"""
Payments through plata by mono (monobank acquiring), plus granting access.

Flow:
  1. The member clicks "Pay" -> create_checkout() makes an Order (one-time) or a Subscription with
     our own order_id, asks mono for an invoice or a monthly subscription and returns mono's
     payment page.
  2. mono charges the card (every month for the subscription) and posts each change to our webhook
     (views.mono_webhook) -> handle_webhook(): an order paid / "paid until" moved on.
  3. The "thank you" page (and the bot's return page) also asks mono itself (sync_status), so access
     opens at once even when the webhook can't reach us (locally) or is late.
     Handling is idempotent: every result is stored once in Payment, a repeat is ignored.
"""
import calendar
import logging
import secrets
from datetime import UTC, timedelta
from urllib.parse import urlsplit

from django.conf import settings
from django.core.mail import mail_admins
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.utils.translation import get_language

from apps.core.frontend import frontend_url

from . import monobank, receipts
from .models import Order, Payment, Product, Subscription
from .monobank import MonoError, MonoNotConfigured  # noqa: F401  (re-exported for callers)
from .signals import order_paid

log = logging.getLogger(__name__)

payments_configured = monobank.configured


# --- small helpers -----------------------------------------------------------

def add_month(moment):
    """The same day and time a month later (31 January -> 28/29 February)."""
    year, month = (moment.year + 1, 1) if moment.month == 12 else (moment.year, moment.month + 1)
    day = min(moment.day, calendar.monthrange(year, month)[1])
    return moment.replace(year=year, month=month, day=day)


def _new_order_id(prefix: str) -> str:
    return f"{prefix}-{timezone.now():%Y%m%d}-{secrets.token_hex(6)}"


def _moment(value):
    moment = parse_datetime(value) if isinstance(value, str) else None
    if moment and timezone.is_naive(moment):
        moment = moment.replace(tzinfo=UTC)
    return moment


def webhook_url():
    """Where mono posts payment changes. None for a local address: mono can't reach it, and the
    return pages ask mono themselves instead."""
    url = settings.MONOBANK_WEBHOOK_URL or f"{settings.SITE_URL}/billing/mono/"
    host = urlsplit(url).hostname or ""
    if host in ("localhost", "127.0.0.1", "::1") or host.endswith(".localhost"):
        return None
    return url


# --- starting a payment ------------------------------------------------------

def create_checkout(
    user, product: Product, *, consent="", contact_method="", contact="", result_url=None, source="site"
) -> str:
    """A link to mono's payment page for this member and plan. After paying, mono sends the buyer
    to result_url (default: the site's "thank you" page); "{order_id}" in it is filled in.
    The Telegram bot passes its own address (source="telegram"). `consent` is the text the buyer
    agreed to; it is kept with the order as proof. Services keep how the buyer wants the stylist to
    write to them (contact_method + contact)."""
    if not monobank.configured():
        raise MonoNotConfigured("MONOBANK_TOKEN is not set")
    is_subscription = product.kind == Product.Kind.SUBSCRIPTION
    order_id = _new_order_id("sub" if is_subscription else "ord")
    back = (result_url or frontend_url("billing", "success") + "?order={order_id}").replace("{order_id}", order_id)
    if is_subscription:
        answer = monobank.create_subscription(
            amount=product.price, currency=product.currency, redirect_url=back, webhook_url=webhook_url(),
        )
        Subscription.objects.create(
            user=user, product=product, order_id=order_id, subscription_id=answer["subscriptionId"],
            consent=consent, consented_at=timezone.now() if consent else None,
            language=(get_language() or settings.LANGUAGE_CODE).split("-")[0],
        )
    else:
        answer = monobank.create_invoice(
            amount=product.price, currency=product.currency, reference=order_id,
            destination=f"{settings.SITE_NAME}: {product.name}"[:280], redirect_url=back, webhook_url=webhook_url(),
        )
        Order.objects.create(
            user=user, product=product, order_id=order_id, payment_id=answer["invoiceId"],
            amount=product.price, currency=product.currency, contact_method=contact_method, contact=contact,
            consent=consent, consented_at=timezone.now() if consent else None,
            language=(get_language() or settings.LANGUAGE_CODE).split("-")[0],
        )
    log.info("Payment page for %s (%s, from the %s)", order_id, product, source)
    return answer["pageUrl"]


# --- handling results --------------------------------------------------------

