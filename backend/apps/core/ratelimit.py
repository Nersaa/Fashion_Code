"""How often one account or one address may try to sign in, sign up, ask for a reset link or open
a payment page. Counters live in the cache (CACHE_URL): a fixed window per limit.

The visitor's address: Django sits behind the Next.js server (and nginx on a server), so REMOTE_ADDR
is the proxy's. The real address is only trusted from the header named in CLIENT_IP_HEADER, which
nginx must set itself (proxy_set_header X-Real-IP $remote_addr). Without it the address is unknown
and only the per-account limits apply: a header the browser sends could be anything."""

import hashlib
import ipaddress
import math
import time
from dataclasses import dataclass

from django.conf import settings
from django.core.cache import cache


@dataclass(frozen=True)
class Limit:
    name: str
    attempts: int
    seconds: int


LOGIN_ACCOUNT = Limit("login-account", 10, 15 * 60)  # wrong passwords for one email
LOGIN_ADDRESS = Limit("login-address", 30, 15 * 60)  # wrong passwords from one address, any email
SIGNUP_ADDRESS = Limit("signup-address", 10, 60 * 60)
RESET_ACCOUNT = Limit("reset-account", 3, 60 * 60)  # reset emails to one address
RESET_ADDRESS = Limit("reset-address", 10, 60 * 60)
CONFIRM_ACCOUNT = Limit("confirm-account", 5, 60 * 60)  # emails with a confirmation link, for one account
CHECKOUT_ACCOUNT = Limit("checkout-account", 10, 10 * 60)  # payment pages opened by one member


def _valid_ip(value: str) -> str | None:
    try:
        return str(ipaddress.ip_address(value.strip()))
    except ValueError:
        return None


def client_ip(request) -> str | None:
    """The visitor's address, or None when it can't be trusted (see the module docstring)."""
    if request is None:
        return None
    header = settings.CLIENT_IP_HEADER
    if header:
        value = request.META.get("HTTP_" + header.upper().replace("-", "_"), "")
        return _valid_ip(value.split(",")[0]) if value else None
    remote = _valid_ip(request.META.get("REMOTE_ADDR", ""))
    if remote is None or ipaddress.ip_address(remote).is_private:
        return None  # our own proxy (Next.js, Docker network): the visitor is unknown
    return remote


def _key(limit: Limit, who: str) -> str:
    digest = hashlib.sha256(who.strip().lower().encode()).hexdigest()[:32]
    return f"ratelimit:{limit.name}:{digest}"


def _state(limit: Limit, who: str) -> tuple[int, float]:
    count, until = cache.get(_key(limit, who)) or (0, 0.0)
    return (count, until) if until > time.time() else (0, 0.0)


def hit(limit: Limit, who) -> None:
    """Counts one attempt. `who` None (unknown address) counts nothing."""
    if not who:
        return
    count, until = _state(limit, str(who))
    now = time.time()
    if not until:
        until = now + limit.seconds
    cache.set(_key(limit, str(who)), (count + 1, until), timeout=math.ceil(until - now))


def clear(limit: Limit, who) -> None:
    if who:
        cache.delete(_key(limit, str(who)))


def wait_seconds(*checks) -> int:
    """How long until every (limit, who) pair allows another attempt; 0 = allowed now."""
    wait = 0.0
    for limit, who in checks:
        if not who:
            continue
        count, until = _state(limit, str(who))
        if count >= limit.attempts:
            wait = max(wait, until - time.time())
    return math.ceil(wait)


def login_checks(request, email):
    return [(LOGIN_ACCOUNT, email), (LOGIN_ADDRESS, client_ip(request))]
