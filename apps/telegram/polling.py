"""
Long polling: the bot keeps asking Telegram for new updates. Used locally, where Telegram
can't reach the computer; on the server Telegram posts to the webhook instead.

Locally it starts by itself together with `manage.py runserver` (apps.py), so there is no
third terminal to forget. `manage.py telegram_bot` runs the same loop on its own.
"""
import logging
import time

from django.db import close_old_connections

from .bot import TelegramError, call
from .services import cleanup, handle_update

log = logging.getLogger(__name__)

ALLOWED_UPDATES = ["message", "callback_query", "chat_join_request", "chat_member", "my_chat_member"]
# Telegram answers 409 when another copy of the bot is already polling
CONFLICT = 409


def poll(cleanup_every=3600, stop=None, report=log.info):
    """Handles updates until `stop` (a threading.Event) is set. report() prints one line."""
    try:
        from .menu import register_commands

        register_commands()  # the commands in Telegram's menu button, in every language
    except TelegramError as exc:
        report(f"Could not register the bot's commands: {exc}")
    offset = None
    next_cleanup = time.monotonic() + 60 if cleanup_every else None
    conflict_reported = False
    while not (stop and stop.is_set()):
        try:
            updates = call("getUpdates", _timeout=40, timeout=30, offset=offset, allowed_updates=ALLOWED_UPDATES)
        except TelegramError as exc:
            if exc.code == CONFLICT:
                if not conflict_reported:
                    report("Another copy of the bot is already running (runserver starts one locally, "
                           "or `manage.py telegram_bot`). Stop one of them.")
                    conflict_reported = True
                time.sleep(15)
            else:
                report(f"{exc}; retrying in 5 s")
                time.sleep(5)
            continue
        conflict_reported = False
        for update in updates:
            offset = update["update_id"] + 1
            kind = next((k for k in update if k != "update_id"), "?")
            chat = (update.get(kind) or {}).get("chat") or {}
            report(f"← {kind} in chat {chat.get('id', '?')}")
            close_old_connections()
            try:
                handle_update(update)
            except Exception:
                # One broken update must not stop the bot for everyone else
                log.exception("Could not handle update %s", update.get("update_id"))
        if next_cleanup and time.monotonic() >= next_cleanup:
            close_old_connections()
            try:
                removed = cleanup()
            except Exception:
                log.exception("Cleanup failed")
                removed = 0
            if removed:
                report(f"Removed {removed} member(s) whose access ended")
            next_cleanup = time.monotonic() + cleanup_every
