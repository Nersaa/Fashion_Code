from datetime import timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.billing.models import Order, Product, Subscription

from .models import CODE_LIFETIME, TelegramMember
from .services import cleanup, handle_update

User = get_user_model()
CHAT = "-1001234567890"
TG_ID = 555000111
INVITE = "https://t.me/+personal"


class FakeTelegram:
    """Records Bot API calls instead of sending them."""

    def __init__(self):
        self.calls = []

    def __call__(self, method, _timeout=15, **params):
        self.calls.append((method, params))
        if method == "createChatInviteLink":
            return {"invite_link": INVITE}
        return True

    def methods(self):
        return [method for method, _ in self.calls]

    def messages(self):
        return [params for method, params in self.calls if method == "sendMessage"]


@override_settings(
    TELEGRAM_BOT_TOKEN="test-token", TELEGRAM_CHAT_ID=CHAT, TELEGRAM_BOT_USERNAME="lab_bot",
    STRIPE_SECRET_KEY="", SITE_URL="https://site.example.com", TELEGRAM_WEBHOOK_SECRET="hook-secret",
    TELEGRAM_ORDERS_CHAT_ID="",
)
class ChannelAccessTests(TestCase):
    def setUp(self):
        self.tg = FakeTelegram()
        for target in ("apps.telegram.bot.call", "apps.telegram.services.call"):
            patcher = mock.patch(target, self.tg)
            patcher.start()
            self.addCleanup(patcher.stop)

        self.product = Product.objects.create(
            name_en="Smart", slug="smart", kind=Product.Kind.SUBSCRIPTION, price=9, stripe_price_id="price_x"
        )
        self.user = User.objects.create_user("member@example.com", "pass-12345-x")
        self.sub = Subscription.objects.create(
            user=self.user, product=self.product, stripe_subscription_id="sub_1", status="active",
            current_period_end=timezone.now() + timedelta(days=30),
        )

    # --- helpers

    def _start(self, text, telegram_id=TG_ID, language="ru"):
        handle_update({"update_id": 1, "message": {
            "chat": {"id": telegram_id, "type": "private"}, "text": text,
            "from": {"id": telegram_id, "username": "anna_member", "language_code": language},
        }})

    def _join(self, telegram_id=TG_ID):
        handle_update({"update_id": 2, "chat_join_request": {
            "chat": {"id": int(CHAT), "type": "channel"}, "from": {"id": telegram_id}, "user_chat_id": telegram_id,
            "invite_link": {"invite_link": INVITE},
        }})

    def _code(self):
        self.client.force_login(self.user)
        resp = self.client.post("/api/telegram/link/", content_type="application/json", HTTP_X_LANGUAGE="uk")
        self.assertEqual(resp.status_code, 200)
        url = resp.json()["url"]
        self.assertTrue(url.startswith("https://t.me/lab_bot?start="))
        return url.split("=", 1)[1]

    def _linked(self, in_channel=True):
        return TelegramMember.objects.create(
            user=self.user, telegram_id=TG_ID, linked_at=timezone.now(), in_channel=in_channel, language="en"
        )

    # --- the site gives a one-time code

    def test_link_needs_an_active_subscription(self):
        self.sub.status = "canceled"
        self.sub.save()
        self.client.force_login(self.user)
        resp = self.client.post("/api/telegram/link/", content_type="application/json")
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(self.client.post("/api/auth/logout/").status_code, 200)
        self.assertEqual(self.client.post("/api/telegram/link/").status_code, 401)

    def test_account_shows_the_telegram_status(self):
        self.client.force_login(self.user)
        telegram = self.client.get("/api/account/").json()["telegram"]
        self.assertEqual(telegram, {
            "enabled": True, "linked": False, "username": "", "in_channel": False,
            "orders_enabled": False, "has_order": False,
        })

    # --- /start links the account and sends the invite

    def test_start_with_the_code_links_and_invites(self):
        code = self._code()
        self._start(f"/start {code}")

        member = TelegramMember.objects.get(user=self.user)
        self.assertEqual(member.telegram_id, TG_ID)
        self.assertEqual(member.username, "anna_member")
        self.assertIsNone(member.code)  # one use only
        invite = dict(self.tg.calls)["createChatInviteLink"]
        self.assertEqual(invite["chat_id"], CHAT)
        self.assertTrue(invite["creates_join_request"])
        message = self.tg.messages()[-1]
        self.assertEqual(message["chat_id"], TG_ID)
        self.assertEqual(message["reply_markup"]["inline_keyboard"][0][0]["url"], INVITE)
        # The language of the site page wins over the Telegram app's language
        self.assertIn("особисте посилання", message["text"])

    def test_used_or_old_code_is_refused(self):
        code = self._code()
        TelegramMember.objects.filter(code=code).update(code_created_at=timezone.now() - CODE_LIFETIME)
        self._start(f"/start {code}")
        self.assertIsNone(TelegramMember.objects.get(user=self.user).telegram_id)
        self.assertNotIn("createChatInviteLink", self.tg.methods())

        self._start("/start not-a-code")
        self.assertNotIn("createChatInviteLink", self.tg.methods())

    def test_start_without_a_subscription_links_but_does_not_invite(self):
        code = self._code()
        self.sub.status = "canceled"
        self.sub.save()
        self._start(f"/start {code}")
        self.assertEqual(TelegramMember.objects.get(user=self.user).telegram_id, TG_ID)
        self.assertNotIn("createChatInviteLink", self.tg.methods())
        self.assertIn("https://site.example.com/uk/tariffs/", self.tg.messages()[-1]["text"])

    def test_a_telegram_account_moves_to_the_last_site_account(self):
        other = User.objects.create_user("second@example.com", "pass-12345-x")
        TelegramMember.objects.create(user=other, telegram_id=TG_ID, linked_at=timezone.now())
        self._start(f"/start {self._code()}")
        self.assertEqual(TelegramMember.objects.get(telegram_id=TG_ID).user, self.user)
        self.assertIsNone(TelegramMember.objects.get(user=other).telegram_id)

    def test_plain_start_from_a_stranger_points_to_the_site(self):
        self._start("/start", telegram_id=42, language="en")
        self.assertIn("https://site.example.com/en/tariffs/", self.tg.messages()[-1]["text"])
        self.assertFalse(TelegramMember.objects.exists())

    # --- join requests

    def test_join_request_from_the_linked_account_is_approved(self):
        self._linked(in_channel=False)
        self._join()
        self.assertIn("approveChatJoinRequest", self.tg.methods())
        self.assertIn("revokeChatInviteLink", self.tg.methods())
        self.assertTrue(TelegramMember.objects.get(user=self.user).in_channel)

    def test_join_request_from_anyone_else_is_declined(self):
        self._linked(in_channel=False)
        self._join(telegram_id=777)
        self.assertEqual(self.tg.methods()[0], "declineChatJoinRequest")
        self.assertNotIn("approveChatJoinRequest", self.tg.methods())

    def test_join_request_without_access_is_declined(self):
        self._linked(in_channel=False)
        Subscription.objects.filter(pk=self.sub.pk).update(status="canceled")
        self._join()
        self.assertIn("declineChatJoinRequest", self.tg.methods())

    def test_requests_to_other_chats_are_ignored(self):
        handle_update({"update_id": 3, "chat_join_request": {
            "chat": {"id": -100999}, "from": {"id": TG_ID}, "user_chat_id": TG_ID,
        }})
        self.assertEqual(self.tg.calls, [])

    # --- removal

    def test_member_is_removed_when_stripe_cancels_the_subscription(self):
        self._linked()
        with self.captureOnCommitCallbacks(execute=True):
            self.sub.status = "canceled"
            self.sub.save()
        self.assertEqual(self.tg.methods()[:2], ["banChatMember", "unbanChatMember"])
        self.assertEqual(dict(self.tg.calls)["unbanChatMember"]["only_if_banned"], True)
        member = TelegramMember.objects.get(user=self.user)
        self.assertFalse(member.in_channel)
        self.assertIsNotNone(member.removed_at)

    def test_another_paid_access_keeps_the_member(self):
        self._linked()
        season = Product.objects.create(name_en="Season", slug="season", kind=Product.Kind.PASS, price=29)
        Order.objects.create(
            user=self.user, product=season, status=Order.Status.PAID, stripe_checkout_session_id="cs_1",
            access_until=timezone.now() + timedelta(days=10),
        )
        with self.captureOnCommitCallbacks(execute=True):
            self.sub.status = "canceled"
            self.sub.save()
        self.assertNotIn("banChatMember", self.tg.methods())

    def test_daily_cleanup_asks_stripe_before_removing(self):
        self._linked()
        Subscription.objects.filter(pk=self.sub.pk).update(current_period_end=timezone.now() - timedelta(hours=1))

        def renewed(user):
            Subscription.objects.filter(pk=self.sub.pk).update(current_period_end=timezone.now() + timedelta(days=30))

        with mock.patch("apps.billing.services.refresh_subscriptions", side_effect=renewed):
            self.assertEqual(cleanup(), 0)
        self.assertNotIn("banChatMember", self.tg.methods())

        Subscription.objects.filter(pk=self.sub.pk).update(current_period_end=timezone.now() - timedelta(hours=1))
        with mock.patch("apps.billing.services.refresh_subscriptions"):
            self.assertEqual(cleanup(), 1)
        self.assertIn("banChatMember", self.tg.methods())

    def test_leaving_on_their_own_is_noticed(self):
        self._linked()
        handle_update({"update_id": 4, "chat_member": {
            "chat": {"id": int(CHAT)}, "new_chat_member": {"status": "left", "user": {"id": TG_ID}},
        }})
        self.assertFalse(TelegramMember.objects.get(user=self.user).in_channel)

    # --- webhook

    def test_webhook_needs_the_secret(self):
        self._linked(in_channel=False)
        update = {"update_id": 5, "chat_join_request": {
            "chat": {"id": int(CHAT)}, "from": {"id": TG_ID}, "user_chat_id": TG_ID,
        }}
        bad = self.client.post("/telegram/webhook/", update, content_type="application/json")
        self.assertEqual(bad.status_code, 403)
        self.assertEqual(self.tg.calls, [])
        ok = self.client.post(
            "/telegram/webhook/", update, content_type="application/json",
            HTTP_X_TELEGRAM_BOT_API_SECRET_TOKEN="hook-secret",
        )
        self.assertEqual(ok.status_code, 200)
        self.assertIn("approveChatJoinRequest", self.tg.methods())


