"""
JSON API for the Next.js site (frontend/). Every page of the site is built from these answers.

The browser talks to Next.js only; Next.js forwards /api/… here, so the session and CSRF
cookies are first-party and no CORS is needed. Texts come in the language of the X-Language header.
"""
import logging

import stripe
from django.conf import settings
from django.contrib.auth import get_user_model, login, logout
from django.contrib.auth.forms import AuthenticationForm, PasswordResetForm, SetPasswordForm
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404
from django.utils.http import urlsafe_base64_decode
from django.utils.translation import gettext as _
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework.decorators import api_view
from rest_framework.response import Response

from apps.accounts.forms import SignupForm
from apps.billing.access import access_until, has_premium_access
from apps.billing.forms import CheckoutForm, consent_label
from apps.billing.models import Order, Product, Subscription
from apps.billing.services import (
    StripeNotConfigured,
    create_checkout_session,
    create_portal_session,
    handle_checkout_session,
    retrieve_checkout_session,
    stripe_configured,
)
from apps.core.frontend import current_language, frontend_url
from apps.lookbooks.models import Lookbook
from apps.pages.models import Profile, Screenshot
from apps.telegram.bot import TelegramError, bot_configured
from apps.telegram.orders import has_paid_service, orders_configured
from apps.telegram.services import link_url, status_for

from .serializers import (
    LookCardSerializer,
    LookDetailSerializer,
    LookItemSerializer,
    ProductSerializer,
    ProfileSerializer,
    ScreenshotSerializer,
)

log = logging.getLogger(__name__)
User = get_user_model()

PAGE_SIZE = 12


# --- helpers -------------------------------------------------------------------

def _user(user):
    if not user.is_authenticated:
        return None
    return {"email": user.email, "is_staff": user.is_staff}


def _errors(form, status=400):
    """Django form errors as {"errors": {"field": ["message"], "__all__": [...]}}."""
    return Response({"errors": {field: list(messages) for field, messages in form.errors.items()}}, status=status)


def _detail(message, status, **extra):
    return Response({"detail": str(message), **extra}, status=status)


def _sign_in_first():
    return _detail(_("Sign in to continue."), 401, code="not_authenticated")


def _offer():
    """Everything that is sold, grouped the way the concept shows it."""
    products = list(Product.objects.filter(is_active=True))
    services = [p for p in products if p.kind == Product.Kind.SERVICE]
    personal = next((p for p in products if p.kind == Product.Kind.PERSONAL), None)
    services_from = min((p.price for p in services if not p.is_free), default=None)
    return {
        # The subscription (and a season pass, if one is ever added)
        "plans": ProductSerializer([p for p in products if p.kind in (Product.Kind.SUBSCRIPTION, Product.Kind.PASS)], many=True).data,
        "personal": ProductSerializer(personal).data if personal else None,
        "services": ProductSerializer(services, many=True).data,
        "services_from": f"{services_from:.2f}" if services_from is not None else None,
        "digital": ProductSerializer([p for p in products if p.kind == Product.Kind.DIGITAL], many=True).data,
    }


# --- site content ----------------------------------------------------------------

@api_view(["GET"])
def site(request):
    """What every page needs: brand, stylist profile, who is signed in."""
    return Response({
        "name": settings.SITE_NAME,
        "slogan": settings.SITE_SLOGAN,
        "profile": ProfileSerializer(Profile.load()).data,
        "user": _user(request.user),
        "payments_enabled": stripe_configured(),
    })


@api_view(["GET"])
def home(request):
    looks = Lookbook.objects.published().with_counts()
    screenshots = Screenshot.objects.filter(is_active=True)
    return Response({
        "open_looks": LookCardSerializer(looks.free()[:6], many=True).data,
        "locked_looks": LookCardSerializer(looks.locked()[:3], many=True).data,
        "posts": ScreenshotSerializer(screenshots.filter(kind=Screenshot.Kind.POST)[:6], many=True).data,
        "reviews": ScreenshotSerializer(screenshots.filter(kind=Screenshot.Kind.REVIEW)[:12], many=True).data,
        "offer": _offer(),
    })


@api_view(["GET"])
def offer(request):
    return Response(_offer())


