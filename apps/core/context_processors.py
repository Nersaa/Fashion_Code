from django.conf import settings
from django.utils.functional import SimpleLazyObject
from django.utils.translation import get_language

from apps.pages.models import Profile

# Short labels for the header switcher. "UA" is what people expect to see for Ukrainian.
SWITCH_LABELS = {"en": "EN", "ru": "RU", "uk": "UA"}


def site(request):
    current = (get_language() or settings.LANGUAGE_CODE).split("-")[0]
    return {
        "SITE_NAME": settings.SITE_NAME,
        "SITE_SLOGAN": settings.SITE_SLOGAN,
        # Read from the database only if a template actually uses it
        "profile": SimpleLazyObject(Profile.load),
        "language_switch": [
            {"code": code, "label": SWITCH_LABELS.get(code, code.upper()), "name": name, "active": code == current}
            for code, name in settings.LANGUAGES
        ],
    }
