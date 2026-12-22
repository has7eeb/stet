"""The arithmetic behind every published figure. Kept small so each line can be checked by hand."""

import math
from collections.abc import Collection, Sequence


def first_right(found: Sequence[int], right: Collection[int]) -> int | None:
    """The place of the first right passage, counting from 1. None if it was not found."""
    return next((place for place, passage in enumerate(found, start=1) if passage in right), None)


def share(places: Sequence[int | None], within: int) -> float:
    """The share of questions whose first right passage is within the first `within` places."""
    if not places:
        raise ValueError("There are no questions to score")
    return sum(place is not None and place <= within for place in places) / len(places)


def spread(right: int, total: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson's 95% interval: how far the true share could be from the measured one with this few questions."""
    p, zz = right / total, z * z
    middle = (p + zz / (2 * total)) / (1 + zz / total)
    half = z * math.sqrt(p * (1 - p) / total + zz / (4 * total * total)) / (1 + zz / total)
    return middle - half, middle + half
