"""
Django serves the admin, the JSON API for the Next.js site, shop redirects, protected photos,
mono and Telegram webhooks. The public pages themselves are the Next.js app in frontend/.
"""
import re

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.http import HttpResponseRedirect
from django.urls import include, path, re_path

from apps.billing import views as billing_views
from apps.lookbooks import views as lookbook_views
from apps.telegram import views as telegram_views

admin.site.site_header = f"{settings.SITE_NAME} admin"
admin.site.site_title = settings.SITE_NAME
admin.site.index_title = "Content and payments"

urlpatterns = [
    path(f"{settings.ADMIN_PATH}/", admin.site.urls),
    path("api/", include("apps.api.urls")),
    path("go/<int:pk>/", lookbook_views.go, name="go"),
    path("private-media/<path:path>", lookbook_views.private_media, name="private_media"),
    path("billing/mono/", billing_views.mono_webhook, name="mono_webhook"),
    path("telegram/webhook/", telegram_views.telegram_webhook, name="telegram_webhook"),
    path("telegram/paid/", telegram_views.telegram_paid, name="telegram_paid"),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

    def to_site(request, rest=""):
        """Locally someone may open Django's port (:8000) by mistake: the pages live on the Next.js site."""
        query = f"?{request.META['QUERY_STRING']}" if request.META.get("QUERY_STRING") else ""
        return HttpResponseRedirect(f"{settings.SITE_URL}/{rest}{query}")

    admin_prefix = re.escape(settings.ADMIN_PATH)
    urlpatterns += [re_path(rf"^(?P<rest>(?!api/|{admin_prefix}/|static/|media/).*)$", to_site)]
