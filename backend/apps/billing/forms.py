import re

from django import forms
from django.utils.translation import gettext_lazy

from .models import ContactMethod

# The box the buyer ticks. The conditions themselves are in the linked documents; the box records
# that the buyer accepted them and asked to start at once (for digital content and services that
# start right away this is what the 14-day cancellation rule turns on). <terms>…</terms> and the
# like become links on the site and in the bot; the text kept with the order has no tags.
CONSENT_ACCESS = gettext_lazy(
    "I accept the <terms>public offer</terms>, the <refunds>refund rules</refunds> and the "
    "<privacy>privacy policy</privacy>, and ask for access right after payment."
)
CONSENT_SERVICE = gettext_lazy(
    "I accept the <terms>public offer</terms>, the <refunds>refund rules</refunds> and the "
    "<privacy>privacy policy</privacy>, and ask to start right after payment."
)
CONSENT_LINK = re.compile(r"<(terms|refunds|privacy)>(.*?)</\1>")


def consent_markup(product) -> str:
    """The consent with <terms>/<refunds>/<privacy> tags around the words that link to the documents."""
    return str(CONSENT_SERVICE if product.is_service else CONSENT_ACCESS)


def consent_label(product) -> str:
    """The consent as plain text: what is kept with the order as proof."""
    return CONSENT_LINK.sub(r"\2", consent_markup(product))


PHONE_CHARS = re.compile(r"^\+?[0-9\s().-]{5,30}$")
# How many digits follow the country code where most buyers live: a missing digit is noticed.
# Everywhere else only the overall length is checked.
PHONE_LENGTH = {"380": 9, "48": 9, "420": 9, "1": 10, "7": 10}
# The first zero is dropped after the country code (067… -> +380 67…), but not in these countries
PHONE_KEEPS_ZERO = {"39", "225", "242", "378"}
TELEGRAM_NAME = re.compile(r"^@?[A-Za-z][A-Za-z0-9_]{4,31}$")
WHATSAPP_NAME = re.compile(r"^@?(?=[A-Za-z0-9._]*[A-Za-z])[A-Za-z0-9._]{3,35}$")


def clean_contact(method: str, value: str, code: str = "") -> str:
    """What the stylist can write to: "@anna_style" or "+380 671234567". `code` is the country code
    picked on the site when the buyer gives a phone number. Raises ValidationError."""
    value = " ".join(value.split())
    looks_like_phone = any(ch.isdigit() for ch in value) and not any(ch.isalpha() for ch in value)
    if code or value.startswith("+") or looks_like_phone:
        return _clean_phone(value, code)
    pattern = TELEGRAM_NAME if method == ContactMethod.TELEGRAM else WHATSAPP_NAME
    if not pattern.match(value):
        raise forms.ValidationError(
            gettext_lazy("Enter a username like @anna_style, or choose “Phone number”."), code="username"
        )
    return "@" + value.lstrip("@")


def _clean_phone(value: str, code: str) -> str:
    if value.startswith("00"):
        value = "+" + value[2:]  # 0048… is another way to write +48…
    if not value.startswith("+"):
        if not code:
            # Never guess the country: a wrong one is somebody else's number
            raise forms.ValidationError(
                gettext_lazy("This is a phone number: choose “Phone number” and your country."), code="phone_country"
            )
        if PHONE_CHARS.match(value):
            number = "".join(ch for ch in value if ch.isdigit())
            if number.startswith(code) and len(number) - len(code) >= 9:
                number = number.removeprefix(code)  # the code was typed once more
            if code not in PHONE_KEEPS_ZERO:
                number = number.removeprefix("0")
            value = f"+{code} {number}"
    if not PHONE_CHARS.match(value) or not _is_phone("".join(ch for ch in value if ch.isdigit())):
        raise forms.ValidationError(
            gettext_lazy("Check the country and the number: a digit is missing or extra."), code="phone"
        )
    return value


def _is_phone(digits: str) -> bool:
    """Whether a full number, country code first, can exist. No country code starts with 0."""
    for code, length in PHONE_LENGTH.items():
        if digits.startswith(code):
            return len(digits) == len(code) + length
    return not digits.startswith("0") and 9 <= len(digits) <= 15


class CheckoutForm(forms.Form):
    consent = forms.BooleanField(
        required=True, error_messages={"required": gettext_lazy("Tick the box to continue to payment.")}
    )

    def __init__(self, *args, product, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["consent"].label = consent_label(product)
        if product.is_service:
            # The stylist writes to the buyer after payment: email is a last resort
            self.fields["contact_method"] = forms.ChoiceField(
                choices=ContactMethod.choices,
                error_messages={
                    "required": gettext_lazy("Choose how the stylist can reach you."),
                    "invalid_choice": gettext_lazy("Choose how the stylist can reach you."),
                },
            )
            self.fields["contact"] = forms.CharField(
                max_length=64, error_messages={"required": gettext_lazy("Enter your username or phone number.")}
            )
            # Digits only; sent when the buyer gives a phone number instead of a username
            self.fields["contact_code"] = forms.RegexField(r"^[1-9][0-9]{0,2}$", required=False)

    def clean(self):
        data = super().clean()
        if "contact" in self.fields and data.get("contact") and data.get("contact_method"):
            try:
                data["contact"] = clean_contact(
                    data["contact_method"], data["contact"], data.get("contact_code") or ""
                )
            except forms.ValidationError as error:
                self.add_error("contact", error)
        return data
