import json
import logging
import secrets

import stripe
from django.conf import settings
from django.http import HttpResponse, HttpResponseForbidden, HttpResponseRedirect
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from apps.billing.services import handle_checkout_session, retrieve_checkout_session, stripe_configured
from apps.core.frontend import frontend_url

from .bot import TelegramError, bot_username
from .services import after_bot_payment, handle_update

log = logging.getLogger(__name__)


@csrf_exempt
@require_POST
def telegram_webhook(request):
    """Updates from Telegram on the server. `manage.py telegram_bot --set-webhook` registers this
    address with a secret that Telegram sends back in a header."""
    secret = settings.TELEGRAM_WEBHOOK_SECRET
    if not secret or not secrets.compare_digest(request.headers.get("X-Telegram-Bot-Api-Secret-Token", ""), secret):
        return HttpResponseForbidden()
    try:
        update = json.loads(request.body)
    except ValueError:
        return HttpResponse(status=400)
    handle_update(update)
    # Always 200: otherwise Telegram keeps resending the same update
    return HttpResponse(status=200)


@require_GET
def telegram_paid(request):
    """Where Stripe sends a buyer who paid from the bot. That browser is usually not signed in
    to the site, so the payment is checked with Stripe here (as the site's success page does;
    handling is idempotent), and the buyer goes back to the chat with the bot."""
    session_id = request.GET.get("session_id", "")
    if session_id.startswith("cs_") and stripe_configured():
        try:
            data = retrieve_checkout_session(session_id)
        except stripe.StripeError:
            log.exception("Could not retrieve checkout session %s", session_id)
        else:
            if (data.get("metadata") or {}).get("source") == "telegram":
                handle_checkout_session(data)
                if data.get("payment_status") in ("paid", "no_payment_required"):
                    try:
                        after_bot_payment(data)
                    except TelegramError:
                        log.exception("Could not message the buyer of session %s", session_id)
    try:
        return HttpResponseRedirect(f"https://t.me/{bot_username()}")
    except TelegramError:
        return HttpResponseRedirect(frontend_url("accounts"))
