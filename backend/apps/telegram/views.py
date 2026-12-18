import json
import logging
import secrets

from django.conf import settings
from django.http import HttpResponse, HttpResponseForbidden, HttpResponseRedirect
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from apps.billing.models import Order, Subscription
from apps.billing.services import sync_status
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
    """Where mono sends a buyer who paid from the bot (?order=…). That browser is usually not
    signed in to the site, so the payment is checked with mono here (as the site's success page
    does; handling is idempotent), and the buyer goes back to the chat with the bot."""
    order_id = request.GET.get("order", "")
    record = (Order.objects.filter(order_id=order_id).first() or Subscription.objects.filter(order_id=order_id).first()
              if order_id else None)
    if record is not None:
        sync_status(order_id)
        record.refresh_from_db()
        if record.status in (Order.Status.PAID, Subscription.Status.ACTIVE):
            try:
                after_bot_payment(record)
            except TelegramError:
                log.exception("Could not message the buyer of %s", order_id)
    try:
        return HttpResponseRedirect(f"https://t.me/{bot_username()}")
    except TelegramError:
        return HttpResponseRedirect(frontend_url("accounts"))
