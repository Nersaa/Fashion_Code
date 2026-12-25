import re
from datetime import datetime, timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.test import Client, TestCase, override_settings

from apps.core import ratelimit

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
    def setUp(self):
        cache.clear()  # rate limit counters

    payload = {
        "email": "  New@Example.com ",
        "password1": "pass-12345-x!",
        "password2": "pass-12345-x!",
        "accept_terms": True,
    }

    def test_sign_up_creates_the_account_and_signs_in(self):
        resp = post(self.client, "/api/auth/signup/", self.payload)
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.json()["user"], {
            "email": "new@example.com", "email_confirmed": False, "is_staff": False,
        })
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
class ConfirmEmailTests(TestCase):
    """After sign-up a link comes to the address; a typo in it can be corrected until then."""

    password = "pass-12345-x!"

    def setUp(self):
        cache.clear()  # rate limit counters
        self._sign_up("new@example.com")
        self.user = User.objects.get(email="new@example.com")

    def _sign_up(self, email, client=None, **extra):
        resp = post(client or self.client, "/api/auth/signup/", {
            "email": email, "password1": self.password, "password2": self.password, "accept_terms": True,
        }, **extra)
        self.assertEqual(resp.status_code, 201, resp.content)

    def _link(self, message=None):
        body = (message or mail.outbox[-1]).body
        found = re.search(r"https://site\.example\.com/(\w+)/accounts/confirm/([^/]+)/([^/]+)/", body)
        self.assertIsNotNone(found, body)
        lang, uid, token = found.groups()
        return lang, {"uid": uid, "token": token}

    def _confirmed(self):
        return self.client.get("/api/site/").json()["user"]["email_confirmed"]

    def test_the_link_confirms_in_any_browser(self):
        [message] = mail.outbox
        self.assertEqual(message.to, ["new@example.com"])
        self.assertFalse(self._confirmed())
        _, link = self._link()
        phone = self.client_class()  # not signed in there
        for _ in range(2):  # opened twice: still fine
            self.assertEqual(post(phone, "/api/auth/confirm-email/", link).status_code, 200)
        self.assertTrue(self._confirmed())
        self.assertEqual(post(self.client, "/api/auth/confirm-email/send/").status_code, 409)  # nothing left to do

    def test_the_email_is_in_the_visitors_language(self):
        self._sign_up("second@example.com", self.client_class(), HTTP_X_LANGUAGE="uk")
        self.assertEqual(self._link()[0], "uk")
        self.assertIn("Вітаємо!", mail.outbox[-1].body)
        self.assertNotIn("Confirm", mail.outbox[-1].subject)

    def test_wrong_and_old_links(self):
        _, link = self._link()
        with mock.patch("apps.accounts.confirmation.tokens._now", return_value=datetime.now() + timedelta(days=4)):
            old = post(self.client, "/api/auth/confirm-email/", link)
        for resp in (
            old, post(self.client, "/api/auth/confirm-email/", link | {"token": "x"}),
            post(self.client, "/api/auth/confirm-email/", {"uid": "?", "token": link["token"]}),
            post(self.client, "/api/auth/confirm-email/"),
        ):
            self.assertEqual((resp.status_code, resp.json()["code"]), (400, "invalid_link"))
        self.assertFalse(self._confirmed())

    def test_the_link_cant_set_a_password(self):
        _, link = self._link()
        self.assertFalse(self.client.get("/api/auth/password-reset/check/", link).json()["valid"])

    def test_correcting_the_address(self):
        _, old_link = self._link()
        url = "/api/auth/confirm-email/send/"
        wrong = post(self.client, url, {"email": "right@example.com", "password": "nope"})
        self.assertEqual(wrong.json()["errors"]["password"], ["The password isn't right."])
        User.objects.create_user("taken@example.com", self.password)
        taken = post(self.client, url, {"email": "taken@example.com", "password": self.password})
        self.assertIn("already registered", taken.json()["errors"]["email"][0])
        self.assertIn("email", post(self.client, url, {"email": "nonsense", "password": self.password}).json()["errors"])
        self.assertEqual(len(mail.outbox), 1)  # only the one after sign-up

        done = post(self.client, url, {"email": " Right@Example.com", "password": self.password})
        self.assertEqual(done.json(), {"email": "right@example.com"})
        self.assertEqual(mail.outbox[-1].to, ["right@example.com"])
        self.assertEqual(self.client.get("/api/site/").json()["user"]["email"], "right@example.com")  # still signed in
        self.assertEqual(post(self.client, "/api/auth/confirm-email/", old_link).status_code, 400)
        self.assertEqual(post(self.client, "/api/auth/confirm-email/", self._link()[1]).status_code, 200)

        # A confirmed address isn't changed here
        again = post(self.client, url, {"email": "other@example.com", "password": self.password})
        self.assertEqual(again.status_code, 409)

    def test_a_new_password_by_email_confirms_too(self):
        post(self.client, "/api/auth/password-reset/", {"email": "new@example.com"})
        uid, token = re.search(r"/accounts/reset/([^/]+)/([^/]+)/", mail.outbox[-1].body).groups()
        new = {"new_password1": "new-pass-12345!", "new_password2": "new-pass-12345!"}
        self.assertEqual(
            post(self.client, "/api/auth/password-reset/confirm/", {"uid": uid, "token": token, **new}).status_code, 200
        )
        self.user.refresh_from_db()
        self.assertIsNotNone(self.user.email_confirmed_at)

    def test_sending_again_is_limited_and_needs_the_account(self):
        url = "/api/auth/confirm-email/send/"
        self.assertEqual(post(self.client_class(), url).status_code, 401)
        answers = [post(self.client, url).status_code for _ in range(ratelimit.CONFIRM_ACCOUNT.attempts)]
        self.assertEqual(answers, [200] * (ratelimit.CONFIRM_ACCOUNT.attempts - 1) + [429])  # sign-up sent one
        self.assertEqual(len(mail.outbox), ratelimit.CONFIRM_ACCOUNT.attempts)

    def test_a_broken_mail_server_doesnt_stop_sign_up(self):
        with mock.patch("apps.accounts.confirmation.send_mail", side_effect=OSError("no route")), \
                self.assertLogs("apps.accounts.confirmation", "ERROR"):
            self._sign_up("second@example.com")
            self.assertEqual(post(self.client, "/api/auth/confirm-email/send/").status_code, 503)


