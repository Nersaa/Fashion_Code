"""
The plata by mono (monobank acquiring) API, nothing else: invoices, subscriptions, webhook signatures.

How it works (https://monobank.ua/api-docs/acquiring):
- Every request carries the merchant token in the `X-Token` header. The token comes from the
  business cabinet (web.monobank.ua); a test token from api.monobank.ua takes any card number
  that passes the Luhn check and moves no money.
- One-time payment: POST /api/merchant/invoice/create -> {invoiceId, pageUrl}; the buyer pays on
  pageUrl, mono posts every status change to webHookUrl and sends the buyer to redirectUrl.
- Monthly subscription: POST /api/merchant/subscription/create (interval "1m") -> {subscriptionId,
  pageUrl}; mono charges the card every month and posts to webHookUrls.chargeUrl / statusUrl.
  /subscription/status and /subscription/payments tell where it stands; /subscription/edit with
  action "cancel" stops it.
- Webhooks are signed: header `X-Sign` = base64 ECDSA (SHA-256) signature of the raw body, checked
  with mono's public key (GET /api/merchant/pubkey, cached). Amounts are in cents, currencies are
  ISO 4217 numbers (978 = EUR, 980 = UAH).
"""
import base64
import json
import logging
from decimal import ROUND_HALF_UP, Decimal
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from django.conf import settings
from django.core.cache import cache

log = logging.getLogger(__name__)

API_URL = "https://api.monobank.ua"
CURRENCIES = {"EUR": 978, "UAH": 980, "USD": 840}
CURRENCY_CODES = {number: code for code, number in CURRENCIES.items()}

# Invoice statuses. created/processing/hold are still in progress.
PAID = ("success",)
FINAL = ("success", "failure", "reversed", "expired")

PUBKEY_CACHE_KEY = "monobank:pubkey"


class MonoNotConfigured(Exception):
    pass


class MonoError(Exception):
    """mono refused or couldn't be reached. `code` is mono's errCode, `status` the HTTP status."""

    def __init__(self, message, code="", status=None):
        super().__init__(message)
        self.code = code
        self.status = status


def configured() -> bool:
    return bool(settings.MONOBANK_TOKEN)


def _require():
    if not configured():
        raise MonoNotConfigured("MONOBANK_TOKEN is not set in .env")


def to_cents(amount) -> int:
    return int((Decimal(str(amount)) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def from_cents(cents):
    return None if cents in (None, "") else Decimal(int(cents)) / 100


def currency_number(code: str) -> int:
    try:
        return CURRENCIES[code.upper()]
    except KeyError:
        raise MonoError(f"Currency {code} isn't supported") from None


def currency_code(number) -> str:
    return CURRENCY_CODES.get(int(number), "") if number not in (None, "") else ""


def request(method: str, path: str, *, params=None, body=None) -> dict:
    """One call to the API. Returns the JSON answer ({} for an empty one); raises MonoError."""
    _require()
    url = API_URL + path + (f"?{urlencode(params)}" if params else "")
    data = json.dumps(body).encode() if body is not None else None
    headers = {"X-Token": settings.MONOBANK_TOKEN, "Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    try:
        with urlopen(Request(url, data=data, method=method, headers=headers), timeout=20) as response:
            raw = response.read()
    except HTTPError as exc:
        try:
            answer = json.loads(exc.read() or b"{}")
        except ValueError:
            answer = {}
        raise MonoError(
            answer.get("errText") or answer.get("errorDescription") or f"HTTP {exc.code}",
            answer.get("errCode") or "",
            exc.code,
        ) from exc
    except (URLError, TimeoutError) as exc:
        raise MonoError(f"mono didn't answer: {exc}") from exc
    try:
        return json.loads(raw) if raw.strip() else {}
    except ValueError as exc:
        raise MonoError("mono's answer is unreadable") from exc


# --- invoices (one-time payments) ----------------------------------------------

def create_invoice(*, amount, currency, reference, destination, redirect_url, webhook_url=None,
                   validity=24 * 3600) -> dict:
    body = {
        "amount": to_cents(amount),
        "ccy": currency_number(currency),
        "merchantPaymInfo": {"reference": reference, "destination": destination},
        "redirectUrl": redirect_url,
        "validity": validity,
        "paymentType": "debit",
    }
    if webhook_url:
        body["webHookUrl"] = webhook_url
    return request("POST", "/api/merchant/invoice/create", body=body)


def invoice_status(invoice_id: str) -> dict:
    return request("GET", "/api/merchant/invoice/status", params={"invoiceId": invoice_id})


# --- subscriptions (monthly charges) --------------------------------------------

def create_subscription(*, amount, currency, redirect_url, webhook_url=None, interval="1m",
                        validity=24 * 3600) -> dict:
    body = {
        "amount": to_cents(amount),
        "ccy": currency_number(currency),
        "redirectUrl": redirect_url,
        "interval": interval,
        "validity": validity,
    }
    if webhook_url:
        body["webHookUrls"] = {"chargeUrl": webhook_url, "statusUrl": webhook_url}
    return request("POST", "/api/merchant/subscription/create", body=body)


def subscription_status(subscription_id: str) -> dict:
    return request("GET", "/api/merchant/subscription/status", params={"subscriptionId": subscription_id})


def subscription_payments(subscription_id: str, since) -> list:
    """Every charge of the subscription since `since` (a datetime), oldest pages first."""
    payments, page = [], 1
    while True:
        answer = request("GET", "/api/merchant/subscription/payments", params={
            "subscriptionId": subscription_id, "dateFrom": since.isoformat(timespec="seconds"),
            "limit": 100, "page": page,
        })
        payments += answer.get("payments") or []
        pages = (answer.get("pagination") or {}).get("totalPages") or 1
        if page >= pages:
            return payments
        page += 1


def cancel_subscription(subscription_id: str) -> None:
    request("POST", "/api/merchant/subscription/edit", body={"action": "cancel", "subscriptionId": subscription_id})


# --- webhook signatures -------------------------------------------------------

def _public_key(refresh=False):
    pem = None if refresh else cache.get(PUBKEY_CACHE_KEY)
    if not pem:
        pem = base64.b64decode(request("GET", "/api/merchant/pubkey")["key"])
        cache.set(PUBKEY_CACHE_KEY, pem, 24 * 3600)
    return serialization.load_pem_public_key(pem)


def _signed(key, body: bytes, signature: bytes) -> bool:
    try:
        key.verify(signature, body, ec.ECDSA(hashes.SHA256()))
        return True
    except InvalidSignature:
        return False


def verify(body: bytes, x_sign: str) -> bool:
    """Is this webhook body really from mono? Checks X-Sign against mono's public key; if it doesn't
    match, the key is fetched again once (mono may have rotated it)."""
    _require()
    try:
        signature = base64.b64decode(x_sign or "", validate=True)
    except ValueError:
        return False
    if not signature:
        return False
    if _signed(_public_key(), body, signature):
        return True
    return _signed(_public_key(refresh=True), body, signature)
