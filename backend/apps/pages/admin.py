from django.contrib import admin
from django.shortcuts import redirect
from django.utils.html import format_html

from .models import Profile, Review, Screenshot


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    fieldsets = (
        (None, {"fields": (("name_en", "name_ru", "name_uk"), ("photo", "about_photo"))}),
        ("About me", {
            "fields": ("about_en", "about_ru", "about_uk", "points_en", "points_ru", "points_uk"),
            "description": "Fill in any language: empty ones fall back to a filled one.",
        }),
        ("Links in the footer", {"fields": (("instagram_url", "tiktok_url"), ("telegram_url", "email"))}),
        ("Seller", {
            "fields": ("seller_name", ("seller_tax_id", "seller_address")),
            "description": "Shown in the public offer, the privacy policy and the refund rules. "
                           "The contact email above is the address for refunds and data requests.",
        }),
    )

    def has_add_permission(self, request):
        return super().has_add_permission(request) and not Profile.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False

    def changelist_view(self, request, extra_context=None):
        # There is only one profile: open it straight away
        profile = Profile.objects.first()
        if profile:
            return redirect("admin:pages_profile_change", profile.pk)
        return redirect("admin:pages_profile_add")


@admin.register(Screenshot)
class ScreenshotAdmin(admin.ModelAdmin):
    list_display = ("thumb", "__str__", "kind", "position", "is_active")
    list_display_links = ("thumb", "__str__")
    list_editable = ("position", "is_active")
    list_filter = ("kind", "is_active")
    fields = ("kind", "image", ("caption_en", "caption_ru", "caption_uk"), ("position", "is_active"))

    @admin.display(description="")
    def thumb(self, obj):
        if not obj.image:
            return ""
        return format_html('<img src="{}" alt="" style="height:64px;border-radius:6px">', obj.image.url)


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("__str__", "text", "position", "is_active")
    list_editable = ("position", "is_active")
    list_filter = ("is_active",)
    fieldsets = (
        (None, {
            "fields": ("text_en", "text_ru", "text_uk", ("author_en", "author_ru", "author_uk"), ("position", "is_active")),
            "description": "Fill in any language: empty ones fall back to a filled one.",
        }),
    )
