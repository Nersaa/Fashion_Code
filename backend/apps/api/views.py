"""
JSON API for the Next.js site (frontend/). Every page of the site is built from these answers.

The browser talks to Next.js only; Next.js forwards /api/… here, so the session and CSRF
cookies are first-party and no CORS is needed. Texts come in the language of the X-Language header.
"""
import logging
import math

from django.conf import settings
from django.contrib.auth import get_user_model, login, logout
from django.contrib.auth.forms import AuthenticationForm, PasswordResetForm, SetPasswordForm
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.core.paginator import Paginator
from django.db import DatabaseError, connection
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils import translation
from django.utils.http import urlsafe_base64_decode
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework.decorators import api_view, authentication_classes
from rest_framework.response import Response

from apps.accounts import confirmation, privacy
from apps.accounts.forms import EmailForm, SignupForm
from apps.billing.access import access_until, has_premium_access
from apps.billing.forms import CheckoutForm, consent_label, consent_markup
from apps.billing.models import Order, Product, Subscription
from apps.billing.services import (
    MonoError,
    MonoNotConfigured,
    cancel_subscription,
    create_checkout,
    payments_configured,
    sync_status,
)
from apps.core import ratelimit
from apps.core.brand import slogan
from apps.core.frontend import current_language, frontend_url
from apps.lookbooks.models import Lookbook
from apps.pages.models import Profile, Review, Screenshot
from apps.quiz import scoring, services as quiz
from apps.quiz.models import Result
from apps.telegram.bot import TelegramError, bot_configured
from apps.telegram.services import link_url, status_for

from .serializers import (
    LookCardSerializer,
    LookDetailSerializer,
    LookItemSerializer,
    ProductSerializer,
    ProfileSerializer,
    ReviewSerializer,
    ScreenshotSerializer,
)

log = logging.getLogger(__name__)
User = get_user_model()

PAGE_SIZE = 12


# --- helpers -------------------------------------------------------------------

def _user(user):
    if not user.is_authenticated:
        return None
    data = {"email": user.email, "email_confirmed": user.email_confirmed_at is not None, "is_staff": user.is_staff}
    if user.is_staff:
        data["admin_url"] = reverse("admin:index")  # ADMIN_PATH: only staff learn where the admin is
    return data


def _errors(form, status=400):
    """Django form errors as {"errors": {"field": ["message"], "__all__": [...]}}."""
    return Response({"errors": {field: list(messages) for field, messages in form.errors.items()}}, status=status)


def _detail(message, status, **extra):
    return Response({"detail": str(message), **extra}, status=status)


def _too_many(seconds):
    """429 with the wait in minutes; Retry-After tells the same to scripts."""
    minutes = max(1, math.ceil(seconds / 60))
    response = _detail(
        _("Too many attempts. Please try again in %(minutes)s min.") % {"minutes": minutes}, 429, code="too_many_attempts"
    )
    response["Retry-After"] = str(seconds)
    return response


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
        "url": settings.SITE_URL,
        "slogan": slogan(),
        "profile": ProfileSerializer(Profile.load()).data,
        "user": _user(request.user),
        "payments_enabled": payments_configured(),
    })


@api_view(["GET"])
def home(request):
    looks = Lookbook.objects.published().with_counts()
    screenshots = Screenshot.objects.filter(is_active=True)
    return Response({
        "open_looks": LookCardSerializer(looks.free()[:3], many=True).data,
        "locked_looks": LookCardSerializer(looks.locked()[:3], many=True).data,
        "posts": ScreenshotSerializer(screenshots.filter(kind=Screenshot.Kind.POST)[:6], many=True).data,
        "reviews": ScreenshotSerializer(screenshots.filter(kind=Screenshot.Kind.REVIEW)[:12], many=True).data,
        "quotes": ReviewSerializer(Review.objects.filter(is_active=True)[:9], many=True).data,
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
        # <terms>, <refunds> and <privacy> mark the words the site turns into links
        "consent_label": consent_markup(item),
        "payments_enabled": payments_configured(),
        "needs_contact": item.is_service,
        "contact": _last_contact(request.user) if item.is_service else None,
    })


