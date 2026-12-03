from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.urls import reverse
from django.utils.html import format_html

from .models import User


class SignupForm(UserCreationForm):
    accept_terms = forms.BooleanField(
        required=True,
        error_messages={"required": "Без согласия с условиями зарегистрироваться нельзя."},
    )

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("email",)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["accept_terms"].label = format_html(
            'Принимаю <a href="{}" target="_blank">условия оферты</a> и '
            '<a href="{}" target="_blank">политику конфиденциальности</a>',
            reverse("pages:offer"),
            reverse("pages:privacy"),
        )

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("Этот email уже зарегистрирован. Войдите или восстановите пароль.")
        return email
