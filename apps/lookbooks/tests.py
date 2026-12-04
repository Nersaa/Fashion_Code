import io
import shutil
import tempfile
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.files.base import ContentFile
from django.core.files.storage import FileSystemStorage
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone, translation

from apps.accounts.models import EDITOR_GROUP
from apps.billing.models import Product, Subscription

from .models import ItemClick, Lookbook, LookItem

User = get_user_model()
TMP = tempfile.mkdtemp()
GIF = b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff!\xf9\x04\x01\x00\x00\x00\x00,\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;"

STORAGES_TMP = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage", "OPTIONS": {"location": f"{TMP}/media"}},
    "private": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
        "OPTIONS": {"location": f"{TMP}/private", "base_url": "/private-media/"},
    },
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}


class TempPrivateStorageMixin:
    """The field storage is bound when the model is imported, so tests swap it by hand.
    Also pins English, so links to the site get /en/ whatever an earlier test requested."""

    def setUp(self):
        translation.activate("en")
        self.addCleanup(translation.deactivate)
        super().setUp()

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        field = LookItem._meta.get_field("image")
        cls._orig_storage = field.storage
        field.storage = FileSystemStorage(location=f"{TMP}/private", base_url="/private-media/")

    @classmethod
    def tearDownClass(cls):
        LookItem._meta.get_field("image").storage = cls._orig_storage
        super().tearDownClass()
        shutil.rmtree(TMP, ignore_errors=True)


@override_settings(STORAGES=STORAGES_TMP, EDITOR_AUTOPUBLISH=False)
class LookbookAccessTests(TempPrivateStorageMixin, TestCase):
    """Free looks are open to everyone. Smart and Premium looks live in the Telegram groups:
    the site shows them only as a teaser, even to subscribers; only staff see the pieces."""

    def setUp(self):
        super().setUp()
        product = Product.objects.create(
            name_en="Smart", slug="smart", kind=Product.Kind.SUBSCRIPTION, club_tier=Product.ClubTier.SMART, price=9,
        )
        self.subscriber = User.objects.create_user("member@example.com", "pass-12345-x")
        Subscription.objects.create(
            user=self.subscriber, product=product, stripe_subscription_id="sub_x", status="active",
            current_period_end=timezone.now() + timedelta(days=10),
        )
        self.stranger = User.objects.create_user("stranger@example.com", "pass-12345-x")
        self.staff = User.objects.create_user("editor@example.com", "pass-12345-x", is_staff=True)
        self.locked = self._look("locked", tier=Lookbook.Tier.SMART)
        self.free = self._look("open", tier=Lookbook.Tier.FREE)
        self.draft = self._look("draft", tier=Lookbook.Tier.FREE, status=Lookbook.Status.PENDING)
        self.item = self._item(self.locked, "Wool coat", "https://shop.example.com/coat")

    def _look(self, slug, tier, status=Lookbook.Status.APPROVED):
        lb = Lookbook(slug=slug, title_en=f"{slug.title()} look", tier=tier, status=status)
        lb.cover.save(f"{slug}.gif", ContentFile(GIF), save=False)
        lb.save()
        return lb

    def _item(self, lookbook, title, url):
        item = LookItem(lookbook=lookbook, title_en=title, shop="COS", price=99, url=url)
        item.image.save("x.gif", ContentFile(GIF), save=False)
        item.save()
        return item

    def _slugs(self, url):
        return [look["slug"] for look in self.client.get(url).json()["results"]]

    def _detail(self, lookbook):
        return self.client.get(f"/api/looks/{lookbook.slug}/")

    def test_catalog_hides_unpublished(self):
        self.assertEqual(sorted(self._slugs("/api/looks/")), ["locked", "open"])
        self.assertEqual(self._detail(self.draft).status_code, 404)

    def test_free_filter(self):
        self.assertEqual(self._slugs("/api/looks/?access=free"), ["open"])

    def test_locked_look_is_a_teaser_even_for_subscribers(self):
        for user in (None, self.stranger, self.subscriber):
            with self.subTest(user=user):
                if user:
                    self.client.force_login(user)
                resp = self._detail(self.locked)
                data = resp.json()
                self.assertFalse(data["can_see"])
                self.assertEqual(data["items"], [])
                self.assertEqual(data["look"]["items_count"], 1)
                self.assertEqual(data["look"]["tier_label"], "Smart")
                # Nothing to scrape: no pieces, shop links or private photos in the answer
                self.assertNotContains(resp, "Wool coat")
                self.assertNotContains(resp, self.item.get_go_url())
                self.assertNotContains(resp, "/private-media/")

    def test_staff_sees_locked_pieces(self):
        self.client.force_login(self.staff)
        data = self._detail(self.locked).json()
        self.assertTrue(data["can_see"])
        self.assertEqual([(i["title"], i["go_url"]) for i in data["items"]], [("Wool coat", self.item.get_go_url())])

    def test_go_redirect_for_locked_look_points_to_the_club(self):
        self.client.force_login(self.subscriber)
        resp = self.client.get(self.item.get_go_url())
        self.assertRedirects(resp, "/en/looks/locked/#join", fetch_redirect_response=False)
        self.assertEqual(ItemClick.objects.count(), 0)

    def test_free_look_open_for_everyone_and_counts_clicks(self):
        free_item = self._item(self.free, "White shirt", "https://shop.example.com/shirt")
        data = self._detail(self.free).json()
        self.assertTrue(data["can_see"])
        self.assertEqual(data["items"][0]["title"], "White shirt")
        self.assertEqual(data["items"][0]["image"], free_item.image.url)
        self.assertEqual(self.client.get(free_item.image.url).status_code, 200)

        self.client.force_login(self.stranger)
        resp = self.client.get(free_item.get_go_url())
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp["Location"], "https://shop.example.com/shirt")
        free_item.refresh_from_db()
        self.assertEqual(free_item.clicks_count, 1)
        self.assertEqual(ItemClick.objects.get().user, self.stranger)

    def test_staff_clicks_are_not_counted(self):
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(self.item.get_go_url())["Location"], "https://shop.example.com/coat")
        self.assertEqual(ItemClick.objects.count(), 0)

    def test_private_images_protected(self):
        url = self.item.image.url
        self.assertTrue(url.startswith("/private-media/"))
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(self.subscriber)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.get("/private-media/items/nope.gif").status_code, 404)

    def test_staff_previews_pending(self):
        self.client.force_login(self.staff)
        look = self._detail(self.draft).json()["look"]
        self.assertFalse(look["is_published"])
        self.assertEqual(look["status_label"], "In review")

    def test_home_shows_free_looks_and_locked_teasers(self):
        resp = self.client.get("/api/home/")
        home = resp.json()
        self.assertEqual([look["slug"] for look in home["open_looks"]], ["open"])
        self.assertEqual([(look["slug"], look["is_locked"]) for look in home["locked_looks"]], [("locked", True)])
        self.assertNotContains(resp, "Wool coat")
        self.assertNotContains(resp, "Draft look")

    def test_page_addresses_lead_to_the_site(self):
        self.assertEqual(self.free.get_absolute_url(), "/en/looks/open/")


