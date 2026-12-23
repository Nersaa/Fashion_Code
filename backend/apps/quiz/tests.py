import json
from datetime import timedelta
from io import StringIO
from unittest import mock

from django.contrib.admin.sites import site as admin_site
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.billing.models import Order, Product, Subscription
from apps.billing.tests import MonoTestCase
from apps.lookbooks.models import Lookbook

from . import scoring
from .admin import AttemptAdmin
from .models import Attempt, Option, Question, Result

User = get_user_model()
R, D, G, N, C = scoring.TYPES


def scores(*numbers):
    return dict(zip(scoring.TYPES, numbers))


def post(client, url, data=None, **extra):
    return client.post(url, data or {}, content_type="application/json", **extra)


class ScoringTests(SimpleTestCase):
    def test_the_examples_from_the_stylists_document(self):
        self.assertEqual(scoring.result_for(scores(10, 4, 2, 2, 2)), R)
        self.assertEqual(scoring.result_for(scores(2, 8, 2, 7, 1)), "dramatic-natural")
        self.assertEqual(scoring.result_for(scores(6, 2, 5, 2, 5)), scoring.MULTI)
        self.assertEqual(scoring.close_types(scores(6, 2, 5, 2, 5)), [R, G, C])

    def test_two_answers_ahead_is_a_plain_type_one_is_not(self):
        self.assertEqual(scoring.result_for(scores(8, 6, 2, 2, 2)), R)
        self.assertEqual(scoring.result_for(scores(7, 6, 3, 2, 2)), "romantic-dramatic")
        self.assertEqual(scoring.result_for(scores(4, 4, 4, 4, 4)), scoring.MULTI)

    def test_every_possible_split_has_a_result(self):
        keys = {key for key, _label in scoring.RESULT_CHOICES}
        self.assertEqual(len(keys), 16)
        seen = set()
        for a in range(21):
            for b in range(21 - a):
                for c in range(21 - a - b):
                    for d in range(21 - a - b - c):
                        seen.add(scoring.result_for(scores(a, b, c, d, 20 - a - b - c - d)))
        self.assertEqual(seen, keys)


class ContentTests(TestCase):
    def test_the_whole_test_is_there_in_three_languages(self):
        self.assertEqual(Question.objects.count(), 20)
        for question in Question.objects.prefetch_related("options"):
            self.assertEqual({o.type for o in question.options.all()}, set(scoring.TYPES))
        self.assertEqual({r.key for r in Result.objects.all()}, {key for key, _label in scoring.RESULT_CHOICES})
        for lang in ("en", "ru", "uk"):
            self.assertFalse(Question.objects.filter(**{f"text_{lang}": ""}).exists())
            self.assertFalse(Option.objects.filter(**{f"text_{lang}": ""}).exists())
            for field in ("name", "description", "advice"):
                self.assertFalse(Result.objects.filter(**{f"{field}_{lang}": ""}).exists())


