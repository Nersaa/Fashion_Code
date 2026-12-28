import json
import logging
import re
from datetime import datetime
from unittest import mock
from zoneinfo import ZoneInfo

import polib
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import DatabaseError
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from django.utils import translation

from apps.billing.models import Product
from apps.lookbooks.models import Lookbook
from apps.pages.models import Profile, Review, Screenshot

from .frontend import frontend_path, frontend_url
from .i18n import slugify_any

User = get_user_model()

MESSAGES_DIR = settings.BASE_DIR.parent / "frontend" / "messages"
# {name}, {count, plural, ...} and <link>…</link> in site texts
MARKS = re.compile(r"\{(\w+)[,}]|<(\w+)>")


class ApiLanguageTests(TestCase):
    """The site asks the API in the page's language (X-Language header or ?lang=)."""

    def setUp(self):
        Product.objects.create(name_en="Season", name_ru="Сезон", slug="season", kind=Product.Kind.PASS, price=29)

    def _name(self, **extra):
        return self.client.get("/api/products/season/", **extra).json()["product"]["name"]

    def test_header_and_query_parameter(self):
        self.assertEqual(self._name(HTTP_X_LANGUAGE="ru"), "Сезон")
        self.assertEqual(self.client.get("/api/products/season/?lang=ru").json()["product"]["name"], "Сезон")
        self.assertEqual(self._name(), "Season")

    def test_unknown_language_falls_back_to_english(self):
        self.assertEqual(self._name(HTTP_X_LANGUAGE="de"), "Season")

    def test_content_falls_back_to_a_filled_language(self):
        Lookbook.objects.create(
            title_en="Winter capsule", title_ru="Зимняя капсула", slug="winter", cover="c.gif",
            status=Lookbook.Status.APPROVED,
        )
        titles = {
            code: self.client.get("/api/looks/", HTTP_X_LANGUAGE=code).json()["results"][0]["title"]
            for code in ("en", "ru", "uk")
        }
        self.assertEqual(titles, {"en": "Winter capsule", "ru": "Зимняя капсула", "uk": "Winter capsule"})

    def test_admin_stays_english_after_an_api_call(self):
        self.client.get("/api/site/", HTTP_X_LANGUAGE="uk")
        resp = self.client.get("/admin/login/", HTTP_ACCEPT_LANGUAGE="ru")
        self.assertContains(resp, '<html lang="en"')


class ProfileTests(TestCase):
    def test_reading_the_profile_writes_nothing(self):
        self.assertEqual(self.client.get("/api/site/").status_code, 200)
        self.assertFalse(Profile.objects.exists())

    def test_profile_is_a_singleton(self):
        Profile(name_en="First").save()
        Profile(name_en="Second").save()
        self.assertEqual(Profile.objects.count(), 1)
        self.assertEqual(Profile.load().name_en, "Second")

    def test_stylist_profile_per_language(self):
        Profile(
            name_en="Anna", name_ru="Анна", instagram_url="https://www.instagram.com/anna_fashionstyle_/",
            about_en="First paragraph.\n\nSecond paragraph.",
        ).save()
        self.assertEqual(self.client.get("/api/site/", HTTP_X_LANGUAGE="ru").json()["profile"]["name"], "Анна")
        self.assertEqual(self.client.get("/api/site/", HTTP_X_LANGUAGE="uk").json()["profile"]["name"], "Anna")
        profile = self.client.get("/api/site/").json()["profile"]
        self.assertEqual(profile["instagram_handle"], "@anna_fashionstyle_")
        self.assertEqual(profile["about_paragraphs"], ["First paragraph.", "Second paragraph."])

    def test_screenshots_on_home(self):
        self.assertEqual(self.client.get("/api/home/").json()["reviews"], [])
        Screenshot.objects.create(kind=Screenshot.Kind.POST, image="screens/post.png", caption_en="Looks of the week")
        Screenshot.objects.create(kind=Screenshot.Kind.REVIEW, image="screens/review.png")
        Screenshot.objects.create(kind=Screenshot.Kind.REVIEW, image="screens/hidden.png", is_active=False)
        home = self.client.get("/api/home/").json()
        self.assertEqual([s["image"] for s in home["posts"]], ["/media/screens/post.png"])
        self.assertEqual(home["posts"][0]["caption"], "Looks of the week")
        self.assertEqual([s["image"] for s in home["reviews"]], ["/media/screens/review.png"])

    def test_quotes_on_home_only_with_consent(self):
        Review.objects.create(text_en="Not agreed yet")  # hidden until the box is ticked
        self.assertEqual(self.client.get("/api/home/").json()["quotes"], [])
        Review.objects.create(text_ru="Спасибо за образ!", author_ru="Имя", is_active=True)
        quotes = self.client.get("/api/home/", HTTP_X_LANGUAGE="uk").json()["quotes"]
        self.assertEqual([(q["text"], q["author"]) for q in quotes], [("Спасибо за образ!", "Имя")])

    @override_settings(SITE_SLOGAN="")
    def test_slogan_comes_in_the_language_of_the_page(self):
        slogans = [self.client.get("/api/site/", HTTP_X_LANGUAGE=code).json()["slogan"] for code in ("en", "ru", "uk")]
        self.assertEqual(slogans, [
            "The art of making an impression", "Искусство производить впечатление", "Мистецтво справляти враження",
        ])
        with override_settings(SITE_SLOGAN="My own"):
            self.assertEqual(self.client.get("/api/site/", HTTP_X_LANGUAGE="ru").json()["slogan"], "My own")


