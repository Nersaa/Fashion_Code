"""The brand's texts that depend on the language."""
from django.conf import settings
from django.utils.translation import gettext as _


def slogan() -> str:
    """In the visitor's language. SITE_SLOGAN in .env replaces it, the same in every language."""
    return settings.SITE_SLOGAN or _("The art of making an impression")
