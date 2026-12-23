import base64
import json
from datetime import UTC, datetime, timedelta
from io import StringIO
from unittest import mock

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from . import monobank
from .access import has_premium_access
from .forms import clean_contact
from .models import Order, Payment, Product, Subscription
from .services import add_month, apply_subscription

User = get_user_model()
TOKEN = {"MONOBANK_TOKEN": "test-token"}


def _pem(key):
    return key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)


class FakeMono:
    """Stands in for monobank.request: remembers calls and answers like the API does."""

    def __init__(self):
        self.calls = []
        self.invoices = {}  # invoiceId -> status answer
        self.subscriptions = {}  # subscriptionId -> status answer
        self.charges = {}  # subscriptionId -> list of charges
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.fail = None  # a MonoError to raise for every call

    def __call__(self, method, path, *, params=None, body=None):
        self.calls.append((method, path, params, body))
        if self.fail:
            raise self.fail
        number = len(self.calls)
        if path == "/api/merchant/invoice/create":
            return {"invoiceId": f"inv{number}", "pageUrl": f"https://pay.mbnk.biz/inv{number}"}
        if path == "/api/merchant/subscription/create":
            return {"subscriptionId": f"s2_{number}", "pageUrl": f"https://pay.mbnk.biz/s2_{number}"}
        if path == "/api/merchant/invoice/status":
            return self._found(self.invoices, params["invoiceId"])
        if path == "/api/merchant/subscription/status":
            return self._found(self.subscriptions, params["subscriptionId"])
        if path == "/api/merchant/subscription/payments":
            return {"payments": self.charges.get(params["subscriptionId"], []), "pagination": {"totalPages": 1}}
        if path == "/api/merchant/subscription/edit":
            return {}
        if path == "/api/merchant/pubkey":
            return {"key": base64.b64encode(_pem(self.key)).decode()}
        raise AssertionError(f"unexpected call {method} {path}")

    @staticmethod
    def _found(table, key):
        if key not in table:
            raise monobank.MonoError("not found", status=404)
        return table[key]

    def sign(self, body: bytes) -> str:
        return base64.b64encode(self.key.sign(body, ec.ECDSA(hashes.SHA256()))).decode()

    def paths(self):
        return [path for _method, path, _params, _body in self.calls]

    def bodies(self, path):
        return [body for _method, called, _params, body in self.calls if called == path]


class MonoTestCase(TestCase):
    """Tests never reach the real mono: monobank.request is a FakeMono."""

    def setUp(self):
        super().setUp()
        cache.clear()  # mono's key and the rate limit counters
        self.mono = FakeMono()
        patcher = mock.patch("apps.billing.monobank.request", self.mono)
        patcher.start()
        self.addCleanup(patcher.stop)

    def webhook(self, payload, signature=None):
        body = json.dumps(payload).encode()
        return self.client.post(
            reverse("mono_webhook"), data=body, content_type="application/json",
            HTTP_X_SIGN=signature if signature is not None else self.mono.sign(body),
        )


