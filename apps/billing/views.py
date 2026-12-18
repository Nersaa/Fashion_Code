import json
import logging

from django.http import HttpResponse, HttpResponseBadRequest
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from . import monobank
from .services import handle_webhook

log = logging.getLogger(__name__)


@csrf_exempt
@require_POST
def mono_webhook(request):
    """mono posts every change of an invoice or a subscription here, signed in the X-Sign header.
    Handling is idempotent, so a repeated webhook changes nothing."""
    if not monobank.configured():
        log.error("mono webhook received but MONOBANK_TOKEN is not set")
        return HttpResponse(status=500)
    try:
        genuine = monobank.verify(request.body, request.headers.get("X-Sign", ""))
    except monobank.MonoError:
        log.exception("Couldn't get mono's public key to check a webhook")
        return HttpResponse(status=503)  # mono tries again
    if not genuine:
        return HttpResponseBadRequest("invalid signature")
    try:
        data = json.loads(request.body)
    except ValueError:
        return HttpResponseBadRequest("invalid body")
    # If handling fails, we answer 500 and mono tries again
    handle_webhook(data if isinstance(data, dict) else {})
    return HttpResponse(status=200)
