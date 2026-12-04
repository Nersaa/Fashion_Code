from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.frontend import frontend_path
from apps.core.i18n import Translated


class Product(models.Model):
    """What is sold. The Stripe price is created in the Dashboard; its price_id is copied here."""

    class Kind(models.TextChoices):
        SUBSCRIPTION = "subscription", "Club subscription (monthly)"
        PERSONAL = "personal", "Personal styling (one-time)"
        SERVICE = "service", "One-off service"
        DIGITAL = "digital", "Digital product"
        PASS = "pass", "Access for a period (one-time payment)"

    class ClubTier(models.TextChoices):
        NONE = "", "No groups"
        SMART = "smart", "Smart group"
        PREMIUM = "premium", "Smart and Premium groups"

    # Kinds where a person does the work: the owner gets an email after payment
    SERVICE_KINDS = (Kind.PERSONAL, Kind.SERVICE)

    name_en = models.CharField("name (EN)", max_length=120, blank=True)
    name_ru = models.CharField("name (RU)", max_length=120, blank=True)
    name_uk = models.CharField("name (UK)", max_length=120, blank=True)
    tagline_en = models.CharField("tagline (EN)", max_length=200, blank=True)
    tagline_ru = models.CharField("tagline (RU)", max_length=200, blank=True)
    tagline_uk = models.CharField("tagline (UK)", max_length=200, blank=True)
    features_en = models.TextField("what's included (EN)", blank=True, help_text="One item per line.")
    features_ru = models.TextField("what's included (RU)", blank=True, help_text="One item per line.")
    features_uk = models.TextField("what's included (UK)", blank=True, help_text="One item per line.")
    price_note_en = models.CharField("price note (EN)", max_length=40, blank=True, help_text='E.g. "per season".')
    price_note_ru = models.CharField("price note (RU)", max_length=40, blank=True)
    price_note_uk = models.CharField("price note (UK)", max_length=40, blank=True)
    name = Translated("name")
    tagline = Translated("tagline")
    features = Translated("features")
    price_note = Translated("price_note")

    slug = models.SlugField("URL slug", unique=True)
    kind = models.CharField("type", max_length=20, choices=Kind.choices)
    price = models.DecimalField("display price", max_digits=9, decimal_places=2)
    currency = models.CharField("currency", max_length=3, default="EUR")
    access_days = models.PositiveIntegerField(
        "days of access", null=True, blank=True, help_text='Only for "Access for a period". A season is about 92 days.'
    )
    club_tier = models.CharField(
        "closed groups", max_length=10, choices=ClubTier.choices, blank=True,
        help_text="Which closed Telegram groups this subscription opens. Premium opens both.",
    )
    price_from = models.BooleanField("starting price", default=False, help_text='Shows the price as "from 15 €".')
    coming_soon = models.BooleanField(
        "coming soon", default=False, help_text="Shown with a \"Coming soon\" label and no buy button."
    )
    stripe_price_id = models.CharField(
        "Stripe price ID", max_length=64, blank=True, help_text="price_… from the Stripe Dashboard. Empty = checkout disabled."
    )
    is_active = models.BooleanField("visible", default=True)
    is_featured = models.BooleanField("highlighted", default=False)
    position = models.PositiveSmallIntegerField("order", default=0)

    class Meta:
        verbose_name = "plan"
        verbose_name_plural = "plans"
        ordering = ["position", "price"]

    def __str__(self):
        return self.name or self.slug

    def clean(self):
        if not (self.name_en or self.name_ru or self.name_uk):
            raise ValidationError({"name_en": "Fill in the name in at least one language."})

    def get_absolute_url(self):
        return frontend_path("billing", "checkout", self.slug)

    @property
    def features_list(self):
        return [line.strip() for line in self.features.splitlines() if line.strip()]

    @property
    def checkout_mode(self) -> str:
        return "subscription" if self.kind == self.Kind.SUBSCRIPTION else "payment"

    @property
    def grants_access(self) -> bool:
        return self.kind in (self.Kind.PASS, self.Kind.SUBSCRIPTION)

    @property
    def is_service(self) -> bool:
        return self.kind in self.SERVICE_KINDS

    @property
    def is_digital(self) -> bool:
        """Digital content: the 14-day withdrawal waiver applies."""
        return self.grants_access or self.kind == self.Kind.DIGITAL

    @property
    def is_free(self) -> bool:
        return self.price == 0

    @property
    def is_purchasable(self) -> bool:
        return bool(self.is_active and self.stripe_price_id and not self.coming_soon)


