import hashlib
import hmac
import json
import time
from datetime import timedelta
from types import SimpleNamespace
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .access import has_premium_access
from .models import Order, Product, StripeEvent, Subscription

WEBHOOK_SECRET = "whsec_test_secret"
User = get_user_model()


def signed_post(client, event: dict, secret=WEBHOOK_SECRET):
    payload = json.dumps(event)
    ts = int(time.time())
    sig = hmac.new(secret.encode(), f"{ts}.{payload}".encode(), hashlib.sha256).hexdigest()
    return client.post(
        reverse("stripe_webhook"),
        data=payload,
        content_type="application/json",
        HTTP_STRIPE_SIGNATURE=f"t={ts},v1={sig}",
    )


def event(event_id, type_, obj):
    return {"id": event_id, "type": type_, "data": {"object": obj}}


@override_settings(STRIPE_WEBHOOK_SECRET=WEBHOOK_SECRET, STRIPE_SECRET_KEY="sk_test_dummy")
class WebhookTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("girl@example.com", "pass-12345-x")
        self.season = Product.objects.create(
            name_en="Season", slug="season", kind=Product.Kind.PASS, price=29, access_days=92, stripe_price_id="price_season"
        )
        self.monthly = Product.objects.create(
            name_en="Monthly", slug="monthly", kind=Product.Kind.SUBSCRIPTION, price=5, stripe_price_id="price_month"
        )

    def _paid_session(self, session_id="cs_1", product=None):
        product = product or self.season
        return {
            "id": session_id,
            "object": "checkout.session",
            "mode": "payment",
            "payment_status": "paid",
            "customer": "cus_1",
            "payment_intent": "pi_1",
            "amount_total": 2900,
            "currency": "eur",
            "client_reference_id": str(self.user.pk),
            "metadata": {"user_id": str(self.user.pk), "product_id": str(product.pk)},
        }

    def test_bad_signature_rejected(self):
        resp = signed_post(self.client, event("evt_1", "checkout.session.completed", self._paid_session()), secret="wrong")
        self.assertEqual(resp.status_code, 400)
        self.assertFalse(StripeEvent.objects.exists())

    def test_paid_session_opens_access(self):
        Order.objects.create(user=self.user, product=self.season, stripe_checkout_session_id="cs_1")
        self.assertFalse(has_premium_access(self.user))

        resp = signed_post(self.client, event("evt_1", "checkout.session.completed", self._paid_session()))

        self.assertEqual(resp.status_code, 200)
        order = Order.objects.get()
        self.assertEqual(order.status, Order.Status.PAID)
        self.assertEqual(str(order.amount), "29.00")
        self.assertEqual(order.stripe_payment_intent_id, "pi_1")
        self.assertAlmostEqual(
            (order.access_until - timezone.now()).total_seconds(), timedelta(days=92).total_seconds(), delta=60
        )
        self.assertTrue(has_premium_access(self.user))
        self.user.refresh_from_db()
        self.assertEqual(self.user.stripe_customer_id, "cus_1")

    def test_order_created_from_metadata_if_missing(self):
        signed_post(self.client, event("evt_1", "checkout.session.completed", self._paid_session()))
        self.assertEqual(Order.objects.get().status, Order.Status.PAID)

    def test_same_event_twice_is_processed_once(self):
        Order.objects.create(user=self.user, product=self.season, stripe_checkout_session_id="cs_1")
        evt = event("evt_1", "checkout.session.completed", self._paid_session())
        signed_post(self.client, evt)
        first_until = Order.objects.get().access_until
        resp = signed_post(self.client, evt)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(Order.objects.get().access_until, first_until)
        self.assertEqual(StripeEvent.objects.count(), 1)

    def test_second_season_extends_access(self):
        signed_post(self.client, event("evt_1", "checkout.session.completed", self._paid_session("cs_1")))
        first = Order.objects.get(stripe_checkout_session_id="cs_1").access_until
        signed_post(self.client, event("evt_2", "checkout.session.completed", self._paid_session("cs_2")))
        second = Order.objects.get(stripe_checkout_session_id="cs_2").access_until
        self.assertAlmostEqual((second - first).total_seconds(), timedelta(days=92).total_seconds(), delta=60)

    def test_unpaid_session_does_not_open_access(self):
        session = self._paid_session() | {"payment_status": "unpaid"}
        signed_post(self.client, event("evt_1", "checkout.session.completed", session))
        self.assertFalse(has_premium_access(self.user))

    def test_full_refund_closes_access(self):
        signed_post(self.client, event("evt_1", "checkout.session.completed", self._paid_session()))
        self.assertTrue(has_premium_access(self.user))
        signed_post(self.client, event("evt_2", "charge.refunded", {"id": "ch_1", "payment_intent": "pi_1", "refunded": True}))
        self.assertEqual(Order.objects.get().status, Order.Status.REFUNDED)
        self.assertFalse(has_premium_access(self.user))

    def test_subscription_lifecycle(self):
        period_end = int((timezone.now() + timedelta(days=30)).timestamp())
        sub = {
            "id": "sub_1",
            "object": "subscription",
            "customer": "cus_1",
            "status": "active",
            "cancel_at_period_end": False,
            "metadata": {"user_id": str(self.user.pk), "product_id": str(self.monthly.pk)},
            "items": {"data": [{"current_period_end": period_end, "price": {"id": "price_month"}}]},
        }
        signed_post(self.client, event("evt_1", "customer.subscription.created", sub))
        self.assertTrue(has_premium_access(self.user))
        self.assertEqual(Subscription.objects.get().product, self.monthly)

        signed_post(self.client, event("evt_2", "customer.subscription.updated", sub | {"cancel_at_period_end": True}))
        self.assertTrue(Subscription.objects.get().cancel_at_period_end)
        self.assertTrue(has_premium_access(self.user))

        signed_post(self.client, event("evt_3", "customer.subscription.deleted", sub | {"status": "canceled"}))
        self.assertFalse(has_premium_access(self.user))
        self.assertEqual(Subscription.objects.count(), 1)

    def test_subscription_found_by_customer_without_metadata(self):
        self.user.stripe_customer_id = "cus_9"
        self.user.save()
        period_end = int((timezone.now() + timedelta(days=30)).timestamp())
        sub = {
            "id": "sub_9", "customer": "cus_9", "status": "active", "metadata": {},
            "items": {"data": [{"current_period_end": period_end, "price": {"id": "price_month"}}]},
        }
        signed_post(self.client, event("evt_1", "customer.subscription.created", sub))
        self.assertEqual(Subscription.objects.get().product, self.monthly)
        self.assertTrue(has_premium_access(self.user))

    def test_handler_error_lets_stripe_retry(self):
        with mock.patch.dict(
            "apps.billing.views.EVENT_HANDLERS", {"checkout.session.completed": mock.Mock(side_effect=RuntimeError)}
        ):
            self.client.raise_request_exception = False
            resp = signed_post(self.client, event("evt_1", "checkout.session.completed", self._paid_session()))
        self.assertEqual(resp.status_code, 500)
        self.assertFalse(StripeEvent.objects.exists())  # not marked as processed, so the retry is handled


