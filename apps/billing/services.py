"""
Everything that talks to Stripe, plus granting access.

Flow:
  1. The member clicks "Pay" -> create_checkout_session() -> redirect to the Stripe page.
  2. Stripe charges the card (every month for subscriptions) and sends webhooks.
  3. Webhook -> handle_checkout_session() / sync_subscription() -> order paid, access open.
  4. The success page also asks Stripe about the session itself, so access opens at once
     even if the webhook is still on its way. Handling is idempotent: running twice is harmless.
"""
import logging
from datetime import UTC, datetime

import stripe
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.mail import mail_admins
from django.db import transaction
from django.utils import timezone

from apps.core.frontend import frontend_url

from .models import Order, Product, Subscription
from .signals import order_paid

log = logging.getLogger(__name__)
User = get_user_model()


class StripeNotConfigured(Exception):
    pass


def stripe_configured() -> bool:
    return bool(settings.STRIPE_SECRET_KEY)


def get_client() -> stripe.StripeClient:
    if not stripe_configured():
        raise StripeNotConfigured("STRIPE_SECRET_KEY is not set in .env")
    return stripe.StripeClient(settings.STRIPE_SECRET_KEY)


# --- small helpers -----------------------------------------------------------

def _id(value) -> str:
    """A Stripe field can be an ID string or an expanded object."""
    if isinstance(value, dict):
        return value.get("id", "")
    return value or ""


def _ts(value):
    return datetime.fromtimestamp(value, tz=UTC) if value else None


def _by_pk(model, value):
    try:
        return model.objects.filter(pk=int(value)).first()
    except (TypeError, ValueError):
        return None


def _user_for(obj: dict):
    meta = obj.get("metadata") or {}
    user = _by_pk(User, meta.get("user_id") or obj.get("client_reference_id"))
    if user:
        return user
    customer = _id(obj.get("customer"))
    if customer:
        return User.objects.filter(stripe_customer_id=customer).first()
    return None


# --- starting a payment ------------------------------------------------------

def ensure_customer(client: stripe.StripeClient, user) -> str:
    if user.stripe_customer_id:
        return user.stripe_customer_id
    customer = client.v1.customers.create(params={"email": user.email, "metadata": {"user_id": str(user.pk)}})
    user.stripe_customer_id = customer.id
    user.save(update_fields=["stripe_customer_id"])
    return customer.id


def create_checkout_session(user, product: Product, *, success_url=None, cancel_url=None, source="site") -> str:
    """A Stripe Checkout page for this member and plan. The site sends the buyer back to its
    success page; the Telegram bot passes its own addresses (source="telegram")."""
    client = get_client()
    meta = {"user_id": str(user.pk), "product_id": str(product.pk), "source": source}
    params = {
        "mode": product.checkout_mode,
        "customer": ensure_customer(client, user),
        "line_items": [{"price": product.stripe_price_id, "quantity": 1}],
        "success_url": success_url or frontend_url("billing", "success") + "?session_id={CHECKOUT_SESSION_ID}",
        "cancel_url": cancel_url or frontend_url("billing", "checkout", product.slug),
        "client_reference_id": str(user.pk),
        "metadata": meta,
        "allow_promotion_codes": True,
        "locale": "auto",
    }
    if product.checkout_mode == "subscription":
        params["subscription_data"] = {"metadata": meta}
    else:
        params["payment_intent_data"] = {"metadata": meta}

    session = client.v1.checkout.sessions.create(params=params)
    if product.checkout_mode == "payment":
        Order.objects.create(
            user=user,
            product=product,
            stripe_checkout_session_id=session.id,
            amount=product.price,
            currency=product.currency,
        )
    return session.url


def create_portal_session(request) -> str:
    """Stripe page where members change their card, cancel the subscription and download receipts."""
    client = get_client()
    session = client.v1.billing_portal.sessions.create(
        params={
            "customer": request.user.stripe_customer_id,
            "return_url": frontend_url("accounts"),
        }
    )
    return session.url


def retrieve_checkout_session(session_id: str) -> dict:
    client = get_client()
    session = client.v1.checkout.sessions.retrieve(session_id, params={"expand": ["subscription"]})
    return session.to_dict()


# --- handling events ---------------------------------------------------------

@transaction.atomic
def handle_checkout_session(session: dict):
    user = _user_for(session)
    customer = _id(session.get("customer"))
    if user and customer and user.stripe_customer_id != customer:
        user.stripe_customer_id = customer
        user.save(update_fields=["stripe_customer_id"])

    if session.get("mode") == "subscription":
        # The subscription itself arrives with customer.subscription.* events; if it is
        # already expanded (success page), sync it right away.
        sub = session.get("subscription")
        if isinstance(sub, dict):
            sync_subscription(sub)
        return None

    if session.get("payment_status") == "paid":
        return fulfill_order(session, user)
    return None


