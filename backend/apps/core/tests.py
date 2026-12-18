import json
import re

import polib
from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import translation

from apps.billing.models import Product
from apps.lookbooks.models import Lookbook
from apps.pages.models import Profile, Screenshot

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

