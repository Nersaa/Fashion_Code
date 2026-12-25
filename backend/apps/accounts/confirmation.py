"""Confirming the email after sign-up.

A typo in the address means no receipts and no way to set a new password, so a new account gets
an email with a link. Nothing is locked until it is opened: the account page and the checkout just
remind of it (frontend/src/components/EmailNotice.tsx), and there a wrong address can be corrected.

The link holds a signed token made for this account and this address: it needs no table, stops
working after PASSWORD_RESET_TIMEOUT (3 days) or when the address changes, and opening it twice
does no harm."""

import logging

from django.conf import settings
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.core.mail import send_mail
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from django.utils.translation import gettext as _

from apps.core.frontend import frontend_url

log = logging.getLogger(__name__)


class ConfirmationTokens(PasswordResetTokenGenerator):
    key_salt = "apps.accounts.confirmation"  # so a confirmation link can't set a new password

    def _make_hash_value(self, user, timestamp):
        return f"{user.pk}{user.email}{timestamp}"


tokens = ConfirmationTokens()


def send_confirmation(user) -> bool:
    """Emails the link in the current language. Never raises: sign-up works without a mail server too."""
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    site = {"site": settings.SITE_NAME}
    body = "\n".join([
        _("Hello!"),
        "",
        _("This email was given for an account on %(site)s. Follow the link to confirm it:") % site,
        "",
        frontend_url("accounts", "confirm", uid, tokens.make_token(user)),
        "",
        _("Receipts and links for a new password come to this address. The link works for 3 days."),
        _("If it wasn't you, just ignore this email."),
    ])
    try:
        send_mail(_("Confirm your email: %(site)s") % site, body, None, [user.email])
    except Exception:  # noqa: BLE001  (whatever the mail server's problem is, the account exists)
        log.exception("Couldn't send the confirmation email to account #%s", user.pk)
        return False
    return True


def mark_confirmed(user) -> None:
    if user.email_confirmed_at is None:
        user.email_confirmed_at = timezone.now()
        user.save(update_fields=["email_confirmed_at"])