def _last_contact(user):
    """What to fill the contact field with: the last one given, or the linked Telegram."""
    if not user.is_authenticated:
        return None
    last = Order.objects.filter(user=user).exclude(contact="").order_by("-created_at").first()
    if last is not None:
        return {"method": last.contact_method, "value": last.contact}
    member = getattr(user, "telegram", None)
    if member is not None and member.is_linked and member.username:
        return {"method": Order.ContactMethod.TELEGRAM, "value": f"@{member.username}"}
    return None


@api_view(["POST"])
def checkout(request, slug):
    """Returns a link to mono's payment page for this plan; the frontend sends the buyer there."""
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
    if item.opens_style_test and quiz.has_unfinished(request.user):
        return _detail(
            _("You already have a test waiting for you in your account. Take it first."), 409, code="test_waiting"
        )
    if not item.is_purchasable:
        return _detail(_("Payments for this plan aren't available yet."), 409, code="not_purchasable")
    wait = ratelimit.wait_seconds((ratelimit.CHECKOUT_ACCOUNT, request.user.pk))
    if wait:
        return _too_many(wait)
    ratelimit.hit(ratelimit.CHECKOUT_ACCOUNT, request.user.pk)
    try:
        contact = {key: form.cleaned_data[key] for key in ("contact_method", "contact") if key in form.cleaned_data}
        return Response({"url": create_checkout(request.user, item, consent=consent_label(item), **contact)})
    except MonoNotConfigured:
        return _detail(_("Payments aren't available yet. Please try again later."), 503, code="payments_off")
    except MonoError:
        log.exception("mono refused a payment page for %s", item)
        return _detail(_("Couldn't open the payment page. Please try again later."), 503, code="payment_error")


@api_view(["GET"])
def payment_status(request):
    """The page mono sends the buyer back to (?order=…). Asks mono itself, so access opens
    at once even if the webhook is late or can't reach us."""
    if not request.user.is_authenticated:
        return _sign_in_first()
    order_id = request.GET.get("order", "")
    order = Order.objects.filter(user=request.user, order_id=order_id).select_related("product").first() if order_id else None
    sub = Subscription.objects.filter(user=request.user, order_id=order_id).first() if order_id and not order else None
    if (order and order.status == Order.Status.PENDING) or (sub and sub.status == Subscription.Status.PENDING):
        sync_status(order_id)
        if order:
            order.refresh_from_db()
        else:
            sub.refresh_from_db()
    paid = (order and order.status == Order.Status.PAID) or (sub and sub.status == Subscription.Status.ACTIVE)
    return Response({
        "paid": bool(paid),
        "product": {
            "name": order.product.name,
            "is_service": order.product.is_service,
            "opens_style_test": order.product.opens_style_test,
        } if order else None,
        "contact": order.contact_display if order else "",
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
        "style_tests": _style_tests(user),
        "can_cancel": any(sub.is_active and not sub.cancel_at_period_end for sub in subscriptions),
        # Staff accounts are removed by the owner in the admin, so nobody locks the admin by mistake
        "can_delete": not user.is_staff,
        "telegram": status_for(user),
    })


# --- the style test ----------------------------------------------------------------

def _style_tests(user):
    """The account page's list: what is left to take and the results so far."""
    total = len(quiz.questions())
    names = {text.key: text.name for text in Result.objects.all()}
    return [
        {
            "id": attempt.pk,
            "name": attempt.order.product.name if attempt.order else "",
            "done": attempt.is_done,
            "result": names.get(attempt.result, ""),
            "answered": min(len(attempt.answers), total),
            "total": total,
        }
        for attempt in quiz.attempts_for(user).select_related("order__product")
    ]


def _result_text(text):
    return {
        "key": text.key, "name": text.name, "motto": text.motto,
        "description": text.description, "code": text.code, "advice": text.advice,
    }


