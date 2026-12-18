from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from .models import User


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
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(_("This email is already registered. Sign in or reset your password."))
        return email
