from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from apps.accounts.privacy import AccountNotDeleted, delete_account


class Command(BaseCommand):
    help = ("Deletes an account at the person's request, as the button in their account does: ends the "
            "subscription and access, removes them from the channel, erases personal data and keeps "
            "payment records anonymously.")

    def add_arguments(self, parser):
        parser.add_argument("email")
        parser.add_argument("--yes", action="store_true", help="Don't ask for confirmation")

    def handle(self, *args, email, yes, **options):
        user = get_user_model().objects.filter(email__iexact=email.strip()).first()
        if user is None:
            raise CommandError(f"No account with the email {email}.")
        if not yes and input(f"Delete {user.email}? It can't be undone. Type yes: ").strip().lower() != "yes":
            self.stdout.write("Nothing changed.")
            return
        try:
            delete_account(user)
        except AccountNotDeleted as exc:
            raise CommandError(f"Couldn't reach {exc}; nothing changed. Try again later.") from exc
        self.stdout.write(f"Deleted. Payment records stay under {user.email}.")