class FrontendLinkTests(SimpleTestCase):
    @override_settings(SITE_URL="https://site.example.com")
    def test_links_carry_the_language_and_a_trailing_slash(self):
        with translation.override("uk"):
            self.assertEqual(frontend_path("looks", "winter"), "/uk/looks/winter/")
            self.assertEqual(frontend_url("billing", "success"), "https://site.example.com/uk/billing/success/")
        with translation.override("de"):
            self.assertEqual(frontend_path(), "/en/")
        self.assertEqual(frontend_path("accounts", lang="ru"), "/ru/accounts/")


class TranslationTests(SimpleTestCase):
    def test_cyrillic_slugs(self):
        self.assertEqual(slugify_any("Зимова капсула: 12 речей"), "zimova-kapsula-12-rechey")
        self.assertEqual(slugify_any("Їжак і щука"), "yizhak-i-shchuka")

    def test_catalogs_are_complete(self):
        """Run `python manage.py i18n_sync` after changing texts, then translate what it lists."""
        for code in ("ru", "uk"):
            po = polib.pofile(str(settings.BASE_DIR / "locale" / code / "LC_MESSAGES" / "django.po"))
            missing = [e.msgid for e in po.untranslated_entries() + po.fuzzy_entries()]
            self.assertEqual(missing, [], f"{code}: untranslated strings")

    def test_site_texts_exist_in_every_language(self):
        """frontend/messages/{en,ru,uk}.json must have the same keys, none of them empty."""

        def flatten(data, prefix=""):
            for key, value in data.items():
                if isinstance(value, dict):
                    yield from flatten(value, f"{prefix}{key}.")
                else:
                    yield f"{prefix}{key}", value

        english = dict(flatten(json.loads((MESSAGES_DIR / "en.json").read_text("utf-8"))))
        for code in ("ru", "uk"):
            with self.subTest(code=code):
                other = dict(flatten(json.loads((MESSAGES_DIR / f"{code}.json").read_text("utf-8"))))
                self.assertEqual(sorted(set(english) ^ set(other)), [], "keys differ from en.json")
                self.assertEqual([k for k, v in other.items() if not str(v).strip()], [], "empty texts")
                # Placeholders like {name} and tags like <link> must survive the translation
                for key, text in english.items():
                    self.assertEqual(set(MARKS.findall(text)), set(MARKS.findall(other[key])), f"{code}: {key}")


