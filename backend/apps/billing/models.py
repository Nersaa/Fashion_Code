from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.frontend import frontend_path
from apps.core.i18n import Translated


class Product(models.Model):
    """What is sold. mono charges the price shown here, in its currency."""

    class Kind(models.TextChoices):
        SUBSCRIPTION = "subscription", "Subscription, opens the Telegram channel (monthly)"
        PERSONAL = "personal", "Personal styling (one-time)"
        SERVICE = "service", "One-off service"
        DIGITAL = "digital", "Digital product"
        PASS = "pass", "Access for a period (one-time payment)"

    # Kinds where a person does the work: the stylist gets a Telegram message (and the owner an email) after payment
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
    opens_style_test = models.BooleanField(
        "opens the style test", default=False,
        help_text="After payment the buyer takes the test in their account, once per purchase.",
    )
    price_from = models.BooleanField("starting price", default=False, help_text='Shows the price as "from 15 €".')
    coming_soon = models.BooleanField(
        "coming soon", default=False, help_text="Shown with a \"Coming soon\" label and no buy button."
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
        return bool(self.is_active and self.price > 0 and not self.coming_soon)


class SubscriptionQuerySet(models.QuerySet):
    def active(self):
        """Subscriptions that open the channel right now (the same rule as Subscription.is_active)."""
        now = timezone.now()
        return self.filter(status=Subscription.Status.ACTIVE).filter(
            Q(current_period_end__isnull=True)
            | Q(current_period_end__gt=now)
            # A renewal is charged on the last day; a few days of grace while mono's charge comes in
            | Q(cancel_at_period_end=False, current_period_end__gt=now - Subscription.RENEWAL_GRACE)
        )


class Subscription(models.Model):
    """A monthly plata by mono subscription. mono charges the card every month and tells us
    (services.sync_subscription); "paid until" is a month after the latest charge."""

    class Status(models.TextChoices):
        PENDING = "pending", "Awaiting the first payment"
        ACTIVE = "active", "Active"
        FAILED = "failed", "First payment failed"
        CANCELED = "canceled", "Ended"

    ACTIVE_STATUSES = (Status.ACTIVE,)
    RENEWAL_GRACE = timedelta(days=3)

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="subscriptions")
    product = models.ForeignKey(Product, null=True, blank=True, on_delete=models.SET_NULL, verbose_name="plan")
    order_id = models.CharField("order ID", max_length=255, unique=True)
    subscription_id = models.CharField("mono subscription ID", max_length=64, blank=True, db_index=True)
    consent = models.TextField("what the buyer agreed to", blank=True, help_text="The box they ticked before paying.")
    consented_at = models.DateTimeField("agreed at", null=True, blank=True)
    language = models.CharField("language", max_length=8, blank=True, help_text="Of the confirmation email.")
    status = models.CharField("status", max_length=16, choices=Status.choices, default=Status.PENDING)
    current_period_end = models.DateTimeField("paid until", null=True, blank=True)
    cancel_at_period_end = models.BooleanField(
        "won't renew", default=False, help_text="mono no longer charges; access lasts until “paid until”."
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = SubscriptionQuerySet.as_manager()

    class Meta:
        verbose_name = "subscription"
        verbose_name_plural = "subscriptions"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user} · {self.get_status_display()}"

    @property
    def is_active(self) -> bool:
        if self.status not in self.ACTIVE_STATUSES:
            return False
        if self.current_period_end is None:
            return True
        end = self.current_period_end if self.cancel_at_period_end else self.current_period_end + self.RENEWAL_GRACE
        return end > timezone.now()


class ContactMethod(models.TextChoices):
    TELEGRAM = "telegram", "Telegram"
    WHATSAPP = "whatsapp", "WhatsApp"


def contact_link(method: str, value: str) -> str:
    """A link that opens the chat: t.me works with a username or a phone number, wa.me only
    with a phone number. Empty when there is none."""
    if not value:
        return ""
    if value.startswith("+"):
        digits = "".join(ch for ch in value if ch.isdigit())
        return f"https://t.me/+{digits}" if method == ContactMethod.TELEGRAM else f"https://wa.me/{digits}"
    if method == ContactMethod.TELEGRAM:
        return f"https://t.me/{value.lstrip('@')}"
    return ""


