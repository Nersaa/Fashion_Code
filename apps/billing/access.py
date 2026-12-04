"""The single place that decides whether members-only content is open."""
from django.db.models import Q
from django.utils import timezone

from .models import Order, Subscription


def has_premium_access(user) -> bool:
    if not user.is_authenticated:
        return False
    if user.is_staff:  # the owner and the editor see everything
        return True
    now = timezone.now()
    has_sub = (
        Subscription.objects.filter(user=user, status__in=Subscription.ACTIVE_STATUSES)
        .filter(Q(current_period_end__isnull=True) | Q(current_period_end__gt=now))
        .exists()
    )
    if has_sub:
        return True
    return Order.objects.filter(user=user, status=Order.Status.PAID, access_until__gt=now).exists()


def access_until(user):
    """Date until which access is open (the latest of subscriptions and one-time payments)."""
    if not user.is_authenticated:
        return None
    now = timezone.now()
    dates = list(
        Order.objects.filter(user=user, status=Order.Status.PAID, access_until__gt=now).values_list(
            "access_until", flat=True
        )
    )
    dates += [
        s.current_period_end
        for s in Subscription.objects.filter(user=user, status__in=Subscription.ACTIVE_STATUSES)
        if s.current_period_end and s.current_period_end > now
    ]
    return max(dates) if dates else None


def request_has_access(request) -> bool:
    """Same as has_premium_access, computed once per request."""
    if not hasattr(request, "_premium_access"):
        request._premium_access = has_premium_access(request.user)
    return request._premium_access
