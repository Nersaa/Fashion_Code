from django.contrib import admin

from .admin_actions import actions_for
from .models import Order, Product, StripeEvent, Subscription


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("__str__", "kind", "price", "stripe_price_id", "is_active", "coming_soon", "position")
    list_editable = ("is_active", "coming_soon", "position")
    list_filter = ("kind", "is_active")
    prepopulated_fields = {"slug": ("name_en",)}
    fieldsets = (
        (None, {
            "fields": (("name_en", "name_ru", "name_uk"), "slug", "kind"),
            "description": "The subscription opens the closed Telegram channel. "
                           "Personal styling, one-off services and digital products are bought once.",
        }),
        ("Price", {"fields": (
            ("price", "currency", "price_from"), ("price_note_en", "price_note_ru", "price_note_uk"),
            "access_days", "stripe_price_id",
        )}),
        ("Short description", {"fields": ("tagline_en", "tagline_ru", "tagline_uk")}),
        ("What's included", {"fields": (("features_en", "features_ru", "features_uk"),)}),
        ("Display", {"fields": (("is_active", "coming_soon", "is_featured"), "position")}),
    )


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "telegram", "product", "status", "amount", "currency", "paid_at", "access_until")
    list_filter = ("status", "product")
    search_fields = ("user__email", "user__telegram__username", "stripe_checkout_session_id", "stripe_payment_intent_id")
    date_hierarchy = "created_at"
    readonly_fields = (
        "user", "telegram", "product", "amount", "currency", "stripe_checkout_session_id",
        "stripe_payment_intent_id", "paid_at", "contact_sent_at", "created_at",
    )
    list_select_related = ("user", "user__telegram", "product")

    @admin.display(description="Telegram")
    def telegram(self, order):
        """The buyer's Telegram, once they linked it through the bot."""
        member = getattr(order.user, "telegram", None)
        if member is None or not member.is_linked:
            return "—"
        return f"@{member.username}" if member.username else f"id {member.telegram_id}"


@admin.register(Subscription)
class SubscriptionAdmin(admin.ModelAdmin):
    list_display = ("user", "product", "status", "current_period_end", "cancel_at_period_end", "updated_at")
    list_filter = ("status", "cancel_at_period_end")
    search_fields = ("user__email", "stripe_subscription_id", "stripe_customer_id")
    readonly_fields = [f.name for f in Subscription._meta.fields]
    # Tick a subscription, pick an action, confirm: Stripe and the Telegram channel follow
    actions = actions_for(lambda queryset: queryset)


@admin.register(StripeEvent)
class StripeEventAdmin(admin.ModelAdmin):
    list_display = ("received_at", "type", "event_id")
    list_filter = ("type",)
    search_fields = ("event_id",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
