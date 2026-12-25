"""What the privacy policy promises about a person's own data: a copy of it on request (export_data) and
deleting the account (delete_account), plus the daily cleanup by the policy's terms (cleanup).

Payment records stay for 3 years, as Ukrainian tax law requires: a deleted account keeps its
orders and payments, but under an anonymous address and without the contact given to the stylist."""

import logging
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

log = logging.getLogger(__name__)

# Terms from the privacy policy (frontend/src/legal/*.ts, "How long we keep data")
CLICKS_KEPT = timedelta(days=365)  # then without the account
CONTACT_KEPT = timedelta(days=365)  # the Telegram/WhatsApp given for a service, after payment
PAYMENTS_KEPT = timedelta(days=3 * 365)  # tax law
UNPAID_KEPT = timedelta(days=30)  # payment pages opened but never paid
UNLINKED_TELEGRAM_KEPT = timedelta(days=30)  # a Telegram link that was asked for but never opened


class AccountNotDeleted(Exception):
    """Deleting stopped before anything changed: mono or Telegram didn't answer."""


def _iso(value):
    return value.isoformat() if value else None


def export_data(user) -> dict:
    """Everything the site keeps about this person, as plain data (`manage.py export_account <email>`)."""
    from apps.billing.models import Order, Payment, Subscription
    from apps.lookbooks.models import ItemClick
    from apps.quiz.models import Attempt, Question
    from apps.telegram.models import TelegramMember

    questions = {str(q.pk): q for q in Question.objects.prefetch_related("options")}
    orders = Order.objects.filter(user=user).select_related("product").order_by("created_at")
    subs = Subscription.objects.filter(user=user).select_related("product").order_by("created_at")
    order_ids = [o.order_id for o in orders] + [s.order_id for s in subs]
    member = TelegramMember.objects.filter(user=user).first()
    clicks = ItemClick.objects.filter(user=user).select_related("item__lookbook").order_by("created_at")
    return {
        "exported_at": _iso(timezone.now()),
        "account": {
            "email": user.email,
            "email_confirmed": _iso(user.email_confirmed_at),
            "joined": _iso(user.date_joined),
            "last_sign_in": _iso(user.last_login),
        },
        "subscriptions": [
            {
                "plan": s.product.name if s.product else "",
                "order": s.order_id,
                "status": s.status,
                "paid_until": _iso(s.current_period_end),
                "renews": not s.cancel_at_period_end,
                "consent": s.consent,
                "consented_at": _iso(s.consented_at),
                "created": _iso(s.created_at),
            }
            for s in subs
        ],
        "orders": [
            {
                "item": o.product.name,
                "order": o.order_id,
                "status": o.status,
                "amount": str(o.amount) if o.amount is not None else None,
                "currency": o.currency,
                "paid_at": _iso(o.paid_at),
                "access_until": _iso(o.access_until),
                "contact": o.contact_display,
                "consent": o.consent,
                "consented_at": _iso(o.consented_at),
                "created": _iso(o.created_at),
            }
            for o in orders
        ],
        "payments": [
            {"order": p.order_id, "status": p.status, "amount": str(p.amount) if p.amount is not None else None,
             "currency": p.currency, "received": _iso(p.received_at)}
            for p in Payment.objects.filter(order_id__in=order_ids).order_by("received_at")
        ],
        "telegram": None if member is None or not member.telegram_id else {
            "id": member.telegram_id,
            "username": member.username,
            "bot_language": member.language,
            "linked": _iso(member.linked_at),
            "in_channel": member.in_channel,
            "joined_channel": _iso(member.joined_at),
            "left_channel": _iso(member.removed_at),
        },
        "style_tests": [
            {
                "answers": [
                    {"question": questions[key].text,
                     "answer": next((o.text for o in questions[key].options.all() if o.type == chosen), chosen)}
                    for key, chosen in a.answers.items() if key in questions
                ],
                "result": a.get_result_display(),
                "opened": _iso(a.created_at),
                "finished": _iso(a.completed_at),
            }
            for a in Attempt.objects.filter(user=user)
        ],
        "link_clicks": [
            {"piece": c.item.title, "look": c.item.lookbook.title, "when": _iso(c.created_at)} for c in clicks
        ],
    }


