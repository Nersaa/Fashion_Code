from django.urls import path

from . import views

app_name = "lookbooks"

urlpatterns = [
    path("lookbooks/", views.lookbook_list, name="list"),
    path("lookbooks/<slug:slug>/", views.lookbook_detail, name="detail"),
    path("go/<int:pk>/", views.go, name="go"),
    path("private-media/<path:path>", views.private_media, name="private_media"),
]
