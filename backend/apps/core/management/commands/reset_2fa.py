from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django_otp.plugins.otp_totp.models import TOTPDevice


class Command(BaseCommand):
    help = "Removes a staff member's authenticator (lost phone): the next admin sign-in shows a new QR code."

    def add_arguments(self, parser):
        parser.add_argument("email")

    def handle(self, *args, email, **options):
        user = get_user_model().objects.filter(email__iexact=email.strip()).first()
        if user is None:
            raise CommandError(f"No account with the email {email}.")
        removed, _ = TOTPDevice.objects.filter(user=user).delete()
        self.stdout.write(f"{user.email}: {removed} authenticator(s) removed. The next admin sign-in shows a new QR code.")
