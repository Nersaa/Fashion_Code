import secrets
from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone

# A code from the site is valid this long; after that the member asks for a new one
CODE_LIFETIME = timedelta(hours=1)


class TelegramMember(models.Model):
    """Ties a site account to a Telegram account and tracks whether it is in the channel.

    The site gives the member a link t.me/<bot>?start=<code>. When they open it, the bot
    learns their Telegram ID from the /start message and stores it here. Only that ID is
    let into the channel, so an invite link passed to someone else is useless.
    """

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="telegram")
    telegram_id = models.BigIntegerField("Telegram ID", null=True, blank=True, unique=True)
    username = models.CharField("Telegram username", max_length=64, blank=True)
    language = models.CharField("bot language", max_length=8, blank=True)
    code = models.CharField(max_length=32, null=True, blank=True, unique=True)
    code_created_at = models.DateTimeField(null=True, blank=True)
    linked_at = models.DateTimeField("linked", null=True, blank=True)
    in_channel = models.BooleanField("in the channel", default=False)
    joined_at = models.DateTimeField("joined", null=True, blank=True)
    removed_at = models.DateTimeField("removed", null=True, blank=True)

    class Meta:
        verbose_name = "Telegram member"
        verbose_name_plural = "Telegram members"
        ordering = ["-linked_at"]

    def __str__(self):
        handle = f"@{self.username}" if self.username else (str(self.telegram_id) if self.telegram_id else "not linked")
        return f"{self.user} · {handle}"

    @property
    def is_linked(self) -> bool:
        return self.telegram_id is not None

    def new_code(self) -> str:
        """A one-time code for the /start link. Telegram allows up to 64 chars of A-Z, a-z, 0-9, _ and -."""
        self.code = secrets.token_urlsafe(16)
        self.code_created_at = timezone.now()
        self.save(update_fields=["code", "code_created_at"])
        return self.code

    @property
    def code_is_fresh(self) -> bool:
        return bool(self.code and self.code_created_at and timezone.now() - self.code_created_at < CODE_LIFETIME)
