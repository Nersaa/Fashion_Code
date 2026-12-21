import json

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from apps.accounts.privacy import export_data


class Command(BaseCommand):
    help = ("Prints everything the site keeps about a person as JSON, to answer a request for a copy of "
            "their data. Send it only to the address the account is registered to.")

    def add_arguments(self, parser):
        parser.add_argument("email")

    def handle(self, *args, email, **options):
        user = get_user_model().objects.filter(email__iexact=email.strip()).first()
        if user is None:
            raise CommandError(f"No account with the email {email}.")
        self.stdout.write(json.dumps(export_data(user), ensure_ascii=False, indent=2))
