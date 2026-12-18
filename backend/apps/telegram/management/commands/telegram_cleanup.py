from django.core.management.base import BaseCommand

from apps.telegram.bot import channel_configured
from apps.telegram.services import cleanup


class Command(BaseCommand):
    help = "Removes members whose access has ended from the Telegram channel. Run it daily (cron)."

    def handle(self, *args, **opts):
        if not channel_configured():
            self.stdout.write("Telegram isn't set up (TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID): nothing to do.")
            return
        removed = cleanup()
        self.stdout.write(self.style.SUCCESS(f"Removed {removed} member(s) whose access ended."))
