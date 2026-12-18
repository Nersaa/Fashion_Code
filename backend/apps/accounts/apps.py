from django.apps import AppConfig


class AccountsConfig(AppConfig):
    name = "apps.accounts"
    label = "accounts"
    verbose_name = "Users"

    def ready(self):
        from . import backends  # noqa: F401  (connects the wrong-password counters)
