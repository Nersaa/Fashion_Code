"""The admin with two-step sign-in: the password, then a code from an authenticator app on the phone
(Google Authenticator, Microsoft Authenticator, 1Password and the like). A stolen or guessed
password alone no longer opens it.

The first time a staff member signs in, the admin shows a QR code to add to the app and asks for one
code to confirm it. Lost the phone: `manage.py reset_2fa <email>`, or a superuser deletes the
device in the admin (Django OTP > TOTP devices); the next sign-in shows a new QR code.
ADMIN_2FA=False switches the second step off (not on a server)."""

from base64 import b32encode

import segno
from django.conf import settings
from django.contrib import admin
from django.http import HttpResponseRedirect
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils.http import url_has_allowed_host_and_scheme, urlencode
from django.views.decorators.cache import never_cache
from django_otp import login as otp_login
from django_otp.plugins.otp_totp.models import TOTPDevice


def is_verified(request) -> bool:
    check = getattr(request.user, "is_verified", None)  # set by django_otp's OTPMiddleware
    return bool(check and check())


def _needs_code(request) -> bool:
    user = request.user
    return settings.ADMIN_2FA and user.is_authenticated and user.is_active and user.is_staff and not is_verified(request)


class SecureAdminSite(admin.AdminSite):
    def has_permission(self, request):
        return super().has_permission(request) and (not settings.ADMIN_2FA or is_verified(request))

    def get_urls(self):
        return [path("login/code/", self.admin_view_code, name="two_factor")] + super().get_urls()

    def _code_url(self, request):
        target = request.POST.get("next") or request.GET.get("next") or ""
        url = reverse("admin:two_factor", current_app=self.name)
        return f"{url}?{urlencode({'next': target})}" if target else url

    def login(self, request, extra_context=None):
        if request.method == "GET" and _needs_code(request):
            return HttpResponseRedirect(self._code_url(request))
        response = super().login(request, extra_context)
        if request.method == "POST" and _needs_code(request):
            return HttpResponseRedirect(self._code_url(request))  # the password was right: now the code
        return response

    def admin_view_code(self, request):
        return never_cache(self.code_view)(request)

    def code_view(self, request):
        user = request.user
        if not (user.is_authenticated and user.is_active and user.is_staff):
            return HttpResponseRedirect(reverse("admin:login", current_app=self.name))
        target = request.POST.get("next") or request.GET.get("next") or ""
        if not url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
            target = ""
        done = target or reverse("admin:index", current_app=self.name)
        if not settings.ADMIN_2FA or is_verified(request):
            return HttpResponseRedirect(done)

        device = TOTPDevice.objects.filter(user=user, confirmed=True).first()
        enrolling = device is None
        if enrolling:
            device = TOTPDevice.objects.filter(user=user, confirmed=False).first() or TOTPDevice.objects.create(
                user=user, name="Authenticator app", confirmed=False
            )
        error = ""
        if request.method == "POST":
            code = "".join(ch for ch in request.POST.get("code", "") if ch.isdigit())
            allowed, _ = device.verify_is_allowed()
            if not allowed:
                error = "Too many wrong codes. Wait a minute and try again."
            elif code and device.verify_token(code):
                if enrolling:
                    device.confirmed = True
                    device.save(update_fields=["confirmed"])
                otp_login(request, device)
                # The owner hears of every sign-in to the admin: one they didn't make stands out
                from . import alerts, ratelimit

                alerts.notify_owner(
                    f"sign-in to the admin: {user.email}"
                    f"{' (authenticator app added)' if enrolling else ''}, IP {ratelimit.client_ip(request) or 'unknown'}"
                )
                return HttpResponseRedirect(done)
            else:
                error = "This code isn't right. Check the time on your phone and enter the newest code."
        context = {
            **self.each_context(request),
            "title": "Two-step sign-in",
            "enrolling": enrolling,
            "error": error,
            "next": target,
        }
        if enrolling:
            secret = b32encode(device.bin_key).decode().rstrip("=")
            context["qr"] = segno.make(device.config_url, error="m").svg_inline(scale=5, dark="#1f1a17", light="#ffffff")
            context["secret"] = " ".join(secret[i:i + 4] for i in range(0, len(secret), 4))
        return TemplateResponse(request, "admin/two_factor.html", context)
