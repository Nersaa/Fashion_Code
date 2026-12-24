"""
Access to the closed Telegram channel.

  1. Site: the member presses "Get the link in Telegram" -> link_url() -> t.me/<bot>?start=<code>.
  2. The bot gets "/start <code>" -> handle_start(): it stores the member's Telegram ID and, if
     the subscription is active, sends a personal invite link to the channel.
  3. That link only asks to join (creates_join_request) -> handle_join_request(): the bot lets in
     a linked Telegram ID with active access and declines everyone else, then revokes the link.
  4. Access ends -> remove_if_expired(): right after mono reports it (signals.py) and once a day
     from `manage.py telegram_cleanup`. Ban + unban removes the member without blocking a return.

Buyers of services use the same /start link: the bot passes their Telegram to the stylist (orders.py).

Updates arrive either by long polling (`manage.py telegram_bot`, for development) or by
webhook (views.telegram_webhook, on the server). Both call handle_update().
"""
import logging
import time

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone, translation
from django.utils.translation import gettext as _

from apps.billing.access import has_premium_access
from apps.core.frontend import frontend_url
from apps.core.i18n import LANGUAGE_CODES

from .bot import TelegramError, bot_configured, bot_username, call, channel_configured, send_message
from . import menu
from .models import TelegramMember
from .orders import has_paid_service, orders_configured, share_contact

log = logging.getLogger(__name__)

INVITE_LIFETIME = 24 * 3600  # seconds


# --- helpers -------------------------------------------------------------------

def _language(member=None, sender=None) -> str:
    """The site language the member used, else the language of their Telegram app."""
    for code in ((member.language if member else ""), ((sender or {}).get("language_code") or "")[:2]):
        if code in LANGUAGE_CODES:
            return code
    return settings.LANGUAGE_CODE


def _site_button(lang, label, *parts):
    """Telegram accepts only public https links in buttons; locally the link goes into the text."""
    url = frontend_url(*parts, lang=lang)
    return (label, url) if url.startswith("https://") else None, url


def _is_our_chat(chat) -> bool:
    return str(chat.get("id")) == str(settings.TELEGRAM_CHAT_ID)


def _reply(chat_id, text, button=None):
    try:
        send_message(chat_id, text, button=button)
    except TelegramError as exc:
        # E.g. the member blocked the bot: nothing else to do
        log.info("Could not message %s: %s", chat_id, exc.description)


# --- site side -------------------------------------------------------------------

def link_url(user, lang: str) -> str:
    """t.me link that opens the bot with a fresh one-time code for this account."""
    member, _created = TelegramMember.objects.get_or_create(user=user)
    if member.language != lang:
        member.language = lang
        member.save(update_fields=["language"])
    return f"https://t.me/{bot_username()}?start={member.new_code()}"


def status_for(user) -> dict:
    """What the site shows next to the "Get the link in Telegram" button."""
    member = TelegramMember.objects.filter(user=user).first()
    return {
        "enabled": channel_configured(),
        # Linking itself works for any account once the bot is set up
        "bot_enabled": bot_configured(),
        "linked": bool(member and member.is_linked),
        "username": member.username if member else "",
        "in_channel": bool(member and member.in_channel),
        # Services: the same button passes the buyer's Telegram to the stylist
        "orders_enabled": orders_configured(),
        "has_order": has_paid_service(user),
    }


# --- invite and removal ------------------------------------------------------------

def create_invite(member) -> str:
    """A link that only asks to join: the bot decides who gets in, so a shared link is useless."""
    result = call(
        "createChatInviteLink",
        chat_id=settings.TELEGRAM_CHAT_ID,
        name=f"site user {member.user_id}"[:32],
        expire_date=int(time.time()) + INVITE_LIFETIME,
        creates_join_request=True,
    )
    return result["invite_link"]


def send_invite(member):
    lang = _language(member)
    with translation.override(lang):
        try:
            link = create_invite(member)
        except TelegramError:
            log.exception("Could not create an invite link for %s", member.user)
            _reply(member.telegram_id, _("Something went wrong on our side. Please try again in a few minutes."))
            return False
        _reply(
            member.telegram_id,
            _("Here is your personal link to the closed channel. It works only for your Telegram account "
              "and is valid for 24 hours."),
            button=(_("Join the channel"), link),
        )
    return True


