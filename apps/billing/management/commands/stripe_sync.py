from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from apps.billing.services import refresh_subscriptions, stripe_configured


class Command(BaseCommand):
    help = (
        "Asks Stripe for every member's subscriptions and updates them here. A safety net for webhooks "
        "that didn't arrive (locally without `stripe listen`)."
    )

    def handle(self, *args, **opts):
        if not stripe_configured():
            raise CommandError("STRIPE_SECRET_KEY is not set.")
        users = get_user_model().objects.exclude(stripe_customer_id="")
        for user in users:
            refresh_subscriptions(user)
        self.stdout.write(self.style.SUCCESS(f"Checked {users.count()} customer(s)."))
