"""A thin client for the Telegram Bot API (https://core.telegram.org/bots/api)."""
import logging

import requests
from django.conf import settings
from django.core.cache import cache

log = logging.getLogger(__name__)
API = "https://api.telegram.org/bot{token}/{method}"


class TelegramError(Exception):
    def __init__(self, method, description, code=None):
        super().__init__(f"{method}: {description}")
        self.description = description
        self.code = code


def bot_configured() -> bool:
    return bool(settings.TELEGRAM_BOT_TOKEN)


def channel_configured() -> bool:
    """The bot can let people in only when it knows the channel."""
    return bool(settings.TELEGRAM_BOT_TOKEN and settings.TELEGRAM_CHAT_ID)


def call(method: str, _timeout: float = 15, **params):
    """Calls a Bot API method; _timeout is the HTTP timeout, other keywords go to Telegram."""
    if not bot_configured():
        raise TelegramError(method, "TELEGRAM_BOT_TOKEN is not set in .env")
    url = API.format(token=settings.TELEGRAM_BOT_TOKEN, method=method)
    try:
        resp = requests.post(url, json={k: v for k, v in params.items() if v is not None}, timeout=_timeout)
        data = resp.json()
    except (requests.RequestException, ValueError) as exc:
        # The token is part of the URL: never log the exception text, it may contain it
        raise TelegramError(method, f"network error ({type(exc).__name__})") from None
    if not data.get("ok"):
        raise TelegramError(method, data.get("description", "unknown error"), data.get("error_code"))
    return data["result"]


def bot_username() -> str:
    """@username of the bot, without the @. Taken from .env or asked once and cached."""
    if settings.TELEGRAM_BOT_USERNAME:
        return settings.TELEGRAM_BOT_USERNAME.lstrip("@")
    name = cache.get("telegram_bot_username")
    if not name:
        name = call("getMe")["username"]
        cache.set("telegram_bot_username", name, 24 * 3600)
    return name


def send_message(chat_id, text, button=None, parse_mode=None):
    """button = (label, url) adds one link button under the message. parse_mode="HTML" for markup."""
    markup = {"inline_keyboard": [[{"text": button[0], "url": button[1]}]]} if button else None
    return call(
        "sendMessage", chat_id=chat_id, text=text, reply_markup=markup, parse_mode=parse_mode,
        link_preview_options={"is_disabled": True},
    )