def remove_member(member, notify=True):
    """Removes the member from the channel. Ban + unban = removed, and free to come back later."""
    call("banChatMember", chat_id=settings.TELEGRAM_CHAT_ID, user_id=member.telegram_id)
    call("unbanChatMember", chat_id=settings.TELEGRAM_CHAT_ID, user_id=member.telegram_id, only_if_banned=True)
    member.in_channel = False
    member.removed_at = timezone.now()
    member.save(update_fields=["in_channel", "removed_at"])
    log.info("Removed %s from the channel", member)
    if notify:
        lang = _language(member)
        with translation.override(lang):
            button, url = _site_button(lang, _("Renew the subscription"), "tariffs")
            _reply(
                member.telegram_id,
                _("Your subscription has ended, so you have been removed from the closed channel. "
                  "Renew it on the site and come back the same way: %(url)s") % {"url": url},
                button=button,
            )


def remove_if_expired(user, refresh=False) -> bool:
    """Removes the member if their access has ended. refresh=True asks mono first, so a monthly
    charge whose callback got lost doesn't remove a paying member."""
    if not channel_configured():
        return False
    member = TelegramMember.objects.filter(user=user, in_channel=True, telegram_id__isnull=False).first()
    if member is None or has_premium_access(user):
        return False
    if refresh:
        from apps.billing.services import refresh_subscriptions

        refresh_subscriptions(user)
        if has_premium_access(user):
            return False
    remove_member(member)
    return True


def cleanup() -> int:
    """Removes everyone whose access has ended. Run daily: `manage.py telegram_cleanup`."""
    removed = 0
    for member in TelegramMember.objects.filter(in_channel=True, telegram_id__isnull=False).select_related("user"):
        try:
            removed += remove_if_expired(member.user, refresh=True)
        except TelegramError:
            log.exception("Could not remove %s", member)
    return removed


def tell_buyer(member, order=None):
    """Tells the buyer of a service where the stylist will write: to the contact given with the
    `order` that was just paid, or else to this Telegram."""
    lang = _language(member)
    stylist = settings.TELEGRAM_STYLIST_USERNAME.lstrip("@")
    with translation.override(lang):
        if order and order.contact:
            _reply(member.telegram_id, _(
                "Payment received, thank you! The stylist has your order and will write to you soon: %(contact)s"
            ) % {"contact": order.contact_display})
            return
        text = _("The stylist has your order and your Telegram and will write to you there soon.")
        button = None
        if stylist and not member.username:
            text += "\n\n" + _(
                "Your Telegram has no username, so the stylist can't write first. "
                "Please write to them yourself: @%(stylist)s"
            ) % {"stylist": stylist}
            button = (_("Write to the stylist"), f"https://t.me/{stylist}")
        _reply(member.telegram_id, text, button=button)


def after_bot_payment(record) -> bool:
    """A buyer paid on the mono page the bot gave them (views.telegram_paid); `record` is the paid
    Order or Subscription. For a plan that opens the channel the bot thanks them and sends the
    link; a service is reported to the stylist and the buyer by the order_paid signal.
    Returns False if this payment was handled already."""
    if not cache.add(f"telegram_paid:{record.order_id}", 1, 7 * 24 * 3600):
        return False  # the return page was opened again
    if record.product and not record.product.grants_access:
        return True  # a service has nothing to do with the channel, even if the buyer is a subscriber
    member = TelegramMember.objects.select_related("user").filter(
        user_id=record.user_id, telegram_id__isnull=False
    ).first()
    if member is None or not has_premium_access(member.user):
        return True
    lang = _language(member)
    with translation.override(lang):
        _reply(member.telegram_id, _("Payment received, thank you! Your access to the closed channel is open."))
    if channel_configured() and not member.in_channel:
        send_invite(member)
    return True


# --- updates from Telegram ------------------------------------------------------------

def handle_update(update: dict):
    try:
        if "message" in update:
            message = update["message"]
            text = message.get("text") or ""
            command = text.split()[0].split("@")[0] if text.strip() else ""
            private = message.get("chat", {}).get("type") == "private"
            if command == "/chatid":
                handle_chat_id(message)
            elif private and command == "/start":
                handle_start(message)
            elif private and command.lstrip("/") in menu.COMMANDS:
                menu.open_screen(command.lstrip("/"), message["chat"]["id"], message["from"])
            elif private:
                menu.handle_message(message)
        elif "callback_query" in update:
            menu.handle_callback(update["callback_query"])
        elif "chat_join_request" in update:
            handle_join_request(update["chat_join_request"])
        elif "chat_member" in update:
            handle_chat_member(update["chat_member"])
        elif "my_chat_member" in update:
            chat = update["my_chat_member"]["chat"]
            status = update["my_chat_member"]["new_chat_member"]["status"]
            log.info("The bot is now %s in %s %s (%s)", status, chat.get("type"), chat.get("id"), chat.get("title"))
    except TelegramError:
        log.exception("Telegram API error while handling update %s", update.get("update_id"))


