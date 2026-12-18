import io

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import translation

from apps.accounts.models import EDITOR_GROUP
from apps.billing.models import Product

from .models import Profile, Screenshot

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

    def test_plans_are_for_the_owner_only(self):
        product = Product.objects.create(name_en="Smart", slug="smart", kind=Product.Kind.SUBSCRIPTION, price=9)
        self.client.force_login(self.owner)
        self.assertContains(self.client.get(reverse("admin:billing_product_changelist")), "Smart")
        self.assertContains(self.client.get(reverse("admin:billing_product_change", args=[product.pk])), 'name="coming_soon"')
        self.client.force_login(self.editor)
        self.assertEqual(self.client.get(reverse("admin:billing_product_changelist")).status_code, 403)
