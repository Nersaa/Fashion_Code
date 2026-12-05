import json
import logging
import secrets

from django.conf import settings
from django.http import HttpResponse, HttpResponseForbidden
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from .services import handle_update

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