def charge(moment, status="success", amount=900):
    return {"amount": amount, "ccy": 978, "status": status, "chargedAt": moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")}


@override_settings(**TOKEN)
class SignatureTests(MonoTestCase):
    def test_genuine_body_passes_and_tampered_fails(self):
        body = b'{"invoiceId": "inv1", "status": "success"}'
        self.assertTrue(monobank.verify(body, self.mono.sign(body)))
        self.assertFalse(monobank.verify(body.replace(b"success", b"failure"), self.mono.sign(body)))
        self.assertFalse(monobank.verify(body, "not base64!"))
        self.assertFalse(monobank.verify(body, ""))
        self.assertEqual(self.mono.paths().count("/api/merchant/pubkey"), 2)  # fetched, then once more on a mismatch

    def test_key_is_cached_and_refetched_when_mono_changes_it(self):
        body = b"{}"
        self.assertTrue(monobank.verify(body, self.mono.sign(body)))
        self.assertTrue(monobank.verify(body, self.mono.sign(body)))
        self.assertEqual(self.mono.paths().count("/api/merchant/pubkey"), 1)
        self.mono.key = ec.generate_private_key(ec.SECP256R1())  # mono rotated its key
        self.assertTrue(monobank.verify(body, self.mono.sign(body)))
        self.assertEqual(self.mono.paths().count("/api/merchant/pubkey"), 2)

    def test_amounts_and_months(self):
        self.assertEqual(monobank.to_cents("9.00"), 900)
        self.assertEqual(monobank.to_cents("29.995"), 3000)
        self.assertEqual(str(monobank.from_cents(2900)), "29")
        self.assertEqual((monobank.currency_number("eur"), monobank.currency_code(980)), (978, "UAH"))
        self.assertEqual(add_month(datetime(2027, 1, 31, 10)), datetime(2027, 2, 28, 10))
        self.assertEqual(add_month(datetime(2026, 12, 15)), datetime(2027, 1, 15))


@override_settings(**TOKEN)
class WebhookTests(MonoTestCase):
    def setUp(self):
        super().setUp()
        self.user = User.objects.create_user("girl@example.com", "pass-12345-x")
        self.season = Product.objects.create(name_en="Season", slug="season", kind=Product.Kind.PASS, price=29, access_days=92)
        self.monthly = Product.objects.create(name_en="Smart", slug="smart", kind=Product.Kind.SUBSCRIPTION, price=9)

    def _invoice(self, invoice_id="inv1", status="success", **extra):
        return {"invoiceId": invoice_id, "status": status, "amount": 2900, "ccy": 978, "reference": "ord-1",
                "modifiedDate": "2026-12-17T10:00:00Z", **extra}

    def test_bad_signature_rejected(self):
        Order.objects.create(user=self.user, product=self.season, order_id="ord-1", payment_id="inv1")
        resp = self.webhook(self._invoice(), signature=base64.b64encode(b"forged").decode())
        self.assertEqual(resp.status_code, 400)
        self.assertFalse(Payment.objects.exists())
        self.assertEqual(Order.objects.get().status, Order.Status.PENDING)

    def test_paid_invoice_opens_access(self):
        Order.objects.create(user=self.user, product=self.season, order_id="ord-1", payment_id="inv1")
        self.assertFalse(has_premium_access(self.user))

        resp = self.webhook(self._invoice())

        self.assertEqual(resp.status_code, 200)
        order = Order.objects.get()
        self.assertEqual(order.status, Order.Status.PAID)
        self.assertEqual((str(order.amount), order.currency, order.payment_id), ("29.00", "EUR", "inv1"))
        self.assertAlmostEqual(
            (order.access_until - timezone.now()).total_seconds(), timedelta(days=92).total_seconds(), delta=60
        )
        self.assertTrue(has_premium_access(self.user))
        self.assertEqual(Payment.objects.get().status, "success")

    def test_same_webhook_twice_is_handled_once(self):
        Order.objects.create(user=self.user, product=self.season, order_id="ord-1", payment_id="inv1")
        self.webhook(self._invoice())
        first_until = Order.objects.get().access_until
        self.assertEqual(self.webhook(self._invoice()).status_code, 200)
        self.assertEqual(Order.objects.get().access_until, first_until)
        self.assertEqual(Payment.objects.count(), 1)

    def test_order_found_by_reference(self):
        Order.objects.create(user=self.user, product=self.season, order_id="ord-1")
        self.webhook(self._invoice())
        self.assertEqual(Order.objects.get().status, Order.Status.PAID)

    def _smart(self, days, **extra):
        return Subscription.objects.create(
            user=self.user, product=self.monthly, order_id="sub-1", subscription_id="s2_1",
            status=Subscription.Status.ACTIVE, current_period_end=timezone.now() + timedelta(days=days), **extra,
        )

    def _pay_for_season(self):
        order = Order.objects.create(user=self.user, product=self.season, order_id="ord-1", payment_id="inv1")
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.webhook(self._invoice()).status_code, 200)
        order.refresh_from_db()
        return order

    def assertDaysLeft(self, moment, days):
        self.assertAlmostEqual((moment - timezone.now()).total_seconds(), timedelta(days=days).total_seconds(), delta=60)

    def test_a_season_replaces_the_subscription_and_keeps_its_days(self):
        sub = self._smart(20)
        order = self._pay_for_season()
        self.assertDaysLeft(order.access_until, 112)  # 20 paid days + 92
        sub.refresh_from_db()
        self.assertTrue(sub.cancel_at_period_end)
        self.assertEqual(sub.status, Subscription.Status.ACTIVE)  # access is never interrupted
        self.assertEqual(
            self.mono.bodies("/api/merchant/subscription/edit"), [{"action": "cancel", "subscriptionId": "s2_1"}]
        )

    def test_a_season_after_a_cancelled_subscription_keeps_its_days_too(self):
        self._smart(20, cancel_at_period_end=True)
        self.assertDaysLeft(self._pay_for_season().access_until, 112)
        self.assertNotIn("/api/merchant/subscription/edit", self.mono.paths())  # nothing left to stop

    def test_an_ended_subscription_adds_nothing_to_a_season(self):
        self._smart(-1)  # in the days of grace: still active, but not a day is paid for
        self.assertDaysLeft(self._pay_for_season().access_until, 92)

    def test_the_owner_hears_when_mono_doesnt_stop_the_replaced_subscription(self):
        sub = self._smart(20)
        with (
            override_settings(ADMINS=["owner@example.com"]),
            mock.patch("apps.billing.monobank.cancel_subscription", side_effect=monobank.MonoError("down", status=500)),
            self.assertLogs("apps.billing.services", "ERROR"),
        ):
            order = self._pay_for_season()
        self.assertEqual(order.status, Order.Status.PAID)  # the payment itself isn't lost
        self.assertDaysLeft(order.access_until, 112)
        sub.refresh_from_db()
        self.assertFalse(sub.cancel_at_period_end)
        self.assertTrue(any("Cancel a subscription by hand" in message.subject for message in mail.outbox))

    def test_other_purchases_leave_the_subscription_alone(self):
        sub = self._smart(20)
        self.season.kind = Product.Kind.DIGITAL
        self.season.save()
        self.assertIsNone(self._pay_for_season().access_until)
        sub.refresh_from_db()
        self.assertFalse(sub.cancel_at_period_end)

    def test_second_season_extends_access(self):
        Order.objects.create(user=self.user, product=self.season, order_id="ord-1", payment_id="inv1")
        Order.objects.create(user=self.user, product=self.season, order_id="ord-2", payment_id="inv2")
        self.webhook(self._invoice("inv1"))
        self.webhook(self._invoice("inv2", reference="ord-2"))
        first, second = (Order.objects.get(order_id=o).access_until for o in ("ord-1", "ord-2"))
        self.assertAlmostEqual((second - first).total_seconds(), timedelta(days=92).total_seconds(), delta=60)

    def test_unfinished_failed_and_expired_invoices_do_not_open_access(self):
        Order.objects.create(user=self.user, product=self.season, order_id="ord-1", payment_id="inv1")
        self.webhook(self._invoice(status="processing"))
        self.assertEqual(Order.objects.get().status, Order.Status.PENDING)
        self.assertFalse(Payment.objects.exists())  # not final: nothing recorded
        self.webhook(self._invoice(status="failure"))
        self.assertEqual(Order.objects.get().status, Order.Status.FAILED)
        Order.objects.create(user=self.user, product=self.season, order_id="ord-2", payment_id="inv2")
        self.webhook(self._invoice("inv2", status="expired", reference="ord-2"))
        self.assertEqual(Order.objects.get(order_id="ord-2").status, Order.Status.CANCELED)
        self.assertFalse(has_premium_access(self.user))

    def test_refund_closes_access(self):
        Order.objects.create(user=self.user, product=self.season, order_id="ord-1", payment_id="inv1")
        self.webhook(self._invoice())
        self.assertTrue(has_premium_access(self.user))
        self.webhook(self._invoice(status="reversed", finalAmount=0))
        self.assertEqual(Order.objects.get().status, Order.Status.REFUNDED)
        self.assertFalse(has_premium_access(self.user))

    def test_unknown_invoice_is_logged_and_accepted(self):
        self.assertEqual(self.webhook(self._invoice("inv-unknown", reference="")).status_code, 200)
        self.assertEqual(Payment.objects.get().payment_id, "inv-unknown")

    def test_paid_order_is_confirmed_by_email_in_the_buyers_language(self):
        """Art. 13 of the consumer protection law: the terms are confirmed by an electronic message."""
        Order.objects.create(user=self.user, product=self.season, order_id="ord-1", payment_id="inv1",
                             consent="Я принимаю публичную оферту.", language="ru")
        with self.captureOnCommitCallbacks(execute=True):
            self.webhook(self._invoice())
        with self.captureOnCommitCallbacks(execute=True):
            self.webhook(self._invoice())  # mono repeats the webhook: still one email
        self.assertEqual(len(mail.outbox), 1)
        email = mail.outbox[0]
        self.assertEqual(email.to, ["girl@example.com"])
        self.assertIn("Подтверждение оплаты", email.subject)
        self.assertIn("Я принимаю публичную оферту.", email.body)
        self.assertIn("29.00 EUR", email.body)
        self.assertIn("/ru/refunds/", email.body)

    def test_started_subscription_is_confirmed_once(self):
        Subscription.objects.create(user=self.user, product=self.monthly, order_id="sub-1", subscription_id="s2_1",
                                    consent="I accept the public offer.", language="en")
        self.mono.subscriptions["s2_1"] = {"subscriptionId": "s2_1", "status": "active", "summary": {"totalPaid": 1}}
        self.mono.charges["s2_1"] = [charge(timezone.now() - timedelta(minutes=5))]
        with self.captureOnCommitCallbacks(execute=True):
            self.webhook({"subscriptionId": "s2_1"})
        with self.captureOnCommitCallbacks(execute=True):
            self.webhook({"subscriptionId": "s2_1"})
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("renews every month", mail.outbox[0].body)
        self.assertIn("/en/accounts/", mail.outbox[0].body)

    def test_subscription_month_by_month(self):
        sub = Subscription.objects.create(user=self.user, product=self.monthly, order_id="sub-1", subscription_id="s2_1")
        first = timezone.now().replace(microsecond=0) - timedelta(minutes=5)
        self.mono.subscriptions["s2_1"] = {"subscriptionId": "s2_1", "status": "active", "summary": {"totalPaid": 1}}
        self.mono.charges["s2_1"] = [charge(first)]

        # The first charge: mono's webhook says the subscription changed, we ask where it stands
        self.assertEqual(self.webhook({"subscriptionId": "s2_1"}).status_code, 200)
        sub.refresh_from_db()
        self.assertEqual(sub.status, Subscription.Status.ACTIVE)
        self.assertEqual(sub.current_period_end, add_month(first))
        self.assertTrue(has_premium_access(self.user))

        # A month later mono charges again: one more month from that charge
        second = add_month(first)
        self.mono.charges["s2_1"].append(charge(second))
        self.webhook({"subscriptionId": "s2_1"})
        self.webhook({"subscriptionId": "s2_1"})
        sub.refresh_from_db()
        self.assertEqual(sub.current_period_end, add_month(second))
        self.assertEqual(Payment.objects.filter(order_id="sub-1", status="success").count(), 2)

        # A failed charge changes nothing
        self.mono.charges["s2_1"].append(charge(add_month(second), status="failure"))
        self.webhook({"subscriptionId": "s2_1"})
        sub.refresh_from_db()
        self.assertEqual(sub.current_period_end, add_month(second))

        # Stopped in mono: access lasts until the paid date
        self.mono.subscriptions["s2_1"]["status"] = "cancelled"
        self.webhook({"subscriptionId": "s2_1"})
        sub.refresh_from_db()
        self.assertTrue(sub.cancel_at_period_end)

    def test_paid_until_is_monos_next_charge_date(self):
        sub = Subscription.objects.create(user=self.user, product=self.monthly, order_id="sub-1", subscription_id="s2_1")
        paid_at = datetime(2026, 12, 18, 1, 8, tzinfo=UTC)
        apply_subscription(sub, {"status": "active", "summary": {"totalPaid": 1},
                                 "nextChargeDate": "2027-01-16T23:09:22Z"}, [charge(paid_at)])
        sub.refresh_from_db()
        self.assertEqual(sub.current_period_end, datetime(2027, 1, 16, 23, 9, 22, tzinfo=UTC))

    def test_subscription_never_paid_and_stopped(self):
        Subscription.objects.create(user=self.user, product=self.monthly, order_id="sub-1", subscription_id="s2_1")
        self.mono.subscriptions["s2_1"] = {"status": "cancelled", "summary": {"totalPaid": 0}}
        self.webhook({"subscriptionId": "s2_1"})
        self.assertEqual(Subscription.objects.get().status, Subscription.Status.CANCELED)
        self.assertFalse(has_premium_access(self.user))

    def test_paid_but_no_charge_list_uses_the_next_charge_date(self):
        sub = Subscription.objects.create(user=self.user, product=self.monthly, order_id="sub-1", subscription_id="s2_1")
        apply_subscription(sub, {"status": "active", "summary": {"totalPaid": 1},
                                 "nextChargeDate": "2027-01-17T10:00:00Z"}, [])
        sub.refresh_from_db()
        self.assertEqual((sub.status, sub.current_period_end), ("active", datetime(2027, 1, 17, 10, tzinfo=UTC)))

    def test_cancelled_by_the_stylist_is_not_reopened(self):
        sub = Subscription.objects.create(
            user=self.user, product=self.monthly, order_id="sub-1", subscription_id="s2_1",
            status=Subscription.Status.CANCELED, current_period_end=timezone.now(),
        )
        self.mono.subscriptions["s2_1"] = {"status": "active"}
        self.mono.charges["s2_1"] = [charge(timezone.now() - timedelta(days=3))]
        self.webhook({"subscriptionId": "s2_1"})
        sub.refresh_from_db()
        self.assertEqual(sub.status, Subscription.Status.CANCELED)

    def test_renewal_has_three_days_of_grace(self):
        sub = Subscription.objects.create(
            user=self.user, product=self.monthly, order_id="sub-1", status=Subscription.Status.ACTIVE,
            current_period_end=timezone.now() - timedelta(days=1),
        )
        self.assertTrue(has_premium_access(self.user))  # the monthly charge may still come
        sub.cancel_at_period_end = True
        sub.save()
        self.assertFalse(has_premium_access(self.user))  # cancelled: ends on the paid date
        sub.cancel_at_period_end = False
        sub.current_period_end = timezone.now() - timedelta(days=4)
        sub.save()
        self.assertFalse(has_premium_access(self.user))

    def test_handler_error_lets_mono_retry(self):
        Order.objects.create(user=self.user, product=self.season, order_id="ord-1", payment_id="inv1")
        self.client.raise_request_exception = False
        with mock.patch("apps.billing.services._order_result", side_effect=RuntimeError):
            resp = self.webhook(self._invoice())
        self.assertEqual(resp.status_code, 500)
        self.assertFalse(Payment.objects.exists())  # not marked as handled, so the retry is


