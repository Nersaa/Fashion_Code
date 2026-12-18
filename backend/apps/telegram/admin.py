from django.contrib import admin

from .models import TelegramMember


@admin.register(TelegramMember)
class TelegramMemberAdmin(admin.ModelAdmin):
    list_display = ("user", "username", "telegram_id", "in_channel", "linked_at", "joined_at", "removed_at")
    list_filter = ("in_channel",)
    search_fields = ("user__email", "username", "telegram_id")
    readonly_fields = (
        "user", "telegram_id", "username", "language", "linked_at", "in_channel", "joined_at", "removed_at",
    )
    exclude = ("code", "code_created_at")

    def has_add_permission(self, request):
        return False  # members link themselves through the bot
