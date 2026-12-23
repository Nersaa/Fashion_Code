"""Who may take the style test, saving the answers and counting the result.

A paid order for a plan with "opens the style test" gives one attempt. The attempt is created the
first time it is needed, so it doesn't matter where the order was paid or how the payment was
confirmed. A refunded order closes the test and its result."""
import random

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.billing.models import Order

from . import scoring
from .models import Attempt, Option, Question


class TestError(Exception):
    """code: "done" (already counted), "unanswered", "unknown_answer"."""

    __test__ = False  # not a test case, whatever the name says

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def attempts_for(user):
    """Everything this person may open: an attempt per paid order, plus a staff preview."""
    paid = Order.objects.filter(user=user, status=Order.Status.PAID, product__opens_style_test=True)
    for order in paid.filter(style_test__isnull=True):
        Attempt.objects.get_or_create(order=order, defaults={"user": user})
    return Attempt.objects.filter(user=user).filter(Q(order__isnull=True) | Q(order__status=Order.Status.PAID))


def current_attempt(user, pk=None):
    """The attempt to show: the one asked for, else the unfinished one, else the latest result."""
    attempts = attempts_for(user)
    if pk is not None:
        return attempts.filter(pk=pk).first()
    attempt = attempts.filter(completed_at__isnull=True).first() or attempts.first()
    if attempt is None and user.is_staff:
        attempt = Attempt.objects.create(user=user)
    return attempt


def has_unfinished(user) -> bool:
    return attempts_for(user).filter(order__isnull=False, completed_at__isnull=True).exists()


def questions():
    return list(Question.objects.prefetch_related("options"))


def answered(attempt, items) -> int:
    return sum(1 for q in items if str(q.pk) in attempt.answers)


def shuffled(attempt, question) -> list:
    """The answers in an order of their own for every person and question (always the same for
    them), so that the place in the list doesn't give away the type."""
    options = list(question.options.all())
    random.Random(f"{attempt.pk}-{question.pk}").shuffle(options)
    return options


def _locked(attempt):
    attempt = Attempt.objects.select_for_update().get(pk=attempt.pk)
    if attempt.is_done:
        raise TestError("done")
    return attempt


def save_answer(attempt, question_id, option_id) -> Attempt:
    with transaction.atomic():
        attempt = _locked(attempt)
        try:
            option = Option.objects.get(pk=option_id, question_id=question_id)
        except (Option.DoesNotExist, TypeError, ValueError) as exc:
            raise TestError("unknown_answer") from exc
        attempt.answers[str(option.question_id)] = option.type
        attempt.save(update_fields=["answers"])
    return attempt


def finish(attempt) -> Attempt:
    """Counts the result, once. Every question must have an answer."""
    with transaction.atomic():
        attempt = _locked(attempt)
        items = questions()
        if not items or answered(attempt, items) < len(items):
            raise TestError("unanswered")
        attempt.scores = scoring.count(attempt.answers[str(q.pk)] for q in items)
        attempt.result = scoring.result_for(attempt.scores)
        attempt.completed_at = timezone.now()
        attempt.save(update_fields=["scores", "result", "completed_at"])
    return attempt


def reopen(attempt) -> None:
    """The person takes the test again from the first question; the old answers are erased."""
    Attempt.objects.filter(pk=attempt.pk).update(answers={}, scores={}, result="", completed_at=None)