def post_json(client, url, data=None, **extra):
    return client.post(url, data or {}, content_type="application/json", **extra)


@override_settings(**TOKEN)
class CheckoutTests(MonoTestCase):
    """The checkout page asks /api/products/<slug>/, its button posts to /api/checkout/<slug>/."""

    def setUp(self):
        super().setUp()
        self.user = User.objects.create_user("girl@example.com", "pass-12345-x")
        self.product = Product.objects.create(
            name_en="Season", name_ru="Сезон", slug="season", kind=Product.Kind.PASS, price=29, access_days=92,
        )
        self.url = "/api/checkout/season/"

    def test_product_page_data(self):
        data = self.client.get("/api/products/season/").json()
        self.assertTrue(data["payments_enabled"])
        self.assertEqual(data["product"]["price"], "29.00")
        self.assertTrue(data["product"]["is_purchasable"])
        # The words that link to the documents are tagged; the site turns them into links
        self.assertIn("<terms>public offer</terms>", data["consent_label"])
        self.assertIn("<refunds>refund rules</refunds>", data["consent_label"])
        self.assertIn("<privacy>privacy policy</privacy>", data["consent_label"])
        self.assertIn("access right after payment", data["consent_label"])
        self.assertEqual(self.client.get("/api/products/nope/").status_code, 404)

    def test_product_in_russian(self):
        data = self.client.get("/api/products/season/", HTTP_X_LANGUAGE="ru").json()
        self.assertEqual(data["product"]["name"], "Сезон")
        self.assertIn("<terms>публичную оферту</terms>", data["consent_label"])

    def test_anonymous_has_to_sign_in(self):
        resp = post_json(self.client, self.url, {"consent": True})
        self.assertEqual(resp.status_code, 401)
        self.assertEqual(resp.json()["code"], "not_authenticated")
        self.assertFalse(Order.objects.exists())

    def test_without_a_token_payments_are_off(self):
        self.client.force_login(self.user)
        with self.settings(MONOBANK_TOKEN=""):
            self.assertFalse(self.client.get("/api/products/season/").json()["payments_enabled"])
            resp = post_json(self.client, self.url, {"consent": True})
        self.assertEqual(resp.status_code, 503)
        self.assertEqual(resp.json()["code"], "payments_off")
        self.assertFalse(Order.objects.exists())
        self.assertEqual(self.mono.calls, [])

    def test_consent_required(self):
        self.client.force_login(self.user)
        resp = post_json(self.client, self.url, {})
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()["errors"]["consent"], ["Tick the box to continue to payment."])
        self.assertFalse(Order.objects.exists())

    @override_settings(SITE_URL="https://site.example.com")
    def test_returns_the_mono_page_and_creates_pending_order(self):
        self.client.force_login(self.user)

        resp = post_json(self.client, self.url, {"consent": True}, HTTP_X_LANGUAGE="uk")

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json(), {"url": "https://pay.mbnk.biz/inv1"})
        order = Order.objects.get()
        self.assertEqual((order.status, order.payment_id), (Order.Status.PENDING, "inv1"))
        body = self.mono.bodies("/api/merchant/invoice/create")[0]
        self.assertEqual((body["amount"], body["ccy"], body["paymentType"]), (2900, 978, "debit"))
        self.assertEqual(body["merchantPaymInfo"]["reference"], order.order_id)
        self.assertIn("Season", body["merchantPaymInfo"]["destination"])
        # mono sends the buyer back to the site, in their language, and reports to the server
        self.assertEqual(body["redirectUrl"], f"https://site.example.com/uk/billing/success/?order={order.order_id}")
        self.assertEqual(body["webHookUrl"], "https://site.example.com/billing/mono/")

    @override_settings(SITE_URL="http://localhost:3000")
    def test_locally_no_webhook_is_asked_for(self):
        self.client.force_login(self.user)
        post_json(self.client, self.url, {"consent": True})
        body = self.mono.bodies("/api/merchant/invoice/create")[0]
        self.assertNotIn("webHookUrl", body)
        self.assertTrue(body["redirectUrl"].startswith("http://localhost:3000/"))

    @override_settings(SITE_URL="https://site.example.com")
    def test_subscription_checkout(self):
        Product.objects.create(name_en="Smart", slug="smart", kind=Product.Kind.SUBSCRIPTION, price=9)
        self.client.force_login(self.user)
        url = post_json(self.client, "/api/checkout/smart/", {"consent": True}).json()["url"]
        sub = Subscription.objects.get()
        self.assertEqual(url, f"https://pay.mbnk.biz/{sub.subscription_id}")
        self.assertEqual(sub.status, Subscription.Status.PENDING)
        body = self.mono.bodies("/api/merchant/subscription/create")[0]
        self.assertEqual((body["amount"], body["ccy"], body["interval"]), (900, 978, "1m"))
        self.assertEqual(body["redirectUrl"], f"https://site.example.com/en/billing/success/?order={sub.order_id}")
        self.assertEqual(body["webHookUrls"], {
            "chargeUrl": "https://site.example.com/billing/mono/", "statusUrl": "https://site.example.com/billing/mono/",
        })
        self.assertFalse(Order.objects.exists())

    def test_mono_refusing_is_reported_and_nothing_is_saved(self):
        self.mono.fail = monobank.MonoError("Invalid ccy", "BAD_REQUEST", 400)
        self.client.force_login(self.user)
        resp = post_json(self.client, self.url, {"consent": True})
        self.assertEqual(resp.status_code, 503)
        self.assertEqual(resp.json()["code"], "payment_error")
        self.assertFalse(Order.objects.exists())

    def test_service_has_its_own_consent(self):
        Product.objects.create(name_en="Personal", slug="personal", kind=Product.Kind.PERSONAL, price=250, price_from=True)
        data = self.client.get("/api/products/personal/").json()
        self.assertIn("start right after payment", data["consent_label"])  # services start at once
        self.assertEqual((data["product"]["price"], data["product"]["price_from"]), ("250.00", True))
        Product.objects.create(name_en="Event outfit", slug="event", kind=Product.Kind.SERVICE, price=35)
        self.assertIn("<refunds>", self.client.get("/api/products/event/").json()["consent_label"])
        ru = self.client.get("/api/products/event/", HTTP_X_LANGUAGE="ru").json()["consent_label"]
        self.assertIn("публичную оферту", ru)

    @override_settings(SITE_URL="https://site.example.com")
    def test_the_consent_is_kept_with_the_order(self):
        self.client.force_login(self.user)
        post_json(self.client, self.url, {"consent": True}, HTTP_X_LANGUAGE="ru")
        order = Order.objects.get()
        self.assertIn("публичную оферту", order.consent)
        self.assertIn("правила возврата", order.consent)
        self.assertNotIn("<", order.consent)  # kept as plain text
        self.assertEqual(order.language, "ru")
        self.assertAlmostEqual((timezone.now() - order.consented_at).total_seconds(), 0, delta=60)

    def test_a_service_asks_where_the_stylist_should_write(self):
        Product.objects.create(name_en="Event outfit", slug="event", kind=Product.Kind.SERVICE, price=35)
        self.client.force_login(self.user)
        self.assertTrue(self.client.get("/api/products/event/").json()["needs_contact"])
        self.assertFalse(self.client.get("/api/products/season/").json()["needs_contact"])

        resp = post_json(self.client, "/api/checkout/event/", {"consent": True})
        self.assertEqual(resp.status_code, 400)
        self.assertIn("contact_method", resp.json()["errors"])
        self.assertIn("contact", resp.json()["errors"])
        for method, value in (("whatsapp", "067 123 45 67"), ("telegram", "@ab"), ("telegram", "+38 0")):
            resp = post_json(self.client, "/api/checkout/event/", {"consent": True, "contact_method": method, "contact": value})
            self.assertIn("contact", resp.json()["errors"], value)
        self.assertFalse(Order.objects.exists())

        resp = post_json(self.client, "/api/checkout/event/",
                         {"consent": True, "contact_method": "whatsapp", "contact": " +380 67  123-45-67 "})
        self.assertEqual(resp.status_code, 200)
        order = Order.objects.get()
        self.assertEqual((order.contact_method, order.contact), ("whatsapp", "+380 67 123-45-67"))
        self.assertEqual(order.contact_url, "https://wa.me/380671234567")
        self.assertEqual(order.contact_display, "WhatsApp +380 67 123-45-67")
        # Next time the field is filled in
        self.assertEqual(self.client.get("/api/products/event/").json()["contact"],
                         {"method": "whatsapp", "value": "+380 67 123-45-67"})

        post_json(self.client, "/api/checkout/event/", {"consent": True, "contact_method": "telegram", "contact": "anna_style"})
        order = Order.objects.latest("created_at")
        self.assertEqual((order.contact, order.contact_url), ("@anna_style", "https://t.me/anna_style"))

    def test_phone_numbers(self):
        for code, typed, saved in (
            ("380", "67 123 45 67", "+380 671234567"),
            ("380", "(067) 123-45-67", "+380 671234567"),  # the first zero isn't dialled from abroad
            ("380", "380 67 123 45 67", "+380 671234567"),  # the code once more
            ("48", "512.345.678", "+48 512345678"),
            ("48", "48 512 345 678", "+48 512345678"),
            ("48", "483 456 789", "+48 483456789"),  # starts like the code, but it's the number itself
            ("39", "06 1234 5678", "+39 0612345678"),  # Italy keeps the zero
            ("380", "+48 512 345 678", "+48 512 345 678"),  # a full number beats the picked country
            ("", "+48 512 345 678", "+48 512 345 678"),
            ("", "0048 512 345 678", "+48 512 345 678"),
        ):
            with self.subTest(code=code, typed=typed):
                self.assertEqual(clean_contact("whatsapp", typed, code), saved)
        for code, typed, error in (
            ("", "48 512 345 678", "phone_country"),  # the country is never guessed
            ("", "067 123 45 67", "phone_country"),
            ("", "+067 123 45 67", "phone"),
            ("", "+0048 512 345 678", "phone"),
            ("380", "67 123 45 6", "phone"),
            ("48", "512 345 678 9", "phone"),
            ("49", "123", "phone"),
            ("49", "anna_style", "phone"),
            ("", "@", "username"),
        ):
            with self.subTest(code=code, typed=typed), self.assertRaises(ValidationError) as caught:
                clean_contact("telegram", typed, code)
            self.assertEqual(caught.exception.code, error)
        self.assertEqual(clean_contact("telegram", "ab12345"), "@ab12345")

    def test_the_country_picked_on_the_site_goes_into_the_number(self):
        Product.objects.create(name_en="Event outfit", slug="event", kind=Product.Kind.SERVICE, price=35)
        self.client.force_login(self.user)
        data = {"consent": True, "contact_method": "telegram", "contact": "512 345 678"}
        errors = post_json(self.client, "/api/checkout/event/", data, HTTP_X_LANGUAGE="ru").json()["errors"]
        self.assertEqual(errors, {"contact": ["Это номер телефона: выберите «Номер телефона» и свою страну."]})
        self.assertEqual(post_json(self.client, "/api/checkout/event/", {**data, "contact_code": "48"}).status_code, 200)
        order = Order.objects.get()
        self.assertEqual((order.contact, order.contact_url), ("+48 512345678", "https://t.me/+48512345678"))

    def test_non_services_dont_ask_for_a_contact(self):
        self.client.force_login(self.user)
        self.assertEqual(post_json(self.client, self.url, {"consent": True}).status_code, 200)
        self.assertEqual(Order.objects.get().contact, "")

    def test_too_many_payment_pages_are_refused_for_a_while(self):
        self.client.force_login(self.user)
        for _ in range(10):
            self.assertEqual(post_json(self.client, self.url, {"consent": True}).status_code, 200)
        resp = post_json(self.client, self.url, {"consent": True})
        self.assertEqual(resp.status_code, 429)
        self.assertEqual(resp.json()["code"], "too_many_attempts")
        self.assertTrue(int(resp["Retry-After"]) > 0)

    def test_coming_soon_cannot_be_bought(self):
        Product.objects.create(name_en="Style DNA", slug="style-dna", kind=Product.Kind.DIGITAL, price=59, coming_soon=True)
        self.client.force_login(self.user)
        self.assertFalse(self.client.get("/api/products/style-dna/").json()["product"]["is_purchasable"])
        resp = post_json(self.client, "/api/checkout/style-dna/", {"consent": True})
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(resp.json()["code"], "not_purchasable")
        self.assertFalse(Order.objects.exists())

    def test_free_plan_cannot_be_bought(self):
        self.product.price = 0
        self.product.save()
        self.client.force_login(self.user)
        self.assertEqual(post_json(self.client, self.url, {"consent": True}).status_code, 409)
        self.assertFalse(Order.objects.exists())

    def test_second_subscription_is_refused(self):
        monthly = Product.objects.create(name_en="Smart", slug="smart", kind=Product.Kind.SUBSCRIPTION, price=9)
        Subscription.objects.create(
            user=self.user, product=monthly, order_id="sub-1", status="active",
            current_period_end=timezone.now() + timedelta(days=10),
        )
        self.client.force_login(self.user)
        resp = post_json(self.client, "/api/checkout/smart/", {"consent": True})
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(resp.json()["code"], "already_subscribed")