def handle_webhook(data: dict):
    """A signed webhook from mono: an invoice changed, or a subscription was charged or changed."""
    subscription_id = data.get("subscriptionId") or ""
    if subscription_id:
        sub = Subscription.objects.filter(subscription_id=subscription_id).first()
        if sub is None:
            log.warning("mono webhook for an unknown subscription %s", subscription_id)
            return None
        # The subscription webhooks' body isn't documented in full: ask mono where it stands
        return sync_subscription(sub)
    if data.get("invoiceId"):
        return handle_invoice(data)
    log.warning("mono webhook without invoiceId or subscriptionId: %s", sorted(data))
    return None


def handle_invoice(data: dict):
    """Acts on an invoice's state (a webhook or a status answer). Returns the Order it changed, or
    None (unknown invoice, not final yet, seen before)."""
    invoice_id, status = data.get("invoiceId") or "", data.get("status") or ""
    if not invoice_id or status not in monobank.FINAL:
        return None
    try:
        with transaction.atomic():
            orders = Order.objects.select_for_update().select_related("product", "user")
            order = orders.filter(payment_id=invoice_id).first() or (
                orders.filter(order_id=data["reference"]).first() if data.get("reference") else None
            )
            Payment.objects.create(
                order_id=order.order_id if order else (data.get("reference") or ""),
                payment_id=invoice_id,
                action="invoice",
                status=status,
                amount=monobank.from_cents(data.get("finalAmount", data.get("amount"))),
                currency=monobank.currency_code(data.get("ccy")),
                data=data,
            )
            if order is None:
                log.warning("mono result for an unknown invoice %s", invoice_id)
                return None
            return _order_result(order, status, data)
    except IntegrityError:
        return None  # this result was already handled (mono repeats webhooks)


def _order_result(order: Order, status: str, data: dict):
    if status in monobank.PAID:
        if order.status == Order.Status.PAID:
            return order
        order.mark_paid(
            payment_id=data.get("invoiceId") or "",
            amount=monobank.from_cents(data.get("amount")),
            currency=monobank.currency_code(data.get("ccy")),
        )
        log.info("Order #%s paid (%s)", order.pk, order.product)
        if order.product.is_service:
            mail_admins(
                f"Service paid: {order.product}",
                f"{order.user.email} paid for “{order.product}” (order #{order.pk}). Get in touch to book a time."
                + (f"\nContact: {order.contact_display} {order.contact_url}".rstrip() if order.contact else ""),
                fail_silently=True,
            )
        order_paid.send(sender=Order, order=order)
        if order.product.kind == Product.Kind.PASS and order.access_until:
            transaction.on_commit(lambda: replace_subscription(order))
        transaction.on_commit(lambda: receipts.send_receipt(order))
    elif status in ("failure", "expired"):
        if order.status == Order.Status.PENDING:
            order.status = Order.Status.FAILED if status == "failure" else Order.Status.CANCELED
            order.save(update_fields=["status"])
    elif status == "reversed":
        now = timezone.now()
        order.status = Order.Status.REFUNDED
        if order.access_until and order.access_until > now:
            order.access_until = now
        order.save(update_fields=["status", "access_until"])
    return order


def sync_subscription(sub: Subscription):
    """Asks mono about a subscription and its charges and brings ours in line. Returns it, or None
    if mono couldn't be asked."""
    if not sub.subscription_id:
        return None
    try:
        info = monobank.subscription_status(sub.subscription_id)
        charges = monobank.subscription_payments(sub.subscription_id, since=sub.created_at - timedelta(days=1))
    except MonoError as exc:
        log.info("mono status for %s: %s", sub.order_id, exc)
        return None
    return apply_subscription(sub, info, charges)