@override_settings(STORAGES=STORAGES_TMP, EDITOR_AUTOPUBLISH=False)
class ModerationAdminTests(TempPrivateStorageMixin, TestCase):
    def setUp(self):
        super().setUp()
        call_command("setup_roles", stdout=io.StringIO())
        self.editor = User.objects.create_user("editor@example.com", "pass-12345-x", is_staff=True)
        self.editor.groups.add(Group.objects.get(name=EDITOR_GROUP))
        self.admin = User.objects.create_superuser("admin@example.com", "pass-12345-x")

    def _post_new(self, send, **fields):
        data = {
            "title_en": "New one", "title_ru": "", "title_uk": "", "slug": "new-one",
            "description_en": "", "description_ru": "", "description_uk": "",
            "season": "all", "tier": "smart", "cover": ContentFile(GIF, name="c.gif"),
            "items-TOTAL_FORMS": "0", "items-INITIAL_FORMS": "0", "items-MIN_NUM_FORMS": "0", "items-MAX_NUM_FORMS": "1000",
        }
        data.update(fields)
        if send:
            data["send_to_review"] = "on"
        return self.client.post(reverse("admin:lookbooks_lookbook_add"), data)

    def test_editor_cannot_publish_directly(self):
        self.client.force_login(self.editor)
        resp = self._post_new(send=True)
        self.assertEqual(resp.status_code, 302, getattr(resp, "context", None) and resp.context["adminform"].form.errors)
        lb = Lookbook.objects.get(slug="new-one")
        self.assertEqual(lb.status, Lookbook.Status.PENDING)
        self.assertEqual(lb.created_by, self.editor)

    def test_editor_draft_without_review(self):
        self.client.force_login(self.editor)
        self._post_new(send=False)
        self.assertEqual(Lookbook.objects.get(slug="new-one").status, Lookbook.Status.DRAFT)

    def test_slug_generated_from_any_language(self):
        self.client.force_login(self.editor)
        self._post_new(send=False, title_en="", title_uk="Зимова капсула", slug="")
        self.assertEqual(Lookbook.objects.get().slug, "zimova-kapsula")

    def test_title_required_in_one_language(self):
        self.client.force_login(self.editor)
        resp = self._post_new(send=False, title_en="", slug="")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Fill in the title in at least one language.")
        self.assertFalse(Lookbook.objects.exists())

    def test_admin_stays_english(self):
        self.client.force_login(self.admin)
        self.client.cookies["django_language"] = "uk"
        resp = self.client.get(reverse("admin:lookbooks_lookbook_changelist"), HTTP_ACCEPT_LANGUAGE="ru")
        self.assertContains(resp, '<html lang="en"')
        self.assertContains(resp, "Select look to change")

    def test_editor_has_no_approve_action(self):
        self.client.force_login(self.editor)
        resp = self.client.get(reverse("admin:lookbooks_lookbook_changelist"))
        self.assertNotContains(resp, 'value="approve"')

    def test_admin_approves(self):
        lb = Lookbook.objects.create(slug="x", title_en="X", status=Lookbook.Status.PENDING, cover="c.gif")
        self.client.force_login(self.admin)
        self.client.post(
            reverse("admin:lookbooks_lookbook_changelist"),
            {"action": "approve", "_selected_action": [lb.pk]},
        )
        lb.refresh_from_db()
        self.assertEqual(lb.status, Lookbook.Status.APPROVED)
        self.assertIsNotNone(lb.published_at)
