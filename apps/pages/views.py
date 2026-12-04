from django.shortcuts import render

from apps.billing.models import Product
from apps.lookbooks.models import Lookbook

from .models import Screenshot


def _offer():
    """Everything that is sold, grouped the way the concept shows it."""
    products = list(Product.objects.filter(is_active=True))
    services = [p for p in products if p.kind == Product.Kind.SERVICE]
    return {
        # Smart and Premium (and a season pass, if one is ever added)
        "plans": [p for p in products if p.kind in (Product.Kind.SUBSCRIPTION, Product.Kind.PASS)],
        "personal": next((p for p in products if p.kind == Product.Kind.PERSONAL), None),
        "services": services,
        "services_from": min((p.price for p in services if not p.is_free), default=None),
        "digital": [p for p in products if p.kind == Product.Kind.DIGITAL],
    }


def home(request):
    looks = Lookbook.objects.published().with_counts()
    screenshots = Screenshot.objects.filter(is_active=True)
    return render(
        request,
        "pages/home.html",
        {
            "open_looks": looks.free()[:6],
            "locked_looks": looks.locked()[:3],
            "posts": screenshots.filter(kind=Screenshot.Kind.POST)[:6],
            "reviews": screenshots.filter(kind=Screenshot.Kind.REVIEW)[:12],
            **_offer(),
        },
    )


def tariffs(request):
    return render(request, "pages/tariffs.html", _offer())


def offer(request):
    return render(request, "pages/legal_offer.html")


def privacy(request):
    return render(request, "pages/legal_privacy.html")


def refunds(request):
    return render(request, "pages/legal_refunds.html")


def cookies(request):
    return render(request, "pages/legal_cookies.html")