def delete_account(user) -> None:
    """Stops the subscription and access at once (no refund), removes the person from the channel,
    then erases their data. Raises AccountNotDeleted, with nothing changed, if mono or Telegram
    can't be reached: a half-deleted account would keep being charged or stay in the channel."""
    from apps.billing.models import Order, Subscription
    from apps.billing.services import MonoError, MonoNotConfigured, cancel_subscription
    from apps.lookbooks.models import ItemClick
    from apps.quiz.models import Attempt
    from apps.telegram.bot import TelegramError, channel_configured
    from apps.telegram.models import TelegramMember
    from apps.telegram.services import remove_member

    now = timezone.now()
    try:
        for sub in Subscription.objects.filter(user=user, status=Subscription.Status.ACTIVE):
            cancel_subscription(sub, now=True)
    except (MonoError, MonoNotConfigured) as exc:
        raise AccountNotDeleted("mono") from exc
    Order.objects.filter(user=user, access_until__gt=now).update(access_until=now)

    member = TelegramMember.objects.filter(user=user, telegram_id__isnull=False, in_channel=True).first()
    if member is not None and channel_configured():
        try:
            remove_member(member, notify=False)
        except TelegramError as exc:
            raise AccountNotDeleted("telegram") from exc

    with transaction.atomic():
        ItemClick.objects.filter(user=user).update(user=None)
        TelegramMember.objects.filter(user=user).delete()
        Attempt.objects.filter(user=user).delete()
        Order.objects.filter(user=user).update(contact="", contact_method="")
        try:
            from django_otp.plugins.otp_totp.models import TOTPDevice

            TOTPDevice.objects.filter(user=user).delete()
        except ImportError:  # pragma: no cover
            pass
        user.email = f"deleted-{user.pk}@deleted.invalid"
        user.email_confirmed_at = None
        user.first_name = user.last_name = ""
        user.is_active = user.is_staff = user.is_superuser = False
        user.set_unusable_password()  # also ends every session of this account
        user.save()
        user.groups.clear()
        user.user_permissions.clear()
    log.info("Account #%s deleted by its owner", user.pk)


def is_deleted(user) -> bool:
    return user.email.endswith("@deleted.invalid")


def cleanup(now=None) -> dict:
    """Applies the policy's terms. Run daily: `manage.py cleanup_data`."""
    from django.core.management import call_command

    from apps.billing.models import Order, Payment, Subscription
    from apps.lookbooks.models import ItemClick
    from apps.telegram.models import TelegramMember

    now = now or timezone.now()
    done = {}
    done["clicks made anonymous"] = ItemClick.objects.filter(
        user__isnull=False, created_at__lt=now - CLICKS_KEPT
    ).update(user=None)
    done["service contacts erased"] = Order.objects.exclude(contact="").filter(
        paid_at__lt=now - CONTACT_KEPT
    ).update(contact="", contact_method="")
    done["unpaid orders deleted"] = Order.objects.filter(
        status__in=[Order.Status.PENDING, Order.Status.FAILED, Order.Status.CANCELED], created_at__lt=now - UNPAID_KEPT
    ).delete()[0]
    old = now - PAYMENTS_KEPT
    done["old orders deleted"] = Order.objects.filter(created_at__lt=old).exclude(access_until__gt=now).delete()[0]
    done["old subscriptions deleted"] = Subscription.objects.filter(created_at__lt=old).exclude(
        status=Subscription.Status.ACTIVE
    ).exclude(current_period_end__gt=old).delete()[0]
    done["old payment records deleted"] = Payment.objects.filter(received_at__lt=old).delete()[0]
    done["unopened Telegram links deleted"] = TelegramMember.objects.filter(
        telegram_id__isnull=True, code_created_at__lt=now - UNLINKED_TELEGRAM_KEPT
    ).delete()[0]
    done["deleted accounts removed"] = (
        get_user_model().objects.filter(email__endswith="@deleted.invalid", orders__isnull=True, subscriptions__isnull=True)
        .distinct().delete()[0]
    )
    try:
        from django_otp.plugins.otp_totp.models import TOTPDevice

        done["unfinished authenticators deleted"] = TOTPDevice.objects.filter(
            confirmed=False, created_at__lt=now - timedelta(days=1)
        ).delete()[0]
    except ImportError:  # pragma: no cover
        pass
    call_command("clearsessions")
    return done
