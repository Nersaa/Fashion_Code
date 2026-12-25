from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from .models import User


def free_email(value: str) -> str:
    """The address in the form it is stored in; an error if another account has it."""
    email = value.strip().lower()
    if User.objects.filter(email__iexact=email).exists():
        raise forms.ValidationError(_("This email is already registered. Sign in or reset your password."))
    return email


class SignupForm(UserCreationForm):
    # The label with links to the terms and the privacy policy is drawn by the frontend
    accept_terms = forms.BooleanField(
        required=True,
        error_messages={"required": gettext_lazy("You need to accept the terms to sign up.")},
    )

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("email",)

    def clean_email(self):
        return free_email(self.cleaned_data["email"])


class EmailForm(forms.Form):
    """Correcting the address of an account that hasn't confirmed it yet."""

    email = forms.EmailField(max_length=User._meta.get_field("email").max_length)

    def clean_email(self):
        return free_email(self.cleaned_data["email"])
