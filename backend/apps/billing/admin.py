from django.contrib import admin
from django.utils.html import format_html

from .admin_actions import actions_for
from .models import Order, Payment, Product, Subscription


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("__str__", "kind", "price", "is_active", "coming_soon", "position")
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
            "access_days", "opens_style_test",
        ), "description": "mono charges this price. A plan with a price of 0 or “coming soon” can't be bought."}),
        ("Short description", {"fields": ("tagline_en", "tagline_ru", "tagline_uk")}),
        ("What's included", {"fields": (("features_en", "features_ru", "features_uk"),)}),
        ("Display", {"fields": (("is_active", "coming_soon", "is_featured"), "position")}),
    )


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "reach", "product", "status", "amount", "currency", "paid_at", "access_until")
    list_filter = ("status", "product")
    search_fields = ("user__email", "user__telegram__username", "contact", "order_id", "payment_id")
    date_hierarchy = "created_at"
    readonly_fields = (
        "user", "reach", "telegram", "contact_method", "contact", "product", "amount", "currency", "order_id",
        "payment_id", "paid_at", "contact_sent_at", "consent", "consented_at", "created_at",
    )
    list_select_related = ("user", "user__telegram", "product")

    @admin.display(description="contact")
    def reach(self, order):
        """Where the buyer asked the stylist to write, as a link that opens the chat."""
        if not order.contact:
            return self.telegram(order)
        if order.contact_url:
            return format_html('<a href="{}" target="_blank" rel="noopener">{}</a>', order.contact_url, order.contact_display)
        return order.contact_display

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
    search_fields = ("user__email", "order_id", "subscription_id")
    readonly_fields = [f.name for f in Subscription._meta.fields]
    # Tick a subscription, pick an action, confirm: mono and the Telegram channel follow
    actions = actions_for(lambda queryset: queryset)


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    """Every result mono reported: one-time payments, monthly charges, refunds, failures."""

    list_display = ("received_at", "order_id", "action", "status", "amount", "currency")
    list_filter = ("action", "status")
    search_fields = ("order_id", "payment_id")
    readonly_fields = [f.name for f in Payment._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
