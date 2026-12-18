from django.db import models

from apps.core.i18n import Translated


class Profile(models.Model):
    """The stylist behind the project. A single row, edited in the admin."""

    name_en = models.CharField("name (EN)", max_length=80, blank=True)
    name_ru = models.CharField("name (RU)", max_length=80, blank=True)
    name_uk = models.CharField("name (UK)", max_length=80, blank=True)
    name = Translated("name")

    photo = models.ImageField(
        "main photo", upload_to="profile/", blank=True, help_text="First screen. A portrait, 4:5 works best."
    )
    about_photo = models.ImageField("photo for “About me”", upload_to="profile/", blank=True)

    about_en = models.TextField("about me (EN)", blank=True, help_text="Paragraphs separated by an empty line.")
    about_ru = models.TextField("about me (RU)", blank=True)
    about_uk = models.TextField("about me (UK)", blank=True)
    about = Translated("about")

    points_en = models.TextField("what sets you apart (EN)", blank=True, help_text="One point per line.")
    points_ru = models.TextField("what sets you apart (RU)", blank=True)
    points_uk = models.TextField("what sets you apart (UK)", blank=True)
    points = Translated("points")

    instagram_url = models.URLField("Instagram", blank=True)
    tiktok_url = models.URLField("TikTok", blank=True)
    telegram_url = models.URLField("Telegram", blank=True, help_text="Public channel or contact, not the closed groups.")
    email = models.EmailField("contact email", blank=True)

    # The seller named in the public offer and the privacy policy
    seller_name = models.CharField(
        "seller", max_length=200, blank=True,
        help_text="As registered, e.g. “ФОП Іваненко Анна Петрівна”. Until it is filled in, the legal pages say it will be added.",
    )
    seller_tax_id = models.CharField("tax number (РНОКПП / ЄДРПОУ)", max_length=20, blank=True)
    seller_address = models.CharField("registered address", max_length=255, blank=True)

    class Meta:
        verbose_name = "stylist profile"
        verbose_name_plural = "stylist profile"

    def __str__(self):
        return self.name or "Stylist profile"

    def save(self, *args, **kwargs):
        self.pk = 1  # there is only one stylist
        super().save(*args, **kwargs)

    @classmethod
    def load(cls):
        """The saved profile, or an empty one until it is filled in (nothing is written to the database)."""
        return cls.objects.filter(pk=1).first() or cls()

    @property
    def about_paragraphs(self):
        return [p.strip() for p in self.about.replace("\r\n", "\n").split("\n\n") if p.strip()]

    @property
    def points_list(self):
        return [line.strip() for line in self.points.splitlines() if line.strip()]

    @property
    def instagram_handle(self):
        """https://www.instagram.com/anna_fashionstyle_/ -> @anna_fashionstyle_"""
        tail = self.instagram_url.rstrip("/").rsplit("/", 1)[-1] if self.instagram_url else ""
        return f"@{tail}" if tail else ""


class Screenshot(models.Model):
    """Screenshots shown on the home page: posts from the closed groups and client reviews."""

    class Kind(models.TextChoices):
        POST = "post", "Post from the closed group"
        REVIEW = "review", "Client review"

    kind = models.CharField("type", max_length=10, choices=Kind.choices)
    image = models.ImageField("screenshot", upload_to="screens/%Y/%m/")
    caption_en = models.CharField("caption (EN)", max_length=120, blank=True)
    caption_ru = models.CharField("caption (RU)", max_length=120, blank=True)
    caption_uk = models.CharField("caption (UK)", max_length=120, blank=True)
    caption = Translated("caption")
    position = models.PositiveSmallIntegerField("order", default=0)
    is_active = models.BooleanField("visible", default=True)

    class Meta:
        verbose_name = "screenshot"
        verbose_name_plural = "screenshots"
        ordering = ["kind", "position", "id"]

    def __str__(self):
        return self.caption or f"{self.get_kind_display()} #{self.pk}"
