import re

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import Client, TestCase, override_settings

User = get_user_model()


def post(client, url, data=None, **extra):
    return client.post(url, data or {}, content_type="application/json", **extra)


class CsrfTests(TestCase):
    """Every POST needs the CSRF token, also from visitors who are not signed in."""

    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)

    def test_post_without_token_is_refused(self):
        resp = post(self.client, "/api/auth/login/", {"email": "a@example.com", "password": "x"})
        self.assertEqual(resp.status_code, 403)

    def test_token_from_the_csrf_endpoint_works(self):
        self.client.get("/api/auth/csrf/")
        token = self.client.cookies["csrftoken"].value
        resp = post(self.client, "/api/auth/login/", {"email": "a@example.com", "password": "x"}, HTTP_X_CSRFTOKEN=token)
        self.assertEqual(resp.status_code, 400)
        self.assertIn("__all__", resp.json()["errors"])

    @override_settings(CSRF_TRUSTED_ORIGINS=["https://site.example.com"])
    def test_origin_of_the_site_is_trusted(self):
        """The browser posts through the Next.js server, so Origin is the site, not Django's host."""
        self.client.get("/api/auth/csrf/")
        token = self.client.cookies["csrftoken"].value
        ok = post(self.client, "/api/auth/logout/", HTTP_X_CSRFTOKEN=token, HTTP_ORIGIN="https://site.example.com")
        self.assertEqual(ok.status_code, 200)
        bad = post(self.client, "/api/auth/logout/", HTTP_X_CSRFTOKEN=token, HTTP_ORIGIN="https://evil.example.com")
        self.assertEqual(bad.status_code, 403)


class SignUpAndSignInTests(TestCase):
    payload = {
        "email": "  New@Example.com ",
        "password1": "pass-12345-x!",
        "password2": "pass-12345-x!",
        "accept_terms": True,
    }

    def test_sign_up_creates_the_account_and_signs_in(self):
        resp = post(self.client, "/api/auth/signup/", self.payload)
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.json()["user"], {"email": "new@example.com", "is_staff": False})
        self.assertEqual(self.client.get("/api/site/").json()["user"]["email"], "new@example.com")

    def test_sign_up_errors_per_field(self):
        User.objects.create_user("new@example.com", "pass-12345-x")
        resp = post(self.client, "/api/auth/signup/", self.payload | {"password2": "other", "accept_terms": False})
        self.assertEqual(resp.status_code, 400)
        errors = resp.json()["errors"]
        self.assertIn("This email is already registered. Sign in or reset your password.", errors["email"])
        self.assertIn("password2", errors)
        self.assertEqual(errors["accept_terms"], ["You need to accept the terms to sign up."])

    def test_errors_in_the_visitors_language(self):
        resp = post(self.client, "/api/auth/signup/", self.payload | {"accept_terms": False}, HTTP_X_LANGUAGE="uk")
        self.assertNotIn("You need to accept", resp.json()["errors"]["accept_terms"][0])

    def test_sign_in_and_out(self):
        User.objects.create_user("member@example.com", "pass-12345-x")
        bad = post(self.client, "/api/auth/login/", {"email": "member@example.com", "password": "nope"})
        self.assertEqual(bad.status_code, 400)
        ok = post(self.client, "/api/auth/login/", {"email": " Member@Example.com", "password": "pass-12345-x"})
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(self.client.get("/api/account/").json()["email"], "member@example.com")
        post(self.client, "/api/auth/logout/")
        self.assertEqual(self.client.get("/api/account/").status_code, 401)


@override_settings(SITE_URL="https://site.example.com")
class PasswordResetTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("member@example.com", "old-pass-12345")

    def _link(self, lang="uk"):
        resp = post(self.client, "/api/auth/password-reset/", {"email": "member@example.com"}, HTTP_X_LANGUAGE=lang)
        self.assertEqual(resp.json(), {"sent": True})
        found = re.search(r"https://site\.example\.com/(\w+)/accounts/reset/([^/]+)/([^/]+)/", mail.outbox[-1].body)
        self.assertIsNotNone(found, mail.outbox[-1].body)
        return found.groups()

    def test_the_email_links_to_the_site_in_the_visitors_language(self):
        lang, _, _ = self._link("uk")
        self.assertEqual(lang, "uk")
        self.assertIn("Вітаємо!", mail.outbox[-1].body)

    def test_unknown_email_gets_the_same_answer(self):
        resp = post(self.client, "/api/auth/password-reset/", {"email": "nobody@example.com"})
        self.assertEqual(resp.json(), {"sent": True})
        self.assertEqual(len(mail.outbox), 0)

    def test_new_password_once_per_link(self):
        _, uid, token = self._link()
        self.assertTrue(self.client.get("/api/auth/password-reset/check/", {"uid": uid, "token": token}).json()["valid"])
        data = {"uid": uid, "token": token, "new_password1": "new-pass-12345!", "new_password2": "new-pass-12345!"}
        self.assertEqual(post(self.client, "/api/auth/password-reset/confirm/", data).status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("new-pass-12345!"))

        again = post(self.client, "/api/auth/password-reset/confirm/", data)
        self.assertEqual(again.status_code, 400)
        self.assertEqual(again.json()["code"], "invalid_link")
        self.assertFalse(self.client.get("/api/auth/password-reset/check/", {"uid": uid, "token": token}).json()["valid"])

    def test_weak_password_is_refused(self):
        _, uid, token = self._link()
        data = {"uid": uid, "token": token, "new_password1": "12345678", "new_password2": "12345678"}
        resp = post(self.client, "/api/auth/password-reset/confirm/", data)
        self.assertEqual(resp.status_code, 400)
        self.assertIn("new_password2", resp.json()["errors"])

    def test_the_old_password_is_refused(self):
        _, uid, token = self._link()
        data = {"uid": uid, "token": token, "new_password1": "old-pass-12345", "new_password2": "old-pass-12345"}
        resp = post(self.client, "/api/auth/password-reset/confirm/", data, HTTP_X_LANGUAGE="ru")
        self.assertEqual(resp.status_code, 400)
        self.assertIn("Новый пароль должен отличаться от текущего.", resp.json()["errors"]["new_password2"])
        # The link still works, so a different password can be set right away
        self.assertTrue(self.client.get("/api/auth/password-reset/check/", {"uid": uid, "token": token}).json()["valid"])

    def test_sign_up_is_not_affected(self):
        resp = post(self.client, "/api/auth/signup/", {
            "email": "new@example.com", "password1": "old-pass-12345", "password2": "old-pass-12345",
            "accept_terms": True,
        })
        self.assertEqual(resp.status_code, 201, resp.content)
