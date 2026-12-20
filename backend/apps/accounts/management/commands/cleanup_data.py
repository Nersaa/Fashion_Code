from django.core.management.base import BaseCommand

from apps.accounts.privacy import cleanup


class Command(BaseCommand):
    help = ("Keeps data only as long as the privacy policy says: link clicks lose the account after a year, "
            "service contacts go a year after payment, payment records after 3 years, unpaid orders after "
            "30 days, expired sessions. Run daily.")

    def handle(self, *args, **options):
        for what, count in cleanup().items():
            self.stdout.write(f"{what}: {count}")
