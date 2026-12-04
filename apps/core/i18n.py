"""
Content translations without extra packages.

A translatable attribute is stored as one column per language (``title_en``,
``title_ru``, ``title_uk``). ``Translated("title")`` returns the value for the
active language and falls back to the other languages, so an author can fill in
a single language and the site still shows something everywhere.
"""
from django.conf import settings
from django.utils.text import slugify
from django.utils.translation import get_language

LANGUAGE_CODES = [code for code, _ in settings.LANGUAGES]


def preferred_languages():
    current = (get_language() or settings.LANGUAGE_CODE).split("-")[0]
    order = [current] + [c for c in settings.CONTENT_FALLBACK_LANGUAGES if c != current]
    return [c for c in order if c in LANGUAGE_CODES]


def first_filled(obj, name, languages=None):
    for code in languages or preferred_languages():
        value = getattr(obj, f"{name}_{code}", "")
        if value:
            return value
    return ""


class Translated:
    """Read-only model attribute: ``lookbook.title`` → title in the active language."""

    def __init__(self, name):
        self.name = name

    def __get__(self, obj, owner=None):
        if obj is None:
            return self
        return first_filled(obj, self.name)


CYRILLIC = {
    "а": "a", "б": "b", "в": "v", "г": "g", "ґ": "g", "д": "d", "е": "e", "є": "ye", "ё": "yo",
    "ж": "zh", "з": "z", "и": "i", "і": "i", "ї": "yi", "й": "y", "к": "k", "л": "l", "м": "m",
    "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "kh",
    "ц": "ts", "ч": "ch", "ш": "sh", "щ": "shch", "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu",
    "я": "ya",
}


def slugify_any(text: str) -> str:
    """slugify() that transliterates Russian and Ukrainian instead of dropping them."""
    return slugify("".join(CYRILLIC.get(ch, ch) for ch in text.lower()))


def unique_slug(instance, source: str, field="slug", max_length=150) -> str:
    base = (slugify_any(source) or "item")[: max_length - 5].strip("-")
    model = type(instance)
    slug, n = base, 2
    while model.objects.filter(**{field: slug}).exclude(pk=instance.pk).exists():
        slug = f"{base}-{n}"
        n += 1
    return slug
