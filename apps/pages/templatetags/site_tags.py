from django import template

register = template.Library()


@register.filter
def ru_plural(value, forms):
    """{{ n|ru_plural:"вещь,вещи,вещей" }} → «5 вещей»."""
    try:
        n = abs(int(value))
    except (TypeError, ValueError):
        return ""
    one, few, many = forms.split(",")
    if n % 10 == 1 and n % 100 != 11:
        word = one
    elif 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        word = few
    else:
        word = many
    return f"{value} {word}"


@register.filter
def money(value):
    """29.00 → «29», 29.50 → «29,50»."""
    if value is None:
        return ""
    if value == int(value):
        return f"{int(value)}"
    return f"{value:.2f}".replace(".", ",")
