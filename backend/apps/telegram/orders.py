"""
The stylist hears about paid services in Telegram.

  1. A service is paid -> notify_paid(): the bot posts the order to TELEGRAM_ORDERS_CHAT_ID
     (the stylist's own chat with the bot, or a private group with the bot in it) with the contact
     the buyer gave before paying. If the buyer's Telegram is already linked to their site account,
     the post carries it too.
  2. Otherwise the payment page offers "Contact the stylist in Telegram". It is the same
     /start link as for the channel; once the bot knows the buyer's Telegram, share_contact()
     posts it to the stylist.

The @username comes from Telegram itself, so it can't have typos and can't be someone else's.
"""
import html
import logging

from django.conf import settings
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.translation import gettext as _

from apps.billing.models import Order, Product

from .bot import bot_configured, send_message
from .models import TelegramMember

log = logging.getLogger(__name__)


def orders_configured() -> bool:
    return bool(bot_configured() and settings.TELEGRAM_ORDERS_CHAT_ID)


def paid_services(user):
    return Order.objects.filter(
        user=user, status=Order.Status.PAID, product__kind__in=Product.SERVICE_KINDS
    ).select_related("product")


def has_paid_service(user) -> bool:
    return paid_services(user).exists()


def _handle(member, asked_to_write=True) -> str:
    """How the stylist finds the buyer in Telegram, as HTML. `asked_to_write`: without a username
    the bot asked them to write first (services.tell_buyer)."""
    if member.username:
        return f"@{html.escape(member.username)}"
    # No username: a mention still opens the profile from this chat
    return f'<a href="tg://user?id={member.telegram_id}">{html.escape(_("profile"))}</a> ' + html.escape(
        _("(no username, they were asked to write first)") if settings.TELEGRAM_STYLIST_USERNAME and asked_to_write
        else _("(no username)")
    )


def _contact_line(order) -> str:
    """"Contact: WhatsApp +380…" with a link that opens the chat when there is one."""
    shown = html.escape(order.contact_display)
    if order.contact_url:
        shown = f'<a href="{html.escape(order.contact_url)}">{shown}</a>'
    return html.escape(_("Contact:")) + " " + shown


def _admin_url(order) -> str:
    return settings.SITE_URL.rstrip("/") + reverse("admin:billing_order_change", args=[order.pk])


def _post(text):
    send_message(settings.TELEGRAM_ORDERS_CHAT_ID, text, parse_mode="HTML")


def notify_paid(order):
    """Tells the stylist about a paid service. Raises TelegramError if Telegram fails."""
    if not orders_configured():
        return
    member = TelegramMember.objects.filter(user=order.user, telegram_id__isnull=False).first()
    with translation.override(settings.TELEGRAM_ORDERS_LANGUAGE):
        amount = f"{order.amount:.2f} {order.currency}" if order.amount is not None else ""
        lines = [
            "<b>" + html.escape(_("New order #%(number)s") % {"number": order.pk}) + "</b>",
            html.escape(_("Service: %(name)s") % {"name": order.product.name}),
            html.escape(_("Paid: %(amount)s") % {"amount": amount}),
            *([_contact_line(order)] if order.contact else []),
            html.escape(_("Email: %(email)s") % {"email": order.user.email}),
            html.escape(_("Telegram:")) + " " + (
                _handle(member, asked_to_write=not order.contact) if member else html.escape(
                    _("not linked yet. I'll send it here as soon as the client presses the button on the site.")
                )
            ),
            html.escape(_admin_url(order)),
        ]
        _post("\n".join(lines))
    if member:
        Order.objects.filter(pk=order.pk).update(contact_sent_at=timezone.now())


def share_contact(member) -> bool:
    """After the bot learned the buyer's Telegram: tells the stylist about orders that were
    reported without it. Returns True if the member has paid services at all."""
    orders = list(paid_services(member.user))
    if not orders:
        return False
    waiting = [order for order in orders if order.contact_sent_at is None]
    if waiting and orders_configured():
        with translation.override(settings.TELEGRAM_ORDERS_LANGUAGE):
            names = ", ".join(f"#{order.pk} “{order.product.name}”" for order in waiting)
            text = html.escape(
                _("The client %(email)s linked Telegram (orders %(orders)s):")
                % {"email": member.user.email, "orders": names}
            ) + " " + _handle(member)
            _post(text)
        Order.objects.filter(pk__in=[order.pk for order in waiting]).update(contact_sent_at=timezone.now())
    return True
