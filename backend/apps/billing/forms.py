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


PHONE = re.compile(r"^\+[\d\s()-]{8,24}$")
TELEGRAM_NAME = re.compile(r"^@?[A-Za-z][A-Za-z0-9_]{4,31}$")
WHATSAPP_NAME = re.compile(r"^@?(?=[A-Za-z0-9._]*[A-Za-z])[A-Za-z0-9._]{3,35}$")


def clean_contact(method: str, value: str) -> str:
    """"+380 67 123-45-67" stays readable but tidy; a username gets its "@". Raises ValidationError."""
    value = " ".join(value.split())
    digits = "".join(ch for ch in value if ch.isdigit())
    if value.startswith("+") or (digits and len(digits) >= len(value.replace(" ", "")) - 3):
        if not PHONE.match(value) or not 9 <= len(digits) <= 15:
            raise forms.ValidationError(
                gettext_lazy("Enter the phone number with the country code, like +380 67 123 45 67."), code="phone"
            )
        return value
    pattern = TELEGRAM_NAME if method == ContactMethod.TELEGRAM else WHATSAPP_NAME
    if not pattern.match(value):
        raise forms.ValidationError(
            gettext_lazy("Enter a username like @anna_style or a phone number with the country code."), code="username"
        )
    return "@" + value.lstrip("@")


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

    def clean(self):
        data = super().clean()
        if "contact" in self.fields and data.get("contact") and data.get("contact_method"):
            try:
                data["contact"] = clean_contact(data["contact_method"], data["contact"])
            except forms.ValidationError as error:
                self.add_error("contact", error)
        return data
