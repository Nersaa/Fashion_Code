from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.billing import monobank
from apps.billing.models import Order, Subscription
from apps.billing.services import expire_abandoned, sync_status


class Command(BaseCommand):
    help = (
        "Asks mono about unfinished payments and subscriptions whose paid month has run out, and "
        "closes payment pages left unpaid. A safety net for webhooks that didn't arrive (locally they never do)."
    )

    def handle(self, *args, **opts):
        if not monobank.configured():
            raise CommandError("MONOBANK_TOKEN is not set.")
        order_ids = list(Order.objects.filter(status=Order.Status.PENDING).values_list("order_id", flat=True))
        order_ids += list(
            Subscription.objects.filter(status=Subscription.Status.PENDING).values_list("order_id", flat=True)
        )
        order_ids += list(
            Subscription.objects.filter(
                status=Subscription.Status.ACTIVE, cancel_at_period_end=False, current_period_end__lt=timezone.now()
            ).values_list("order_id", flat=True)
        )
        for order_id in order_ids:
            sync_status(order_id)
        closed = expire_abandoned()
        self.stdout.write(self.style.SUCCESS(f"Checked {len(order_ids)} payment(s), closed {closed} unpaid."))
