from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand

from apps.accounts.models import EDITOR_GROUP

EDITOR_PERMISSIONS = {
    "lookbooks": {
        "lookbook": ["add", "change", "delete", "view"],
        "lookitem": ["add", "change", "delete", "view"],
        "itemclick": ["view"],
    },
    "quiz": {
        "question": ["change", "view"],
        "option": ["change", "view"],
        "result": ["change", "view"],
        "attempt": ["change", "view"],  # change: "let them take it again"; the answers are read-only
    },
    "pages": {
        "profile": ["add", "change", "view"],  # add: the first save on a fresh install
        "screenshot": ["add", "change", "delete", "view"],
        "review": ["add", "change", "delete", "view"],
    },
}


class Command(BaseCommand):
    help = 'Creates the "Editor" group: looks, the style test, profile, screenshots and reviews (but no right to publish).'

    def handle(self, *args, **options):
        group, _ = Group.objects.get_or_create(name=EDITOR_GROUP)
        perms = []
        for app_label, models in EDITOR_PERMISSIONS.items():
            for model, actions in models.items():
                codenames = [f"{a}_{model}" for a in actions]
                perms += list(Permission.objects.filter(content_type__app_label=app_label, codename__in=codenames))
        group.permissions.set(perms)
        self.stdout.write(self.style.SUCCESS(f'Group "{EDITOR_GROUP}": {len(perms)} permissions'))
        self.stdout.write(
            f'To give the author access: admin > Users > tick "Staff status" and add the "{EDITOR_GROUP}" group.'
        )
