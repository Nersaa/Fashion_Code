"""Messages to the site's owner in Telegram: server errors, admin sign-ins, backup results.

They go to TELEGRAM_ALERTS_CHAT_ID (the owner's own chat with the bot), in the background, so a slow
Telegram never slows a page. The same error is reported once per ALERT_REPEAT_AFTER, not on every
request. Without a bot token or the chat ID nothing is sent."""

import hashlib
import logging
import threading

from django.conf import settings
from django.core.cache import cache

log = logging.getLogger(__name__)
REPEAT_AFTER = 15 * 60
LIMIT = 900  # characters: Telegram allows 4096, a long traceback helps nobody on a phone


def configured() -> bool:
    return bool(settings.TELEGRAM_BOT_TOKEN and settings.TELEGRAM_ALERTS_CHAT_ID)


def _send(text: str):
    from apps.telegram.bot import TelegramError, call

    try:
        call("sendMessage", chat_id=settings.TELEGRAM_ALERTS_CHAT_ID, text=text[:LIMIT],
             disable_web_page_preview=True)
    except TelegramError as exc:
        # Logged below ERROR, so a failing alert doesn't try to report itself
        log.warning("Could not send an alert: %s", exc)


def notify_owner(text: str, *, once_per: str = "", wait=False) -> bool:
    """Sends `text` to the owner. once_per: a key; the same key is sent once per REPEAT_AFTER."""
    if not configured():
        return False
    if once_per:
        key = "alert:" + hashlib.sha256(once_per.encode()).hexdigest()[:32]
        try:
            if not cache.add(key, 1, REPEAT_AFTER):
                return False
        except Exception:  # the cache is the database: if it is down, still say so
            pass
    message = f"{settings.SITE_NAME}: {text}"
    if wait:
        _send(message)
    else:
        threading.Thread(target=_send, args=(message,), daemon=True).start()
    return True


class OwnerAlertHandler(logging.Handler):
    """Logging handler: every ERROR (an unhandled exception on a page, a failed job) to the owner."""

    def emit(self, record):
        try:
            request = getattr(record, "request", None)
            where = f"{request.method} {request.path}" if request is not None else record.name
            if record.exc_info and record.exc_info[1] is not None:
                exc = record.exc_info[1]
                what = f"{type(exc).__name__}: {str(exc)[:300]}"
            else:
                what = record.getMessage()[:300]
            # Same place, same kind of error: one message per quarter of an hour
            kind = type(record.exc_info[1]).__name__ if record.exc_info and record.exc_info[1] else record.msg
            notify_owner(f"error\n{where}\n{what}", once_per=f"{where}|{kind}")
        except Exception:  # never let reporting break the page
            self.handleError(record)
