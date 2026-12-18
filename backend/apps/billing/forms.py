import re

from django import forms
from django.utils.translation import gettext_lazy

from .models import ContactMethod

CONSENT_DIGITAL = gettext_lazy(
    "I accept the public offer and ask for access right after payment. I've been told that once access is "
    "given, I can no longer cancel the contract within 14 days (Art. 13 of the Law of Ukraine “On Consumer "
    "Rights Protection”), so the payment isn't refunded."
)
CONSENT_PERSONAL = gettext_lazy(
    "I accept the public offer and ask to start right after payment. If I cancel, I get back 70% within "
    "24 hours of payment, 50% within 48 hours, and nothing after that."
)
CONSENT_SERVICE = gettext_lazy(
    "I accept the public offer and ask to start right after payment. I can cancel within 14 days: before "
    "work starts I get everything back, after that the price less the part already done; a service "
    "fully provided isn't refunded."
)


def consent_label(product) -> str:
    """The legal text the buyer ticks (and that is kept with the order): digital content waives the
    14-day withdrawal; only personal styling (with the shopping) can be partly refunded."""
    if product.is_digital:
        return str(CONSENT_DIGITAL)
    if product.kind == product.Kind.PERSONAL:
        return str(CONSENT_PERSONAL)
    return str(CONSENT_SERVICE)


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