ORDERS = "-1009876543210"


@override_settings(
    TELEGRAM_BOT_TOKEN="test-token", TELEGRAM_CHAT_ID=CHAT, TELEGRAM_BOT_USERNAME="lab_bot",
    TELEGRAM_ORDERS_CHAT_ID=ORDERS, TELEGRAM_ORDERS_LANGUAGE="ru", TELEGRAM_STYLIST_USERNAME="",
    STRIPE_SECRET_KEY="", SITE_URL="https://site.example.com",
)
class ServiceOrderTests(TestCase):
    """A paid service is reported to the stylist's chat with the buyer's Telegram."""

    def setUp(self):
        self.tg = FakeTelegram()
        for target in ("apps.telegram.bot.call", "apps.telegram.services.call"):
            patcher = mock.patch(target, self.tg)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.service = Product.objects.create(
            name_en="Wardrobe audit", name_ru="Разбор гардероба", slug="audit", kind=Product.Kind.SERVICE, price=49,
        )
        self.user = User.objects.create_user("buyer@example.com", "pass-12345-x")
        self.order = Order.objects.create(user=self.user, product=self.service, stripe_checkout_session_id="cs_1")

    def _pay(self, order=None):
        from apps.billing.services import fulfill_order

        order = order or self.order
        with self.captureOnCommitCallbacks(execute=True):
            fulfill_order({"id": order.stripe_checkout_session_id, "amount_total": 4900, "currency": "eur"}, self.user)
        order.refresh_from_db()
        return order

    def _to(self, chat_id):
        return [m for m in self.tg.messages() if str(m["chat_id"]) == str(chat_id)]

    def _start_with_code(self, username="buyer_tg"):
        self.client.force_login(self.user)
        resp = self.client.post("/api/telegram/link/", content_type="application/json", HTTP_X_LANGUAGE="ru")
        self.assertEqual(resp.status_code, 200)  # a service buyer gets the link without a subscription
        code = resp.json()["url"].split("=", 1)[1]
        sender = {"id": TG_ID, "language_code": "ru"}
        if username:
            sender["username"] = username
        handle_update({"update_id": 10, "message": {
            "chat": {"id": TG_ID, "type": "private"}, "text": f"/start {code}", "from": sender,
        }})

    def test_paid_service_is_reported_and_the_telegram_follows(self):
        order = self._pay()
        [report] = self._to(ORDERS)
        self.assertEqual(report["parse_mode"], "HTML")
        self.assertIn(f"#{order.pk}", report["text"])
        self.assertIn("Разбор гардероба", report["text"])
        self.assertIn("49.00 EUR", report["text"])
        self.assertIn("buyer@example.com", report["text"])
        self.assertIn(f"/admin/billing/order/{order.pk}/change/", report["text"])
        self.assertIsNone(order.contact_sent_at)

        self._start_with_code()
        follow_up = self._to(ORDERS)[-1]["text"]
        self.assertIn("@buyer_tg", follow_up)
        self.assertIn(f"#{order.pk}", follow_up)
        order.refresh_from_db()
        self.assertIsNotNone(order.contact_sent_at)
        self.assertEqual(len(self._to(TG_ID)), 1)  # the buyer hears the stylist will write
        self.assertNotIn("createChatInviteLink", self.tg.methods())  # no subscription, no channel

        self._start_with_code()  # pressing the button again doesn't repeat the report
        self.assertEqual(len(self._to(ORDERS)), 2)

    def test_linked_buyer_is_reported_with_the_tag_at_once(self):
        TelegramMember.objects.create(user=self.user, telegram_id=TG_ID, username="buyer_tg", linked_at=timezone.now())
        order = self._pay()
        self.assertIn("@buyer_tg", self._to(ORDERS)[0]["text"])
        self.assertIsNotNone(order.contact_sent_at)
        self.assertEqual(len(self._to(TG_ID)), 1)

    @override_settings(TELEGRAM_STYLIST_USERNAME="anna_stylist")
    def test_buyer_without_a_username_is_asked_to_write_first(self):
        self._pay()
        self._start_with_code(username="")
        self.assertIn(f"tg://user?id={TG_ID}", self._to(ORDERS)[-1]["text"])
        reply = self._to(TG_ID)[-1]
        self.assertIn("@anna_stylist", reply["text"])
        self.assertEqual(reply["reply_markup"]["inline_keyboard"][0][0]["url"], "https://t.me/anna_stylist")

    def test_html_in_names_is_escaped(self):
        self.service.name_ru = "Look <b>& more"
        self.service.save()
        self._pay()
        self.assertIn("Look &lt;b&gt;&amp; more", self._to(ORDERS)[0]["text"])

    def test_passes_and_subscriptions_are_not_reported(self):
        season = Product.objects.create(name_en="Season", slug="season", kind=Product.Kind.PASS, price=29)
        self._pay(Order.objects.create(user=self.user, product=season, stripe_checkout_session_id="cs_2"))
        self.assertEqual(self._to(ORDERS), [])

    def test_paying_twice_reports_once(self):
        self._pay()
        self._pay()
        self.assertEqual(len(self._to(ORDERS)), 1)

    @override_settings(TELEGRAM_ORDERS_CHAT_ID="")
    def test_without_an_orders_chat_nothing_is_sent_and_buyers_get_no_link(self):
        self._pay()
        self.assertEqual(self.tg.calls, [])
        self.client.force_login(self.user)
        self.assertEqual(self.client.post("/api/telegram/link/").status_code, 403)
        status = self.client.get("/api/account/").json()["telegram"]
        self.assertEqual((status["orders_enabled"], status["has_order"]), (False, True))

    def test_chatid_answers_in_any_chat(self):
        handle_update({"update_id": 11, "message": {
            "chat": {"id": -100555, "type": "supergroup"}, "text": "/chatid@lab_bot", "from": {"id": 1},
        }})
        self.assertIn("-100555", self._to(-100555)[0]["text"])
