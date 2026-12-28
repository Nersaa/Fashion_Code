"""
Writes the plans, services and the stylist's texts from apps/pages/content.py into the database.

    python manage.py load_content            # shows what would change
    python manage.py load_content --apply    # writes it

Existing plans get the names, texts and prices from the file, so changes made to them in the admin
are lost. Plans that are no longer sold are hidden, not deleted. New screenshots in
backend/media/screens/reviews/ are added to the reviews, and the grey samples there are hidden.
Three demo looks go back to drafts. Other looks, photos and reviews that are already there,
the seller's details, the contact email and orders are left alone.
"""
from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.billing.models import Product
from apps.lookbooks.models import Lookbook
from apps.pages.content import PHOTOS, PRODUCTS, PROFILE, RETIRED, RETIRED_LOOKS, REVIEWS, fields
from apps.pages.models import Profile, Screenshot

# What a plan has unless content.py says otherwise
PLAN_DEFAULTS = {
    "price_from": False, "coming_soon": False, "is_active": True, "is_featured": False, "opens_style_test": False,
}


class Command(BaseCommand):
    help = "Updates the plans, services and the stylist's texts from apps/pages/content.py."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="Write the changes (without it they are only shown)")

    @transaction.atomic
    def handle(self, *args, **options):
        self.apply = options["apply"]
        changes = sum(self._plan(data) for data in PRODUCTS) + self._retired()
        changes += self._looks() + self._profile() + self._reviews()
        if not changes:
            self.stdout.write(self.style.SUCCESS("Everything is up to date."))
        elif self.apply:
            self.stdout.write(self.style.SUCCESS("The content is loaded."))
        else:
            self.stdout.write(self.style.WARNING("Nothing is written yet. Run it again with --apply."))

    def _save(self, obj, values, label):
        """Sets the values that differ; returns 1 if there were any."""
        changed = [name for name, value in values.items() if obj.pk is None or getattr(obj, name) != value]
        if not changed:
            return 0
        self.stdout.write(f"+ {label}" if obj.pk is None else f"~ {label}: {', '.join(changed)}")
        for name, value in values.items():
            setattr(obj, name, value)
        if self.apply:
            obj.save()
        return 1

    def _plan(self, data):
        values = {**PLAN_DEFAULTS, **fields(data)}
        slug = values.pop("slug")
        plan = Product.objects.filter(slug=slug).first() or Product(slug=slug)
        return self._save(plan, values, f"plan {slug}, {data['price']} €")

    def _retired(self):
        plans = Product.objects.filter(slug__in=RETIRED, is_active=True)
        slugs = list(plans.values_list("slug", flat=True))
        for slug in slugs:
            self.stdout.write(f"- plan {slug}: hidden")
        if self.apply:
            plans.update(is_active=False)
        return len(slugs)

    def _looks(self):
        looks = Lookbook.objects.published().filter(slug__in=RETIRED_LOOKS)
        slugs = list(looks.values_list("slug", flat=True))
        for slug in slugs:
            self.stdout.write(f"- look {slug}: draft")
        if self.apply:
            looks.update(status=Lookbook.Status.DRAFT)
        return len(slugs)

    def _profile(self):
        profile = Profile.objects.filter(pk=1).first() or Profile()
        values = fields(PROFILE)
        for field, name in PHOTOS.items():
            if getattr(profile, field):
                continue
            if default_storage.exists(name):
                values[field] = name
            else:
                self.stdout.write(f"  no {field}: put it into backend/media/{name} or upload it in the admin")
        return self._save(profile, values, "stylist profile")

    def _reviews(self):
        """Files that are already in the database are skipped: one hidden in the admin stays hidden."""
        if not default_storage.exists(REVIEWS):
            return 0
        names = sorted(
            f"{REVIEWS}/{name}" for name in default_storage.listdir(REVIEWS)[1]
            if name.lower().endswith((".jpg", ".jpeg", ".png", ".webp"))
        )
        known = set(Screenshot.objects.values_list("image", flat=True))
        new = [(place, name) for place, name in enumerate(names) if name not in known]
        samples = Screenshot.objects.filter(kind=Screenshot.Kind.REVIEW, is_active=True, image__contains="/sample-") \
            if names else Screenshot.objects.none()
        hidden = samples.count()
        if new:
            self.stdout.write(f"+ {len(new)} client screenshots")
        if hidden:
            self.stdout.write(f"- {hidden} sample reviews: hidden")
        if self.apply:
            samples.update(is_active=False)
            Screenshot.objects.bulk_create(
                [Screenshot(kind=Screenshot.Kind.REVIEW, image=name, position=place) for place, name in new]
            )
        return len(new) + hidden
