import json
import logging

import stripe
from django.conf import settings
from django.db import IntegrityError, transaction
from django.http import HttpResponse, HttpResponseBadRequest
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from .models import StripeEvent
from .services import EVENT_HANDLERS

log = logging.getLogger(__name__)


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
