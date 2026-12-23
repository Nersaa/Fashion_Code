"""The payment confirmation the buyer gets by email.

Art. 13 of the Law of Ukraine "On Consumer Rights Protection": for a contract made online the buyer
gets the terms confirmed in writing or by an electronic message. It must say what was bought, the
price and how the contract can be cancelled; the 14-day cancellation doesn't apply to access given
right away only when the confirmation says so. Hence the consent text and both documents' links."""

import logging

from django.conf import settings
from django.core.mail import send_mail
from django.utils import formats, timezone, translation
from django.utils.translation import gettext as _

from apps.core.frontend import frontend_url

from .models import Subscription

log = logging.getLogger(__name__)


def send_receipt(record) -> bool:
    """Emails the confirmation for a paid Order or a started Subscription. Never raises."""
    user = record.user
    if not user.email or record.product is None:
        return False
    is_subscription = isinstance(record, Subscription)
    lang = record.language or settings.LANGUAGE_CODE
    with translation.override(lang):
        product = record.product
        amount = product.price if is_subscription else (record.amount or product.price)
        currency = product.currency if is_subscription else record.currency
        paid = timezone.localtime(record.created_at if is_subscription else (record.paid_at or timezone.now()))
        lines = [
            _("Hello! This confirms your payment on %(site)s.") % {"site": settings.SITE_NAME},
            "",
            _("What: %(product)s") % {"product": product.name},
            _("Amount: %(amount)s %(currency)s") % {"amount": f"{amount:.2f}", "currency": currency},
            _("Date: %(date)s") % {"date": formats.date_format(paid, "DATETIME_FORMAT")},
            _("Order: %(order)s") % {"order": record.order_id},
        ]
        if not is_subscription and record.contact:
            lines += ["", _("The stylist will write to you: %(contact)s") % {"contact": record.contact_display}]
        if is_subscription:
            lines += ["", _("The subscription renews every month. You can cancel it at any time in your account: %(url)s")
                      % {"url": frontend_url("accounts", lang=lang)}]
        if product.opens_style_test:
            lines += ["", _("Your test is open: %(url)s") % {"url": frontend_url("style-test", lang=lang)}]
        if record.consent:
            lines += ["", _("What you agreed to before paying:"), record.consent]
        lines += [
            "",
            _("Public offer: %(url)s") % {"url": frontend_url("terms", lang=lang)},
            _("Refund rules and how to cancel: %(url)s") % {"url": frontend_url("refunds", lang=lang)},
        ]
        subject = _("Payment confirmation: %(product)s") % {"product": product.name}
    try:
        send_mail(subject, "\n".join(lines), None, [user.email])
    except Exception:  # noqa: BLE001  (a mail server problem mustn't undo a payment)
        log.exception("Couldn't send the payment confirmation for %s", record.order_id)
        return False
    return True