def _test_result(attempt, user):
    texts = {text.key: text for text in Result.objects.all()}
    close = scoring.close_types(attempt.scores)
    looks = Lookbook.objects.published().for_types(close).with_counts()[:3]
    plan = Product.objects.filter(is_active=True, kind=Product.Kind.SUBSCRIPTION).first()
    return {
        **_result_text(texts[attempt.result]),
        "completed_at": attempt.completed_at,
        "scores": [
            {"name": texts[t].name, "count": attempt.scores.get(t, 0), "is_close": t in close}
            for t in sorted(scoring.TYPES, key=lambda t: -attempt.scores.get(t, 0))
        ],
        "total": sum(attempt.scores.values()),
        # Three or more types: the person reads the description of each
        "parts": [_result_text(texts[t]) for t in close] if attempt.result == scoring.MULTI else [],
        "looks": LookCardSerializer(looks, many=True).data,
        # What comes next: the closed channel. Staff see the offer the way a buyer without a subscription does
        "channel": {
            "has_access": has_premium_access(user) and not user.is_staff,
            "plan": ProductSerializer(plan).data if plan else None,
            "telegram": status_for(user),
        },
    }


@api_view(["GET"])
def style_test(request):
    """The test page: "none" (nothing bought), "open" (questions) or "done" (the result).
    The result's texts and what each answer counts for stay here until the test is finished."""
    if not request.user.is_authenticated:
        return _sign_in_first()
    asked = request.GET.get("id", "")
    attempt = quiz.current_attempt(request.user, int(asked) if asked.isdecimal() and len(asked) < 10 else None)
    if attempt is None:
        product = Product.objects.filter(is_active=True, opens_style_test=True).first()
        return Response({"state": "none", "product": ProductSerializer(product).data if product else None})
    head = {"id": attempt.pk, "is_preview": attempt.order_id is None and request.user.is_staff}
    if attempt.is_done:
        return Response({**head, "state": "done", "result": _test_result(attempt, request.user)})
    questions = []
    for question in quiz.questions():
        options = quiz.shuffled(attempt, question)
        chosen = attempt.answers.get(str(question.pk))
        questions.append({
            "id": question.pk,
            "section": question.get_section_display(),
            "text": question.text,
            "options": [{"id": option.pk, "text": option.text} for option in options],
            "answer": next((option.pk for option in options if option.type == chosen), None),
        })
    return Response({**head, "state": "open", "questions": questions})


TEST_ERRORS = {
    "done": gettext_lazy("The result is already counted, the answers can't be changed."),
    "unanswered": gettext_lazy("Answer every question first."),
    "unknown_answer": gettext_lazy("Choose one of the answers."),
}


def _change_test(request, change):
    """Finds the person's own attempt from the request and applies `change` to it."""
    if not request.user.is_authenticated:
        return _sign_in_first()
    pk = request.data.get("id")
    attempt = quiz.current_attempt(request.user, pk) if isinstance(pk, int) else None
    if attempt is None:
        return _detail(_("This test isn't open for you."), 404)
    try:
        return change(attempt)
    except quiz.TestError as error:
        return _detail(TEST_ERRORS[error.code], 409 if error.code == "done" else 400, code=error.code)


@api_view(["POST"])
def style_test_answer(request):
    def change(attempt):
        quiz.save_answer(attempt, request.data.get("question"), request.data.get("option"))
        return Response({"saved": True})

    return _change_test(request, change)


@api_view(["POST"])
def style_test_finish(request):
    def change(attempt):
        quiz.finish(attempt)
        return Response({"done": True})

    return _change_test(request, change)


@api_view(["POST"])
def style_test_restart(request):
    """Only for a staff preview. A buyer's test is opened again by the stylist, in the admin."""
    def change(attempt):
        if attempt.order_id is not None or not request.user.is_staff:
            return _detail(_("The stylist can open the test again for you."), 403)
        quiz.reopen(attempt)
        return Response({"restarted": True})

    return _change_test(request, change)


