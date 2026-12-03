from django.contrib import admin

from .models import Order, Product, StripeEvent, Subscription


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "kind", "price", "price_note", "access_days", "stripe_price_id", "is_active", "is_featured", "position")
    list_editable = ("is_active", "is_featured", "position")
    list_filter = ("kind", "is_active")
    prepopulated_fields = {"slug": ("name",)}
    fieldsets = (
        (None, {"fields": ("name", "slug", "kind", "tagline", "features")}),
        ("Цена", {"fields": ("price", "currency", "price_note", "access_days", "stripe_price_id")}),
        ("Витрина", {"fields": ("is_active", "is_featured", "position")}),
    )


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "product", "status", "amount", "currency", "paid_at", "access_until")
    list_filter = ("status", "product")
    search_fields = ("user__email", "stripe_checkout_session_id", "stripe_payment_intent_id")
    date_hierarchy = "created_at"
    readonly_fields = ("user", "product", "amount", "currency", "stripe_checkout_session_id", "stripe_payment_intent_id", "paid_at", "created_at")
    list_select_related = ("user", "product")


@admin.register(Subscription)
class SubscriptionAdmin(admin.ModelAdmin):
    list_display = ("user", "product", "status", "current_period_end", "cancel_at_period_end", "updated_at")
    list_filter = ("status", "cancel_at_period_end")
    search_fields = ("user__email", "stripe_subscription_id", "stripe_customer_id")
    readonly_fields = [f.name for f in Subscription._meta.fields]


@admin.register(StripeEvent)
class StripeEventAdmin(admin.ModelAdmin):
    list_display = ("received_at", "type", "event_id")
    list_filter = ("type",)
    search_fields = ("event_id",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