@api_view(["GET"])
def looks(request):
    qs = Lookbook.objects.published().with_counts()
    season = request.GET.get("season", "")
    access = request.GET.get("access", "")
    if season in Lookbook.Season.values:
        qs = qs.filter(season=season)
    else:
        season = ""
    if access == "free":
        qs = qs.free()
    else:
        access = ""
    page = Paginator(qs, PAGE_SIZE).get_page(request.GET.get("page"))
    return Response({
        "results": LookCardSerializer(page.object_list, many=True).data,
        "page": page.number,
        "num_pages": page.paginator.num_pages,
        "count": page.paginator.count,
        "season": season,
        "access": access,
        "seasons": [{"value": value, "label": str(label)} for value, label in Lookbook.Season.choices],
    })


@api_view(["GET"])
def look_detail(request, slug):
    visible = Lookbook.objects.all() if request.user.is_staff else Lookbook.objects.published()
    lookbook = get_object_or_404(visible.with_counts(), slug=slug)
    can_see = lookbook.is_open_to(request.user)
    more = Lookbook.objects.published().free().exclude(pk=lookbook.pk).with_counts()[:3]
    return Response({
        "look": LookDetailSerializer(lookbook).data,
        "can_see": can_see,
        # Locked looks never send their pieces: nothing to scrape from the answer
        "items": LookItemSerializer(lookbook.items.all(), many=True).data if can_see else [],
        "more": LookCardSerializer(more, many=True).data,
    })


# --- buying ----------------------------------------------------------------------

@api_view(["GET"])
def product(request, slug):
    item = get_object_or_404(Product, slug=slug, is_active=True)
    return Response({
        "product": ProductSerializer(item).data,
        "consent_label": consent_label(item),
        "payments_enabled": stripe_configured(),
    })


@api_view(["POST"])
def checkout(request, slug):
    """Starts a Stripe Checkout session and returns its URL; the frontend sends the buyer there."""
    item = get_object_or_404(Product, slug=slug, is_active=True)
    if not request.user.is_authenticated:
        return _sign_in_first()
    form = CheckoutForm(request.data, product=item)
    if not form.is_valid():
        return _errors(form)
    if item.kind == Product.Kind.SUBSCRIPTION and any(s.is_active for s in Subscription.objects.filter(user=request.user)):
        return _detail(
            _("Your subscription is already active. You can manage it in your account."), 409, code="already_subscribed"
        )
    if not item.is_purchasable:
        return _detail(_("Payments for this plan aren't available yet."), 409, code="not_purchasable")
    try:
        return Response({"url": create_checkout_session(request, item)})
    except StripeNotConfigured:
        return _detail(_("Payments aren't available yet. Please try again later."), 503, code="payments_off")
    except stripe.StripeError:
        log.exception("Stripe checkout error")
        return _detail(_("The payment provider didn't accept the request. Please try again later."), 502)


@api_view(["GET"])
def payment_status(request):
    """The page Stripe sends the buyer back to. Asks Stripe itself, so access opens
    at once even if the webhook is still on its way."""
    if not request.user.is_authenticated:
        return _sign_in_first()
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
    order = (
        Order.objects.filter(user=request.user, stripe_checkout_session_id=session_id).select_related("product").first()
        if session_id else None
    )
    return Response({
        "paid": bool(paid or (order and order.status == Order.Status.PAID)),
        "product": {"name": order.product.name, "is_service": order.product.is_service} if order else None,
        "has_access": has_premium_access(request.user),
        "access_until": access_until(request.user),
        "booking_url": settings.BOOKING_URL,
        "email": request.user.email,
        "telegram": status_for(request.user),
    })


@api_view(["GET"])
def account(request):
    user = request.user
    if not user.is_authenticated:
        return _sign_in_first()
    subscriptions = Subscription.objects.filter(user=user).select_related("product")
    orders = Order.objects.filter(user=user).exclude(status=Order.Status.PENDING).select_related("product")
    return Response({
        "email": user.email,
        "has_access": has_premium_access(user),
        "access_until": access_until(user),
        "subscriptions": [
            {
                "name": sub.product.name if sub.product else "",
                "is_active": sub.is_active,
                "current_period_end": sub.current_period_end,
                "cancel_at_period_end": sub.cancel_at_period_end,
            }
            for sub in subscriptions
        ],
        "orders": [
            {
                "name": order.product.name,
                "amount": f"{order.amount:.2f}" if order.amount is not None else None,
                "currency": order.currency,
                "status": order.status,
                "status_label": order.get_status_display(),
                "paid_at": order.paid_at,
            }
            for order in orders
        ],
        "can_manage_payments": bool(user.stripe_customer_id),
        "telegram": status_for(user),
    })


