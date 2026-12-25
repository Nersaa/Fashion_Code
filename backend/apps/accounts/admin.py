from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.forms import AdminUserCreationForm, UserChangeForm
from django.utils import formats, timezone

from apps.billing.admin_actions import actions_for, active_subscription
from apps.billing.models import Subscription

from .models import User


class UserAddForm(AdminUserCreationForm):
    class Meta(AdminUserCreationForm.Meta):
        model = User
        fields = ("email",)


class UserEditForm(UserChangeForm):
    class Meta(UserChangeForm.Meta):
        model = User
        fields = "__all__"


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    add_form = UserAddForm
    form = UserEditForm
    ordering = ("-date_joined",)
    list_display = ("email", "email_ok", "membership", "telegram", "is_staff", "date_joined")
    list_select_related = ("telegram",)
    readonly_fields = ("membership", "telegram", "email_confirmed_at")
    # Pick people, then an action: cancel their subscription without opening the mono cabinet
    actions = actions_for(lambda users: Subscription.objects.filter(user__in=users))
    list_filter = ("is_staff", "is_superuser", "is_active", "groups")
    search_fields = ("email", "first_name", "last_name")
    fieldsets = (
        (None, {"fields": ("email", "email_confirmed_at", "password")}),
        ("Membership", {
            "fields": ("membership", "telegram"),
            "description": "To end a subscription, tick the person in the Users list and choose "
                           "“Cancel subscription …” in the Action menu. A member with an active "
                           "subscription can't be deleted until it is cancelled.",
        }),
        ("Profile", {"fields": ("first_name", "last_name")}),
        ("Permissions", {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Dates", {"fields": ("last_login", "date_joined")}),
    )

    @admin.display(description="Confirmed", boolean=True, ordering="email_confirmed_at")
    def email_ok(self, user):
        return user.email_confirmed_at is not None

    def save_model(self, request, obj, form, change):
        if change and "email" in form.changed_data:
            obj.email_confirmed_at = None  # that was about the old address
        super().save_model(request, obj, form, change)

    @admin.display(description="Subscription")
    def membership(self, user):
        sub = active_subscription(user)
        if sub is None:
            return "—"
        until = formats.date_format(timezone.localtime(sub.current_period_end), "DATE_FORMAT")             if sub.current_period_end else ""
        if sub.cancel_at_period_end:
            return f"ends {until}"
        return f"active, renews {until}" if until else "active"

    @admin.display(description="Telegram")
    def telegram(self, user):
        member = getattr(user, "telegram", None)
        if member is None or not member.is_linked:
            return "—"
        name = f"@{member.username}" if member.username else f"id {member.telegram_id}"
        return f"{name} (in the channel)" if member.in_channel else name

    def has_delete_permission(self, request, obj=None):
        # Deleting would leave mono charging and the person in the channel: cancel first
        if obj is not None and active_subscription(obj) is not None:
            return False
        # Deleting the row would take the payment records with it (they're kept 3 years by law):
        # such a person is deleted with `manage.py delete_account <email>`, which keeps them anonymously
        if obj is not None and (obj.orders.exists() or obj.subscriptions.exists()):
            return False
        return super().has_delete_permission(request, obj)

    add_fieldsets = (
        (None, {"classes": ("wide",), "fields": ("email", "usable_password", "password1", "password2")}),
    )
