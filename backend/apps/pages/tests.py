import io
from pathlib import Path
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import translation

from apps.accounts.models import EDITOR_GROUP
from apps.billing.models import Product
from apps.lookbooks.models import Lookbook

from .content import PRODUCTS
from .models import Profile, Review, Screenshot

User = get_user_model()


@override_settings(ADMIN_2FA=False)  # the code step has its own tests (core)
class AdminSmokeTests(TestCase):
    """The admin pages for the stylist's content open for the owner and the editor."""

    def setUp(self):
        translation.activate("en")
        self.addCleanup(translation.deactivate)
        call_command("setup_roles", stdout=io.StringIO())
        self.owner = User.objects.create_superuser("owner@example.com", "pass-12345-x")
        self.editor = User.objects.create_user("editor@example.com", "pass-12345-x", is_staff=True)
        self.editor.groups.add(Group.objects.get(name=EDITOR_GROUP))

    def test_profile_opens_the_single_record(self):
        self.client.force_login(self.owner)
        changelist = reverse("admin:pages_profile_changelist")
        self.assertRedirects(self.client.get(changelist), reverse("admin:pages_profile_add"))
        profile = Profile(name_en="Anna")
        profile.save()
        self.assertRedirects(self.client.get(changelist), reverse("admin:pages_profile_change", args=[profile.pk]))
        resp = self.client.get(reverse("admin:pages_profile_change", args=[profile.pk]))
        self.assertContains(resp, "Links in the footer")
        self.assertNotContains(resp, "deletelink")
        self.assertEqual(self.client.get(reverse("admin:pages_profile_add")).status_code, 403)

    def test_editor_can_fill_in_the_profile_on_a_fresh_install(self):
        self.client.force_login(self.editor)
        self.assertEqual(self.client.get(reverse("admin:pages_profile_add")).status_code, 200)

    def test_screenshots_list(self):
        Screenshot.objects.create(kind=Screenshot.Kind.REVIEW, image="screens/review.png")
        for user in (self.owner, self.editor):
            with self.subTest(user=user.email):
                self.client.force_login(user)
                resp = self.client.get(reverse("admin:pages_screenshot_changelist"))
                self.assertContains(resp, "/media/screens/review.png")

    def test_reviews_list(self):
        Review.objects.create(text_en="Loved it", author_en="Kate")
        for user in (self.owner, self.editor):
            with self.subTest(user=user.email):
                self.client.force_login(user)
                self.assertContains(self.client.get(reverse("admin:pages_review_changelist")), "Loved it")

    def test_plans_are_for_the_owner_only(self):
        product = Product.objects.create(name_en="Smart", slug="smart", kind=Product.Kind.SUBSCRIPTION, price=9)
        self.client.force_login(self.owner)
        self.assertContains(self.client.get(reverse("admin:billing_product_changelist")), "Smart")
        self.assertContains(self.client.get(reverse("admin:billing_product_change", args=[product.pk])), 'name="coming_soon"')
        self.client.force_login(self.editor)
        self.assertEqual(self.client.get(reverse("admin:billing_product_changelist")).status_code, 403)


class LoadContentTests(TestCase):
    """`load_content`: the plans and texts from content.py reach a database that already has others."""

    def _run(self, *args):
        out = io.StringIO()
        call_command("load_content", *args, stdout=out)
        return out.getvalue()

    def setUp(self):
        Product.objects.create(slug="smart", kind=Product.Kind.SUBSCRIPTION, name_en="Smart", price=9)
        self.old = Product.objects.create(slug="personal", kind=Product.Kind.PERSONAL, name_en="Personal", price=250)
        self.other = Product.objects.create(slug="my-own", kind=Product.Kind.SERVICE, name_en="Added in the admin", price=20)
        Profile(name_en="Anna", email="hello@example.com", seller_name="FOP", photo="profile/own.jpg").save()

    def test_without_apply_nothing_is_written(self):
        self.assertIn("~ plan smart", self._run())
        self.assertEqual(Product.objects.count(), 3)
        self.assertEqual(Product.objects.get(slug="smart").price, 9)
        self.assertTrue(Product.objects.get(slug="personal").is_active)

    def test_apply_updates_hides_and_keeps_the_rest(self):
        self._run("--apply")
        self.assertEqual(set(Product.objects.filter(is_active=True).values_list("slug", flat=True)),
                         {p["slug"] for p in PRODUCTS} | {"my-own"})
        self.assertFalse(Product.objects.get(pk=self.old.pk).is_active)  # hidden, orders still point to it
        self.assertEqual(Product.objects.get(slug="smart").price, 15)
        profile = Profile.load()
        self.assertEqual(profile.name_ru, "Анна Туманян")
        self.assertEqual((profile.email, profile.seller_name, profile.photo.name), ("hello@example.com", "FOP", "profile/own.jpg"))
        self.assertIn("up to date", self._run("--apply"))

    def test_texts_are_filled_in_for_every_language(self):
        self._run("--apply")
        for plan in Product.objects.exclude(slug__in=["my-own", "personal"]):
            for name in ("name", "tagline"):
                for code in ("en", "ru", "uk"):
                    self.assertTrue(getattr(plan, f"{name}_{code}"), f"{plan.slug} {name}_{code}")
            self.assertEqual(len({len(getattr(plan, f"features_{c}").splitlines()) for c in ("en", "ru", "uk")}), 1)
            plan.full_clean()

    def test_client_screenshots_come_from_the_folder(self):
        with TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media):
            folder = Path(media, "screens", "reviews")
            folder.mkdir(parents=True)
            for name in ("review-02.jpg", "review-01.jpg", "notes.txt"):
                (folder / name).write_bytes(b"x")
            sample = Screenshot.objects.create(kind=Screenshot.Kind.REVIEW, image="screens/2026/12/sample-review-0.png")
            self._run("--apply")
            shown = Screenshot.objects.filter(kind=Screenshot.Kind.REVIEW, is_active=True)
            self.assertEqual([s.image.name for s in shown], ["screens/reviews/review-01.jpg", "screens/reviews/review-02.jpg"])
            sample.refresh_from_db()
            self.assertFalse(sample.is_active)
            shown.filter(image__endswith="02.jpg").update(is_active=False)  # hidden in the admin
            self.assertIn("up to date", self._run("--apply"))
            self.assertEqual(shown.all().count(), 1)

    def test_retired_demo_looks_leave_the_site(self):
        old = Lookbook.objects.create(title_en="Basics", slug="wardrobe-basics", cover="c.jpg", status=Lookbook.Status.APPROVED)
        own = Lookbook.objects.create(title_en="Own", slug="own", cover="c.jpg", status=Lookbook.Status.APPROVED)
        self._run("--apply")
        old.refresh_from_db()
        own.refresh_from_db()
        self.assertEqual((old.status, own.status), (Lookbook.Status.DRAFT, Lookbook.Status.APPROVED))
