"""
Вся работа со Stripe и выдача доступа.

Схема:
  1. Пользователь жмёт «Оплатить» → create_checkout_session() → редирект на страницу Stripe.
  2. Stripe списывает деньги (и каждый месяц для подписки) и шлёт вебхуки.
  3. Вебхук → handle_checkout_session() / sync_subscription() → заказ «оплачен», доступ открыт.
  4. Страница успеха дополнительно сама спрашивает Stripe о сессии, чтобы доступ открылся сразу,
     даже если вебхук ещё в пути. Обработка идемпотентна, двойной вызов ничего не ломает.
"""
import logging
from datetime import UTC, datetime

import stripe
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.mail import mail_admins
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from .models import Order, Product, Subscription

log = logging.getLogger(__name__)
User = get_user_model()


class StripeNotConfigured(Exception):
    pass


def stripe_configured() -> bool:
    return bool(settings.STRIPE_SECRET_KEY)


def get_client() -> stripe.StripeClient:
    if not stripe_configured():
        raise StripeNotConfigured("STRIPE_SECRET_KEY не задан в .env")
    return stripe.StripeClient(settings.STRIPE_SECRET_KEY)


# --- мелкие помощники --------------------------------------------------------

def _id(value) -> str:
    """Поле Stripe бывает строкой-ID или развёрнутым объектом."""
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


# --- создание оплаты ---------------------------------------------------------

def ensure_customer(client: stripe.StripeClient, user) -> str:
    if user.stripe_customer_id:
        return user.stripe_customer_id
    customer = client.v1.customers.create(params={"email": user.email, "metadata": {"user_id": str(user.pk)}})
    user.stripe_customer_id = customer.id
    user.save(update_fields=["stripe_customer_id"])
    return customer.id


def create_checkout_session(request, product: Product) -> str:
    client = get_client()
    user = request.user
    meta = {"user_id": str(user.pk), "product_id": str(product.pk)}
    params = {
        "mode": product.checkout_mode,
        "customer": ensure_customer(client, user),
        "line_items": [{"price": product.stripe_price_id, "quantity": 1}],
        "success_url": request.build_absolute_uri(reverse("billing:success")) + "?session_id={CHECKOUT_SESSION_ID}",
        "cancel_url": request.build_absolute_uri(product.get_absolute_url()),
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
    """Страница Stripe, где подписчица сама меняет карту, отменяет подписку, качает чеки."""
    client = get_client()
    session = client.v1.billing_portal.sessions.create(
        params={
            "customer": request.user.stripe_customer_id,
            "return_url": request.build_absolute_uri(reverse("accounts:account")),
        }
    )
    return session.url


def retrieve_checkout_session(session_id: str) -> dict:
    client = get_client()
    session = client.v1.checkout.sessions.retrieve(session_id, params={"expand": ["subscription"]})
    return session.to_dict()


# --- обработка событий -------------------------------------------------------

@transaction.atomic
def handle_checkout_session(session: dict):
    user = _user_for(session)
    customer = _id(session.get("customer"))
    if user and customer and user.stripe_customer_id != customer:
        user.stripe_customer_id = customer
        user.save(update_fields=["stripe_customer_id"])

    if session.get("mode") == "subscription":
        # Сама подписка приходит событиями customer.subscription.*; если она уже
        # развёрнута (страница успеха), синхронизируем сразу.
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
            log.warning("Оплаченная сессия %s без пользователя или тарифа", session.get("id"))
            return None
        order = Order.objects.create(user=user, product=product, stripe_checkout_session_id=session["id"])

    if order.status == Order.Status.PAID:
        return order

    order.mark_paid(
        payment_intent_id=_id(session.get("payment_intent")),
        amount_total=session.get("amount_total"),
        currency=session.get("currency") or "",
    )
    log.info("Заказ #%s оплачен (%s)", order.pk, order.product)
    if order.product.kind == Product.Kind.SERVICE:
        mail_admins(
            f"Оплачена услуга: {order.product}",
            f"{order.user.email} оплатила «{order.product}» (заказ #{order.pk}). Нужно связаться и назначить время.",
            fail_silently=True,
        )
    return order


def mark_session(session: dict, status: str):
    Order.objects.filter(stripe_checkout_session_id=session["id"], status=Order.Status.PENDING).update(status=status)


def sync_subscription(sub: dict):
    user = _user_for(sub)
    if user is None:
        log.warning("Подписка %s: не нашли пользователя", sub.get("id"))
        return None

    items = (sub.get("items") or {}).get("data") or []
    first = items[0] if items else {}
    # С API 2025-03-31 дата конца периода живёт в items, раньше была на самой подписке.
    period_end = first.get("current_period_end") or sub.get("current_period_end")

    product = _by_pk(Product, (sub.get("metadata") or {}).get("product_id"))
    if product is None and first:
        product = Product.objects.filter(stripe_price_id=_id(first.get("price"))).first()

    obj, _ = Subscription.objects.update_or_create(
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


def handle_charge_refunded(charge: dict):
    if not charge.get("refunded"):
        return  # частичный возврат: доступ не трогаем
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