@transaction.atomic
def _link(member, sender):
    """Stores the Telegram account on the site account. If it was linked to another site
    account before, it moves here."""
    telegram_id = sender["id"]
    other = TelegramMember.objects.select_for_update().filter(telegram_id=telegram_id).exclude(pk=member.pk).first()
    moved_in = False
    if other:
        moved_in = other.in_channel
        other.telegram_id = None
        other.in_channel = False
        other.save(update_fields=["telegram_id", "in_channel"])
    # Another Telegram account of this member that is in the channel has to leave it
    old_id = member.telegram_id if member.in_channel and member.telegram_id not in (None, telegram_id) else None
    member.in_channel = moved_in if old_id else (member.in_channel or moved_in)
    member.telegram_id = telegram_id
    member.username = sender.get("username") or ""
    member.code = None
    member.linked_at = timezone.now()
    member.save()
    return old_id


def handle_start(message):
    sender = message["from"]
    parts = (message.get("text") or "").split(maxsplit=1)
    code = parts[1].strip() if len(parts) > 1 else ""

    if code:
        member = TelegramMember.objects.select_related("user").filter(code=code).first()
        if member is None or not member.code_is_fresh:
            lang = _language(member, sender)
            with translation.override(lang):
                button, url = _site_button(lang, _("Open my account"), "accounts")
                _reply(
                    sender["id"],
                    _("This link has expired or was already used. Open your account on the site and press "
                      "the Telegram button again: %(url)s") % {"url": url},
                    button=button,
                )
            return
        old_id = _link(member, sender)
        if old_id and channel_configured():
            # The member switched to another Telegram account: the old one leaves the channel
            try:
                remove_member(TelegramMember(user=member.user, telegram_id=old_id, language=member.language), notify=False)
            except TelegramError:
                log.info("Old Telegram account %s was not in the channel", old_id)
    else:
        # A plain /start (someone found the bot in a chat list): the menu
        menu.open_screen("menu", message["chat"]["id"], sender)
        return

    has_service = orders_configured() and has_paid_service(member.user)
    if has_service:
        try:
            share_contact(member)
        except TelegramError:
            log.exception("Could not pass %s to the stylist", member)
        tell_buyer(member)
    if has_premium_access(member.user) and channel_configured():
        send_invite(member)
        return
    if has_service:
        return
    if has_premium_access(member.user):
        lang = _language(member, sender)
        with translation.override(lang):
            _reply(sender["id"], _("Your Telegram account is linked. The channel isn't connected yet; "
                                   "we will send the link here as soon as it is."))
        return
    # No subscription yet: the plans, payable right here
    menu.open_screen("linked", message["chat"]["id"], sender)


def handle_chat_id(message):
    """/chatid tells the ID of the chat it was sent in: that's how TELEGRAM_ORDERS_CHAT_ID is found."""
    chat = message["chat"]
    with translation.override(_language(None, message.get("from"))):
        _reply(chat["id"], _("The ID of this chat: %(id)s") % {"id": chat["id"]})


def handle_join_request(request):
    if not _is_our_chat(request["chat"]):
        return
    sender = request["from"]
    member = TelegramMember.objects.select_related("user").filter(telegram_id=sender["id"]).first()
    chat_id = settings.TELEGRAM_CHAT_ID

    if member and has_premium_access(member.user):
        try:
            call("approveChatJoinRequest", chat_id=chat_id, user_id=sender["id"])
        except TelegramError as exc:
            if "USER_ALREADY_PARTICIPANT" not in exc.description:
                raise
        member.in_channel = True
        member.joined_at = timezone.now()
        member.save(update_fields=["in_channel", "joined_at"])
        log.info("Let %s into the channel", member)
        link = (request.get("invite_link") or {}).get("invite_link")
        if link:
            try:  # one link, one entry
                call("revokeChatInviteLink", chat_id=chat_id, invite_link=link)
            except TelegramError:
                log.info("Could not revoke an invite link")
        return

    call("declineChatJoinRequest", chat_id=chat_id, user_id=sender["id"])
    log.info("Declined a join request from Telegram user %s", sender["id"])
    lang = _language(member, sender)
    with translation.override(lang):
        button, url = _site_button(lang, _("Subscribe"), "tariffs")
        _reply(
            request.get("user_chat_id") or sender["id"],
            _("There is no active subscription for this Telegram account, so I couldn't let you in. "
              "Subscribe on the site: %(url)s") % {"url": url},
            button=button,
        )


def handle_chat_member(update):
    """Keeps in_channel right when someone leaves on their own or an admin removes them."""
    if not _is_our_chat(update["chat"]):
        return
    new = update["new_chat_member"]
    in_channel = new["status"] in ("member", "administrator", "creator", "restricted")
    TelegramMember.objects.filter(telegram_id=new["user"]["id"]).exclude(in_channel=in_channel).update(
        in_channel=in_channel
    )
