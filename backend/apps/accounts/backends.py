"""Sign-in for the site and the admin, with a limit on wrong passwords (apps.core.ratelimit)."""

from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.signals import user_logged_in, user_login_failed
from django.core.exceptions import PermissionDenied
from django.dispatch import receiver

from apps.core import ratelimit


class LimitedModelBackend(ModelBackend):
    """While an email or an address has too many wrong passwords behind it, nobody signs in with
    it, not even with the right password: guessing becomes pointless."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        if username and ratelimit.wait_seconds(*ratelimit.login_checks(request, username)):
            raise PermissionDenied  # Django stops here and reports a failed sign-in
        return super().authenticate(request, username=username, password=password, **kwargs)


@receiver(user_login_failed)
def count_failure(sender, credentials, request=None, **kwargs):
    for limit, who in ratelimit.login_checks(request, credentials.get("username") or ""):
        ratelimit.hit(limit, who)


@receiver(user_logged_in)
def forget_failures(sender, request, user, **kwargs):
    ratelimit.clear(ratelimit.LOGIN_ACCOUNT, user.get_username())
