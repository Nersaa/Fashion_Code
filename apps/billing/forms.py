from django import forms
from django.utils.translation import gettext_lazy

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


class CheckoutForm(forms.Form):
    consent = forms.BooleanField(
        required=True, error_messages={"required": gettext_lazy("Tick the box to continue to payment.")}
    )

    def __init__(self, *args, product, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["consent"].label = consent_label(product)
