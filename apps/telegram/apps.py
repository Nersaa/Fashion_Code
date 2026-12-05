from django.apps import AppConfig


class TelegramConfig(AppConfig):
    name = "apps.telegram"
    verbose_name = "Telegram channel"

    def ready(self):
        from . import signals  # noqa: F401