class TakingTestCase(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user("buyer@example.com", "pass-12345-x")
        self.product = Product.objects.create(
            name_en="STYLE DNA test", slug="dna", kind=Product.Kind.DIGITAL, price=19, opens_style_test=True
        )
        self.smart = Product.objects.create(name_en="Smart", slug="smart", kind=Product.Kind.SUBSCRIPTION, price=9)
        self.client.force_login(self.user)

    def buy(self, number=1, status=Order.Status.PAID):
        return Order.objects.create(
            user=self.user, product=self.product, order_id=f"ord-{number}", status=status, amount=19, paid_at=timezone.now()
        )

    def page(self, **query):
        return self.client.get("/api/style-test/", query).json()

    def answer(self, pk, types):
        """Answers the questions in order with these types."""
        for question, style_type in zip(Question.objects.all(), types, strict=True):
            option = question.options.get(type=style_type)
            resp = post(self.client, "/api/style-test/answer/", {"id": pk, "question": question.pk, "option": option.pk})
            self.assertEqual(resp.status_code, 200, resp.content)

    def take(self, types):
        pk = self.page()["id"]
        self.answer(pk, types)
        self.assertEqual(post(self.client, "/api/style-test/finish/", {"id": pk}).status_code, 200)
        return pk


class AccessTests(TakingTestCase):
    def test_only_after_payment(self):
        self.assertEqual(self.page()["state"], "none")
        order = self.buy(status=Order.Status.PENDING)
        self.assertEqual(self.page()["state"], "none")
        order.mark_paid()
        page = self.page()
        self.assertEqual(page["state"], "open")
        self.assertFalse(page["is_preview"])
        self.assertEqual(len(page["questions"]), 20)
        self.page()
        self.assertEqual(Attempt.objects.count(), 1)  # opening the page again doesn't add attempts

    def test_signed_out_and_other_people(self):
        self.buy()
        pk = self.page()["id"]
        self.client.logout()
        self.assertEqual(self.client.get("/api/style-test/").status_code, 401)
        self.assertEqual(post(self.client, "/api/style-test/finish/", {"id": pk}).status_code, 401)
        self.client.force_login(User.objects.create_user("other@example.com", "pass-12345-x"))
        self.assertEqual(self.page(id=pk)["state"], "none")
        option = Option.objects.first()
        resp = post(self.client, "/api/style-test/answer/", {"id": pk, "question": option.question_id, "option": option.pk})
        self.assertEqual(resp.status_code, 404)
        self.assertEqual(Attempt.objects.get(pk=pk).answers, {})

    def test_a_refund_closes_the_test_and_the_result(self):
        order = self.buy()
        pk = self.take([R] * 20)
        self.assertEqual(self.page()["state"], "done")
        order.status = Order.Status.REFUNDED
        order.save()
        self.assertEqual(self.page()["state"], "none")
        self.assertEqual(self.page(id=pk)["state"], "none")

    def test_the_result_outlives_the_order_record(self):
        order = self.buy()
        self.take([R] * 20)
        order.delete()  # payment records are deleted after 3 years
        self.assertEqual(self.page()["state"], "done")

    def test_what_an_answer_counts_for_is_never_sent(self):
        self.buy()
        text = json.dumps(self.page())
        for word in ("type", *scoring.TYPES):
            self.assertNotIn(f'"{word}"', text)
        orders = {tuple(Option.objects.get(pk=o["id"]).type for o in q["options"]) for q in self.page()["questions"]}
        self.assertGreater(len(orders), 5)  # shuffled for each question
        self.assertEqual(self.page()["questions"], self.page()["questions"])  # and the same on every visit


class AnswersTests(TakingTestCase):
    def setUp(self):
        super().setUp()
        self.buy()
        self.pk = self.page()["id"]

    def test_answers_are_saved_and_can_be_changed_before_the_result(self):
        question = Question.objects.first()
        for style_type in (R, C):
            option = question.options.get(type=style_type)
            post(self.client, "/api/style-test/answer/", {"id": self.pk, "question": question.pk, "option": option.pk})
            self.assertEqual(self.page()["questions"][0]["answer"], option.pk)
        self.assertEqual(Attempt.objects.get().answers, {str(question.pk): C})

    def test_all_questions_need_an_answer(self):
        resp = post(self.client, "/api/style-test/finish/", {"id": self.pk}, HTTP_X_LANGUAGE="ru")
        self.assertEqual((resp.status_code, resp.json()["detail"]), (400, "Сначала ответьте на все вопросы."))
        self.assertEqual(self.page()["state"], "open")

    def test_wrong_answers_are_refused(self):
        first, second = Question.objects.all()[:2]
        for question, option in ((first.pk, second.options.first().pk), (first.pk, "x"), (None, None), (first.pk, [1]), (first.pk, 10**30)):
            resp = post(self.client, "/api/style-test/answer/", {"id": self.pk, "question": question, "option": option})
            self.assertEqual(resp.status_code, 400, (question, option))
        self.assertEqual(Attempt.objects.get().answers, {})

    def test_the_result_is_counted_once(self):
        self.answer(self.pk, [D] * 8 + [N] * 7 + [R] * 2 + [G] * 2 + [C])
        post(self.client, "/api/style-test/finish/", {"id": self.pk})
        result = self.client.get("/api/style-test/", headers={"X-Language": "ru"}).json()["result"]
        self.assertEqual((result["name"], result["motto"]), ("Драматик + Натурал", "Wild Power — естественная сила"))
        self.assertEqual([(s["name"], s["count"], s["is_close"]) for s in result["scores"][:3]],
                         [("Драматик", 8, True), ("Натурал", 7, True), ("Романтик", 2, False)])
        self.assertEqual((result["total"], result["parts"]), (20, []))

        option = Option.objects.filter(type=R).first()
        data = {"id": self.pk, "question": option.question_id, "option": option.pk}
        self.assertEqual(post(self.client, "/api/style-test/answer/", data).status_code, 409)
        self.assertEqual(post(self.client, "/api/style-test/finish/", {"id": self.pk}).json()["code"], "done")
        self.assertEqual(post(self.client, "/api/style-test/restart/", {"id": self.pk}).status_code, 403)

    def test_several_types_show_the_text_of_each(self):
        self.take([R] * 6 + [G] * 5 + [C] * 5 + [D] * 2 + [N] * 2)
        result = self.page()["result"]
        self.assertEqual(result["key"], "multi")
        self.assertEqual([part["key"] for part in result["parts"]], [R, G, C])

    def test_a_new_purchase_is_a_new_test_and_the_old_result_stays(self):
        self.take([R] * 20)
        self.buy(2)
        self.assertEqual(self.page()["state"], "open")
        self.assertEqual(self.page(id=self.pk)["result"]["key"], R)
        tests = self.client.get("/api/account/").json()["style_tests"]
        self.assertEqual([(t["done"], t["result"], t["answered"]) for t in tests], [(False, "", 0), (True, "Romantic", 20)])


class AfterTheResultTests(TakingTestCase):
    def setUp(self):
        super().setUp()
        self.buy()

    def test_looks_for_the_type(self):
        def look(title, types, **extra):
            Lookbook.objects.create(title_en=title, style_types=types, **{"status": Lookbook.Status.APPROVED, **extra})

        look("Silk", "romantic,classic")
        look("Closed", "romantic", tier=Lookbook.Tier.SMART)
        look("Leather", "dramatic")
        look("Unmarked", "")
        look("Draft", "romantic", status=Lookbook.Status.DRAFT)
        self.take([R] * 20)
        looks = self.page()["result"]["looks"]
        self.assertEqual({(item["title"], item["is_locked"]) for item in looks}, {("Silk", False), ("Closed", True)})

    def test_the_channel_is_offered_to_those_without_a_subscription(self):
        self.take([R] * 20)
        channel = self.page()["result"]["channel"]
        self.assertFalse(channel["has_access"])
        self.assertEqual((channel["plan"]["slug"], channel["plan"]["is_purchasable"]), ("smart", True))
        Subscription.objects.create(
            user=self.user, product=self.smart, order_id="sub-1", status=Subscription.Status.ACTIVE,
            current_period_end=timezone.now() + timedelta(days=20),
        )
        self.assertTrue(self.page()["result"]["channel"]["has_access"])


@override_settings(MONOBANK_TOKEN="test-token", SITE_URL="https://site.example.com")
class BuyingTests(MonoTestCase):
    def test_from_payment_to_the_test(self):
        user = User.objects.create_user("buyer@example.com", "pass-12345-x")
        Product.objects.create(name_en="STYLE DNA test", slug="dna", kind=Product.Kind.DIGITAL, price=19, opens_style_test=True)
        self.client.force_login(user)
        self.assertEqual(post(self.client, "/api/checkout/dna/", {"consent": True}).status_code, 200)
        order = Order.objects.get()
        self.mono.invoices[order.payment_id] = {
            "invoiceId": order.payment_id, "status": "success", "amount": 1900, "ccy": 978, "reference": order.order_id,
        }
        with self.captureOnCommitCallbacks(execute=True):
            status = self.client.get("/api/payment-status/", {"order": order.order_id}).json()
        self.assertTrue(status["paid"])
        self.assertTrue(status["product"]["opens_style_test"])
        self.assertIn("https://site.example.com/en/style-test/", mail.outbox[-1].body)
        self.assertEqual(self.client.get("/api/style-test/").json()["state"], "open")

        # A second one isn't sold while the first is waiting
        again = post(self.client, "/api/checkout/dna/", {"consent": True})
        self.assertEqual((again.status_code, again.json()["code"]), (409, "test_waiting"))


class StaffTests(TakingTestCase):
    def setUp(self):
        super().setUp()
        self.staff = User.objects.create_superuser("owner@example.com", "pass-12345-x")

    def test_preview_without_a_purchase(self):
        self.client.force_login(self.staff)
        self.assertTrue(self.page()["is_preview"])
        pk = self.take([G] * 20)
        self.assertEqual(self.page()["result"]["key"], G)
        self.assertFalse(self.page()["result"]["channel"]["has_access"])  # the offer as buyers see it
        self.assertEqual(post(self.client, "/api/style-test/restart/", {"id": pk}).status_code, 200)
        self.assertEqual(self.page()["state"], "open")
        self.assertEqual(Attempt.objects.count(), 1)

    @override_settings(ADMIN_2FA=False)
    def test_the_admin_shows_answers_and_opens_the_test_again(self):
        self.buy()
        pk = self.take([N] * 20)
        self.client.force_login(self.staff)
        page = self.client.get(reverse("admin:quiz_attempt_change", args=[pk]))
        self.assertContains(page, "Natural 20")
        self.assertContains(page, Option.objects.filter(type=N).first().text_en)
        for name in ("question", "result", "attempt"):
            self.assertEqual(self.client.get(reverse(f"admin:quiz_{name}_changelist")).status_code, 200)
        self.assertEqual(self.client.get(reverse("admin:quiz_question_add")).status_code, 200)
        self.assertEqual(
            self.client.get(reverse("admin:quiz_question_change", args=[Question.objects.first().pk])).status_code, 200
        )
        self.assertEqual(self.client.get(reverse("admin:quiz_result_change", args=[Result.objects.first().pk])).status_code, 200)

        self.client.post(reverse("admin:quiz_attempt_changelist"), {"action": "take_again", "_selected_action": [pk]})
        attempt = Attempt.objects.get(pk=pk)
        self.assertEqual((attempt.is_done, attempt.answers, attempt.result), (False, {}, ""))
        self.client.force_login(self.user)
        self.assertEqual(self.page()["state"], "open")

    @override_settings(ADMIN_2FA=False)
    def test_looks_are_marked_with_checkboxes(self):
        call_command("setup_roles", stdout=StringIO())
        look = Lookbook.objects.create(title_en="Silk", cover="covers/x.jpg", style_types="romantic")
        self.client.force_login(self.staff)
        url = reverse("admin:lookbooks_lookbook_change", args=[look.pk])
        self.assertContains(self.client.get(url), 'value="romantic" id="id_style_types_0" checked')
        resp = self.client.post(url, {
            "title_en": "Silk", "slug": look.slug, "tier": "free", "season": "all", "status": "draft",
            "style_types": ["dramatic", "classic"],
            "items-TOTAL_FORMS": 0, "items-INITIAL_FORMS": 0,
        })
        self.assertEqual(resp.status_code, 302)
        look.refresh_from_db()
        self.assertEqual(look.style_types, "dramatic,classic")

    def test_the_editor_may_change_texts_but_not_delete(self):
        call_command("setup_roles", stdout=StringIO())
        from django.contrib.auth.models import Group

        from apps.accounts.models import EDITOR_GROUP

        editor = User.objects.create_user("editor@example.com", "pass-12345-x", is_staff=True)
        editor.groups.add(Group.objects.get(name=EDITOR_GROUP))
        self.assertTrue(editor.has_perm("quiz.change_question") and editor.has_perm("quiz.change_result"))
        self.assertFalse(editor.has_perm("quiz.delete_question") or editor.has_perm("quiz.delete_attempt"))
        request = mock.Mock(user=editor)
        self.assertTrue(AttemptAdmin(Attempt, admin_site).has_change_permission(request))


class PersonalDataTests(TakingTestCase):
    def test_the_copy_of_the_data_and_deleting_the_account(self):
        self.buy()
        self.take([C] * 20)
        out = StringIO()
        call_command("export_account", "buyer@example.com", stdout=out)
        test = json.loads(out.getvalue())["style_tests"][0]
        self.assertEqual((test["result"], len(test["answers"])), ("Classic", 20))
        resp = post(self.client, "/api/account/delete/", {"password": "pass-12345-x"})
        self.assertEqual(resp.json(), {"deleted": True})
        self.assertFalse(Attempt.objects.exists())
        self.assertTrue(Order.objects.exists())
