"""
Lookbook admin = the author's workspace + moderation.

Roles:
  * superuser (owner): sees everything, changes the status, approves / rejects;
  * "Editor" group (the stylist): creates and edits lookbooks but cannot publish.
    Saving with "Send for review" ticked moves a look to "In review"
    (or publishes it right away when EDITOR_AUTOPUBLISH=True).
"""
from django import forms
from django.conf import settings
from django.contrib import admin, messages
from django.core.mail import mail_admins
from django.db.models import Count, Sum
from django.urls import reverse
from django.utils.html import format_html

from apps.quiz.scoring import StyleType

from .models import ItemClick, Lookbook, LookItem

Status = Lookbook.Status

STATUS_COLORS = {
    Status.DRAFT: "#7a7d8c",
    Status.PENDING: "#b7791f",
    Status.APPROVED: "#2f7d4f",
    Status.REJECTED: "#c53b4f",
}


class LookItemInline(admin.TabularInline):
    model = LookItem
    extra = 1
    fields = (
        "position", "image", "preview", "title_en", "title_ru", "title_uk",
        "shop", "price", "currency", "url", "clicks_count",
    )
    readonly_fields = ("preview", "clicks_count")

    @admin.display(description="preview")
    def preview(self, obj):
        if obj.pk and obj.image:
            return format_html('<img src="{}" style="height:64px;border-radius:4px" alt="">', obj.image.url)
        return "—"


class LookbookAdminForm(forms.ModelForm):
    send_to_review = forms.BooleanField(
        label="Send for review",
        required=False,
        initial=True,
        help_text="Untick to save as a draft that is not visible on the site.",
    )
    style_types = forms.MultipleChoiceField(
        label="Suits the types", choices=StyleType.choices, required=False, widget=forms.CheckboxSelectMultiple,
        help_text="The look is shown under the result to people whose style test came out as one of these types.",
    )

    class Meta:
        model = Lookbook
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.initial["style_types"] = [t for t in self.instance.style_types.split(",") if t]

    def clean_style_types(self):
        return ",".join(self.cleaned_data["style_types"])


@admin.register(Lookbook)
class LookbookAdmin(admin.ModelAdmin):
    form = LookbookAdminForm
    list_display = ("thumb", "__str__", "status_badge", "tier", "season", "items_total", "clicks_total", "updated_at")
    list_display_links = ("thumb", "__str__")
    list_filter = ("status", "tier", "season")
    search_fields = ("title_en", "title_ru", "title_uk", "items__shop", "items__title_en", "items__title_ru")
    prepopulated_fields = {"slug": ("title_en",)}
    inlines = [LookItemInline]
    actions = ["submit_for_review", "approve", "reject"]

    # --- list -----------------------------------------------------------------
    def get_queryset(self, request):
        return super().get_queryset(request).annotate(
            _items=Count("items", distinct=True), _clicks=Sum("items__clicks_count")
        )

    @admin.display(description="")
    def thumb(self, obj):
        if obj.cover:
            return format_html('<img src="{}" style="height:56px;width:42px;object-fit:cover" alt="">', obj.cover.url)
        return "—"

    @admin.display(description="status", ordering="status")
    def status_badge(self, obj):
        return format_html(
            '<span style="background:{};color:#fff;padding:2px 8px;border-radius:10px;font-size:12px">{}</span>',
            STATUS_COLORS.get(obj.status, "#555"),
            obj.get_status_display(),
        )

    @admin.display(description="pieces", ordering="_items")
    def items_total(self, obj):
        return obj._items

    @admin.display(description="clicks", ordering="_clicks")
    def clicks_total(self, obj):
        return obj._clicks or 0

    # --- form -----------------------------------------------------------------
    def get_fieldsets(self, request, obj=None):
        content = (None, {"fields": (
            ("title_en", "title_ru", "title_uk"),
            "slug", "cover", ("tier", "season"), "style_types",
        )})
        description = ("Description", {
            "fields": ("description_en", "description_ru", "description_uk"),
            "description": "Visible to everyone, including visitors without access. "
                           "Fill in any language: empty ones fall back to a filled one.",
        })
        if request.user.is_superuser:
            moderation = ("Moderation", {"fields": ("status", "rejection_reason", "published_at", "created_by")})
        else:
            moderation = ("Publishing", {"fields": ("send_to_review", "status", "rejection_reason")})
        return (content, description, moderation)

    def get_readonly_fields(self, request, obj=None):
        if request.user.is_superuser:
            return ("created_by",)
        return ("status", "rejection_reason", "published_at", "created_by")

    # --- saving ---------------------------------------------------------------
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
        mail_admins("Look waiting for review", f"Check and publish:\n{links}", fail_silently=True)

    # --- actions --------------------------------------------------------------
    def get_actions(self, request):
        actions = super().get_actions(request)
        if not request.user.is_superuser:
            actions.pop("approve", None)
            actions.pop("reject", None)
        return actions

    @admin.action(description="Send for review")
    def submit_for_review(self, request, queryset):
        to_send = list(queryset.filter(status__in=[Status.DRAFT, Status.REJECTED]))
        for lb in to_send:
            lb.status = Status.APPROVED if settings.EDITOR_AUTOPUBLISH else Status.PENDING
            lb.save()
        if to_send and not settings.EDITOR_AUTOPUBLISH:
            self._notify_review(request, to_send)
        self.message_user(request, f"Sent for review: {len(to_send)}")

    @admin.action(description="Approve and publish")
    def approve(self, request, queryset):
        count = 0
        for lb in queryset.exclude(status=Status.APPROVED):
            lb.status = Status.APPROVED
            lb.rejection_reason = ""
            lb.save()
            count += 1
        self.message_user(request, f"Published: {count}", messages.SUCCESS)

    @admin.action(description="Reject")
    def reject(self, request, queryset):
        count = queryset.exclude(status=Status.REJECTED).update(status=Status.REJECTED)
        self.message_user(
            request, f"Rejected: {count}. You can write the reason on the look page.", messages.WARNING
        )


@admin.register(LookItem)
class LookItemAdmin(admin.ModelAdmin):
    """All pieces in one list: handy to see what gets clicked the most."""

    list_display = ("__str__", "shop", "price", "lookbook", "clicks_count")
    list_filter = ("shop", "lookbook__season")
    search_fields = ("title_en", "title_ru", "title_uk", "shop", "lookbook__title_en", "lookbook__title_ru")
    ordering = ("-clicks_count",)
    readonly_fields = ("clicks_count",)
    autocomplete_fields = ("lookbook",)
    fields = (("title_en", "title_ru", "title_uk"), "lookbook", "position", "image", "shop", ("price", "currency"), "url", "clicks_count")


@admin.register(ItemClick)
class ItemClickAdmin(admin.ModelAdmin):
    list_display = ("created_at", "item", "lookbook_title", "user")
    list_filter = ("created_at",)
    date_hierarchy = "created_at"
    search_fields = ("item__title_en", "item__title_ru", "item__shop", "user__email")
    list_select_related = ("item__lookbook", "user")

    @admin.display(description="look")
    def lookbook_title(self, obj):
        return obj.item.lookbook

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
