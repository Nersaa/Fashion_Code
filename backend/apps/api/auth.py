from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import SAFE_METHODS


class CsrfSessionAuthentication(SessionAuthentication):
    """Django session, as in the admin. DRF checks CSRF only for signed-in users;
    this checks it for every POST, so sign-in and sign-up are protected too.
    The frontend sends the csrftoken cookie back in the X-CSRFToken header."""

    def authenticate(self, request):
        if request.method not in SAFE_METHODS:
            self.enforce_csrf(request)
        user = getattr(request._request, "user", None)
        if not user or not user.is_active:
            return None
        return (user, None)
