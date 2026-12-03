from django.urls import path

from . import views

app_name = "pages"

urlpatterns = [
    path("", views.home, name="home"),
    path("tariffs/", views.tariffs, name="tariffs"),
    path("offer/", views.offer, name="offer"),
    path("privacy/", views.privacy, name="privacy"),
]