class Subscription(models.Model):
    """Mirror of a Stripe subscription. Updated only by webhooks / the success page."""

    ACTIVE_STATUSES = ("active", "trialing")

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="subscriptions")
    product = models.ForeignKey(Product, null=True, blank=True, on_delete=models.SET_NULL, verbose_name="plan")
    stripe_subscription_id = models.CharField(max_length=64, unique=True)
    stripe_customer_id = models.CharField(max_length=64, blank=True)
    status = models.CharField("Stripe status", max_length=32)
    current_period_end = models.DateTimeField("paid until", null=True, blank=True)
    cancel_at_period_end = models.BooleanField("cancels at period end", default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "subscription"
        verbose_name_plural = "subscriptions"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user} · {self.status}"

    @property
    def is_active(self) -> bool:
        if self.status not in self.ACTIVE_STATUSES:
            return False
        return self.current_period_end is None or self.current_period_end > timezone.now()


class Order(models.Model):
    """One-time purchase: a season pass or a service."""

    class Status(models.TextChoices):
        PENDING = "pending", _("Awaiting payment")
        PAID = "paid", _("Paid")
        FAILED = "failed", _("Payment failed")
        CANCELED = "canceled", _("Cancelled")
        REFUNDED = "refunded", _("Refunded")

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="orders")
    product = models.ForeignKey(Product, on_delete=models.PROTECT, verbose_name="plan")
    status = models.CharField("status", max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True)
    amount = models.DecimalField("amount", max_digits=9, decimal_places=2, null=True, blank=True)
    currency = models.CharField("currency", max_length=3, default="EUR")
    stripe_checkout_session_id = models.CharField(max_length=255, unique=True)
    stripe_payment_intent_id = models.CharField(max_length=255, blank=True, db_index=True)
    paid_at = models.DateTimeField("paid at", null=True, blank=True)
    access_until = models.DateTimeField("access until", null=True, blank=True)
    created_at = models.DateTimeField("created", auto_now_add=True)

    class Meta:
        verbose_name = "order"
        verbose_name_plural = "orders"
        ordering = ["-created_at"]

    def __str__(self):
        return f"#{self.pk} {self.product} · {self.user}"

    def mark_paid(self, *, payment_intent_id="", amount_total=None, currency=""):
        now = timezone.now()
        self.status = self.Status.PAID
        self.paid_at = now
        if payment_intent_id:
            self.stripe_payment_intent_id = payment_intent_id
        if amount_total is not None:
            self.amount = Decimal(amount_total) / 100
        if currency:
            self.currency = currency.upper()
        if self.product.kind == Product.Kind.PASS and self.product.access_days:
            # If access is still running, the new period is added on top instead of overlapping it.
            current = (
                Order.objects.filter(user=self.user, status=self.Status.PAID, access_until__gt=now)
                .exclude(pk=self.pk)
                .order_by("-access_until")
                .values_list("access_until", flat=True)
                .first()
            )
            start = max(now, current) if current else now
            self.access_until = start + timedelta(days=self.product.access_days)
        self.save()


class StripeEvent(models.Model):
    """Log of processed webhooks. Protects against handling the same event twice."""

    event_id = models.CharField(max_length=255, unique=True)
    type = models.CharField(max_length=100)
    received_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Stripe event"
        verbose_name_plural = "Stripe events"
        ordering = ["-received_at"]

    def __str__(self):
        return f"{self.type} {self.event_id}"