@override_settings(**TOKEN)
class AccountTests(MonoTestCase):
    def setUp(self):
        super().setUp()
        self.user = User.objects.create_user("girl@example.com", "pass-12345-x")
        self.product = Product.objects.create(name_en="Season", slug="season", kind=Product.Kind.PASS, price=29)
        self.monthly = Product.objects.create(name_en="Smart", slug="smart", kind=Product.Kind.SUBSCRIPTION, price=9)

    def test_needs_sign_in(self):
        self.assertEqual(self.client.get("/api/account/").status_code, 401)
        self.assertEqual(self.client.get("/api/payment-status/").status_code, 401)
        self.assertEqual(post_json(self.client, "/api/account/cancel/").status_code, 401)

    def test_access_and_purchases(self):
        Order.objects.create(
            user=self.user, product=self.product, order_id="ord-1", status=Order.Status.PAID,
            amount=29, access_until=timezone.now() + timedelta(days=30), paid_at=timezone.now(),
        )
        Order.objects.create(user=self.user, product=self.product, order_id="ord-2")  # pending
        self.client.force_login(self.user)
        data = self.client.get("/api/account/").json()
        self.assertTrue(data["has_access"])
        self.assertIsNotNone(data["access_until"])
        self.assertEqual([(o["name"], o["amount"], o["status"]) for o in data["orders"]], [("Season", "29.00", "paid")])
        self.assertFalse(data["can_cancel"])

        status = self.client.get("/api/payment-status/", {"order": "ord-1"}).json()
        self.assertTrue(status["paid"])
        self.assertEqual(status["product"], {"name": "Season", "is_service": False, "opens_style_test": False})
        self.assertEqual(status["email"], "girl@example.com")
        self.assertEqual(self.mono.calls, [])  # already paid: mono isn't asked

    def test_thank_you_page_asks_mono_about_a_pending_order(self):
        Order.objects.create(user=self.user, product=self.product, order_id="ord-1", payment_id="inv7")
        self.mono.invoices["inv7"] = {"invoiceId": "inv7", "status": "success", "amount": 2900, "ccy": 978}
        self.client.force_login(self.user)
        status = self.client.get("/api/payment-status/", {"order": "ord-1"}).json()
        self.assertTrue(status["paid"])
        self.assertEqual(self.mono.calls[0][1:3], ("/api/merchant/invoice/status", {"invoiceId": "inv7"}))
        self.assertEqual(Order.objects.get().status, Order.Status.PAID)

    def test_thank_you_page_for_a_subscription(self):
        Subscription.objects.create(user=self.user, product=self.monthly, order_id="sub-1", subscription_id="s2_1")
        self.mono.subscriptions["s2_1"] = {"status": "active"}
        self.client.force_login(self.user)
        self.assertFalse(self.client.get("/api/payment-status/", {"order": "sub-1"}).json()["paid"])  # not charged yet
        self.mono.charges["s2_1"] = [charge(timezone.now())]
        self.assertTrue(self.client.get("/api/payment-status/", {"order": "sub-1"}).json()["paid"])
        self.assertEqual(Subscription.objects.get().status, Subscription.Status.ACTIVE)

    def test_someone_elses_order_is_not_shown(self):
        other = User.objects.create_user("other@example.com", "pass-12345-x")
        Order.objects.create(user=other, product=self.product, order_id="ord-1", status=Order.Status.PAID)
        self.client.force_login(self.user)
        status = self.client.get("/api/payment-status/", {"order": "ord-1"}).json()
        self.assertFalse(status["paid"])
        self.assertIsNone(status["product"])

    def test_cancel_without_subscription(self):
        self.client.force_login(self.user)
        resp = post_json(self.client, "/api/account/cancel/")
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()["detail"], "There is no subscription to cancel.")

    def test_member_cancels_the_subscription(self):
        Subscription.objects.create(
            user=self.user, product=self.monthly, order_id="sub-1", subscription_id="s2_1", status="active",
            current_period_end=timezone.now() + timedelta(days=12),
        )
        self.client.force_login(self.user)
        self.assertTrue(self.client.get("/api/account/").json()["can_cancel"])

        resp = post_json(self.client, "/api/account/cancel/")

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(self.mono.bodies("/api/merchant/subscription/edit"), [{"action": "cancel", "subscriptionId": "s2_1"}])
        self.assertTrue(Subscription.objects.get().cancel_at_period_end)
        self.assertTrue(has_premium_access(self.user))  # until the paid date
        data = self.client.get("/api/account/").json()
        self.assertFalse(data["can_cancel"])
        self.assertTrue(data["subscriptions"][0]["cancel_at_period_end"])

    def test_cancel_when_mono_refuses(self):
        Subscription.objects.create(
            user=self.user, product=self.monthly, order_id="sub-1", subscription_id="s2_1", status="active",
            current_period_end=timezone.now() + timedelta(days=12),
        )
        self.mono.fail = monobank.MonoError("Something broke", "", 500)
        self.client.force_login(self.user)
        self.assertEqual(post_json(self.client, "/api/account/cancel/").status_code, 503)
        self.assertFalse(Subscription.objects.get().cancel_at_period_end)

    def test_cancel_of_a_subscription_mono_doesnt_know(self):
        Subscription.objects.create(
            user=self.user, product=self.monthly, order_id="sub-1", subscription_id="s2_gone", status="active",
            current_period_end=timezone.now() + timedelta(days=12),
        )
        self.mono.fail = monobank.MonoError("not found", "", 404)
        self.client.force_login(self.user)
        self.assertEqual(post_json(self.client, "/api/account/cancel/").status_code, 200)
        self.assertTrue(Subscription.objects.get().cancel_at_period_end)


@override_settings(**TOKEN)
class SyncCommandTests(MonoTestCase):
    def setUp(self):
        super().setUp()
        self.user = User.objects.create_user("girl@example.com", "pass-12345-x")
        self.product = Product.objects.create(name_en="Season", slug="season", kind=Product.Kind.PASS, price=29, access_days=30)

    def test_asks_about_pending_orders_and_closes_abandoned_ones(self):
        fresh = Order.objects.create(user=self.user, product=self.product, order_id="ord-fresh", payment_id="inv-fresh")
        old = Order.objects.create(user=self.user, product=self.product, order_id="ord-old", payment_id="inv-old")
        Order.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=3))
        self.mono.invoices["inv-fresh"] = {"invoiceId": "inv-fresh", "status": "success", "amount": 2900, "ccy": 978}
        self.mono.invoices["inv-old"] = {"invoiceId": "inv-old", "status": "created"}

        call_command("mono_sync", stdout=StringIO())

        fresh.refresh_from_db()
        old.refresh_from_db()
        self.assertEqual(fresh.status, Order.Status.PAID)
        self.assertEqual(old.status, Order.Status.CANCELED)
