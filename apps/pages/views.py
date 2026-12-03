from django.shortcuts import render

from apps.billing.models import Product
from apps.lookbooks.models import Lookbook


def home(request):
    lookbooks = Lookbook.objects.published().with_counts()
    return render(
        request,
        "pages/home.html",
        {
            "rail": lookbooks[:8],
            "latest": lookbooks[:6],
            "free_lookbook": lookbooks.filter(is_premium=False).first(),
            "products": Product.objects.filter(is_active=True),
        },
    )


def tariffs(request):
    return render(request, "pages/tariffs.html", {"products": Product.objects.filter(is_active=True)})


def offer(request):
    return render(request, "pages/legal_offer.html")


def privacy(request):
    return render(request, "pages/legal_privacy.html")
