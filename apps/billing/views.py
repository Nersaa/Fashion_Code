import json
import logging

import stripe
from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import redirect_to_login
from django.db import IntegrityError, transaction
from django.http import HttpResponse, HttpResponseBadRequest, HttpResponseRedirect
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from .access import access_until, has_premium_access
from .models import Order, Product, StripeEvent, Subscription
from .services import (
    EVENT_HANDLERS,
    StripeNotConfigured,
    create_checkout_session,
    create_portal_session,
    handle_checkout_session,
    retrieve_checkout_session,
    stripe_configured,
)

log = logging.getLogger(__name__)

CONSENT_DIGITAL = (
    "Хочу получить доступ сразу после оплаты и понимаю, что после открытия цифрового контента "
    "право на отказ от покупки в течение 14 дней не действует."
)
CONSENT_SERVICE = "Принимаю условия оферты на оказание услуги."


class CheckoutForm(forms.Form):
    consent = forms.BooleanField(
        required=True, error_messages={"required": "Отметьте согласие, чтобы перейти к оплате."}
    )

    def __init__(self, *args, product, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["consent"].label = CONSENT_DIGITAL if product.grants_access else CONSENT_SERVICE


def _see_other(url):
    response = HttpResponseRedirect(url)
    response.status_code = 303
    return response


def checkout(request, slug):
    product = get_object_or_404(Product, slug=slug, is_active=True)
    form = CheckoutForm(request.POST or None, product=product)

    if request.method == "POST":
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        if not form.is_valid():
            context = {"product": product, "form": form, "stripe_ready": stripe_configured()}
            return render(request, "billing/checkout.html", context, status=400)
        if product.kind == Product.Kind.SUBSCRIPTION and any(
            s.is_active for s in Subscription.objects.filter(user=request.user)
        ):
            messages.info(request, "Подписка уже активна. Управлять ей можно в кабинете.")
            return redirect("accounts:account")
        if not product.is_purchasable:
            messages.error(request, "Оплата этого тарифа ещё не подключена.")
            return redirect(product.get_absolute_url())
        try:
            return _see_other(create_checkout_session(request, product))
        except StripeNotConfigured:
            messages.error(request, "Платежи пока не настроены: добавьте ключи Stripe в .env.")
        except stripe.StripeError as exc:
            log.exception("Stripe checkout error")
            messages.error(request, f"Stripe не принял запрос: {exc.user_message or 'попробуйте ещё раз позже'}.")
        return redirect(product.get_absolute_url())

    return render(
        request,
        "billing/checkout.html",
        {"product": product, "form": form, "stripe_ready": stripe_configured()},
    )


@login_required
def success(request):
    session_id = request.GET.get("session_id", "")
    paid = False
    if session_id and stripe_configured():
        try:
            data = retrieve_checkout_session(session_id)
        except stripe.StripeError:
            log.exception("Не удалось получить checkout session %s", session_id)
        else:
            if (data.get("metadata") or {}).get("user_id") == str(request.user.pk):
                handle_checkout_session(data)
                paid = data.get("payment_status") in ("paid", "no_payment_required")
    order = Order.objects.filter(user=request.user, stripe_checkout_session_id=session_id).select_related("product").first()
    return render(
        request,
        "billing/success.html",
        {
            "paid": paid or (order and order.status == Order.Status.PAID),
            "order": order,
            "has_access": has_premium_access(request.user),
            "access_until": access_until(request.user),
            "booking_url": settings.BOOKING_URL,
        },
    )


@login_required
@require_POST
def portal(request):
    if not request.user.stripe_customer_id:
        messages.info(request, "Платежей пока не было, управлять нечем.")
        return redirect("accounts:account")
    try:
        return _see_other(create_portal_session(request))
    except (StripeNotConfigured, stripe.StripeError):
        log.exception("Stripe portal error")
        messages.error(request, "Не получилось открыть управление оплатой. Попробуйте позже.")
        return redirect("accounts:account")


@csrf_exempt
@require_POST
def stripe_webhook(request):
    secret = settings.STRIPE_WEBHOOK_SECRET
    if not secret:
        log.error("Вебхук пришёл, но STRIPE_WEBHOOK_SECRET не задан")
        return HttpResponse(status=500)
    try:
        stripe.Webhook.construct_event(request.body, request.headers.get("Stripe-Signature", ""), secret)
    except (ValueError, stripe.SignatureVerificationError):
        return HttpResponseBadRequest("invalid signature")

    event = json.loads(request.body)
    handler = EVENT_HANDLERS.get(event.get("type"))
    # Если обработчик упадёт, транзакция откатится вместе с записью StripeEvent,
    # вернётся 500, и Stripe повторит событие позже.
    with transaction.atomic():
        try:
            with transaction.atomic():
                _, created = StripeEvent.objects.get_or_create(event_id=event["id"], defaults={"type": event["type"]})
        except IntegrityError:
            return HttpResponse(status=200)  # то же событие уже обрабатывается параллельно
        if created and handler:
            handler(event["data"]["object"])
    return HttpResponse(status=200)
