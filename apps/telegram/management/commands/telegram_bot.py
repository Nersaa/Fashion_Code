"""
The Telegram bot.

    python manage.py telegram_bot --check          # is the bot set up right? which chats does it see?
    python manage.py telegram_bot                  # run the bot by long polling (development)
    python manage.py telegram_bot --set-webhook    # on the server: Telegram posts to SITE_URL/telegram/webhook/
    python manage.py telegram_bot --delete-webhook # back to polling
"""
import time

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.telegram.bot import TelegramError, bot_configured, call
from apps.telegram.services import cleanup, handle_update

ALLOWED_UPDATES = ["message", "chat_join_request", "chat_member", "my_chat_member"]
RIGHTS = {
    "can_invite_users": "Invite users via link",
    "can_restrict_members": "Ban users",
}


class Command(BaseCommand):
    help = "Runs the Telegram bot (long polling), checks its setup or switches it to a webhook."

    def add_arguments(self, parser):
        parser.add_argument("--check", action="store_true", help="Check the token, the channel and the bot's rights.")
        parser.add_argument("--set-webhook", action="store_true", help="Receive updates at SITE_URL/telegram/webhook/.")
        parser.add_argument("--delete-webhook", action="store_true", help="Remove the webhook to use polling.")
        parser.add_argument(
            "--cleanup-every", type=int, default=3600, metavar="SECONDS",
            help="While polling, remove members whose access ended this often (0 = never). Default: 3600.",
        )

    def handle(self, *args, **opts):
        if not bot_configured():
            raise CommandError("Set TELEGRAM_BOT_TOKEN in .env first.")
        try:
            if opts["check"]:
                return self.check_setup()
            if opts["set_webhook"]:
                return self.set_webhook()
            if opts["delete_webhook"]:
                call("deleteWebhook")
                self.stdout.write(self.style.SUCCESS("Webhook removed. Run `manage.py telegram_bot` to poll."))
                return
            self.poll(opts["cleanup_every"])
        except TelegramError as exc:
            raise CommandError(f"Telegram answered: {exc}") from None

    # --- setup ------------------------------------------------------------------------

    def check_setup(self):
        me = call("getMe")
        self.stdout.write(f"Bot: @{me['username']} (id {me['id']})")
        hook = call("getWebhookInfo")
        self.stdout.write(f"Webhook: {hook['url'] or 'none (polling)'}")

        if not hook["url"]:
            seen = {}
            for update in call("getUpdates", allowed_updates=ALLOWED_UPDATES + ["channel_post"], timeout=0):
                for key in ("my_chat_member", "chat_member", "chat_join_request", "channel_post", "message"):
                    chat = (update.get(key) or {}).get("chat")
                    if chat and chat.get("type") != "private":
                        seen[chat["id"]] = f"{chat.get('type')} “{chat.get('title', '')}”"
            if seen:
                self.stdout.write("Chats in recent updates (put the channel's ID into TELEGRAM_CHAT_ID):")
                for chat_id, label in seen.items():
                    self.stdout.write(f"  {chat_id}  {label}")

        chat_id = settings.TELEGRAM_CHAT_ID
        if not chat_id:
            self.stdout.write(self.style.WARNING(
                "TELEGRAM_CHAT_ID is not set. Make the bot an admin of the channel, post anything in the channel, "
                "then run --check again to see its ID."
            ))
            return
        chat = call("getChat", chat_id=chat_id)
        self.stdout.write(f"Channel: {chat.get('type')} “{chat.get('title', '')}” ({chat['id']})")
        bot = call("getChatMember", chat_id=chat_id, user_id=me["id"])
        if bot["status"] != "administrator":
            raise CommandError(f"The bot is “{bot['status']}” in this chat; make it an administrator.")
        missing = [label for right, label in RIGHTS.items() if not bot.get(right)]
        if missing:
            raise CommandError("The bot needs these admin rights: " + ", ".join(missing))
        self.stdout.write(self.style.SUCCESS("The bot is an admin with the rights it needs. All set."))

    def set_webhook(self):
        if not settings.TELEGRAM_WEBHOOK_SECRET:
            raise CommandError("Set TELEGRAM_WEBHOOK_SECRET in .env (any long random string).")
        url = f"{settings.SITE_URL}/telegram/webhook/"
        if not url.startswith("https://"):
            raise CommandError(f"Telegram needs a public https address, got {url}. Use polling locally.")
        call("setWebhook", url=url, secret_token=settings.TELEGRAM_WEBHOOK_SECRET, allowed_updates=ALLOWED_UPDATES)
        self.stdout.write(self.style.SUCCESS(f"Telegram will post updates to {url}"))

    # --- polling ------------------------------------------------------------------------

    def poll(self, cleanup_every):
        if call("getWebhookInfo")["url"]:
            raise CommandError("A webhook is set, so polling won't get updates. Run with --delete-webhook first.")
        me = call("getMe")
        if not settings.TELEGRAM_CHAT_ID:
            self.stdout.write(self.style.WARNING("TELEGRAM_CHAT_ID is not set: the bot links accounts but can't invite."))
        self.stdout.write(self.style.SUCCESS(f"@{me['username']} is listening. Ctrl+C to stop."))

        try:
            self._loop(cleanup_every)
        except KeyboardInterrupt:
            self.stdout.write("Stopped.")

    def _loop(self, cleanup_every):
        offset = None
        next_cleanup = time.monotonic() + 60 if cleanup_every else None
        while True:
            try:
                updates = call("getUpdates", _timeout=40, timeout=30, offset=offset, allowed_updates=ALLOWED_UPDATES)
            except TelegramError as exc:
                self.stderr.write(f"{exc}; retrying in 5 s")
                time.sleep(5)
                continue
            for update in updates:
                offset = update["update_id"] + 1
                kind = next((k for k in update if k != "update_id"), "?")
                self.stdout.write(f"← {kind}")
                handle_update(update)
            if next_cleanup and time.monotonic() >= next_cleanup:
                removed = cleanup()
                if removed:
                    self.stdout.write(f"Removed {removed} member(s) whose access ended")
                next_cleanup = time.monotonic() + cleanup_every
