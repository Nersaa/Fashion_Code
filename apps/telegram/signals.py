"""Closes channel access as soon as Stripe reports that it has ended (cancelled, unpaid, refunded)."""
import logging

from django.db import transaction
from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.billing.models import Order, Subscription

from .bot import TelegramError
from .models import TelegramMember

log = logging.getLogger(__name__)


def _check_later(user_id):
    def check():
        from django.contrib.auth import get_user_model

        from .services import remove_if_expired

        user = get_user_model().objects.filter(pk=user_id).first()
        if user is None:
            return
        try:
            remove_if_expired(user)
        except TelegramError:
            # The daily `telegram_cleanup` will try again
            log.exception("Could not remove user %s from the channel", user_id)

    transaction.on_commit(check)


@receiver(post_save, sender=Subscription)
def subscription_changed(sender, instance, **kwargs):
    if not instance.is_active and TelegramMember.objects.filter(user_id=instance.user_id, in_channel=True).exists():
        _check_later(instance.user_id)


@receiver(post_save, sender=Order)
def order_changed(sender, instance, **kwargs):
    if instance.status == Order.Status.REFUNDED and TelegramMember.objects.filter(
        user_id=instance.user_id, in_channel=True
    ).exists():
        _check_later(instance.user_id)
