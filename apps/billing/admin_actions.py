"""
Admin actions that end a member's subscription without opening the mono cabinet.

They live on two lists: Users (pick the person) and Subscriptions. Each asks for
confirmation first, stops the monthly charges in mono and mirrors it here. Cancelling at
once also removes the member from the Telegram channel (the bot tells them). No money is
refunded here: refunds are made in the mono business cabinet. A stopped mono subscription
can't be restarted: the member subscribes again.
"""
import logging

from django.contrib import admin, messages
from django.contrib.admin import helpers
from django.template.response import TemplateResponse
from django.utils import formats, timezone

from .access import access_until, has_premium_access
from .models import Subscription
from .monobank import MonoError, MonoNotConfigured
from .services import cancel_subscription

log = logging.getLogger(__name__)

NOW, AT_END = "now", "end"

MODES = {
    NOW: {
        "title": "Cancel the subscription now and remove from the channel",
        "explanation": "The subscription ends right away: mono stops charging, the member loses access "
                       "and the bot removes them from the closed Telegram channel and tells them. "
                       "No money is refunded; refunds are made in the mono business cabinet.",
        "confirm": "Yes, cancel now",
        "applies": lambda sub: sub.is_active,
    },
    AT_END: {
        "title": "Cancel the subscription at the end of the paid period",
        "explanation": "mono stops the monthly charges. The member keeps access until the date in “Paid until”, "
                       "then the bot removes them from the channel. This can't be undone: to come back, "
                       "the member subscribes again.",
        "confirm": "Yes, don't renew",
        "applies": lambda sub: sub.is_active and not sub.cancel_at_period_end,
    },
}


def _date(value):
    return formats.date_format(timezone.localtime(value), "DATETIME_FORMAT") if value else "—"


def _telegram(user):
    member = getattr(user, "telegram", None)
    if member is None or not member.is_linked:
        return "not linked"
    name = f"@{member.username}" if member.username else f"id {member.telegram_id}"
    return f"{name}, in the channel" if member.in_channel else name


def _in_channel(user) -> bool:
    from apps.telegram.models import TelegramMember

    return TelegramMember.objects.filter(user=user, in_channel=True).exists()


def _cancel_now(modeladmin, request, sub):
    was_in = _in_channel(sub.user)
    cancel_subscription(sub, now=True)
    user = sub.user
    if has_premium_access(user):
        until = access_until(user)
        return f"{user}: subscription cancelled, but another purchase keeps access until {_date(until)}."
    if was_in:
        from apps.telegram.bot import TelegramError
        from apps.telegram.services import remove_if_expired

        try:
            remove_if_expired(user)  # usually already done by the signal; harmless twice
        except TelegramError:
            log.exception("Could not remove %s from the channel", user)
        if _in_channel(user):
            modeladmin.message_user(
                request, f"{user}: subscription cancelled, but Telegram didn't let the bot remove them yet; "
                         "the hourly check will try again.", messages.WARNING,
            )
            return None
        return f"{user}: subscription cancelled and removed from the Telegram channel."
    return f"{user}: subscription cancelled (they weren't in the channel)."


def run(modeladmin, request, queryset, subscriptions, mode):
    """Shared by the Users and Subscriptions lists. `queryset` is what was ticked there,
    `subscriptions` the subscriptions it stands for."""
    spec = MODES[mode]
    subs = [s for s in subscriptions.select_related("user", "user__telegram", "product") if spec["applies"](s)]
    if not subs:
        modeladmin.message_user(request, "None of the selected has a subscription this applies to.", messages.WARNING)
        return None

    if request.POST.get("post") == "yes":
        for sub in subs:
            try:
                if mode == NOW:
                    text = _cancel_now(modeladmin, request, sub)
                else:
                    sub = cancel_subscription(sub, now=False)
                    text = f"{sub.user}: won't renew; access until {_date(sub.current_period_end)}."
            except MonoNotConfigured:
                modeladmin.message_user(request, "plata by mono isn't set up (MONOBANK_TOKEN).", messages.ERROR)
                return None
            except MonoError as exc:
                log.exception("mono refused to stop %s", sub)
                modeladmin.message_user(request, f"{sub.user}: mono refused: {exc}", messages.ERROR)
                continue
            if text:
                modeladmin.message_user(request, text, messages.SUCCESS)
        return None

    rows = [
        {"user": sub.user, "plan": sub.product or "—", "until": _date(sub.current_period_end),
         "renews": "no" if sub.cancel_at_period_end else "yes", "telegram": _telegram(sub.user)}
        for sub in subs
    ]
    context = {
        **modeladmin.admin_site.each_context(request),
        "title": spec["title"],
        "explanation": spec["explanation"],
        "confirm": spec["confirm"],
        "rows": rows,
        "queryset": queryset,
        "opts": modeladmin.model._meta,
        "action": request.POST.get("action", ""),
        "action_checkbox_name": helpers.ACTION_CHECKBOX_NAME,
    }
    return TemplateResponse(request, "admin/billing/subscription_action.html", context)


def actions_for(subscriptions_of):
    """The two actions for a list; subscriptions_of(queryset) gives the subscriptions."""

    @admin.action(description="Cancel subscription now and remove from the Telegram channel")
    def cancel_now(modeladmin, request, queryset):
        return run(modeladmin, request, queryset, subscriptions_of(queryset), NOW)

    @admin.action(description="Cancel subscription at the end of the paid period")
    def cancel_at_period_end(modeladmin, request, queryset):
        return run(modeladmin, request, queryset, subscriptions_of(queryset), AT_END)

    return [cancel_now, cancel_at_period_end]


def active_subscription(user):
    return next((s for s in Subscription.objects.filter(user=user).order_by("-current_period_end") if s.is_active), None)
