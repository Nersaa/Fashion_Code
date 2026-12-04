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
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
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

CONSENT_DIGITAL = gettext_lazy(
    "I want access right after payment and understand that once digital content is opened, "
    "the 14-day right of withdrawal no longer applies."
)
CONSENT_SERVICE = gettext_lazy("I accept the terms of service for this service.")


class CheckoutForm(forms.Form):
    consent = forms.BooleanField(
        required=True, error_messages={"required": gettext_lazy("Tick the box to continue to payment.")}
    )

    def __init__(self, *args, product, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["consent"].label = CONSENT_DIGITAL if product.is_digital else CONSENT_SERVICE


def _see_other(url):
    response = HttpResponseRedirect(url)
    response.status_code = 303
    return response


def checkout(request, slug):
    product = get_object_or_404(Product, slug=slug, is_active=True)
    form = CheckoutForm(request.POST or None, product=product)
    context = {"product": product, "form": form, "stripe_ready": stripe_configured()}

    if request.method == "POST":
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        if not form.is_valid():
            return render(request, "billing/checkout.html", context, status=400)
        if product.kind == Product.Kind.SUBSCRIPTION and any(
            s.is_active for s in Subscription.objects.filter(user=request.user)
        ):
            messages.info(request, _("Your subscription is already active. You can manage it in your account."))
            return redirect("accounts:account")
        if not product.is_purchasable:
            messages.error(request, _("Payments for this plan aren't available yet."))
            return redirect(product.get_absolute_url())
        try:
            return _see_other(create_checkout_session(request, product))
        except StripeNotConfigured:
            messages.error(request, _("Payments aren't available yet. Please try again later."))
        except stripe.StripeError:
            log.exception("Stripe checkout error")
            messages.error(request, _("The payment provider didn't accept the request. Please try again later."))
        return redirect(product.get_absolute_url())

    return render(request, "billing/checkout.html", context)


@login_required
def success(request):
    session_id = request.GET.get("session_id", "")
    paid = False
    if session_id and stripe_configured():
        try:
            data = retrieve_checkout_session(session_id)
        except stripe.StripeError:
            log.exception("Could not retrieve checkout session %s", session_id)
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
        messages.info(request, _("There are no payments yet, so there is nothing to manage."))
        return redirect("accounts:account")
    try:
        return _see_other(create_portal_session(request))
    except (StripeNotConfigured, stripe.StripeError):
        log.exception("Stripe portal error")
        messages.error(request, _("Couldn't open payment management. Please try again later."))
        return redirect("accounts:account")


@csrf_exempt
@require_POST
def stripe_webhook(request):
    secret = settings.STRIPE_WEBHOOK_SECRET
    if not secret:
        log.error("Webhook received but STRIPE_WEBHOOK_SECRET is not set")
        return HttpResponse(status=500)
    try:
        stripe.Webhook.construct_event(request.body, request.headers.get("Stripe-Signature", ""), secret)
    except (ValueError, stripe.SignatureVerificationError):
        return HttpResponseBadRequest("invalid signature")

    event = json.loads(request.body)
    handler = EVENT_HANDLERS.get(event.get("type"))
    # If the handler fails, the transaction rolls back together with the StripeEvent row,
    # we answer 500 and Stripe retries the event later.
    with transaction.atomic():
        try:
            with transaction.atomic():
                _event, created = StripeEvent.objects.get_or_create(
                    event_id=event["id"], defaults={"type": event["type"]}
                )
        except IntegrityError:
            return HttpResponse(status=200)  # the same event is being processed in parallel
        if created and handler:
            handler(event["data"]["object"])
    return HttpResponse(status=200)
