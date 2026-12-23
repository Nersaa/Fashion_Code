"""The stylist edits the questions and the result texts here and sees who got which type."""
from django import forms
from django.contrib import admin, messages
from django.db import models
from django.utils.html import format_html_join

from . import services
from .models import Attempt, Option, Question, Result
from .scoring import StyleType


class OptionInline(admin.TabularInline):
    model = Option
    max_num = len(StyleType.values)
    can_delete = False
    fields = ("type", "text_en", "text_ru", "text_uk")
    formfield_overrides = {models.CharField: {"widget": forms.Textarea(attrs={"rows": 2, "cols": 32})}}

    def get_extra(self, request, obj=None, **kwargs):
        return 0 if obj else self.max_num  # a new question gets its five answers

    def get_readonly_fields(self, request, obj=None):
        return ("type",) if obj else ()  # what an answer counts for is the test itself, not its wording


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = ("position", "__str__", "section")
    list_display_links = ("__str__",)
    list_filter = ("section",)
    fields = (("position", "section"), "text_en", "text_ru", "text_uk")
    inlines = [OptionInline]


@admin.register(Result)
class ResultAdmin(admin.ModelAdmin):
    list_display = ("__str__", "name_ru", "motto_ru")
    readonly_fields = ("key",)
    fieldsets = (
        (None, {
            "fields": ("key", ("name_en", "name_ru", "name_uk"), ("motto_en", "motto_ru", "motto_uk")),
            "description": "Fill in any language: empty ones fall back to a filled one. "
                           "“Several types” also shows the texts of every type that came close.",
        }),
        ("Description", {"fields": ("description_en", "description_ru", "description_uk")}),
        ("Visual code", {"fields": ("code_en", "code_ru", "code_uk")}),
        ("What to try", {"fields": ("advice_en", "advice_ru", "advice_uk")}),
    )

    def has_add_permission(self, request):
        return False  # one text per result, all of them exist from the start

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Attempt)
class AttemptAdmin(admin.ModelAdmin):
    list_display = ("user", "result_name", "score_line", "created_at", "completed_at")
    list_filter = ("result", "completed_at")
    search_fields = ("user__email",)
    date_hierarchy = "created_at"
    list_select_related = ("user", "order")
    fields = readonly_fields = ("user", "order", "result_name", "score_line", "answer_list", "created_at", "completed_at")
    actions = ["take_again"]

    @admin.display(description="result", ordering="result")
    def result_name(self, attempt):
        if not attempt.is_done:
            return f"not finished ({len(attempt.answers)} answered)"
        return attempt.get_result_display()

    @admin.display(description="answers per type")
    def score_line(self, attempt):
        scores = sorted(attempt.scores.items(), key=lambda item: -item[1])
        return ", ".join(f"{StyleType(t).label} {number}" for t, number in scores) or "—"

    @admin.display(description="answers")
    def answer_list(self, attempt):
        rows = []
        for question in services.questions():
            chosen = attempt.answers.get(str(question.pk))
            if chosen:
                option = next((o for o in question.options.all() if o.type == chosen), None)
                rows.append((question, option or "", StyleType(chosen).label))
        return format_html_join("", "<p><b>{}</b><br>{} <i>({})</i></p>", rows) or "—"

    @admin.action(description="Let them take the test again (erases the answers)", permissions=["change"])
    def take_again(self, request, queryset):
        for attempt in queryset:
            services.reopen(attempt)
        self.message_user(request, f"Opened again: {len(queryset)}", messages.SUCCESS)

    def has_add_permission(self, request):
        return False