def post_json(client, url, data=None):
    return client.post(url, data or {}, content_type="application/json")


@override_settings(STRIPE_SECRET_KEY="sk_test_dummy")
class CheckoutTests(TestCase):
    """The checkout page asks /api/products/<slug>/, its button posts to /api/checkout/<slug>/."""

    def setUp(self):
        self.user = User.objects.create_user("girl@example.com", "pass-12345-x")
        self.product = Product.objects.create(
            name_en="Season", name_ru="Сезон", slug="season", kind=Product.Kind.PASS, price=29, access_days=92,
            stripe_price_id="price_season",
        )
        self.url = "/api/checkout/season/"

    def test_product_page_data(self):
        data = self.client.get("/api/products/season/").json()
        self.assertTrue(data["payments_enabled"])
        self.assertEqual(data["product"]["price"], "29.00")
        self.assertTrue(data["product"]["is_purchasable"])
        self.assertIn("14-day right of withdrawal", data["consent_label"])
        self.assertEqual(self.client.get("/api/products/nope/").status_code, 404)

    def test_product_in_russian(self):
        data = self.client.get("/api/products/season/", HTTP_X_LANGUAGE="ru").json()
        self.assertEqual(data["product"]["name"], "Сезон")
        self.assertNotIn("withdrawal", data["consent_label"])

    def test_anonymous_has_to_sign_in(self):
        resp = post_json(self.client, self.url, {"consent": True})
        self.assertEqual(resp.status_code, 401)
        self.assertEqual(resp.json()["code"], "not_authenticated")
        self.assertFalse(Order.objects.exists())

    def test_without_stripe_keys_payments_are_off(self):
        self.client.force_login(self.user)
        with self.settings(STRIPE_SECRET_KEY=""):
            self.assertFalse(self.client.get("/api/products/season/").json()["payments_enabled"])
            resp = post_json(self.client, self.url, {"consent": True})
        self.assertEqual(resp.status_code, 503)
        self.assertEqual(resp.json()["code"], "payments_off")
        self.assertFalse(Order.objects.exists())

    def test_consent_required(self):
        self.client.force_login(self.user)
        resp = post_json(self.client, self.url, {})
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()["errors"]["consent"], ["Tick the box to continue to payment."])
        self.assertFalse(Order.objects.exists())

    @override_settings(SITE_URL="https://site.example.com")
    @mock.patch("apps.billing.services.stripe.StripeClient")
    def test_returns_the_stripe_page_and_creates_pending_order(self, client_cls):
        client = client_cls.return_value
        client.v1.customers.create.return_value = SimpleNamespace(id="cus_new")
        client.v1.checkout.sessions.create.return_value = SimpleNamespace(id="cs_new", url="https://checkout.stripe.com/c/cs_new")
        self.client.force_login(self.user)

        resp = self.client.post(self.url, {"consent": True}, content_type="application/json", HTTP_X_LANGUAGE="uk")

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json(), {"url": "https://checkout.stripe.com/c/cs_new"})
        order = Order.objects.get()
        self.assertEqual(order.status, Order.Status.PENDING)
        self.assertEqual(order.stripe_checkout_session_id, "cs_new")
        params = client.v1.checkout.sessions.create.call_args.kwargs["params"]
        self.assertEqual(params["mode"], "payment")
        self.assertEqual(params["customer"], "cus_new")
        self.assertEqual(params["metadata"]["product_id"], str(self.product.pk))
        # Stripe sends the buyer back to the site, in their language
        self.assertTrue(params["success_url"].startswith("https://site.example.com/uk/billing/success/?session_id="))
        self.assertEqual(params["cancel_url"], "https://site.example.com/uk/billing/checkout/season/")

    def test_service_has_its_own_consent(self):
        Product.objects.create(
            name_en="Personal", slug="personal", kind=Product.Kind.PERSONAL, price=250, price_from=True,
            stripe_price_id="price_personal",
        )
        data = self.client.get("/api/products/personal/").json()
        self.assertEqual(data["consent_label"], "I accept the terms of service for this service.")
        self.assertEqual((data["product"]["price"], data["product"]["price_from"]), ("250.00", True))

    def test_coming_soon_cannot_be_bought(self):
        Product.objects.create(
            name_en="Style DNA", slug="style-dna", kind=Product.Kind.DIGITAL, price=59, coming_soon=True,
            stripe_price_id="price_dna",
        )
        self.client.force_login(self.user)
        self.assertFalse(self.client.get("/api/products/style-dna/").json()["product"]["is_purchasable"])
        resp = post_json(self.client, "/api/checkout/style-dna/", {"consent": True})
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(resp.json()["code"], "not_purchasable")
        self.assertFalse(Order.objects.exists())

    def test_without_price_id_no_payment(self):
        self.product.stripe_price_id = ""
        self.product.save()
        self.client.force_login(self.user)
        self.assertEqual(post_json(self.client, self.url, {"consent": True}).status_code, 409)
        self.assertFalse(Order.objects.exists())

    def test_second_subscription_is_refused(self):
        monthly = Product.objects.create(
            name_en="Smart", slug="smart", kind=Product.Kind.SUBSCRIPTION, price=9, stripe_price_id="price_smart"
        )
        Subscription.objects.create(
            user=self.user, product=monthly, stripe_subscription_id="sub_1", status="active",
            current_period_end=timezone.now() + timedelta(days=10),
        )
        self.client.force_login(self.user)
        resp = post_json(self.client, "/api/checkout/smart/", {"consent": True})
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(resp.json()["code"], "already_subscribed")