def apply_subscription(sub: Subscription, info: dict, charges: list):
    """"Paid until" is mono's next charge date (mono's "1m" is 30 days), or a month after the latest
    successful charge when mono doesn't give one. A subscription stopped in mono doesn't renew."""
    with transaction.atomic():
        sub = Subscription.objects.select_for_update().get(pk=sub.pk)
        paid = []
        for charge in charges:
            charged_at, status = _moment(charge.get("chargedAt")), charge.get("status") or ""
            if not charged_at or not status:
                continue
            _, created = Payment.objects.get_or_create(
                order_id=sub.order_id, payment_id=charge["chargedAt"], status=status,
                defaults={
                    "action": "charge", "amount": monobank.from_cents(charge.get("amount")),
                    "currency": monobank.currency_code(charge.get("ccy")), "data": charge,
                },
            )
            if created and status not in monobank.PAID:
                log.warning("Monthly charge for %s failed (%s)", sub.order_id, status)
            if status in monobank.PAID:
                paid.append(charged_at)
        next_charge = _moment(info.get("nextChargeDate"))
        if paid:
            end = next_charge if next_charge and next_charge > max(paid) else add_month(max(paid))
        else:
            # Paid, but the charge list came back empty
            end = next_charge if (info.get("summary") or {}).get("totalPaid") else None
        if end is not None and sub.status in (Subscription.Status.PENDING, Subscription.Status.FAILED):
            sub.status = Subscription.Status.ACTIVE
            log.info("Subscription %s started", sub.order_id)
            transaction.on_commit(lambda: receipts.send_receipt(sub))
        if end is not None and sub.status == Subscription.Status.ACTIVE and (
            sub.current_period_end is None or end > sub.current_period_end
        ):
            sub.current_period_end = end
            log.info("Subscription %s paid until %s", sub.order_id, end)
        if (info.get("status") or "").lower() in ("cancelled", "canceled", "inactive"):
            if sub.status == Subscription.Status.ACTIVE:
                sub.cancel_at_period_end = True
            elif sub.status == Subscription.Status.PENDING:
                sub.status = Subscription.Status.CANCELED
        sub.save()
    return sub


def sync_status(order_id: str):
    """Asks mono how this order or subscription stands and acts on the answer. Returns the record,
    or None."""
    if not monobank.configured() or not order_id:
        return None
    order = Order.objects.filter(order_id=order_id).first()
    if order is not None:
        if not order.payment_id:
            return None
        try:
            handle_invoice(monobank.invoice_status(order.payment_id))
        except MonoError as exc:
            log.info("mono status for %s: %s", order_id, exc)
            return None
        order.refresh_from_db()
        return order
    sub = Subscription.objects.filter(order_id=order_id).first()
    return sync_subscription(sub) if sub is not None else None


def refresh_subscriptions(user):
    """Asks mono about the member's subscriptions whose paid month has run out. Covers a monthly
    charge whose webhook never arrived, so a paying member isn't removed."""
    now = timezone.now()
    for sub in Subscription.objects.filter(
        user=user, status=Subscription.Status.ACTIVE, cancel_at_period_end=False, current_period_end__lt=now
    ):
        sync_subscription(sub)


def cancel_subscription(sub: Subscription, *, now: bool) -> Subscription:
    """Stops the monthly charges in mono (from the admin or the member's account).
    now=True also ends access at once: saving fires the signal that removes the member from the
    channel. now=False keeps access until "paid until". A stopped mono subscription can't be
    restarted: to come back the member subscribes again."""
    if sub.subscription_id and not sub.cancel_at_period_end and sub.status == Subscription.Status.ACTIVE:
        try:
            monobank.cancel_subscription(sub.subscription_id)
        except MonoError as exc:
            # Unknown in mono (e.g. made with another token): nothing left to stop there
            if exc.status != 404:
                raise
            log.info("mono cancel for %s: %s", sub.order_id, exc)
    sub.cancel_at_period_end = True
    if now:
        sub.status = Subscription.Status.CANCELED
        sub.current_period_end = timezone.now()
    sub.save()
    return sub


def replace_subscription(order: Order):
    """A paid pass takes the subscription's place: the days left on it are already part of the pass
    (Order.mark_paid), so mono must stop the monthly charges. The payment has gone through by now, so
    a refusal from mono doesn't undo it: the owner is asked to cancel by hand."""
    for sub in Subscription.objects.active().filter(user=order.user, cancel_at_period_end=False):
        try:
            cancel_subscription(sub, now=False)
            log.info("Subscription %s replaced by order #%s", sub.order_id, order.pk)
        except (MonoError, MonoNotConfigured):
            log.exception("Couldn't stop subscription %s after order #%s", sub.order_id, order.pk)
            mail_admins(
                f"Cancel a subscription by hand: {order.user.email}",
                f"{order.user.email} paid for “{order.product}” (order #{order.pk}), but mono didn't stop the "
                f"monthly charges of subscription {sub.order_id}. Cancel it in the admin: Billing > Subscriptions.",
                fail_silently=True,
            )


def expire_abandoned(older_than=timedelta(days=2)) -> int:
    """Orders and subscriptions whose payment page was opened but never paid (mono's page itself
    expires after a day)."""
    cutoff = timezone.now() - older_than
    count = Order.objects.filter(status=Order.Status.PENDING, created_at__lt=cutoff).update(
        status=Order.Status.CANCELED
    )
    count += Subscription.objects.filter(status=Subscription.Status.PENDING, created_at__lt=cutoff).update(
        status=Subscription.Status.CANCELED
    )
    return count