@api_view(["GET"])
@authentication_classes([])
def health(request):
    """For the uptime check and Docker: is the database answering? Says nothing else about the site."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except DatabaseError:
        log.exception("Health check: the database doesn't answer")
        return Response({"status": "error"}, status=503, headers={"Cache-Control": "no-store"})
    return Response({"status": "ok"}, headers={"Cache-Control": "no-store"})


@api_view(["POST"])
def account_delete(request):
    """The member deletes their account, confirming with the password. Access and the subscription
    end at once (no refund), the bot removes them from the channel, personal data is erased;
    payment records stay, without the name, for 3 years (tax law)."""
    user = request.user
    if not user.is_authenticated:
        return _sign_in_first()
    if user.is_staff:
        return _detail(_("A staff account is removed by the owner in the admin."), 403, code="staff")
    wait = ratelimit.wait_seconds((ratelimit.LOGIN_ACCOUNT, user.email))
    if wait:
        return _too_many(wait)
    if not user.check_password(str(request.data.get("password", ""))):
        ratelimit.hit(ratelimit.LOGIN_ACCOUNT, user.email)
        return Response({"errors": {"password": [_("The password isn't right.")]}}, status=400)
    email, lang = user.email, current_language()
    try:
        privacy.delete_account(user)
    except privacy.AccountNotDeleted:
        log.exception("Couldn't delete account #%s", user.pk)
        return _detail(_("Couldn't delete the account right now. Please try again in a few minutes."), 503)
    logout(request._request)
    with translation.override(lang):
        send_mail(
            _("Your account has been deleted"),
            _("Your account on %(site)s and its personal data have been deleted. Payment records are kept "
              "for 3 years without your name, as tax law requires. If it wasn't you, reply to this email.")
            % {"site": settings.SITE_NAME},
            None, [email], fail_silently=True,
        )
    return Response({"deleted": True})


@api_view(["POST"])
def cancel(request):
    """The member stops their subscription: no more monthly charges, access lasts until the paid date."""
    if not request.user.is_authenticated:
        return _sign_in_first()
    subs = [s for s in Subscription.objects.filter(user=request.user) if s.is_active and not s.cancel_at_period_end]
    if not subs:
        return _detail(_("There is no subscription to cancel."), 400)
    try:
        for sub in subs:
            cancel_subscription(sub, now=False)
    except (MonoNotConfigured, MonoError):
        log.exception("Could not cancel the subscription of %s", request.user)
        return _detail(_("Couldn't cancel the subscription. Please try again later or write to us."), 503)
    return Response({"access_until": access_until(request.user)})


@api_view(["POST"])
def telegram_link(request):
    """t.me link that opens our bot with a one-time code: the bot ties the Telegram account
    to this site account. Any account may link: then the bot shows the subscription and takes
    payments; it sends the invite to the channel only with active access, and passes the
    Telegram of a service buyer to the stylist."""
    if not request.user.is_authenticated:
        return _sign_in_first()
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
    email = str(request.data.get("email", "")).strip().lower()
    wait = ratelimit.wait_seconds(*ratelimit.login_checks(request._request, email))
    if wait:
        return _too_many(wait)
    form = AuthenticationForm(request._request, data={"username": email, "password": request.data.get("password", "")})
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
    address = ratelimit.client_ip(request._request)
    wait = ratelimit.wait_seconds((ratelimit.SIGNUP_ADDRESS, address))
    if wait:
        return _too_many(wait)
    ratelimit.hit(ratelimit.SIGNUP_ADDRESS, address)
    form = SignupForm(data={
        "email": request.data.get("email", ""),
        "password1": request.data.get("password1", ""),
        "password2": request.data.get("password2", ""),
        "accept_terms": request.data.get("accept_terms", False),
    })
    if not form.is_valid():
        return _errors(form)
    user = form.save()
    login(request._request, user, backend="apps.accounts.backends.LimitedModelBackend")
    ratelimit.hit(ratelimit.CONFIRM_ACCOUNT, user.pk)
    confirmation.send_confirmation(user)
    return Response({"user": _user(user)}, status=201)


@api_view(["POST"])
def password_reset(request):
    """Emails a link to /<lang>/accounts/reset/<uid>/<token>/. Answers the same whether
    or not the email is registered, so nobody can check who has an account."""
    address = ratelimit.client_ip(request._request)
    wait = ratelimit.wait_seconds((ratelimit.RESET_ADDRESS, address))
    if wait:
        return _too_many(wait)
    form = PasswordResetForm(data={"email": request.data.get("email", "")})
    if not form.is_valid():
        return _errors(form)
    email = form.cleaned_data["email"]
    ratelimit.hit(ratelimit.RESET_ADDRESS, address)
    if ratelimit.wait_seconds((ratelimit.RESET_ACCOUNT, email)):
        return Response({"sent": True})  # enough emails to this address for now; the answer stays the same
    ratelimit.hit(ratelimit.RESET_ACCOUNT, email)
    form.save(
        request=request._request,
        use_https=request.is_secure(),
        email_template_name="registration/password_reset_email.html",
        extra_email_context={"reset_url": frontend_url("accounts", "reset"), "site_name": settings.SITE_NAME},
    )
    return Response({"sent": True})


def _user_by_link(uidb64, token, tokens):
    """Whose link from an email this is; None = a wrong or outdated one."""
    try:
        user = User._default_manager.get(pk=urlsafe_base64_decode(uidb64).decode())
    except (TypeError, ValueError, OverflowError, User.DoesNotExist, ValidationError):
        return None
    return user if tokens.check_token(user, token) else None


def _reset_user(uidb64, token):
    return _user_by_link(uidb64, token, default_token_generator)


def _bad_link():
    return _detail(_("This link was already used or has expired. Request a new one."), 400, code="invalid_link")


@api_view(["GET"])
def password_reset_check(request):
    return Response({"valid": _reset_user(request.GET.get("uid", ""), request.GET.get("token", "")) is not None})


@api_view(["POST"])
def password_reset_confirm(request):
    user = _reset_user(str(request.data.get("uid", "")), str(request.data.get("token", "")))
    if user is None:
        return _bad_link()
    form = SetPasswordForm(user, data={
        "new_password1": request.data.get("new_password1", ""),
        "new_password2": request.data.get("new_password2", ""),
    })
    if not form.is_valid():
        return _errors(form)
    form.save()
    confirmation.mark_confirmed(user)  # the link came to that mailbox
    return Response({"saved": True})


@api_view(["POST"])
def confirm_email(request):
    """The link from the email after sign-up. Works in any browser, signed in or not."""
    user = _user_by_link(str(request.data.get("uid", "")), str(request.data.get("token", "")), confirmation.tokens)
    if user is None:
        return _bad_link()
    confirmation.mark_confirmed(user)
    return Response({"confirmed": True})


@api_view(["POST"])
def confirm_email_send(request):
    """Sends the confirmation link again. With `email` it first corrects the address (a typo at
    sign-up), which takes the password: whoever has the address can set a new one."""
    user = request.user
    if not user.is_authenticated:
        return _sign_in_first()
    if user.email_confirmed_at is not None:
        return _detail(_("This email is already confirmed."), 409, code="already_confirmed")
    limits = [(ratelimit.CONFIRM_ACCOUNT, user.pk)]
    new_email = str(request.data.get("email", "")).strip().lower()
    change = bool(new_email) and new_email != user.email
    if change:
        limits.append((ratelimit.LOGIN_ACCOUNT, user.email))
    wait = ratelimit.wait_seconds(*limits)
    if wait:
        return _too_many(wait)
    if change:
        if not user.check_password(str(request.data.get("password", ""))):
            ratelimit.hit(ratelimit.LOGIN_ACCOUNT, user.email)
            return Response({"errors": {"password": [_("The password isn't right.")]}}, status=400)
        form = EmailForm({"email": new_email})
        if not form.is_valid():
            return _errors(form)
        user.email = form.cleaned_data["email"]
        user.save(update_fields=["email"])
    ratelimit.hit(ratelimit.CONFIRM_ACCOUNT, user.pk)
    if not confirmation.send_confirmation(user):
        return _detail(_("Couldn't send the email. Please try again in a few minutes."), 503, code="email_error")
    return Response({"email": user.email})
