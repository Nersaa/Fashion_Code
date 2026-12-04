from django import template
from django.utils.translation import get_language

register = template.Library()

CURRENCY_SIGNS = {"EUR": "€", "USD": "$", "PLN": "zł", "UAH": "₴", "GBP": "£"}


@register.filter
def money(value, currency="EUR"):
    """29.00 -> "29 €". 29.5 -> "29.50 €" in English, "29,50 €" in Russian and Ukrainian."""
    if value is None or value == "":
        return ""
    if value == int(value):
        amount = f"{int(value)}"
    else:
        amount = f"{value:.2f}"
        if not (get_language() or "en").startswith("en"):
            amount = amount.replace(".", ",")
    return f"{amount} {CURRENCY_SIGNS.get(currency, currency)}"


@register.filter
def brand_lines(name):
    """"Style & Identity Lab" -> ["Style &", "Identity Lab"], the two-line lockup from the concept cover."""
    left, sep, right = (name or "").partition(" & ")
    return [f"{left} &", right] if sep else [name]


@register.filter
def monogram(name):
    """"Style & Identity Lab" -> "S&I"."""
    lines = brand_lines(name)
    if len(lines) == 2 and lines[0] and lines[1]:
        return f"{lines[0][0]}&{lines[1][0]}"
    words = [w for w in (name or "").split() if w[:1].isalpha()]
    return "".join(w[0] for w in words[:2]).upper()