def fulfill_order(session: dict, user):
    order = (
        Order.objects.select_for_update()
        .select_related("product", "user")
        .filter(stripe_checkout_session_id=session["id"])
        .first()
    )
    if order is None:
        product = _by_pk(Product, (session.get("metadata") or {}).get("product_id"))
        if not (user and product):
            log.warning("Paid session %s has no user or plan", session.get("id"))
            return None
        order = Order.objects.create(user=user, product=product, stripe_checkout_session_id=session["id"])

    if order.status == Order.Status.PAID:
        return order

    order.mark_paid(
        payment_intent_id=_id(session.get("payment_intent")),
        amount_total=session.get("amount_total"),
        currency=session.get("currency") or "",
    )
    log.info("Order #%s paid (%s)", order.pk, order.product)
    if order.product.is_service:
        mail_admins(
            f"Service paid: {order.product}",
            f"{order.user.email} paid for “{order.product}” (order #{order.pk}). Get in touch to book a time.",
            fail_silently=True,
        )
    order_paid.send(sender=Order, order=order)
    return order


def mark_session(session: dict, status: str):
    Order.objects.filter(stripe_checkout_session_id=session["id"], status=Order.Status.PENDING).update(status=status)


def sync_subscription(sub: dict):
    user = _user_for(sub)
    if user is None:
        log.warning("Subscription %s: user not found", sub.get("id"))
        return None

    items = (sub.get("items") or {}).get("data") or []
    first = items[0] if items else {}
    # Since API 2025-03-31 the period end lives on the items; before that it was on the subscription.
    period_end = first.get("current_period_end") or sub.get("current_period_end")

    product = _by_pk(Product, (sub.get("metadata") or {}).get("product_id"))
    if product is None and first:
        product = Product.objects.filter(stripe_price_id=_id(first.get("price"))).first()

    obj, _created = Subscription.objects.update_or_create(
        stripe_subscription_id=sub["id"],
        defaults={
            "user": user,
            "product": product,
            "stripe_customer_id": _id(sub.get("customer")),
            "status": sub.get("status", ""),
            "current_period_end": _ts(period_end),
            "cancel_at_period_end": bool(sub.get("cancel_at_period_end")),
        },
    )
    return obj


def refresh_subscriptions(user):
    """Asks Stripe for the member's subscriptions again. Covers webhooks that never arrived
    (no `stripe listen` locally, or a server outage): a renewal still counts."""
    if not (stripe_configured() and user.stripe_customer_id):
        return
    client = get_client()
    found = client.v1.subscriptions.list(params={"customer": user.stripe_customer_id, "status": "all", "limit": 20})
    for sub in found.data:
        sync_subscription(sub.to_dict())


def cancel_subscription(sub: Subscription, *, now: bool) -> Subscription:
    """Cancels a member's subscription in Stripe (from the admin) and mirrors the result here.
    now=True ends it at once: saving it fires the signal that removes the member from the
    channel. now=False stops renewal; access lasts until the paid period ends."""
    client = get_client()
    try:
        if now:
            data = client.v1.subscriptions.cancel(sub.stripe_subscription_id)
        else:
            data = client.v1.subscriptions.update(sub.stripe_subscription_id, params={"cancel_at_period_end": True})
    except stripe.InvalidRequestError as exc:
        if getattr(exc, "code", "") != "resource_missing":
            raise
        # Already gone in Stripe (e.g. deleted in the Dashboard): mirror that here
        sub.status = "canceled"
        sub.save(update_fields=["status", "updated_at"])
        return sub
    return sync_subscription(data.to_dict()) or sub


def resume_subscription(sub: Subscription) -> Subscription:
    """Undoes a cancellation at period end: the subscription renews again."""
    client = get_client()
    data = client.v1.subscriptions.update(sub.stripe_subscription_id, params={"cancel_at_period_end": False})
    return sync_subscription(data.to_dict()) or sub


def handle_charge_refunded(charge: dict):
    if not charge.get("refunded"):
        return  # partial refund: access stays
    now = timezone.now()
    for order in Order.objects.filter(
        stripe_payment_intent_id=_id(charge.get("payment_intent")), status=Order.Status.PAID
    ):
        order.status = Order.Status.REFUNDED
        if order.access_until and order.access_until > now:
            order.access_until = now
        order.save(update_fields=["status", "access_until"])


EVENT_HANDLERS = {
    "checkout.session.completed": handle_checkout_session,
    "checkout.session.async_payment_succeeded": handle_checkout_session,
    "checkout.session.async_payment_failed": lambda s: mark_session(s, Order.Status.FAILED),
    "checkout.session.expired": lambda s: mark_session(s, Order.Status.CANCELED),
    "customer.subscription.created": sync_subscription,
    "customer.subscription.updated": sync_subscription,
    "customer.subscription.deleted": sync_subscription,
    "charge.refunded": handle_charge_refunded,
}