@override_settings(SITE_URL="https://site.example.com")
class PasswordResetTests(TestCase):
    def setUp(self):
        cache.clear()  # rate limit counters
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


@override_settings(SITE_URL="https://site.example.com")
class RateLimitTests(TestCase):
    """Guessing passwords, creating accounts in bulk and flooding someone with reset emails stop
    after a few tries."""

    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user("member@example.com", "pass-12345-x")

    def _login(self, password, client=None, **extra):
        return post(client or self.client, "/api/auth/login/", {"email": "member@example.com", "password": password}, **extra)

    def test_wrong_passwords_lock_the_account_for_a_while(self):
        for _ in range(10):
            self.assertEqual(self._login("wrong").status_code, 400)
        locked = self._login("pass-12345-x", HTTP_X_LANGUAGE="ru")
        self.assertEqual(locked.status_code, 429)  # even the right password waits now
        self.assertIn("Слишком много попыток", locked.json()["detail"])
        self.assertTrue(int(locked["Retry-After"]) > 0)
        # The admin's sign-in form is behind the same lock
        admin = self.client.post("/admin/login/", {"username": "member@example.com", "password": "pass-12345-x"})
        self.assertEqual(admin.status_code, 200)  # the form again, not a redirect
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_a_right_password_clears_the_count(self):
        for _ in range(9):
            self._login("wrong")
        self.assertEqual(self._login("pass-12345-x").status_code, 200)
        post(self.client, "/api/auth/logout/")
        for _ in range(9):
            self.assertEqual(self._login("wrong").status_code, 400)

    def test_without_a_trusted_header_addresses_are_not_counted(self):
        """Behind the Next.js server every request comes from 127.0.0.1: counting it would lock everyone out."""
        for n in range(15):
            post(self.client, "/api/auth/login/", {"email": f"guess{n}@example.com", "password": "x"})
        self.assertEqual(self._login("pass-12345-x").status_code, 200)

    @override_settings(CLIENT_IP_HEADER="X-Real-IP")
    def test_one_address_guessing_many_accounts(self):
        for n in range(30):
            post(self.client, "/api/auth/login/", {"email": f"guess{n}@example.com", "password": "x"}, HTTP_X_REAL_IP="203.0.113.9")
        self.assertEqual(self._login("pass-12345-x", HTTP_X_REAL_IP="203.0.113.9").status_code, 429)
        self.assertEqual(self._login("pass-12345-x", client=Client(), HTTP_X_REAL_IP="198.51.100.7").status_code, 200)

    @override_settings(CLIENT_IP_HEADER="X-Real-IP")
    def test_sign_ups_from_one_address(self):
        for n in range(10):
            data = {"email": f"new{n}@example.com", "password1": "pass-12345-x!", "password2": "pass-12345-x!", "accept_terms": True}
            self.assertEqual(post(Client(), "/api/auth/signup/", data, HTTP_X_REAL_IP="203.0.113.9").status_code, 201)
        data = {"email": "new11@example.com", "password1": "pass-12345-x!", "password2": "pass-12345-x!", "accept_terms": True}
        self.assertEqual(post(Client(), "/api/auth/signup/", data, HTTP_X_REAL_IP="203.0.113.9").status_code, 429)

    def test_reset_emails_to_one_address_are_capped_quietly(self):
        for _ in range(5):
            resp = post(self.client, "/api/auth/password-reset/", {"email": "member@example.com"})
            self.assertEqual(resp.json(), {"sent": True})  # the same answer, so nothing is revealed
        self.assertEqual(len(mail.outbox), 3)

