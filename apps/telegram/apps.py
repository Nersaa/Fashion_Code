import logging
import os
import sys
import threading

from django.apps import AppConfig
from django.conf import settings

log = logging.getLogger(__name__)


class TelegramConfig(AppConfig):
    name = "apps.telegram"
    verbose_name = "Telegram channel"

    def ready(self):
        from . import signals  # noqa: F401

        if _runserver_should_poll():
            threading.Thread(target=_poll_with_runserver, name="telegram-bot", daemon=True).start()


def _runserver_should_poll() -> bool:
    """Locally `manage.py runserver` runs the bot too, so it can't be forgotten. With the
    autoreloader only the process that serves requests polls (RUN_MAIN), not its watcher."""
    if not (settings.DEBUG and settings.TELEGRAM_POLL_WITH_RUNSERVER and settings.TELEGRAM_BOT_TOKEN):
        return False
    if sys.argv[1:2] != ["runserver"]:
        return False
    return os.environ.get("RUN_MAIN") == "true" or "--noreload" in sys.argv


def _poll_with_runserver():
    from .bot import TelegramError, call
    from .polling import poll

    try:
        if call("getWebhookInfo")["url"]:
            log.info("Telegram bot: a webhook is set, so runserver doesn't poll")
            return
        username = call("getMe")["username"]
    except TelegramError as exc:
        log.warning("Telegram bot didn't start: %s", exc)
        return
    log.info("Telegram bot @%s is listening together with runserver", username)
    poll()