@override_settings(STRIPE_SECRET_KEY="")  # never ask the real Stripe from tests
class AccountTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("girl@example.com", "pass-12345-x")
        self.product = Product.objects.create(name_en="Season", slug="season", kind=Product.Kind.PASS, price=29)

    def test_needs_sign_in(self):
        self.assertEqual(self.client.get("/api/account/").status_code, 401)
        self.assertEqual(self.client.get("/api/payment-status/").status_code, 401)
        self.assertEqual(post_json(self.client, "/api/account/portal/").status_code, 401)

    def test_access_and_purchases(self):
        Order.objects.create(
            user=self.user, product=self.product, stripe_checkout_session_id="cs_1", status=Order.Status.PAID,
            amount=29, access_until=timezone.now() + timedelta(days=30), paid_at=timezone.now(),
        )
        Order.objects.create(user=self.user, product=self.product, stripe_checkout_session_id="cs_2")  # pending
        self.client.force_login(self.user)
        data = self.client.get("/api/account/").json()
        self.assertTrue(data["has_access"])
        self.assertIsNotNone(data["access_until"])
        self.assertEqual([(o["name"], o["amount"], o["status"]) for o in data["orders"]], [("Season", "29.00", "paid")])
        self.assertFalse(data["can_manage_payments"])

        status = self.client.get("/api/payment-status/", {"session_id": "cs_1"}).json()
        self.assertTrue(status["paid"])
        self.assertEqual(status["product"], {"name": "Season", "is_service": False})
        self.assertEqual(status["email"], "girl@example.com")

    def test_portal_without_payments(self):
        self.client.force_login(self.user)
        resp = post_json(self.client, "/api/account/portal/")
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()["detail"], "There are no payments yet, so there is nothing to manage.")
