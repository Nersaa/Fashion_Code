import json
from datetime import timedelta
from io import StringIO
from unittest import mock

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.billing.models import Order, Payment, Product, Subscription
from apps.billing.monobank import MonoError
from apps.billing.tests import FakeMono
from apps.lookbooks.models import ItemClick, Lookbook, LookItem
from apps.telegram.models import TelegramMember
from apps.telegram.tests import CHAT, TG_ID, FakeTelegram

from .privacy import cleanup

User = get_user_model()


def post(client, url, data=None, **extra):
    return client.post(url, data or {}, content_type="application/json", **extra)


@override_settings(
    MONOBANK_TOKEN="test-token", TELEGRAM_BOT_TOKEN="test-token", TELEGRAM_CHAT_ID=CHAT,
    TELEGRAM_BOT_USERNAME="lab_bot", TELEGRAM_ORDERS_CHAT_ID="", SITE_URL="https://site.example.com",
)
class YourDataTests(TestCase):
    """Deleting the account, and a copy of the data on request."""

    def setUp(self):
        cache.clear()
        self.mono, self.tg = FakeMono(), FakeTelegram()
        for target, fake in (("apps.billing.monobank.request", self.mono), ("apps.telegram.bot.call", self.tg),
                             ("apps.telegram.services.call", self.tg)):
            patcher = mock.patch(target, fake)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.user = User.objects.create_user("member@example.com", "pass-12345-x")
        self.smart = Product.objects.create(name_en="Smart", slug="smart", kind=Product.Kind.SUBSCRIPTION, price=9)
        self.service = Product.objects.create(name_en="Event outfit", slug="event", kind=Product.Kind.SERVICE, price=35)
        self.order = Order.objects.create(
            user=self.user, product=self.service, order_id="ord-1", status=Order.Status.PAID, amount=35,
            paid_at=timezone.now(), contact_method="whatsapp", contact="+380 67 123 45 67", consent="I accept.",
        )
        Payment.objects.create(order_id="ord-1", payment_id="inv1", status="success", amount=35, currency="EUR")
        self.member = TelegramMember.objects.create(
            user=self.user, telegram_id=TG_ID, username="member_tg", linked_at=timezone.now(), in_channel=True,
        )
        look = Lookbook.objects.create(title_en="Winter", status=Lookbook.Status.APPROVED)
        self.click = ItemClick.objects.create(item=LookItem.objects.create(lookbook=look, title_en="Coat", shop="COS", url="https://example.com/coat"), user=self.user)
        self.client.force_login(self.user)

    def _subscribe(self):
        return Subscription.objects.create(
            user=self.user, product=self.smart, order_id="sub-1", subscription_id="s2_1",
            status=Subscription.Status.ACTIVE, current_period_end=timezone.now() + timedelta(days=20),
        )

    def test_a_copy_of_the_data_on_request(self):
        out = StringIO()
        call_command("export_account", "Member@Example.com", stdout=out)
        data = json.loads(out.getvalue())
        self.assertEqual(data["account"]["email"], "member@example.com")
        self.assertEqual(data["orders"][0]["contact"], "WhatsApp +380 67 123 45 67")
        self.assertEqual(data["payments"][0]["status"], "success")
        self.assertEqual(data["telegram"]["username"], "member_tg")
        self.assertEqual(data["link_clicks"][0]["piece"], "Coat")

    def test_delete_needs_the_password(self):
        resp = post(self.client, "/api/account/delete/", {"password": "wrong"}, HTTP_X_LANGUAGE="ru")
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()["errors"]["password"], ["Неверный пароль."])
        self.assertTrue(User.objects.filter(email="member@example.com").exists())

    def test_delete_erases_the_person_and_keeps_payments_anonymously(self):
        sub = self._subscribe()
        resp = post(self.client, "/api/account/delete/", {"password": "pass-12345-x"}, HTTP_X_LANGUAGE="uk")
        self.assertEqual(resp.json(), {"deleted": True})

        user = User.objects.get(pk=self.user.pk)
        self.assertEqual(user.email, f"deleted-{user.pk}@deleted.invalid")
        self.assertFalse(user.is_active)
        self.assertFalse(user.has_usable_password())
        # mono stops charging and access ends now; the bot removed them from the channel
        self.assertIn(("POST", "/api/merchant/subscription/edit"), [(m, p) for m, p, *_ in self.mono.calls])
        sub.refresh_from_db()
        self.assertEqual(sub.status, Subscription.Status.CANCELED)
        self.assertIn("banChatMember", self.tg.methods())
        self.assertFalse(TelegramMember.objects.exists())
        # Payment records stay, without the contact; clicks lose the account
        self.order.refresh_from_db()
        self.assertEqual((self.order.user_id, self.order.contact, self.order.amount), (user.pk, "", 35))
        self.assertTrue(Payment.objects.filter(order_id="ord-1").exists())
        self.click.refresh_from_db()
        self.assertIsNone(self.click.user)
        # Signed out, and told by email in their language
        self.assertEqual(self.client.get("/api/account/").status_code, 401)
        self.assertEqual(mail.outbox[-1].to, ["member@example.com"])
        self.assertEqual(mail.outbox[-1].subject, "Ваш акаунт видалено")
        # The same email can sign up again
        again = post(self.client, "/api/auth/signup/", {
            "email": "member@example.com", "password1": "pass-12345-y!", "password2": "pass-12345-y!", "accept_terms": True,
        })
        self.assertEqual(again.status_code, 201)

    def test_nothing_changes_when_mono_cant_be_reached(self):
        self._subscribe()
        self.mono.fail = MonoError("Something broke", "", 500)
        resp = post(self.client, "/api/account/delete/", {"password": "pass-12345-x"})
        self.assertEqual(resp.status_code, 503)
        self.assertTrue(User.objects.filter(email="member@example.com", is_active=True).exists())
        self.assertTrue(TelegramMember.objects.exists())

    def test_staff_accounts_are_removed_in_the_admin(self):
        self.user.is_staff = True
        self.user.save()
        self.client.force_login(self.user)
        self.assertFalse(self.client.get("/api/account/").json()["can_delete"])
        self.assertEqual(post(self.client, "/api/account/delete/", {"password": "pass-12345-x"}).status_code, 403)

    def test_the_owner_deletes_on_request(self):
        out = StringIO()
        call_command("delete_account", "Member@Example.com", "--yes", stdout=out)
        self.assertIn("Deleted", out.getvalue())
        self.assertFalse(User.objects.filter(email="member@example.com").exists())


