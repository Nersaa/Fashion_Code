from django.conf import settings
from django.conf.urls.i18n import i18n_patterns
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from apps.billing import views as billing_views
from apps.lookbooks import views as lookbook_views

admin.site.site_header = f"{settings.SITE_NAME} admin"
admin.site.site_title = settings.SITE_NAME
admin.site.index_title = "Content and payments"

# Language-independent URLs
urlpatterns = [
    path("admin/", admin.site.urls),
    path("i18n/", include("django.conf.urls.i18n")),  # set_language view for the switcher
    path("go/<int:pk>/", lookbook_views.go, name="go"),
    path("private-media/<path:path>", lookbook_views.private_media, name="private_media"),
    path("billing/webhook/stripe/", billing_views.stripe_webhook, name="stripe_webhook"),
]

# Pages: /en/..., /ru/..., /uk/...
urlpatterns += i18n_patterns(
    path("accounts/", include("apps.accounts.urls")),
    path("billing/", include("apps.billing.urls")),
    path("looks/", include("apps.lookbooks.urls")),
    path("", include("apps.pages.urls")),
)

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
