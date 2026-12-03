from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand

from apps.accounts.models import EDITOR_GROUP

EDITOR_PERMISSIONS = {
    "lookbooks": {
        "lookbook": ["add", "change", "delete", "view"],
        "lookitem": ["add", "change", "delete", "view"],
        "itemclick": ["view"],
    },
}


class Command(BaseCommand):
    help = "Создаёт группу «Редактор» с правами на лукбуки (без права публиковать)."

    def handle(self, *args, **options):
        group, _ = Group.objects.get_or_create(name=EDITOR_GROUP)
        perms = []
        for app_label, models in EDITOR_PERMISSIONS.items():
            for model, actions in models.items():
                codenames = [f"{a}_{model}" for a in actions]
                perms += list(
                    Permission.objects.filter(content_type__app_label=app_label, codename__in=codenames)
                )
        group.permissions.set(perms)
        self.stdout.write(self.style.SUCCESS(f"Группа «{EDITOR_GROUP}»: {len(perms)} прав"))
        self.stdout.write(
            "Чтобы дать доступ автору: админка > Пользователи > поставить «Статус персонала» "
            f"и добавить в группу «{EDITOR_GROUP}»."
        )
