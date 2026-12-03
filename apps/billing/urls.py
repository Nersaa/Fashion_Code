from django.urls import path

from . import views

app_name = "billing"

urlpatterns = [
    path("checkout/<slug:slug>/", views.checkout, name="checkout"),
    path("success/", views.success, name="success"),
    path("portal/", views.portal, name="portal"),
    path("webhook/stripe/", views.stripe_webhook, name="stripe_webhook"),
]