class Order(models.Model):
    """One-time purchase: a season pass or a service."""

    ContactMethod = ContactMethod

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
    order_id = models.CharField("order ID", max_length=255, unique=True)
    payment_id = models.CharField("mono invoice ID", max_length=255, blank=True, db_index=True)
    consent = models.TextField("what the buyer agreed to", blank=True, help_text="The box they ticked before paying.")
    consented_at = models.DateTimeField("agreed at", null=True, blank=True)
    language = models.CharField("language", max_length=8, blank=True, help_text="Of the confirmation email.")
    paid_at = models.DateTimeField("paid at", null=True, blank=True)
    access_until = models.DateTimeField("access until", null=True, blank=True)
    contact_method = models.CharField(
        "contact by", max_length=10, choices=ContactMethod.choices, blank=True,
        help_text="Services: where the buyer asked the stylist to write.",
    )
    contact = models.CharField("contact", max_length=64, blank=True, help_text="A username or a phone number.")
    contact_sent_at = models.DateTimeField(
        "Telegram sent to the stylist", null=True, blank=True,
        help_text="When the bot told the stylist the buyer's Telegram (services only).",
    )
    created_at = models.DateTimeField("created", auto_now_add=True)

    class Meta:
        verbose_name = "order"
        verbose_name_plural = "orders"
        ordering = ["-created_at"]

    def __str__(self):
        return f"#{self.pk} {self.product} · {self.user}"

    @property
    def contact_display(self) -> str:
        """"WhatsApp +380 67 123 45 67" — how the buyer asked to be reached (services)."""
        if not self.contact:
            return ""
        return f"{ContactMethod(self.contact_method).label} {self.contact}" if self.contact_method else self.contact

    @property
    def contact_url(self) -> str:
        return contact_link(self.contact_method, self.contact)

    def mark_paid(self, *, payment_id="", amount=None, currency=""):
        now = timezone.now()
        self.status = self.Status.PAID
        self.paid_at = now
        if payment_id:
            self.payment_id = payment_id
        if amount is not None:
            self.amount = Decimal(str(amount))
        if currency:
            self.currency = currency.upper()
        if self.product.kind == Product.Kind.PASS and self.product.access_days:
            # Days already paid for (an earlier pass or the subscription) aren't lost: the new period
            # starts where they end. The subscription itself is stopped by services.replace_subscription.
            passes = Order.objects.filter(user=self.user, status=self.Status.PAID, access_until__gt=now)
            subscriptions = Subscription.objects.active().filter(user=self.user, current_period_end__gt=now)
            start = max([
                now,
                *passes.exclude(pk=self.pk).values_list("access_until", flat=True),
                *subscriptions.values_list("current_period_end", flat=True),
            ])
            self.access_until = start + timedelta(days=self.product.access_days)
        self.save()


class Payment(models.Model):
    """Every payment result from mono that was acted on (webhooks and status checks).
    A log for the owner, and protection against handling the same result twice."""

    order_id = models.CharField("order ID", max_length=255, db_index=True)
    payment_id = models.CharField(
        "mono payment", max_length=255, blank=True, help_text="The invoice ID, or the time of a monthly charge."
    )
    action = models.CharField(max_length=32, blank=True, help_text="invoice (a one-time payment) or charge (a monthly one)")
    status = models.CharField(max_length=32)
    amount = models.DecimalField(max_digits=9, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=3, blank=True)
    data = models.JSONField("mono's answer", default=dict)
    received_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "mono payment"
        verbose_name_plural = "mono payments"
        ordering = ["-received_at"]
        constraints = [
            models.UniqueConstraint(fields=["order_id", "payment_id", "status"], name="unique_payment_result"),
        ]

    def __str__(self):
        return f"{self.order_id} · {self.action} · {self.status}"
