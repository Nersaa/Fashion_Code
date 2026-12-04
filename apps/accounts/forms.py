from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.urls import reverse
from django.utils.safestring import mark_safe
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from .models import User


class SignupForm(UserCreationForm):
    accept_terms = forms.BooleanField(
        required=True,
        error_messages={"required": gettext_lazy("You need to accept the terms to sign up.")},
    )

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("email",)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # URLs are reversed here (not at import time) so they get the active language prefix
        self.fields["accept_terms"].label = mark_safe(
            _(
                'I accept the <a href="%(terms)s" target="_blank">terms of service</a> and the '
                '<a href="%(privacy)s" target="_blank">privacy policy</a>'
            )
            % {"terms": reverse("pages:offer"), "privacy": reverse("pages:privacy")}
        )

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(_("This email is already registered. Sign in or reset your password."))
        return email
