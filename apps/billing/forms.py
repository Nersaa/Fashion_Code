from django import forms
from django.utils.translation import gettext_lazy

CONSENT_DIGITAL = gettext_lazy(
    "I want access right after payment and understand that once digital content is opened, "
    "the 14-day right of withdrawal no longer applies."
)
CONSENT_SERVICE = gettext_lazy("I accept the terms of service for this service.")


def consent_label(product) -> str:
    """The legal text the buyer ticks: digital content waives the 14-day withdrawal."""
    return str(CONSENT_DIGITAL if product.is_digital else CONSENT_SERVICE)


class CheckoutForm(forms.Form):
    consent = forms.BooleanField(
        required=True, error_messages={"required": gettext_lazy("Tick the box to continue to payment.")}
    )

    def __init__(self, *args, product, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["consent"].label = consent_label(product)
