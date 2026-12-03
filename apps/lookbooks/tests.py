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
from django.utils import timezone

from apps.accounts.models import EDITOR_GROUP
from apps.billing.models import Order, Product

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
    """Хранилище поля задаётся при импорте модели, поэтому в тестах подменяем его вручную."""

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

    def setUp(self):
        self.product = Product.objects.create(name="Сезон", slug="season", kind=Product.Kind.PASS, price=29, access_days=92)
        self.buyer = User.objects.create_user("buyer@example.com", "pass-12345-x")
        self.stranger = User.objects.create_user("stranger@example.com", "pass-12345-x")
        Order.objects.create(
            user=self.buyer, product=self.product, stripe_checkout_session_id="cs_x",
            status=Order.Status.PAID, access_until=timezone.now() + timedelta(days=10),
        )
        self.premium = self._lookbook("premium", premium=True)
        self.free = self._lookbook("free", premium=False)
        self.draft = self._lookbook("draft", premium=True, status=Lookbook.Status.PENDING)
        self.item = self._item(self.premium, "Пальто", "https://shop.example.com/coat")

    def _lookbook(self, slug, premium, status=Lookbook.Status.APPROVED):
        lb = Lookbook(slug=slug, title=slug.title(), is_premium=premium, status=status)
        lb.cover.save(f"{slug}.gif", ContentFile(GIF), save=False)
        lb.save()
        return lb

    def _item(self, lookbook, title, url):
        item = LookItem(lookbook=lookbook, title=title, shop="COS", price=99, url=url)
        item.image.save("x.gif", ContentFile(GIF), save=False)
        item.save()
        return item

    def test_catalog_hides_unpublished(self):
        resp = self.client.get(reverse("lookbooks:list"))
        self.assertContains(resp, "Premium")
        self.assertNotContains(resp, "Draft")
        self.assertEqual(self.client.get(self.draft.get_absolute_url()).status_code, 404)

    def test_premium_items_hidden_without_access(self):
        for user in (None, self.stranger):
            if user:
                self.client.force_login(user)
            resp = self.client.get(self.premium.get_absolute_url())
            self.assertContains(resp, 'id="paywall"')
            self.assertNotContains(resp, "Пальто")
            self.assertNotContains(resp, self.item.get_go_url())
            self.assertNotContains(resp, "/private-media/")

    def test_premium_items_visible_with_access(self):
        self.client.force_login(self.buyer)
        resp = self.client.get(self.premium.get_absolute_url())
        self.assertNotContains(resp, 'id="paywall"')
        self.assertContains(resp, "Пальто")
        self.assertContains(resp, self.item.get_go_url())

    def test_access_expires(self):
        Order.objects.update(access_until=timezone.now() - timedelta(minutes=1))
        self.client.force_login(self.buyer)
        self.assertContains(self.client.get(self.premium.get_absolute_url()), 'id="paywall"')

    def test_go_redirect_requires_access_and_counts_clicks(self):
        resp = self.client.get(self.item.get_go_url())
        self.assertRedirects(resp, f"{self.premium.get_absolute_url()}#paywall", fetch_redirect_response=False)
        self.assertEqual(ItemClick.objects.count(), 0)

        self.client.force_login(self.buyer)
        resp = self.client.get(self.item.get_go_url())
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp["Location"], "https://shop.example.com/coat")
        self.item.refresh_from_db()
        self.assertEqual(self.item.clicks_count, 1)
        self.assertEqual(ItemClick.objects.get().user, self.buyer)

    def test_free_lookbook_open_for_everyone(self):
        free_item = self._item(self.free, "Рубашка", "https://shop.example.com/shirt")
        self.assertContains(self.client.get(self.free.get_absolute_url()), "Рубашка")
        self.assertEqual(self.client.get(free_item.get_go_url()).status_code, 302)
        self.assertEqual(self.client.get(free_item.image.url).status_code, 200)

    def test_private_images_protected(self):
        url = self.item.image.url
        self.assertTrue(url.startswith("/private-media/"))
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(self.stranger)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.get("/private-media/items/nope.gif").status_code, 404)

    def test_staff_previews_pending(self):
        staff = User.objects.create_user("editor@example.com", "pass-12345-x", is_staff=True)
        self.client.force_login(staff)
        resp = self.client.get(self.draft.get_absolute_url())
        self.assertContains(resp, "Этот лукбук видите только вы")


@override_settings(STORAGES=STORAGES_TMP, EDITOR_AUTOPUBLISH=False)
class ModerationAdminTests(TempPrivateStorageMixin, TestCase):
    def setUp(self):
        call_command("setup_roles", stdout=io.StringIO())
        self.editor = User.objects.create_user("editor@example.com", "pass-12345-x", is_staff=True)
        self.editor.groups.add(Group.objects.get(name=EDITOR_GROUP))
        self.admin = User.objects.create_superuser("admin@example.com", "pass-12345-x")

    def _post_new(self, send):
        data = {
            "title": "Новый", "slug": "novyj", "description": "", "season": "all", "is_premium": "on",
            "cover": ContentFile(GIF, name="c.gif"),
            "items-TOTAL_FORMS": "0", "items-INITIAL_FORMS": "0", "items-MIN_NUM_FORMS": "0", "items-MAX_NUM_FORMS": "1000",
        }
        if send:
            data["send_to_review"] = "on"
        return self.client.post(reverse("admin:lookbooks_lookbook_add"), data)

    def test_editor_cannot_publish_directly(self):
        self.client.force_login(self.editor)
        resp = self._post_new(send=True)
        self.assertEqual(resp.status_code, 302, getattr(resp, "context", None) and resp.context["adminform"].form.errors)
        lb = Lookbook.objects.get(slug="novyj")
        self.assertEqual(lb.status, Lookbook.Status.PENDING)
        self.assertEqual(lb.created_by, self.editor)

    def test_editor_draft_without_review(self):
        self.client.force_login(self.editor)
        self._post_new(send=False)
        self.assertEqual(Lookbook.objects.get(slug="novyj").status, Lookbook.Status.DRAFT)

    def test_editor_has_no_approve_action(self):
        self.client.force_login(self.editor)
        resp = self.client.get(reverse("admin:lookbooks_lookbook_changelist"))
        self.assertNotContains(resp, 'value="approve"')

    def test_admin_approves(self):
        lb = Lookbook.objects.create(slug="x", title="X", status=Lookbook.Status.PENDING, cover="c.gif")
        self.client.force_login(self.admin)
        self.client.post(
            reverse("admin:lookbooks_lookbook_changelist"),
            {"action": "approve", "_selected_action": [lb.pk]},
        )
        lb.refresh_from_db()
        self.assertEqual(lb.status, Lookbook.Status.APPROVED)
        self.assertIsNotNone(lb.published_at)