@override_settings(ADMIN_2FA=True)
class AdminTwoStepTests(TestCase):
    """The admin asks for a code from an authenticator app after the password."""

    def setUp(self):
        from django.core.cache import cache

        cache.clear()
        self.staff = User.objects.create_user("stylist@example.com", "pass-12345-x", is_staff=True, is_superuser=True)

    def _password(self):
        return self.client.post("/admin/login/", {"username": "stylist@example.com", "password": "pass-12345-x"})

    def _code(self, device, offset=0):
        from django_otp.oath import totp

        return f"{totp(device.bin_key, step=device.step, t0=device.t0, digits=device.digits, drift=offset):06d}"

    def test_first_sign_in_adds_the_app_then_asks_for_codes(self):
        from django_otp.plugins.otp_totp.models import TOTPDevice

        self.assertRedirects(self._password(), "/admin/login/code/", fetch_redirect_response=False)
        # The password alone doesn't open the admin
        self.assertRedirects(self.client.get("/admin/"), "/admin/login/?next=/admin/", fetch_redirect_response=False)
        self.assertRedirects(self.client.get("/admin/login/"), "/admin/login/code/", fetch_redirect_response=False)

        page = self.client.get("/admin/login/code/")
        self.assertContains(page, 'class="otp-qr"')  # the QR code to scan
        device = TOTPDevice.objects.get(user=self.staff)
        self.assertFalse(device.confirmed)
        self.assertContains(self.client.post("/admin/login/code/", {"code": "000000"}), "This code")

        device.refresh_from_db()
        device.throttle_reset()
        done = self.client.post("/admin/login/code/", {"code": self._code(device)})
        self.assertRedirects(done, "/admin/", fetch_redirect_response=False)
        self.assertEqual(self.client.get("/admin/").status_code, 200)
        device.refresh_from_db()
        self.assertTrue(device.confirmed)

        # Next time: the code only, no QR
        self.client.post("/admin/logout/")
        self._password()
        again = self.client.get("/admin/login/code/")
        self.assertNotContains(again, 'class="otp-qr"')
        self.assertContains(again, "6-digit code")

    @override_settings(TELEGRAM_BOT_TOKEN="test-token", TELEGRAM_ALERTS_CHAT_ID="42")
    def test_the_owner_hears_of_each_sign_in(self):
        from django_otp.plugins.otp_totp.models import TOTPDevice

        sent = []
        with mock.patch("apps.core.alerts.threading.Thread", SyncThread), \
                mock.patch("apps.telegram.bot.call", lambda method, **params: sent.append(params)):
            self._password()
            self.client.get("/admin/login/code/")
            self.assertEqual(sent, [])  # the password alone isn't a sign-in
            device = TOTPDevice.objects.get(user=self.staff)
            self.client.post("/admin/login/code/", {"code": self._code(device)})
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0]["chat_id"], "42")
        self.assertIn("sign-in to the admin: stylist@example.com (authenticator app added)", sent[0]["text"])

    def test_someone_elses_next_address_is_ignored(self):
        from django_otp.plugins.otp_totp.models import TOTPDevice

        self._password()
        self.client.get("/admin/login/code/")
        device = TOTPDevice.objects.get(user=self.staff)
        done = self.client.post("/admin/login/code/", {"code": self._code(device), "next": "https://evil.example.com/"})
        self.assertRedirects(done, "/admin/", fetch_redirect_response=False)

    def test_a_member_never_reaches_the_code_step(self):
        User.objects.create_user("member@example.com", "pass-12345-x")
        resp = self.client.post("/admin/login/", {"username": "member@example.com", "password": "pass-12345-x"})
        self.assertEqual(resp.status_code, 200)  # the admin's own "not a staff account" message
        self.assertRedirects(self.client.get("/admin/login/code/"), "/admin/login/", fetch_redirect_response=False)

    def test_lost_phone(self):
        from io import StringIO

        from django.core.management import call_command
        from django_otp.plugins.otp_totp.models import TOTPDevice

        TOTPDevice.objects.create(user=self.staff, name="Phone", confirmed=True)
        out = StringIO()
        call_command("reset_2fa", "Stylist@Example.com", stdout=out)
        self.assertIn("1 authenticator", out.getvalue())
        self.assertFalse(TOTPDevice.objects.filter(user=self.staff).exists())

    def test_only_staff_learn_the_admin_address(self):
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get("/api/site/").json()["user"]["admin_url"], "/admin/")
        member = User.objects.create_user("member@example.com", "pass-12345-x")
        self.client.force_login(member)
        self.assertNotIn("admin_url", self.client.get("/api/site/").json()["user"])



