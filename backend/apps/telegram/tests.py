from datetime import timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import OperationalError
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.billing.models import Order, Product, Subscription
from apps.billing.monobank import MonoError
from apps.billing.tests import FakeMono, charge
from apps.core import ratelimit

from .bot import TelegramError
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
        """Messages sent or redrawn (a button press edits the message it belongs to)."""
        return [params for method, params in self.calls if method in ("sendMessage", "editMessageText")]


@override_settings(
    TELEGRAM_BOT_TOKEN="test-token", TELEGRAM_CHAT_ID=CHAT, TELEGRAM_BOT_USERNAME="lab_bot",
    MONOBANK_TOKEN="", SITE_URL="https://site.example.com", TELEGRAM_WEBHOOK_SECRET="hook-secret",
    TELEGRAM_ORDERS_CHAT_ID="",
)
class ChannelAccessTests(TestCase):
    def setUp(self):
        cache.clear()  # rate limits and the pause between hints
        self.tg = FakeTelegram()
        for target in ("apps.telegram.bot.call", "apps.telegram.services.call", "apps.telegram.menu.call"):
            patcher = mock.patch(target, self.tg)
            patcher.start()
            self.addCleanup(patcher.stop)

        self.product = Product.objects.create(
            name_en="Smart", slug="smart", kind=Product.Kind.SUBSCRIPTION, price=9
        )
        self.user = User.objects.create_user("member@example.com", "pass-12345-x")
        self.sub = Subscription.objects.create(
            user=self.user, product=self.product, order_id="sub_1", status="active",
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

    def test_any_account_can_link_without_a_subscription(self):
        self.sub.status = "canceled"
        self.sub.save()
        self.client.force_login(self.user)
        self.assertTrue(self.client.get("/api/account/").json()["telegram"]["bot_enabled"])
        resp = self.client.post("/api/telegram/link/", content_type="application/json")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(self.client.post("/api/auth/logout/").status_code, 200)
        self.assertEqual(self.client.post("/api/telegram/link/").status_code, 401)

    @override_settings(TELEGRAM_BOT_TOKEN="")
    def test_no_link_without_the_bot(self):
        self.client.force_login(self.user)
        self.assertFalse(self.client.get("/api/account/").json()["telegram"]["bot_enabled"])
        self.assertEqual(self.client.post("/api/telegram/link/").status_code, 503)

    def test_account_shows_the_telegram_status(self):
        self.client.force_login(self.user)
        telegram = self.client.get("/api/account/").json()["telegram"]
        self.assertEqual(telegram, {
            "enabled": True, "bot_enabled": True, "linked": False, "username": "", "in_channel": False,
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
        message = self.tg.messages()[-1]
        self.assertIn("member@example.com", message["text"])
        self.assertIn("plans", self._actions(message))  # pay right in the bot

    def test_a_telegram_account_moves_to_the_last_site_account(self):
        other = User.objects.create_user("second@example.com", "pass-12345-x")
        TelegramMember.objects.create(user=other, telegram_id=TG_ID, linked_at=timezone.now())
        self._start(f"/start {self._code()}")
        self.assertEqual(TelegramMember.objects.get(telegram_id=TG_ID).user, self.user)
        self.assertIsNone(TelegramMember.objects.get(user=other).telegram_id)

    @override_settings(SITE_NAME="Brand & Co")
    def test_plain_start_from_a_stranger_shows_the_menu(self):
        self._start("/start", telegram_id=42, language="en")
        message = self.tg.messages()[-1]
        self.assertIn("Brand &amp; Co", message["text"])
        actions = [b["callback_data"] for row in message["reply_markup"]["inline_keyboard"] for b in row]
        self.assertEqual(actions, ["status", "plans", "site"])
        self.assertFalse(TelegramMember.objects.exists())

    # --- the bot's menu

    def _command(self, text, telegram_id=TG_ID):
        handle_update({"update_id": 20, "message": {
            "chat": {"id": telegram_id, "type": "private"}, "text": text,
            "from": {"id": telegram_id, "language_code": "ru"},
        }})
        return self.tg.messages()[-1]

    def _press(self, action, telegram_id=TG_ID, message_id=None):
        handle_update({"update_id": 21, "callback_query": {
            "id": "cb1", "data": action, "from": {"id": telegram_id, "language_code": "ru"},
            "message": {"chat": {"id": telegram_id, "type": "private"}, "message_id": message_id},
        }})
        return self.tg.messages()[-1] if self.tg.messages() else None

    @staticmethod
    def _buttons(message):
        return [b for row in message["reply_markup"]["inline_keyboard"] for b in row]

    def test_status_shows_the_subscription_and_offers_the_channel(self):
        self._linked(in_channel=False)
        message = self._command("/status")
        self.assertIn("member@example.com", message["text"])
        self.assertIn("Smart", message["text"])
        self.assertIn("renews on", message["text"])  # the member's site language is English
        self.assertIn("invite", [b.get("callback_data") for b in self._buttons(message)])

        self._press("invite")
        self.assertIn("answerCallbackQuery", self.tg.methods())
        self.assertIn("createChatInviteLink", self.tg.methods())

    def test_status_of_a_cancelled_subscription(self):
        self._linked()
        Subscription.objects.filter(pk=self.sub.pk).update(cancel_at_period_end=True)
        self.assertIn("won't renew", self._command("/status")["text"])
        self.assertNotIn("invite", [b.get("callback_data") for b in self._buttons(self.tg.messages()[-1])])

    def test_status_for_an_unlinked_telegram_points_to_the_account(self):
        message = self._command("/status", telegram_id=999)
        self.assertIn("не привязан", message["text"])
        self.assertIn("https://site.example.com/ru/accounts/", [b.get("url") for b in self._buttons(message)])

    def _actions(self, message):
        return [b.get("callback_data") for b in self._buttons(message)]

    def test_plans_show_sections_with_prices(self):
        Product.objects.create(name_en="Wardrobe audit", slug="audit", kind=Product.Kind.SERVICE, price=60)
        Product.objects.create(name_en="Shopping", slug="shopping", kind=Product.Kind.SERVICE, price=90)
        Product.objects.create(name_en="Test", slug="test", kind=Product.Kind.DIGITAL, price=19, coming_soon=True)
        message = self._command("/plans", telegram_id=999)
        self.assertIn("Smart: 9 €", message["text"])
        self.assertIn("Wardrobe audit: 60 €", message["text"])
        self.assertNotIn("Test:", message["text"])  # coming soon
        # One plan in a section opens straight on its card; several open the section
        self.assertEqual(self._actions(message), ["product:smart", "section:services", "menu"])

        section = self._press("section:services", telegram_id=999)
        self.assertIn("Shopping", section["text"])
        self.assertEqual(self._actions(section), ["product:audit", "product:shopping", "plans", "menu"])

    def test_a_button_press_redraws_its_message(self):
        self._command("/plans", telegram_id=999)
        sent = len(self.tg.calls)
        self._press("site", telegram_id=999, message_id=77)
        edits = [params for method, params in self.tg.calls[sent:] if method == "editMessageText"]
        self.assertEqual(len(edits), 1)
        self.assertEqual(edits[0]["message_id"], 77)
        self.assertNotIn("sendMessage", [method for method, _ in self.tg.calls[sent:]])

    def _write(self, telegram_id=999, **message):
        """Something that isn't a command; returns how many messages the bot answered with."""
        before = len(self.tg.messages())
        handle_update({"update_id": 22, "message": {
            "chat": {"id": telegram_id, "type": "private"}, "from": {"id": telegram_id, "language_code": "en"}, **message,
        }})
        return len(self.tg.messages()) - before

    def test_a_message_gets_a_hint_with_the_menu(self):
        self.assertEqual(self._write(text="How much is it?"), 1)
        self.assertIn("I'm a bot", self.tg.messages()[-1]["text"])
        self.assertNotIn("stylist", self.tg.messages()[-1]["text"])
        self.assertEqual(self._actions(self.tg.messages()[-1]), ["status", "plans", "site"])
        self.assertEqual(self._write(text="Hello?"), 0)  # several in a row get one answer
        with override_settings(TELEGRAM_STYLIST_USERNAME="@anna_style"):
            self.assertEqual(self._write(telegram_id=998, sticker={"file_id": "x"}), 1)
        self.assertIn("Write to the stylist: @anna_style", self.tg.messages()[-1]["text"])
        self.assertEqual(self._write(telegram_id=997, pinned_message={"message_id": 1}), 0)  # Telegram's own note

    def test_groups_get_no_hint(self):
        handle_update({"update_id": 23, "message": {
            "chat": {"id": -100, "type": "group"}, "from": {"id": 999}, "text": "How much is it?",
        }})
        self.assertEqual(self.tg.messages(), [])

    def test_unknown_buttons_are_ignored(self):
        for data in ("section:nope", "pay:", "product", "another:", "nonsense:1"):
            self._press(data, telegram_id=999)
        self.assertEqual(self.tg.messages(), [])

    def test_card_for_an_unlinked_telegram_leads_to_the_site(self):
        card = self._press("product:smart", telegram_id=999)
        self.assertIn("https://site.example.com/ru/billing/checkout/smart/", [b.get("url") for b in self._buttons(card)])
        self.assertNotIn("pay:smart", self._actions(card))

    def test_card_when_already_subscribed(self):
        self._linked()
        card = self._press("product:smart")
        self.assertIn("already active", card["text"])
        self.assertNotIn("pay:smart", self._actions(card))
        self._press("pay:smart")  # an old button: still no payment page
        self.assertNotIn("pay:smart", self._actions(self.tg.messages()[-1]))

    def test_card_of_a_plan_without_a_price(self):
        Product.objects.create(name_en="Wardrobe audit", slug="audit", kind=Product.Kind.SERVICE, price=0)
        self._linked()
        card = self._press("product:audit")
        self.assertIn("aren't available yet", card["text"])
        self.assertNotIn("pay:audit", self._actions(card))

    def test_paying_from_the_bot(self):
        self._linked(in_channel=False)
        self.sub.delete()
        Product.objects.filter(pk=self.product.pk).update(features_en="Daily looks\nQ&A")
        card = self._press("product:smart")
        self.assertIn("Daily looks", card["text"])
        self.assertIn("https://site.example.com/en/terms/", card["text"])
        self.assertIn("pay:smart", self._actions(card))

        mono = FakeMono()
        with override_settings(MONOBANK_TOKEN="test-token"), mock.patch("apps.billing.monobank.request", mono):
            page = self._press("pay:smart", message_id=5)
        sub = Subscription.objects.get(user=self.user)
        self.assertEqual((sub.product, sub.status), (self.product, Subscription.Status.PENDING))
        self.assertIn(f"https://pay.mbnk.biz/{sub.subscription_id}", [b.get("url") for b in self._buttons(page)])
        body = mono.bodies("/api/merchant/subscription/create")[0]
        self.assertEqual((body["amount"], body["interval"]), (900, "1m"))
        self.assertEqual(body["redirectUrl"], f"https://site.example.com/telegram/paid/?order={sub.order_id}")
        self.assertEqual(self.tg.calls[-1][0], "editMessageText")

    def test_paying_from_the_bot_when_mono_refuses(self):
        self._linked(in_channel=False)
        self.sub.delete()
        mono = FakeMono()
        mono.fail = MonoError("Invalid ccy", "", 400)
        with override_settings(MONOBANK_TOKEN="test-token"), mock.patch("apps.billing.monobank.request", mono):
            page = self._press("pay:smart")
        self.assertIn("Couldn't open the payment page", page["text"])
        self.assertFalse(Subscription.objects.filter(user=self.user).exists())

    def test_paying_from_the_bot_without_mono(self):
        self._linked(in_channel=False)
        self.sub.delete()
        page = self._press("pay:smart")
        self.assertIn("Payments aren't available yet", page["text"])

    # --- back from mono

    def _back(self, order_id, mono):
        with override_settings(MONOBANK_TOKEN="test-token"), mock.patch("apps.billing.monobank.request", mono):
            resp = self.client.get(f"/telegram/paid/?order={order_id}")
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp["Location"], "https://t.me/lab_bot")

    def test_after_paying_in_the_bot_the_member_gets_the_channel(self):
        self._linked(in_channel=False)
        self.sub.delete()
        pending = Subscription.objects.create(
            user=self.user, product=self.product, order_id="sub-bot-1", subscription_id="s2_bot"
        )
        mono = FakeMono()
        mono.subscriptions["s2_bot"] = {"status": "active"}
        mono.charges["s2_bot"] = [charge(timezone.now())]
        self._back("sub-bot-1", mono)
        self.assertIn("/api/merchant/subscription/status", mono.paths())
        pending.refresh_from_db()
        self.assertEqual(pending.status, Subscription.Status.ACTIVE)
        self.assertIn("Payment received", self.tg.messages()[0]["text"])
        self.assertEqual(self.tg.methods().count("createChatInviteLink"), 1)

        self._back("sub-bot-1", mono)  # the page opened again: no second message
        self.assertEqual(self.tg.methods().count("createChatInviteLink"), 1)

    def test_back_without_paying_sends_nothing(self):
        self._linked(in_channel=False)
        self.sub.delete()
        Subscription.objects.create(user=self.user, product=self.product, order_id="sub-bot-2", subscription_id="s2_x")
        mono = FakeMono()
        mono.subscriptions["s2_x"] = {"status": "active"}
        self._back("sub-bot-2", mono)
        self.assertEqual(self.tg.messages(), [])
        self._back("nonexistent", mono)
        self.assertEqual(self.tg.messages(), [])

    def test_locally_links_go_into_the_text(self):
        with override_settings(SITE_URL="http://localhost:3000"):
            message = self._command("/site", telegram_id=999)
        self.assertIn("http://localhost:3000/ru/", message["text"])
        self.assertTrue(all(b.get("url", "https://").startswith("https://") for b in self._buttons(message)))

    @override_settings(SITE_NAME="FASHION CODE", SITE_SLOGAN="")
    def test_profile_is_written_in_every_language(self):
        from .menu import register_profile

        register_profile()
        calls = {(method, params["language_code"]): params for method, params in self.tg.calls}
        self.assertEqual(
            set(calls), {(m, c) for m in ("setMyName", "setMyDescription", "setMyShortDescription") for c in (None, "ru", "uk")}
        )
        self.assertEqual(calls["setMyName", "uk"]["name"], "FASHION CODE")
        self.assertIn("Искусство производить впечатление", calls["setMyDescription", "ru"]["description"])
        for params in calls.values():  # Telegram's limits
            self.assertLessEqual(len(params.get("description", "")), 512)
            self.assertLessEqual(len(params.get("short_description", "")), 120)

    def test_commands_are_registered_in_every_language(self):
        from .menu import register_commands

        register_commands()
        calls = [params for method, params in self.tg.calls if method == "setMyCommands"]
        self.assertEqual(sorted(str(c.get("language_code")) for c in calls), ["None", "ru", "uk"])
        russian = next(c for c in calls if c.get("language_code") == "ru")
        self.assertIn({"command": "status", "description": "Моя подписка"}, russian["commands"])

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

    def test_member_is_removed_when_the_subscription_ends(self):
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
            user=self.user, product=season, status=Order.Status.PAID, order_id="ord_1",
            access_until=timezone.now() + timedelta(days=10),
        )
        with self.captureOnCommitCallbacks(execute=True):
            self.sub.status = "canceled"
            self.sub.save()
        self.assertNotIn("banChatMember", self.tg.methods())

    def test_daily_cleanup_asks_mono_before_removing(self):
        self._linked()
        Subscription.objects.filter(pk=self.sub.pk).update(current_period_end=timezone.now() - timedelta(days=4))

        def renewed(user):
            Subscription.objects.filter(pk=self.sub.pk).update(current_period_end=timezone.now() + timedelta(days=30))

        with mock.patch("apps.billing.services.refresh_subscriptions", side_effect=renewed):
            self.assertEqual(cleanup(), 0)
        self.assertNotIn("banChatMember", self.tg.methods())

        Subscription.objects.filter(pk=self.sub.pk).update(current_period_end=timezone.now() - timedelta(days=4))
        with mock.patch("apps.billing.services.refresh_subscriptions"):
            self.assertEqual(cleanup(), 1)
        self.assertIn("banChatMember", self.tg.methods())

    def test_a_removed_member_comes_back_after_paying_again(self):
        self._linked()
        with self.captureOnCommitCallbacks(execute=True):
            self.sub.status = "canceled"
            self.sub.save()
        self.assertFalse(TelegramMember.objects.get(user=self.user).in_channel)

        Subscription.objects.create(
            user=self.user, product=self.product, order_id="sub_2", status="active",
            current_period_end=timezone.now() + timedelta(days=30),
        )
        self.tg.calls.clear()
        self._start(f"/start {self._code()}")  # the same Telegram account presses the button again
        self.assertIn("createChatInviteLink", self.tg.methods())
        self._join()
        self.assertIn("approveChatJoinRequest", self.tg.methods())
        self.assertTrue(TelegramMember.objects.get(user=self.user).in_channel)

    def test_polling_survives_a_broken_update(self):
        import threading

        from . import polling

        stop = threading.Event()
        batches = [[{"update_id": 1, "message": {}}, {"update_id": 2, "message": {}}]]
        offsets = []

        def fake_call(method, _timeout=15, **params):
            offsets.append(params.get("offset"))
            if batches:
                return batches.pop()
            stop.set()
            return []

        handled = []

        def flaky(update):
            handled.append(update["update_id"])
            if update["update_id"] == 1:
                raise RuntimeError("broken update")

        with mock.patch.object(polling, "call", fake_call), mock.patch.object(polling, "handle_update", flaky),                 self.assertLogs("apps.telegram.polling", "ERROR"):
            polling.poll(cleanup_every=0, stop=stop, report=lambda line: None)
        self.assertEqual(handled, [1, 2])
        self.assertEqual(offsets, [None, 3])  # both were confirmed, none is fetched again

    def test_runserver_starts_the_bot_only_where_it_should(self):
        from .apps import _runserver_should_poll

        cases = [
            (True, ["manage.py", "runserver"], {"RUN_MAIN": "true"}, True),
            (True, ["manage.py", "runserver", "--noreload"], {}, True),
            (True, ["manage.py", "runserver"], {}, False),  # the autoreloader's watcher process
            (True, ["manage.py", "test"], {"RUN_MAIN": "true"}, False),
            (False, ["manage.py", "runserver"], {"RUN_MAIN": "true"}, False),  # production
        ]
        for debug, argv, environ, expected in cases:
            with self.subTest(argv=argv, environ=environ, debug=debug), override_settings(DEBUG=debug),                     mock.patch("sys.argv", argv), mock.patch.dict("os.environ", environ, clear=True):
                self.assertEqual(_runserver_should_poll(), expected)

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

    def test_a_bug_doesnt_make_telegram_repeat_the_update(self):
        cases = [(RuntimeError("bug"), 200), (OperationalError("the database is restarting"), 503)]
        for error, status in cases:
            with self.subTest(error=error), mock.patch("apps.telegram.views.handle_update", side_effect=error), \
                    self.assertLogs("apps.telegram.views", "ERROR"):
                answer = self.client.post(
                    "/telegram/webhook/", {"update_id": 6}, content_type="application/json",
                    HTTP_X_TELEGRAM_BOT_API_SECRET_TOKEN="hook-secret",
                )
                self.assertEqual(answer.status_code, status)


ORDERS = "-1009876543210"


@override_settings(
    TELEGRAM_BOT_TOKEN="test-token", TELEGRAM_CHAT_ID=CHAT, TELEGRAM_BOT_USERNAME="lab_bot",
    TELEGRAM_ORDERS_CHAT_ID=ORDERS, TELEGRAM_ORDERS_LANGUAGE="ru", TELEGRAM_STYLIST_USERNAME="",
    MONOBANK_TOKEN="", SITE_URL="https://site.example.com",
)
class ServiceOrderTests(TestCase):
    """A paid service is reported to the stylist's chat with the buyer's Telegram."""

    def setUp(self):
        self.tg = FakeTelegram()
        for target in ("apps.telegram.bot.call", "apps.telegram.services.call", "apps.telegram.menu.call"):
            patcher = mock.patch(target, self.tg)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.service = Product.objects.create(
            name_en="Wardrobe audit", name_ru="Разбор гардероба", slug="audit", kind=Product.Kind.SERVICE, price=49,
        )
        self.user = User.objects.create_user("buyer@example.com", "pass-12345-x")
        self.order = Order.objects.create(user=self.user, product=self.service, order_id="ord_1")

    def _pay(self, order=None):
        from apps.billing.services import handle_invoice

        order = order or self.order
        with self.captureOnCommitCallbacks(execute=True):
            handle_invoice({
                "invoiceId": f"inv-{order.pk}", "status": "success", "reference": order.order_id,
                "amount": 4900, "ccy": 978,
            })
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

    def test_the_contact_given_at_checkout_is_in_the_report(self):
        self.order.contact_method, self.order.contact = "whatsapp", "+380 67 123 45 67"
        self.order.save()
        self._pay()
        report = self._to(ORDERS)[0]["text"]
        self.assertIn('<a href="https://wa.me/380671234567">WhatsApp +380 67 123 45 67</a>', report)

    def test_html_in_names_is_escaped(self):
        self.service.name_ru = "Look <b>& more"
        self.service.save()
        self._pay()
        self.assertIn("Look &lt;b&gt;&amp; more", self._to(ORDERS)[0]["text"])

    def test_passes_and_subscriptions_are_not_reported(self):
        season = Product.objects.create(name_en="Season", slug="season", kind=Product.Kind.PASS, price=29)
        self._pay(Order.objects.create(user=self.user, product=season, order_id="ord_2"))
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
        status = self.client.get("/api/account/").json()["telegram"]
        self.assertEqual((status["orders_enabled"], status["has_order"]), (False, True))

    def test_chatid_answers_in_any_chat(self):
        handle_update({"update_id": 11, "message": {
            "chat": {"id": -100555, "type": "supergroup"}, "text": "/chatid@lab_bot", "from": {"id": 1},
        }})
        self.assertIn("-100555", self._to(-100555)[0]["text"])


@override_settings(
    TELEGRAM_BOT_TOKEN="test-token", TELEGRAM_CHAT_ID=CHAT, TELEGRAM_BOT_USERNAME="lab_bot",
    TELEGRAM_ORDERS_CHAT_ID=ORDERS, TELEGRAM_ORDERS_LANGUAGE="ru", TELEGRAM_STYLIST_USERNAME="anna_stylist",
    MONOBANK_TOKEN="test-token", SITE_URL="https://site.example.com",
)
class ServiceInTheBotTests(TestCase):
    """A service bought in the bot: before the payment it asks where the stylist should write."""

    def setUp(self):
        cache.clear()  # the question the bot is waiting for an answer to
        self.tg = FakeTelegram()
        for target in ("apps.telegram.bot.call", "apps.telegram.services.call", "apps.telegram.menu.call"):
            patcher = mock.patch(target, self.tg)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.mono = FakeMono()
        patcher = mock.patch("apps.billing.monobank.request", self.mono)
        patcher.start()
        self.addCleanup(patcher.stop)

        self.service = Product.objects.create(
            name_en="Wardrobe audit", slug="audit", kind=Product.Kind.SERVICE, price=49
        )
        self.user = User.objects.create_user("buyer@example.com", "pass-12345-x")
        self.member = TelegramMember.objects.create(
            user=self.user, telegram_id=TG_ID, username="buyer_tg", linked_at=timezone.now(), language="en"
        )
        self.sender = {"id": TG_ID, "username": "buyer_tg", "language_code": "ru"}

    # --- helpers

    def _press(self, action):
        handle_update({"update_id": 30, "callback_query": {
            "id": "cb1", "data": action, "from": self.sender,
            "message": {"chat": {"id": TG_ID, "type": "private"}, "message_id": 5},
        }})
        return self.tg.messages()[-1]

    def _write(self, text=None, **message):
        """The buyer writes into the chat; returns the bot's answer (None = it said nothing)."""
        before = len(self.tg.messages())
        handle_update({"update_id": 31, "message": {
            "chat": {"id": TG_ID, "type": "private"}, "from": self.sender, "text": text, **message,
        }})
        return self.tg.messages()[-1] if len(self.tg.messages()) > before else None

    @staticmethod
    def _buttons(message):
        """{what the button does: its label}"""
        rows = message["reply_markup"]["inline_keyboard"]
        return {b.get("callback_data") or b["url"]: b["text"] for row in rows for b in row}

    def _contacts(self):
        return list(Order.objects.order_by("pk").values_list("contact_method", "contact"))

    def _pay(self):
        """Pays the last order and comes back to the bot from mono's page."""
        order = Order.objects.latest("pk")
        self.mono.invoices[order.payment_id] = {
            "invoiceId": order.payment_id, "status": "success", "amount": 4900, "ccy": 978,
        }
        with self.captureOnCommitCallbacks(execute=True):
            self.client.get(f"/telegram/paid/?order={order.order_id}")
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.PAID)

    def _to(self, chat_id):
        return [m["text"] for m in self.tg.messages() if str(m["chat_id"]) == str(chat_id)]

    # --- the question

    def test_no_payment_page_without_a_contact(self):
        for kind in Product.SERVICE_KINDS:
            with self.subTest(kind=kind):
                Product.objects.filter(pk=self.service.pk).update(kind=kind)
                self.assertEqual(self._buttons(self._press("product:audit"))["pay:audit"], "I accept, continue")
                question = self._press("pay:audit")
                self.assertIn("How should the stylist reach you?", question["text"])
                self.assertEqual(self._buttons(question), {
                    "mine:audit": "Telegram @buyer_tg", "another:audit": "Another Telegram",
                    "product:audit": "« Back", "menu": "« Menu",
                })
        self.assertEqual((self._contacts(), self.mono.calls), ([], []))

    def test_this_telegram_takes_one_press(self):
        page = self._press("mine:audit")
        order = Order.objects.get(user=self.user)
        self.assertEqual((order.contact_method, order.contact), ("telegram", "@buyer_tg"))
        self.assertIn("ask to start right after payment", order.consent)
        self.assertIn("The stylist will write to you: Telegram @buyer_tg", page["text"])
        buttons = self._buttons(page)
        self.assertEqual(buttons[f"https://pay.mbnk.biz/{order.payment_id}"], "Pay 49 €")
        self.assertEqual(buttons["pay:audit"], "Change the contact")  # the question again

    def test_another_telegram_is_typed_into_the_chat(self):
        cases = [
            ("another:audit", "sister_tg", "@sister_tg"),
            ("another:audit", "0048 512 345 678", "+48 512 345 678"),
            ("pay:audit", " +380671234567 ", "+380671234567"),  # right under the question, without a button
        ]
        for question, text, contact in cases:
            with self.subTest(question=question, text=text):
                self._press(question)
                page = self._write(text)
                self.assertEqual(self._contacts()[-1], ("telegram", contact))
                self.assertIn(f"The stylist will write to you: Telegram {contact}", page["text"])
                self.assertTrue([url for url in self._buttons(page) if url.startswith("https://pay.mbnk.biz/")])
                self._write("another_name")  # answered: the chat isn't read any more
        self.assertEqual(len(self._contacts()), len(cases))

    def test_a_contact_card_is_read_too(self):
        self._press("another:audit")
        self._write(contact={"phone_number": "380671234567", "first_name": "Buyer"})
        self.assertEqual(self._contacts(), [("telegram", "+380671234567")])

    def test_a_mistake_is_explained_and_asked_again(self):
        self._press("another:audit")
        for text, error in [
            ("067 123 45 67", "must start with +"),  # which country?
            ("+380 67 123 45", "a digit is missing"),
            ("call me", "doesn't look like"),
            (None, "doesn't look like"),  # a photo or a sticker
        ]:
            with self.subTest(text=text):
                answer = self._write(text)
                self.assertIn(error, answer["text"])
                self.assertIn("<code>@anna_style</code>", answer["text"])
                self.assertNotIn("“Phone number”", answer["text"])  # that button is on the site
        self.assertEqual(self._contacts(), [])
        self._write("+380 67 123 45 67")
        self.assertEqual(self._contacts(), [("telegram", "+380 67 123 45 67")])

    def test_moving_on_stops_the_waiting(self):
        for question in ("pay:audit", "another:audit"):
            for leave in (lambda: self._press("product:audit"), lambda: self._write("/plans")):
                self._press(question)
                leave()
                self._write("+380 67 123 45 67")
        self.assertEqual(self._contacts(), [])

    def test_the_last_telegram_is_offered(self):
        for number, (method, contact) in enumerate([("telegram", "+380 671234567"), ("whatsapp", "+48 512345678")]):
            Order.objects.create(
                user=self.user, product=self.service, order_id=f"ord_{number}", contact_method=method, contact=contact
            )
        question = self._press("pay:audit")
        self.assertEqual(self._buttons(question)["last:audit"], "Telegram +380 671234567")
        self.assertNotIn("WhatsApp", str(question))  # given on the site: in the bot it's only Telegram
        self._press("last:audit")
        self.assertEqual(self._contacts()[-1], ("telegram", "+380 671234567"))
        # Still offered after this Telegram was picked once, and this Telegram isn't offered twice
        self._press("mine:audit")
        buttons = self._buttons(self._press("pay:audit"))
        self.assertEqual((buttons["mine:audit"], buttons["last:audit"]), ("Telegram @buyer_tg", "Telegram +380 671234567"))

    def test_without_a_username_the_contact_is_typed_at_once(self):
        del self.sender["username"]
        for action in ("pay:audit", "mine:audit"):  # "mine" is an old button: the username was removed since
            question = self._press(action)
            self.assertIn("Write your Telegram here", question["text"])
            self.assertEqual(self._buttons(question), {"product:audit": "« Back", "menu": "« Menu"})
        self.assertEqual(self._contacts(), [])
        self._write("+380 67 123 45 67")
        self.assertEqual(self._contacts(), [("telegram", "+380 67 123 45 67")])

    def test_payment_pages_are_limited_together_with_the_site(self):
        for _ in range(ratelimit.CHECKOUT_ACCOUNT.attempts - 1):
            self._press("mine:audit")
        ratelimit.hit(ratelimit.CHECKOUT_ACCOUNT, self.user.pk)  # one more, opened on the site
        answer = self._press("mine:audit")
        self.assertIn("Too many attempts. Please try again in 10 min.", answer["text"])
        self.assertEqual([b for b in self._buttons(answer) if b.startswith("https://pay.")], [])
        self.assertEqual(Order.objects.count(), ratelimit.CHECKOUT_ACCOUNT.attempts - 1)

    def test_the_username_is_the_current_one(self):
        self.sender["username"] = "new_name"  # changed after the account was linked
        self._press("mine:audit")
        self.assertEqual(self._contacts(), [("telegram", "@new_name")])
        self.member.refresh_from_db()
        self.assertEqual(self.member.username, "new_name")

    def test_a_service_taken_off_sale_meanwhile(self):
        self._press("another:audit")
        Product.objects.filter(pk=self.service.pk).update(is_active=False)
        self.assertIn("Nothing is on sale", self._write("+380 67 123 45 67")["text"])
        self.assertIn("Nothing is on sale", self._press("mine:audit")["text"])
        self.assertEqual(self._contacts(), [])

    # --- after the payment

    def test_a_subscriber_hears_about_the_service_not_the_channel(self):
        smart = Product.objects.create(name_en="Smart", slug="smart", kind=Product.Kind.SUBSCRIPTION, price=9)
        Subscription.objects.create(
            user=self.user, product=smart, order_id="sub_1", status="active",
            current_period_end=timezone.now() + timedelta(days=30),
        )
        self._press("another:audit")
        self._write("+380 67 123 45 67")
        self.tg.calls.clear()
        self._pay()
        [text] = self._to(TG_ID)
        self.assertIn("Payment received", text)
        self.assertIn("Telegram +380 67 123 45 67", text)
        self.assertNotIn("channel", text)
        self.assertNotIn("createChatInviteLink", self.tg.methods())
        [report] = self._to(ORDERS)
        self.assertIn('<a href="https://t.me/+380671234567">Telegram +380 67 123 45 67</a>', report)

    def test_a_buyer_without_a_username_isnt_asked_to_write_first(self):
        del self.sender["username"]
        self._press("pay:audit")
        self._write("+380 67 123 45 67")
        self.tg.calls.clear()
        self._pay()
        self.assertNotIn("@anna_stylist", self._to(TG_ID)[0])
        self.assertIn("(нет username)", self._to(ORDERS)[0])  # and the report doesn't say they were

    def test_the_buyer_hears_even_if_the_report_fails(self):
        self._press("mine:audit")

        def orders_chat_is_gone(method, _timeout=15, **params):
            if str(params.get("chat_id")) == ORDERS:
                raise TelegramError(method, "chat not found")
            return self.tg(method, **params)

        self.tg.calls.clear()
        with mock.patch("apps.telegram.bot.call", orders_chat_is_gone), self.assertLogs("apps.telegram.signals", "ERROR"):
            self._pay()
        self.assertIn("Telegram @buyer_tg", self._to(TG_ID)[0])


