from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.core.i18n import Translated

from .scoring import RESULT_CHOICES, StyleType


class Question(models.Model):
    class Section(models.TextChoices):
        IDENTITY = "identity", _("My style identity")
        HABITS = "habits", _("My real habits")
        LANGUAGE = "language", _("My visual language")
        WISHES = "wishes", _("The version of me I want")

    position = models.PositiveSmallIntegerField("order", default=0)
    section = models.CharField("part of the test", max_length=10, choices=Section.choices)
    text_en = models.CharField("question (EN)", max_length=300, blank=True)
    text_ru = models.CharField("question (RU)", max_length=300, blank=True)
    text_uk = models.CharField("question (UK)", max_length=300, blank=True)
    text = Translated("text")

    class Meta:
        verbose_name = "question"
        verbose_name_plural = "questions"
        ordering = ["position", "id"]

    def __str__(self):
        return self.text or f"question {self.pk}"

    def clean(self):
        if not (self.text_en or self.text_ru or self.text_uk):
            raise ValidationError({"text_en": "Write the question in at least one language."})


class Option(models.Model):
    """One of a question's answers. Each stands for one type; the site never says which."""

    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="options")
    type = models.CharField("counts for", max_length=10, choices=StyleType.choices)
    text_en = models.CharField("answer (EN)", max_length=300, blank=True)
    text_ru = models.CharField("answer (RU)", max_length=300, blank=True)
    text_uk = models.CharField("answer (UK)", max_length=300, blank=True)
    text = Translated("text")

    class Meta:
        verbose_name = "answer"
        verbose_name_plural = "answers"
        ordering = ["id"]
        constraints = [models.UniqueConstraint(fields=["question", "type"], name="one_answer_per_type")]

    def __str__(self):
        return self.text or self.get_type_display()


class Result(models.Model):
    """The texts of one result: five types, ten pairs and "several types"."""

    key = models.CharField("result", max_length=20, choices=RESULT_CHOICES, unique=True)
    name_en = models.CharField("name (EN)", max_length=120, blank=True)
    name_ru = models.CharField("name (RU)", max_length=120, blank=True)
    name_uk = models.CharField("name (UK)", max_length=120, blank=True)
    motto_en = models.CharField("motto (EN)", max_length=200, blank=True)
    motto_ru = models.CharField("motto (RU)", max_length=200, blank=True)
    motto_uk = models.CharField("motto (UK)", max_length=200, blank=True)
    description_en = models.TextField("description (EN)", blank=True)
    description_ru = models.TextField("description (RU)", blank=True)
    description_uk = models.TextField("description (UK)", blank=True)
    code_en = models.TextField("visual code (EN)", blank=True)
    code_ru = models.TextField("visual code (RU)", blank=True)
    code_uk = models.TextField("visual code (UK)", blank=True)
    advice_en = models.TextField("what to try (EN)", blank=True)
    advice_ru = models.TextField("what to try (RU)", blank=True)
    advice_uk = models.TextField("what to try (UK)", blank=True)
    name = Translated("name")
    motto = Translated("motto")
    description = Translated("description")
    code = Translated("code")
    advice = Translated("advice")

    class Meta:
        verbose_name = "result text"
        verbose_name_plural = "result texts"
        ordering = ["id"]

    def __str__(self):
        return self.get_key_display()


class Attempt(models.Model):
    """One purchase is one attempt: the answers are saved as the person goes, the result is
    counted once. Staff have attempts without an order, to preview the test."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="style_tests", verbose_name="who")
    order = models.OneToOneField(
        "billing.Order", null=True, blank=True, on_delete=models.SET_NULL, related_name="style_test", verbose_name="order"
    )
    answers = models.JSONField("answers", default=dict, blank=True)  # {"question id": type}
    scores = models.JSONField("answers per type", default=dict, blank=True)  # {type: number}, once finished
    result = models.CharField("result", max_length=20, choices=RESULT_CHOICES, blank=True)
    created_at = models.DateTimeField("opened", auto_now_add=True)
    completed_at = models.DateTimeField("finished", null=True, blank=True)

    class Meta:
        verbose_name = "test taken"
        verbose_name_plural = "tests taken"
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.user} · {self.get_result_display() or 'not finished'}"

    @property
    def is_done(self) -> bool:
        return self.completed_at is not None
