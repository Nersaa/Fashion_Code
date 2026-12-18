from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _


class NotCurrentPasswordValidator:
    """A new password has to differ from the current one: after a reset by email (for example when
    someone else may know the old password) the account must not end up with the same password."""

    def validate(self, password, user=None):
        if user is None or user.pk is None or not user.has_usable_password():
            return  # sign-up: there is no current password yet
        if user.check_password(password):
            raise ValidationError(
                _("The new password must differ from the current one."), code="password_unchanged"
            )

    def get_help_text(self):
        return _("Your new password can't be the same as the current one.")