class AdminTests(TestCase):
    @override_settings(ADMIN_2FA=False)
    def test_a_new_address_has_to_be_confirmed_again(self):
        self.client.force_login(User.objects.create_superuser("owner@example.com", "pass-12345-x"))
        user = User.objects.create_user("old@example.com", "pass-12345-x", email_confirmed_at=timezone.now())
        page = f"/admin/accounts/user/{user.pk}/change/"
        form = self.client.get(page).context["adminform"].form
        data = {name: value for name, value in form.initial.items() if value not in (None, False)}
        joined = timezone.localtime(user.date_joined)
        data |= {"date_joined_0": joined.strftime("%Y-%m-%d"), "date_joined_1": joined.strftime("%H:%M:%S"), "is_active": "on"}
        for email, confirmed in (("old@example.com", True), ("new@example.com", False)):
            resp = self.client.post(page, data | {"email": email})
            self.assertEqual(resp.status_code, 302, getattr(resp, "context", None) and resp.context["errors"])
            user.refresh_from_db()
            self.assertEqual((user.email, user.email_confirmed_at is not None), (email, confirmed))


class CleanupTests(TestCase):
    """manage.py cleanup_data keeps data only as long as the privacy policy says."""

    def test_terms_of_the_policy(self):
        now = timezone.now()
        user = User.objects.create_user("member@example.com", "pass-12345-x")
        service = Product.objects.create(name_en="Event outfit", slug="event", kind=Product.Kind.SERVICE, price=35)
        look = Lookbook.objects.create(title_en="Winter", status=Lookbook.Status.APPROVED)
        item = LookItem.objects.create(lookbook=look, title_en="Coat", shop="COS", url="https://example.com/coat")
        old_click, new_click = ItemClick.objects.create(item=item, user=user), ItemClick.objects.create(item=item, user=user)
        ItemClick.objects.filter(pk=old_click.pk).update(created_at=now - timedelta(days=400))

        def order(order_id, **fields):
            return Order.objects.create(user=user, product=service, order_id=order_id, **fields)

        old_contact = order("ord-1", status=Order.Status.PAID, paid_at=now - timedelta(days=400), contact="@old")
        new_contact = order("ord-2", status=Order.Status.PAID, paid_at=now - timedelta(days=10), contact="@new")
        unpaid = order("ord-3", status=Order.Status.CANCELED)
        Order.objects.filter(pk=unpaid.pk).update(created_at=now - timedelta(days=40))
        ancient = order("ord-4", status=Order.Status.PAID, paid_at=now - timedelta(days=4 * 365))
        Order.objects.filter(pk=ancient.pk).update(created_at=now - timedelta(days=4 * 365))
        Payment.objects.create(order_id="ord-4", payment_id="a", status="success")
        Payment.objects.filter(order_id="ord-4").update(received_at=now - timedelta(days=4 * 365))
        Payment.objects.create(order_id="ord-2", payment_id="b", status="success")

        call_command("cleanup_data", stdout=StringIO())

        old_click.refresh_from_db(), new_click.refresh_from_db()
        self.assertIsNone(old_click.user)
        self.assertEqual(new_click.user, user)
        old_contact.refresh_from_db(), new_contact.refresh_from_db()
        self.assertEqual((old_contact.contact, new_contact.contact), ("", "@new"))
        self.assertFalse(Order.objects.filter(pk__in=[unpaid.pk, ancient.pk]).exists())
        self.assertEqual(list(Payment.objects.values_list("order_id", flat=True)), ["ord-2"])

    def test_a_deleted_account_with_nothing_left_goes(self):
        User.objects.create_user("deleted-1@deleted.invalid", None, is_active=False)
        self.assertEqual(cleanup()["deleted accounts removed"], 1)
