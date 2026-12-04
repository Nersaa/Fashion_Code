"""Links to pages of the public site. The site itself is the Next.js app in frontend/."""
from django.conf import settings
from django.utils.translation import get_language

from .i18n import LANGUAGE_CODES


def current_language() -> str:
    code = (get_language() or settings.LANGUAGE_CODE).split("-")[0]
    return code if code in LANGUAGE_CODES else settings.LANGUAGE_CODE


def frontend_path(*parts: str, lang: str | None = None) -> str:
    """frontend_path("looks", "winter") -> "/en/looks/winter/". The site uses trailing slashes."""
    segments = [lang or current_language(), *(str(p).strip("/") for p in parts if p)]
    return "/" + "/".join(segments) + "/"


def frontend_url(*parts: str, lang: str | None = None) -> str:
    """Absolute link for emails and Stripe redirects: SITE_URL + frontend_path()."""
    return settings.SITE_URL + frontend_path(*parts, lang=lang)
