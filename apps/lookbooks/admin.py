"""
Админка лукбуков = кабинет автора + модерация.

Роли:
  * суперпользователь (ты): видит всё, меняет статус, одобряет/отклоняет;
  * группа «Редактор» (она): создаёт и правит лукбуки, но статус сама не ставит.
    Сохранение с галочкой «Отправить на модерацию» переводит лукбук в «На модерации»
    (или сразу публикует, если EDITOR_AUTOPUBLISH=True).
"""
from django import forms
from django.conf import settings
from django.contrib import admin, messages
from django.core.mail import mail_admins
from django.db.models import Count, Sum
from django.urls import reverse
from django.utils.html import format_html

from .models import ItemClick, Lookbook, LookItem

Status = Lookbook.Status

STATUS_COLORS = {
    Status.DRAFT: "#8a8a8a",
    Status.PENDING: "#c98a00",
    Status.APPROVED: "#1f7a3a",
    Status.REJECTED: "#bc1515",
}


class LookItemInline(admin.TabularInline):
    model = LookItem
    extra = 1
    fields = ("position", "image", "preview", "title", "shop", "price", "currency", "url", "clicks_count")
    readonly_fields = ("preview", "clicks_count")

    @admin.display(description="превью")
    def preview(self, obj):
        if obj.pk and obj.image:
            return format_html('<img src="{}" style="height:64px;border-radius:4px" alt="">', obj.image.url)
        return "—"


class LookbookAdminForm(forms.ModelForm):
    send_to_review = forms.BooleanField(
        label="Отправить на модерацию",
        required=False,
        initial=True,
        help_text="Без галочки лукбук сохранится как черновик и не будет виден на сайте.",
    )

    class Meta:
        model = Lookbook
        fields = "__all__"


@admin.register(Lookbook)
class LookbookAdmin(admin.ModelAdmin):
    form = LookbookAdminForm
    list_display = ("thumb", "title", "status_badge", "is_premium", "season", "items_total", "clicks_total", "updated_at")
    list_display_links = ("thumb", "title")
    list_filter = ("status", "is_premium", "season")
    search_fields = ("title", "description", "items__shop", "items__title")
    prepopulated_fields = {"slug": ("title",)}
    inlines = [LookItemInline]
    actions = ["submit_for_review", "approve", "reject"]

    # --- отображение ---------------------------------------------------------
    def get_queryset(self, request):
        return super().get_queryset(request).annotate(
            _items=Count("items", distinct=True), _clicks=Sum("items__clicks_count")
        )

    @admin.display(description="")
    def thumb(self, obj):
        if obj.cover:
            return format_html('<img src="{}" style="height:56px;width:44px;object-fit:cover" alt="">', obj.cover.url)
        return "—"

    @admin.display(description="статус", ordering="status")
    def status_badge(self, obj):
        return format_html(
            '<span style="background:{};color:#fff;padding:2px 8px;border-radius:10px;font-size:12px">{}</span>',
            STATUS_COLORS.get(obj.status, "#555"),
            obj.get_status_display(),
        )

    @admin.display(description="вещей", ordering="_items")
    def items_total(self, obj):
        return obj._items

    @admin.display(description="переходов", ordering="_clicks")
    def clicks_total(self, obj):
        return obj._clicks or 0

    def get_fieldsets(self, request, obj=None):
        main = (None, {"fields": ("title", "slug", "description", "cover", "season", "is_premium")})
        if request.user.is_superuser:
            moderation = ("Модерация", {"fields": ("status", "rejection_reason", "published_at", "created_by")})
        else:
            moderation = ("Публикация", {"fields": ("send_to_review", "status", "rejection_reason")})
        return (main, moderation)

    def get_readonly_fields(self, request, obj=None):
        if request.user.is_superuser:
            return ("created_by",)
        return ("status", "rejection_reason", "published_at", "created_by")

    # --- сохранение ----------------------------------------------------------
    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_by = request.user
        sent = False
        if not request.user.is_superuser:
            if form.cleaned_data.get("send_to_review"):
                obj.status = Status.APPROVED if settings.EDITOR_AUTOPUBLISH else Status.PENDING
                sent = obj.status == Status.PENDING
            else:
                obj.status = Status.DRAFT
        super().save_model(request, obj, form, change)
        if sent:
            self._notify_review(request, [obj])

    def _notify_review(self, request, lookbooks):
        links = "\n".join(
            request.build_absolute_uri(reverse("admin:lookbooks_lookbook_change", args=[lb.pk])) for lb in lookbooks
        )
        mail_admins("Лукбук ждёт модерации", f"Проверь и опубликуй:\n{links}", fail_silently=True)

    # --- действия ------------------------------------------------------------
    def get_actions(self, request):
        actions = super().get_actions(request)
        if not request.user.is_superuser:
            actions.pop("approve", None)
            actions.pop("reject", None)
        return actions

    @admin.action(description="Отправить на модерацию")
    def submit_for_review(self, request, queryset):
        to_send = list(queryset.filter(status__in=[Status.DRAFT, Status.REJECTED]))
        for lb in to_send:
            lb.status = Status.APPROVED if settings.EDITOR_AUTOPUBLISH else Status.PENDING
            lb.save()
        if to_send and not settings.EDITOR_AUTOPUBLISH:
            self._notify_review(request, to_send)
        self.message_user(request, f"Отправлено на модерацию: {len(to_send)}")

    @admin.action(description="Одобрить и опубликовать")
    def approve(self, request, queryset):
        count = 0
        for lb in queryset.exclude(status=Status.APPROVED):
            lb.status = Status.APPROVED
            lb.rejection_reason = ""
            lb.save()
            count += 1
        self.message_user(request, f"Опубликовано: {count}", messages.SUCCESS)

    @admin.action(description="Отклонить")
    def reject(self, request, queryset):
        count = queryset.exclude(status=Status.REJECTED).update(status=Status.REJECTED)
        self.message_user(
            request, f"Отклонено: {count}. Причину можно написать в карточке лукбука.", messages.WARNING
        )


@admin.register(LookItem)
class LookItemAdmin(admin.ModelAdmin):
    """Отдельный список вещей: удобно смотреть, что кликают чаще всего."""

    list_display = ("title", "shop", "price", "lookbook", "clicks_count")
    list_filter = ("shop", "lookbook__season")
    search_fields = ("title", "shop", "lookbook__title")
    ordering = ("-clicks_count",)
    readonly_fields = ("clicks_count",)
    autocomplete_fields = ("lookbook",)


@admin.register(ItemClick)
class ItemClickAdmin(admin.ModelAdmin):
    list_display = ("created_at", "item", "lookbook_title", "user")
    list_filter = ("created_at",)
    date_hierarchy = "created_at"
    search_fields = ("item__title", "item__shop", "item__lookbook__title", "user__email")
    list_select_related = ("item__lookbook", "user")

    @admin.display(description="лукбук")
    def lookbook_title(self, obj):
        return obj.item.lookbook.title

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