@api_view(["POST"])
def portal(request):
    """Stripe page where members change their card, cancel and download receipts."""
    if not request.user.is_authenticated:
        return _sign_in_first()
    if not request.user.stripe_customer_id:
        return _detail(_("There are no payments yet, so there is nothing to manage."), 400)
    try:
        return Response({"url": create_portal_session(request)})
    except (StripeNotConfigured, stripe.StripeError):
        log.exception("Stripe portal error")
        return _detail(_("Couldn't open payment management. Please try again later."), 503)


@api_view(["POST"])
def telegram_link(request):
    """t.me link that opens our bot with a one-time code: the bot ties the Telegram account
    to this site account, sends the personal invite to the channel and passes the Telegram
    of a service buyer to the stylist."""
    if not request.user.is_authenticated:
        return _sign_in_first()
    buyer = orders_configured() and has_paid_service(request.user)
    if not (has_premium_access(request.user) or buyer):
        return _detail(_("The channel opens with an active subscription."), 403, code="no_access")
    if not bot_configured():
        return _detail(_("The Telegram bot isn't connected yet. Please try again later."), 503, code="telegram_off")
    try:
        return Response({"url": link_url(request.user, current_language())})
    except TelegramError:
        log.exception("Telegram link error")
        return _detail(_("Telegram isn't answering right now. Please try again in a few minutes."), 503)


# --- accounts --------------------------------------------------------------------

@ensure_csrf_cookie
@api_view(["GET"])
def csrf(request):
    """Sets the csrftoken cookie. The frontend calls it before its first POST."""
    return Response({"user": _user(request.user)})


@api_view(["POST"])
def sign_in(request):
    form = AuthenticationForm(
        request._request,
        data={"username": str(request.data.get("email", "")).strip().lower(), "password": request.data.get("password", "")},
    )
    if not form.is_valid():
        return _errors(form)
    login(request._request, form.get_user())
    return Response({"user": _user(form.get_user())})


@api_view(["POST"])
def sign_out(request):
    logout(request._request)
    return Response({"user": None})


@api_view(["POST"])
def sign_up(request):
    form = SignupForm(data={
        "email": request.data.get("email", ""),
        "password1": request.data.get("password1", ""),
        "password2": request.data.get("password2", ""),
        "accept_terms": request.data.get("accept_terms", False),
    })
    if not form.is_valid():
        return _errors(form)
    user = form.save()
    login(request._request, user, backend="django.contrib.auth.backends.ModelBackend")
    return Response({"user": _user(user)}, status=201)


@api_view(["POST"])
def password_reset(request):
    """Emails a link to /<lang>/accounts/reset/<uid>/<token>/. Answers the same whether
    or not the email is registered, so nobody can check who has an account."""
    form = PasswordResetForm(data={"email": request.data.get("email", "")})
    if not form.is_valid():
        return _errors(form)
    form.save(
        request=request._request,
        use_https=request.is_secure(),
        email_template_name="registration/password_reset_email.html",
        extra_email_context={"reset_url": frontend_url("accounts", "reset"), "site_name": settings.SITE_NAME},
    )
    return Response({"sent": True})


def _reset_user(uidb64, token):
    try:
        user = User._default_manager.get(pk=urlsafe_base64_decode(uidb64).decode())
    except (TypeError, ValueError, OverflowError, User.DoesNotExist, ValidationError):
        return None
    return user if default_token_generator.check_token(user, token) else None


@api_view(["GET"])
def password_reset_check(request):
    return Response({"valid": _reset_user(request.GET.get("uid", ""), request.GET.get("token", "")) is not None})


@api_view(["POST"])
def password_reset_confirm(request):
    user = _reset_user(str(request.data.get("uid", "")), str(request.data.get("token", "")))
    if user is None:
        return _detail(_("This link was already used or has expired. Request a new one."), 400, code="invalid_link")
    form = SetPasswordForm(user, data={
        "new_password1": request.data.get("new_password1", ""),
        "new_password2": request.data.get("new_password2", ""),
    })
    if not form.is_valid():
        return _errors(form)
    form.save()
    return Response({"saved": True})
