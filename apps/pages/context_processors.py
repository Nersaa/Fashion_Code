from django.conf import settings
from django.utils.functional import SimpleLazyObject

from apps.billing.access import request_has_access


def site(request):
    return {
        "SITE_NAME": settings.SITE_NAME,
        "SITE_AUTHOR": settings.SITE_AUTHOR,
        "TELEGRAM_URL": settings.TELEGRAM_URL,
        "INSTAGRAM_URL": settings.INSTAGRAM_URL,
        # Считается только если шаблон реально спросит
        "user_has_access": SimpleLazyObject(lambda: request_has_access(request)),
    }