@override_settings(
    TELEGRAM_BOT_TOKEN="test-token", TELEGRAM_CHAT_ID=CHAT, TELEGRAM_BOT_USERNAME="lab_bot",
    MONOBANK_TOKEN="test-token", SITE_URL="https://site.example.com",
    TELEGRAM_ORDERS_CHAT_ID="", ADMIN_2FA=False,  # the code step has its own tests (core)
)
class SubscriptionAdminTests(TestCase):
    """The stylist ends a subscription from the admin: mono and the channel follow."""

    def setUp(self):
        self.tg = FakeTelegram()
        for target in ("apps.telegram.bot.call", "apps.telegram.services.call", "apps.telegram.menu.call"):
            patcher = mock.patch(target, self.tg)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.mono = FakeMono()
        patcher = mock.patch("apps.billing.monobank.request", self.mono)
        patcher.start()
        self.addCleanup(patcher.stop)

        self.product = Product.objects.create(name_en="Smart", slug="smart", kind=Product.Kind.SUBSCRIPTION, price=9)
        self.user = User.objects.create_user("member@example.com", "pass-12345-x")
        self.end = timezone.now() + timedelta(days=20)
        self.sub = Subscription.objects.create(
            user=self.user, product=self.product, order_id="sub_1", subscription_id="s2_1", status="active",
            current_period_end=self.end,
        )
        TelegramMember.objects.create(
            user=self.user, telegram_id=TG_ID, linked_at=timezone.now(), in_channel=True, language="ru"
        )
        self.admin = User.objects.create_superuser("owner@example.com", "pass-12345-x")
        self.client.force_login(self.admin)

    def _act(self, action, ids, url="/admin/accounts/user/", confirm=True):
        data = {"action": action, "_selected_action": [str(i) for i in ids]}
        if confirm:
            data["post"] = "yes"
        return self.client.post(url, data, follow=confirm)

    def test_cancel_now_asks_first_then_removes_from_the_channel(self):
        page = self._act("cancel_now", [self.user.pk], confirm=False)
        self.assertContains(page, "Yes, cancel now")
        self.assertContains(page, "member@example.com")
        self.assertEqual(self.mono.calls, [])

        with self.captureOnCommitCallbacks(execute=True):
            done = self._act("cancel_now", [self.user.pk])
        self.assertEqual(self.mono.bodies("/api/merchant/subscription/edit"), [{"action": "cancel", "subscriptionId": "s2_1"}])
        self.assertEqual(Subscription.objects.get(pk=self.sub.pk).status, "canceled")
        self.assertIn("banChatMember", self.tg.methods())
        self.assertFalse(TelegramMember.objects.get(user=self.user).in_channel)
        self.assertContains(done, "removed from the Telegram channel")

    def test_cancel_at_period_end_keeps_the_channel(self):
        done = self._act("cancel_at_period_end", [self.sub.pk], url="/admin/billing/subscription/")
        self.assertEqual(self.mono.bodies("/api/merchant/subscription/edit"), [{"action": "cancel", "subscriptionId": "s2_1"}])
        self.assertTrue(Subscription.objects.get(pk=self.sub.pk).cancel_at_period_end)
        self.assertNotIn("banChatMember", self.tg.methods())
        self.assertContains(done, "won&#x27;t renew")

    def test_mono_refusing_is_reported(self):
        self.mono.fail = MonoError("Access denied", "", 403)
        done = self._act("cancel_at_period_end", [self.sub.pk], url="/admin/billing/subscription/")
        self.assertContains(done, "mono refused: Access denied")
        self.assertFalse(Subscription.objects.get(pk=self.sub.pk).cancel_at_period_end)

    def test_a_subscription_unknown_to_mono_is_still_cancelled_here(self):
        self.mono.fail = MonoError("not found", "", 404)
        self._act("cancel_at_period_end", [self.sub.pk], url="/admin/billing/subscription/")
        self.assertTrue(Subscription.objects.get(pk=self.sub.pk).cancel_at_period_end)

    def test_nothing_to_cancel(self):
        other = User.objects.create_user("free@example.com", "pass-12345-x")
        done = self._act("cancel_now", [other.pk], confirm=False)
        self.assertEqual(done.status_code, 302)
        self.assertEqual(self.mono.calls, [])

    def test_a_member_with_an_active_subscription_cant_be_deleted(self):
        self.assertEqual(self.client.get(f"/admin/accounts/user/{self.user.pk}/delete/").status_code, 403)
        Subscription.objects.filter(pk=self.sub.pk).update(status="canceled")
        # Still not: the row would take the payment records with it (manage.py delete_account keeps them)
        self.assertEqual(self.client.get(f"/admin/accounts/user/{self.user.pk}/delete/").status_code, 403)
        nobody = User.objects.create_user("nobody@example.com", "pass-12345-x")
        self.assertEqual(self.client.get(f"/admin/accounts/user/{nobody.pk}/delete/").status_code, 200)
