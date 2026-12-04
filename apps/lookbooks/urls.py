from django.urls import path

from . import views

app_name = "lookbooks"

# /go/ and /private-media/ live in config/urls.py: they don't need a language prefix.
urlpatterns = [
    path("", views.lookbook_list, name="list"),
    path("<slug:slug>/", views.lookbook_detail, name="detail"),
]
