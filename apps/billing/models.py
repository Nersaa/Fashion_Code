from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone


class Product(models.Model):
    """Что продаём. Цена в Stripe создаётся в Dashboard, сюда копируется её price_id."""

    class Kind(models.TextChoices):
        PASS = "pass", "Доступ на срок (разовая оплата)"
        SUBSCRIPTION = "subscription", "Ежемесячная подписка"
        SERVICE = "service", "Услуга (консультация, шопинг)"

    name = models.CharField("название", max_length=120)
    slug = models.SlugField("адрес", unique=True)
    kind = models.CharField("тип", max_length=20, choices=Kind.choices)
    tagline = models.CharField("коротко", max_length=200, blank=True)
    features = models.TextField("что входит", blank=True, help_text="Один пункт на строку.")
    price = models.DecimalField("цена для витрины", max_digits=9, decimal_places=2)
    currency = models.CharField("валюта", max_length=3, default="EUR")
    price_note = models.CharField("подпись к цене", max_length=40, blank=True, help_text="Например «за сезон» или «в месяц».")
    access_days = models.PositiveIntegerField(
        "дней доступа", null=True, blank=True, help_text="Только для «Доступа на срок». Сезон ≈ 92 дня."
    )
    stripe_price_id = models.CharField(
        "Stripe price ID", max_length=64, blank=True, help_text="price_… из Stripe Dashboard. Пока пусто, кнопка оплаты выключена."
    )
    is_active = models.BooleanField("показывать", default=True)
    is_featured = models.BooleanField("выделить", default=False)
    position = models.PositiveSmallIntegerField("порядок", default=0)

    class Meta:
        verbose_name = "тариф"
        verbose_name_plural = "тарифы"
        ordering = ["position", "price"]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("billing:checkout", kwargs={"slug": self.slug})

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
    def is_purchasable(self) -> bool:
        return bool(self.is_active and self.stripe_price_id)


class Subscription(models.Model):
    """Зеркало подписки из Stripe. Обновляется только вебхуками / после возврата с оплаты."""

    ACTIVE_STATUSES = ("active", "trialing")

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="subscriptions")
    product = models.ForeignKey(Product, null=True, blank=True, on_delete=models.SET_NULL, verbose_name="тариф")
    stripe_subscription_id = models.CharField(max_length=64, unique=True)
    stripe_customer_id = models.CharField(max_length=64, blank=True)
    status = models.CharField("статус в Stripe", max_length=32)
    current_period_end = models.DateTimeField("оплачено до", null=True, blank=True)
    cancel_at_period_end = models.BooleanField("отменится в конце периода", default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "подписка"
        verbose_name_plural = "подписки"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user} · {self.status}"

    @property
    def is_active(self) -> bool:
        if self.status not in self.ACTIVE_STATUSES:
            return False
        return self.current_period_end is None or self.current_period_end > timezone.now()


class Order(models.Model):
    """Разовая покупка: доступ на сезон или услуга."""

    class Status(models.TextChoices):
        PENDING = "pending", "Ожидает оплаты"
        PAID = "paid", "Оплачен"
        FAILED = "failed", "Оплата не прошла"
        CANCELED = "canceled", "Отменён"
        REFUNDED = "refunded", "Возврат"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="orders")
    product = models.ForeignKey(Product, on_delete=models.PROTECT, verbose_name="тариф")
    status = models.CharField("статус", max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True)
    amount = models.DecimalField("сумма", max_digits=9, decimal_places=2, null=True, blank=True)
    currency = models.CharField("валюта", max_length=3, default="EUR")
    stripe_checkout_session_id = models.CharField(max_length=255, unique=True)
    stripe_payment_intent_id = models.CharField(max_length=255, blank=True, db_index=True)
    paid_at = models.DateTimeField("оплачен", null=True, blank=True)
    access_until = models.DateTimeField("доступ до", null=True, blank=True)
    created_at = models.DateTimeField("создан", auto_now_add=True)

    class Meta:
        verbose_name = "заказ"
        verbose_name_plural = "заказы"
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
            # Если доступ ещё действует, новый срок добавляется к нему, а не сгорает.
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
    """Журнал обработанных вебхуков. Защищает от повторной обработки одного события."""

    event_id = models.CharField(max_length=255, unique=True)
    type = models.CharField(max_length=100)
    received_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "событие Stripe"
        verbose_name_plural = "события Stripe"
        ordering = ["-received_at"]

    def __str__(self):
        return f"{self.type} {self.event_id}"
