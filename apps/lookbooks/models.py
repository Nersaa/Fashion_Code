from django.conf import settings
from django.core.files.storage import storages
from django.core.validators import URLValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone


def private_storage():
    """Фото вещей лежат отдельно от публичных media и не раздаются напрямую."""
    return storages["private"]


class LookbookQuerySet(models.QuerySet):
    def published(self):
        return self.filter(status=Lookbook.Status.APPROVED)

    def with_counts(self):
        # С annotate() Django не применяет Meta.ordering, поэтому порядок задаём явно
        return self.annotate(items_count=models.Count("items")).order_by("-published_at", "-created_at")


class Lookbook(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Черновик"
        PENDING = "pending", "На модерации"
        APPROVED = "approved", "Опубликован"
        REJECTED = "rejected", "Отклонён"

    class Season(models.TextChoices):
        ALL = "all", "Всесезонный"
        WINTER = "winter", "Зима"
        SPRING = "spring", "Весна"
        SUMMER = "summer", "Лето"
        AUTUMN = "autumn", "Осень"

    title = models.CharField("название", max_length=140)
    slug = models.SlugField("адрес (slug)", max_length=160, unique=True, allow_unicode=False)
    description = models.TextField("описание", blank=True, help_text="Видно всем, в том числе без доступа.")
    cover = models.ImageField("обложка", upload_to="covers/%Y/%m/", help_text="Публичная картинка-превью.")
    season = models.CharField("сезон", max_length=10, choices=Season.choices, default=Season.ALL)
    is_premium = models.BooleanField(
        "только по доступу", default=True, help_text="Снимите галочку, чтобы лукбук был открыт всем как пример."
    )
    status = models.CharField("статус", max_length=10, choices=Status.choices, default=Status.DRAFT, db_index=True)
    rejection_reason = models.TextField("причина отклонения", blank=True)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="автор", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="lookbooks",
    )
    created_at = models.DateTimeField("создан", auto_now_add=True)
    updated_at = models.DateTimeField("изменён", auto_now=True)
    published_at = models.DateTimeField("опубликован", null=True, blank=True)

    objects = LookbookQuerySet.as_manager()

    class Meta:
        verbose_name = "лукбук"
        verbose_name_plural = "лукбуки"
        ordering = ["-published_at", "-created_at"]

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if self.status == self.Status.APPROVED and not self.published_at:
            self.published_at = timezone.now()
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse("lookbooks:detail", kwargs={"slug": self.slug})

    @property
    def is_published(self) -> bool:
        return self.status == self.Status.APPROVED


class LookItem(models.Model):
    lookbook = models.ForeignKey(Lookbook, on_delete=models.CASCADE, related_name="items", verbose_name="лукбук")
    position = models.PositiveSmallIntegerField("порядок", default=0)
    title = models.CharField("вещь", max_length=140)
    shop = models.CharField("магазин", max_length=80)
    price = models.DecimalField("цена", max_digits=9, decimal_places=2, null=True, blank=True)
    currency = models.CharField("валюта", max_length=3, default="EUR")
    url = models.URLField(
        "ссылка на вещь", max_length=1000, validators=[URLValidator(schemes=["http", "https"])],
        help_text="Покупательница не увидит её напрямую: переход идёт через /go/ и считается.",
    )
    image = models.ImageField("фото", upload_to="items/%Y/%m/", storage=private_storage, blank=True)
    clicks_count = models.PositiveIntegerField("переходов", default=0, editable=False)

    class Meta:
        verbose_name = "вещь"
        verbose_name_plural = "вещи"
        ordering = ["position", "id"]

    def __str__(self):
        return f"{self.title} ({self.shop})"

    def get_go_url(self):
        return reverse("lookbooks:go", kwargs={"pk": self.pk})


class ItemClick(models.Model):
    """Каждый переход по ссылке на вещь. Из этого строится статистика для автора."""

    item = models.ForeignKey(LookItem, on_delete=models.CASCADE, related_name="clicks", verbose_name="вещь")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, verbose_name="кто"
    )
    created_at = models.DateTimeField("когда", auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = "переход по ссылке"
        verbose_name_plural = "переходы по ссылкам"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.item} @ {self.created_at:%d.%m.%Y %H:%M}"
