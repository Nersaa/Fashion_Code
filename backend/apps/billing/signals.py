"""Billing events other apps react to (the Telegram bot tells the stylist about paid services)."""
from django.dispatch import Signal

# Sent once, inside the transaction, when a one-time order becomes paid. Argument: order.
order_paid = Signal()
