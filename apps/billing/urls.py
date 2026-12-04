from django.urls import path

from . import views

app_name = "billing"

# The Stripe webhook is registered in config/urls.py without a language prefix.
urlpatterns = [
    path("checkout/<slug:slug>/", views.checkout, name="checkout"),
    path("success/", views.success, name="success"),
    path("portal/", views.portal, name="portal"),
]
