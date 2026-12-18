from django.contrib.admin.apps import AdminConfig


class StudioAdminConfig(AdminConfig):
    """The Django admin, with the two-step sign-in site (apps.core.admin_site) as admin.site."""

    default_site = "apps.core.admin_site.SecureAdminSite"
