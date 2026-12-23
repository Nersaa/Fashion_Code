from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.storage import storages
from django.core.validators import URLValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.frontend import frontend_path
from apps.core.i18n import Translated, first_filled, unique_slug


def private_storage():
    """Photos of pieces are kept apart from public media and never served directly."""
    return storages["private"]


class LookbookQuerySet(models.QuerySet):
    def published(self):
        return self.filter(status=Lookbook.Status.APPROVED)

    def free(self):
        return self.filter(tier=Lookbook.Tier.FREE)

    def locked(self):
        return self.exclude(tier=Lookbook.Tier.FREE)

    def for_types(self, types):
        """Looks marked as suiting at least one of these style types."""
        suits = models.Q(pk__in=[])
        for style_type in types:
            suits |= models.Q(style_types__contains=style_type)
        return self.filter(suits)

    def with_counts(self):
        # annotate() switches off Meta.ordering, so the order is set explicitly
        return self.annotate(items_count=models.Count("items")).order_by("-published_at", "-created_at")


class Lookbook(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", _("Draft")
        PENDING = "pending", _("In review")
        APPROVED = "approved", _("Published")
        REJECTED = "rejected", _("Rejected")

    class Tier(models.TextChoices):
        FREE = "free", _("Free")
        SMART = "smart", "Smart"

    class Season(models.TextChoices):
        ALL = "all", _("All-season")
        WINTER = "winter", _("Winter")
        SPRING = "spring", _("Spring")
        SUMMER = "summer", _("Summer")
        AUTUMN = "autumn", _("Autumn")

    title_en = models.CharField("title (EN)", max_length=140, blank=True)
    title_ru = models.CharField("title (RU)", max_length=140, blank=True)
    title_uk = models.CharField("title (UK)", max_length=140, blank=True)
    description_en = models.TextField("description (EN)", blank=True)
    description_ru = models.TextField("description (RU)", blank=True)
    description_uk = models.TextField("description (UK)", blank=True)
    title = Translated("title")
    description = Translated("description")

    slug = models.SlugField(
        "URL slug", max_length=160, unique=True, blank=True, help_text="Leave empty to generate it from the title."
    )
    cover = models.ImageField("photo", upload_to="covers/%Y/%m/", help_text="The look itself, portrait 4:5.")
    season = models.CharField("season", max_length=10, choices=Season.choices, default=Season.ALL)
    tier = models.CharField(
        "who sees it", max_length=10, choices=Tier.choices, default=Tier.FREE,
        help_text="Free looks are open on the site with every link. Smart looks show up blurred, "
                  "as a teaser of the closed Telegram channel.",
    )
    style_types = models.CharField(
        "suits the types", max_length=60, blank=True,  # "romantic,classic"
        help_text="Shown to people whose style test came out as one of these types.",
    )
    status = models.CharField("status", max_length=10, choices=Status.choices, default=Status.DRAFT, db_index=True)
    rejection_reason = models.TextField("rejection reason", blank=True)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="author", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="lookbooks",
    )
    created_at = models.DateTimeField("created", auto_now_add=True)
    updated_at = models.DateTimeField("updated", auto_now=True)
    published_at = models.DateTimeField("published", null=True, blank=True)

    objects = LookbookQuerySet.as_manager()

    class Meta:
        verbose_name = "look"
        verbose_name_plural = "looks"
        ordering = ["-published_at", "-created_at"]

    def __str__(self):
        return self.title or self.slug or "look"

    def clean(self):
        if not (self.title_en or self.title_ru or self.title_uk):
            raise ValidationError({"title_en": "Fill in the title in at least one language."})

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = unique_slug(self, first_filled(self, "title", ["en", "ru", "uk"]))
        if self.status == self.Status.APPROVED and not self.published_at:
            self.published_at = timezone.now()
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return frontend_path("looks", self.slug)

    @property
    def is_published(self) -> bool:
        return self.status == self.Status.APPROVED

    @property
    def is_locked(self) -> bool:
        """Smart looks live in the closed channel; the site only shows a teaser."""
        return self.tier != self.Tier.FREE

    def is_open_to(self, user) -> bool:
        """Free looks are open to everyone. The pieces of Smart looks are in the Telegram
        channel; on the site only the owner and the editor see them, to preview."""
        return not self.is_locked or bool(user and user.is_staff)


class LookItem(models.Model):
    lookbook = models.ForeignKey(Lookbook, on_delete=models.CASCADE, related_name="items", verbose_name="look")
    position = models.PositiveSmallIntegerField("order", default=0)
    title_en = models.CharField("piece (EN)", max_length=140, blank=True)
    title_ru = models.CharField("piece (RU)", max_length=140, blank=True)
    title_uk = models.CharField("piece (UK)", max_length=140, blank=True)
    title = Translated("title")
    shop = models.CharField("shop", max_length=80)
    price = models.DecimalField("price", max_digits=9, decimal_places=2, null=True, blank=True)
    currency = models.CharField("currency", max_length=3, default="EUR")
    url = models.URLField(
        "product link", max_length=1000, validators=[URLValidator(schemes=["http", "https"])],
        help_text="Visitors never see it directly: clicks go through /go/ and are counted.",
    )
    image = models.ImageField("photo", upload_to="items/%Y/%m/", storage=private_storage, blank=True)
    clicks_count = models.PositiveIntegerField("clicks", default=0, editable=False)

    class Meta:
        verbose_name = "piece"
        verbose_name_plural = "pieces"
        ordering = ["position", "id"]

    def __str__(self):
        return f"{self.title or 'piece'} ({self.shop})"

    def clean(self):
        if not (self.title_en or self.title_ru or self.title_uk):
            raise ValidationError({"title_en": "Fill in the name in at least one language."})

    def get_go_url(self):
        return reverse("go", kwargs={"pk": self.pk})


class ItemClick(models.Model):
    """One click on a shop link. The author's statistics are built from these."""

    item = models.ForeignKey(LookItem, on_delete=models.CASCADE, related_name="clicks", verbose_name="piece")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, verbose_name="who")
    created_at = models.DateTimeField("when", auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = "link click"
        verbose_name_plural = "link clicks"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.item} @ {self.created_at:%d.%m.%Y %H:%M}"
