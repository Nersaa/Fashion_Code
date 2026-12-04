from decimal import Decimal

import polib
from django.conf import settings
from django.test import SimpleTestCase, TestCase
from django.utils import translation
from django.utils.translation import ngettext

from apps.lookbooks.models import Lookbook
from apps.pages.models import Profile, Screenshot

from .i18n import slugify_any
from .templatetags.site_tags import money


class LanguageRoutingTests(TestCase):
    def test_root_follows_browser_language(self):
        resp = self.client.get("/", HTTP_ACCEPT_LANGUAGE="uk")
        self.assertRedirects(resp, "/uk/", fetch_redirect_response=False)

    def test_home_in_every_language(self):
        for code, text in (
            ("en", "Not just about fashion. About you."),
            ("ru", "Не просто про моду. Про тебя."),
            ("uk", "Не просто про моду. Про тебе."),
        ):
            with self.subTest(code=code):
                resp = self.client.get(f"/{code}/")
                self.assertContains(resp, f'<html lang="{code}">')
                self.assertContains(resp, text)

    def test_switcher_keeps_the_current_page(self):
        resp = self.client.post("/i18n/setlang/", {"language": "uk", "next": "/en/looks/"})
        self.assertRedirects(resp, "/uk/looks/", fetch_redirect_response=False)
        self.assertEqual(resp.cookies[settings.LANGUAGE_COOKIE_NAME].value, "uk")

    def test_content_falls_back_to_a_filled_language(self):
        Lookbook.objects.create(
            title_en="Winter capsule", title_ru="Зимняя капсула", slug="winter", cover="c.gif",
            status=Lookbook.Status.APPROVED,
        )
        self.assertContains(self.client.get("/ru/looks/"), "Зимняя капсула")
        self.assertContains(self.client.get("/uk/looks/"), "Winter capsule")
        self.assertContains(self.client.get("/en/looks/"), "Winter capsule")

    def test_legal_pages_in_every_language(self):
        for code in ("en", "ru", "uk"):
            for page in ("terms", "privacy", "refunds", "cookies"):
                with self.subTest(code=code, page=page):
                    self.assertEqual(self.client.get(f"/{code}/{page}/").status_code, 200)


class ProfileTests(TestCase):
    def test_reading_the_profile_writes_nothing(self):
        self.assertEqual(self.client.get("/en/").status_code, 200)
        self.assertFalse(Profile.objects.exists())

    def test_profile_is_a_singleton(self):
        Profile(name_en="First").save()
        Profile(name_en="Second").save()
        self.assertEqual(Profile.objects.count(), 1)
        self.assertEqual(Profile.load().name_en, "Second")

    def test_stylist_name_per_language(self):
        Profile(
            name_en="Anna", name_ru="Анна", instagram_url="https://www.instagram.com/anna_fashionstyle_/",
            about_en="First paragraph.\n\nSecond paragraph.",
        ).save()
        self.assertContains(self.client.get("/ru/"), "Анна, стилист")
        self.assertContains(self.client.get("/uk/"), "Anna, стиліст")  # no Ukrainian spelling: falls back
        resp = self.client.get("/en/")
        self.assertContains(resp, "@anna_fashionstyle_")
        self.assertContains(resp, "Second paragraph.")

    def test_screenshots_on_home(self):
        resp = self.client.get("/en/")
        self.assertNotContains(resp, 'id="reviews"')
        Screenshot.objects.create(kind=Screenshot.Kind.POST, image="screens/post.png", caption_en="Looks of the week")
        Screenshot.objects.create(kind=Screenshot.Kind.REVIEW, image="screens/review.png")
        Screenshot.objects.create(kind=Screenshot.Kind.REVIEW, image="screens/hidden.png", is_active=False)
        resp = self.client.get("/en/")
        self.assertContains(resp, "/media/screens/post.png")
        self.assertContains(resp, 'id="reviews"')
        self.assertContains(resp, "/media/screens/review.png")
        self.assertNotContains(resp, "/media/screens/hidden.png")


class TranslationHelpersTests(SimpleTestCase):
    def test_cyrillic_slugs(self):
        self.assertEqual(slugify_any("Зимова капсула: 12 речей"), "zimova-kapsula-12-rechey")
        self.assertEqual(slugify_any("Їжак і щука"), "yizhak-i-shchuka")

    def test_money_format_follows_language(self):
        with translation.override("en"):
            self.assertEqual(money(Decimal("29.50")), "29.50 €")
        with translation.override("uk"):
            self.assertEqual(money(Decimal("29.50")), "29,50 €")
            self.assertEqual(money(Decimal("90.00"), "UAH"), "90 ₴")

    def test_plural_forms(self):
        cases = {"ru": {1: "1 вещь", 3: "3 вещи", 5: "5 вещей", 21: "21 вещь"}, "uk": {1: "1 річ", 4: "4 речі", 11: "11 речей"}}
        for code, expected in cases.items():
            with translation.override(code):
                for n, text in expected.items():
                    self.assertEqual(ngettext("%(counter)s piece", "%(counter)s pieces", n) % {"counter": n}, text)

    def test_catalogs_are_complete(self):
        """Run `python manage.py i18n_sync` after changing texts, then translate what it lists."""
        for code in ("ru", "uk"):
            po = polib.pofile(str(settings.BASE_DIR / "locale" / code / "LC_MESSAGES" / "django.po"))
            missing = [e.msgid for e in po.untranslated_entries() + po.fuzzy_entries()]
            self.assertEqual(missing, [], f"{code}: untranslated strings")