class SyncThread:
    """Runs an alert's sending at once instead of in the background."""

    def __init__(self, target, args=(), daemon=None):
        self.target, self.args = target, args

    def start(self):
        self.target(*self.args)


@override_settings(TELEGRAM_BOT_TOKEN="test-token", TELEGRAM_ALERTS_CHAT_ID="42")
class OwnerAlertTests(TestCase):
    """Server errors reach the owner in Telegram, without flooding them."""

    def setUp(self):
        cache.clear()
        self.sent = []
        for target, fake in (("apps.core.alerts.threading.Thread", SyncThread),
                             ("apps.telegram.bot.call", lambda method, **params: self.sent.append(params))):
            patcher = mock.patch(target, fake)
            patcher.start()
            self.addCleanup(patcher.stop)

    def _page_error(self, path="/api/account/"):
        try:
            raise ValueError("something broke")
        except ValueError:
            logging.getLogger("django.request").error(
                "Internal Server Error: %s", path, exc_info=True, extra={"request": RequestFactory().get(path)}
            )

    def test_a_page_error_is_reported_once_per_quarter_hour(self):
        self._page_error()
        self._page_error()
        self.assertEqual(len(self.sent), 1)
        self.assertIn("GET /api/account/", self.sent[0]["text"])
        self.assertIn("ValueError: something broke", self.sent[0]["text"])
        self._page_error("/api/products/")  # another place: reported too
        self.assertEqual(len(self.sent), 2)

    def test_a_failed_job_is_reported(self):
        from apps.core.management.commands.run_schedule import Job, run_job

        with mock.patch("apps.core.management.commands.run_schedule.call_command", side_effect=RuntimeError("no")):
            self.assertFalse(run_job(Job("mono_sync", hour=4, minute=0)))
        self.assertIn("RuntimeError: no", self.sent[0]["text"])

    @override_settings(TELEGRAM_ALERTS_CHAT_ID="")
    def test_nothing_is_sent_without_the_chat(self):
        self._page_error()
        self.assertEqual(self.sent, [])


class HealthTests(TestCase):
    def test_ok_while_the_database_answers(self):
        resp = self.client.get("/api/health/")
        self.assertEqual((resp.status_code, resp.json()), (200, {"status": "ok"}))
        self.assertEqual(resp["Cache-Control"], "no-store")

    def test_503_when_it_doesnt(self):
        from apps.api import views

        with mock.patch.object(views, "connection") as connection:
            connection.cursor.side_effect = DatabaseError("down")
            resp = self.client.get("/api/health/")
        self.assertEqual((resp.status_code, resp.json()), (503, {"status": "error"}))


class ScheduleTests(SimpleTestCase):
    """manage.py run_schedule: when each job runs next."""

    def test_next_runs(self):
        from apps.core.management.commands.run_schedule import Job

        zone = ZoneInfo("Europe/Warsaw")
        hourly, nightly = Job("telegram_cleanup", minute=5), Job("mono_sync", hour=4, minute=0)
        at = lambda d, h, m: datetime(2026, 12, d, h, m, tzinfo=zone)  # noqa: E731
        self.assertEqual(hourly.next_run(at(21, 10, 4)), at(21, 10, 5))
        self.assertEqual(hourly.next_run(at(21, 10, 5)), at(21, 11, 5))
        self.assertEqual(hourly.next_run(at(21, 23, 30)), at(22, 0, 5))
        self.assertEqual(nightly.next_run(at(21, 3, 59)), at(21, 4, 0))
        self.assertEqual(nightly.next_run(at(21, 4, 0)), at(22, 4, 0))
