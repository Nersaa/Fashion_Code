"""How the style test is counted. The rule is the stylist's own: one answer is one point, every
question weighs the same, and the types that got as many answers as the leader or one fewer count
as close. One close type is a plain result, two are a mixed one, three or more a multi-faceted one."""
from itertools import combinations

from django.db import models

CLOSE = 1  # this many answers behind the leader still counts as close


class StyleType(models.TextChoices):
    """The five types; the order is the one of the answers in the stylist's test (А, Б, В, Г, Д)."""

    ROMANTIC = "romantic", "Romantic"
    DRAMATIC = "dramatic", "Dramatic"
    GAMINE = "gamine", "Gamine"
    NATURAL = "natural", "Natural"
    CLASSIC = "classic", "Classic"


TYPES = StyleType.values
MULTI = "multi"


def pair_key(first: str, second: str) -> str:
    """"romantic-classic", whichever of the two came first."""
    return "-".join(sorted((first, second), key=TYPES.index))


RESULT_CHOICES = (
    [(value, label) for value, label in StyleType.choices]
    + [(pair_key(a, b), f"{StyleType(a).label} + {StyleType(b).label}") for a, b in combinations(TYPES, 2)]
    + [(MULTI, "Several types (three or more)")]
)


def count(answers) -> dict:
    """The types chosen in the answers -> how many times each one was."""
    answers = list(answers)
    return {value: answers.count(value) for value in TYPES}


def close_types(scores: dict) -> list:
    """The leader and the types close to it, the most answers first."""
    top = max(scores.values())
    return sorted((t for t in TYPES if scores[t] >= top - CLOSE), key=lambda t: (-scores[t], TYPES.index(t)))


def result_for(scores: dict) -> str:
    close = close_types(scores)
    if len(close) == 1:
        return close[0]
    return pair_key(*close) if len(close) == 2 else MULTI
