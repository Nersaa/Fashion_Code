"""
Django serves the admin, the JSON API for the Next.js site, shop redirects, protected photos
Stripe and Telegram webhooks. The public pages themselves are the Next.js app in frontend/.
"""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from apps.billing import views as billing_views
from apps.lookbooks import views as lookbook_views
from apps.telegram import views as telegram_views

admin.site.site_header = f"{settings.SITE_NAME} admin"
admin.site.site_title = settings.SITE_NAME
admin.site.index_title = "Content and payments"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("apps.api.urls")),
    path("go/<int:pk>/", lookbook_views.go, name="go"),
    path("private-media/<path:path>", lookbook_views.private_media, name="private_media"),
    path("billing/webhook/stripe/", billing_views.stripe_webhook, name="stripe_webhook"),
    path("telegram/webhook/", telegram_views.telegram_webhook, name="telegram_webhook"),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
