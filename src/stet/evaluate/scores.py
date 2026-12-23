"""The arithmetic behind every published figure. Kept small so each line can be checked by hand."""

import math
from collections.abc import Collection, Iterable, Sequence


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


def mean_reciprocal(places: Sequence[int | None], within: int = 10) -> float:
    """1 for first place, 1/2 for second, 1/3 for third, and 0 when the right passage is not near the top."""
    return sum(1 / p for p in places if p is not None and p <= within) / len(places)


def right_version(found: Iterable[tuple[str, str]], right: Collection[tuple[str, str]]) -> bool:
    """Whether the first version shown of a right document is the right one. Each item is a document and a version."""
    documents = {document for document, _ in right}
    return next((item for item in found if item[0] in documents), None) in right


def changes(before: Sequence[int | None], after: Sequence[int | None], within: int = 10) -> dict[str, int]:
    """How many questions a step fixed and how many it broke. An average hides the second number."""
    was, now = ([p is not None and p <= within for p in places] for places in (before, after))
    pairs = list(zip(was, now, strict=True))
    return {"fixed": pairs.count((False, True)), "broke": pairs.count((True, False))}


def percentile(times: Sequence[int], part: float) -> int:
    return sorted(times)[max(0, math.ceil(part * len(times)) - 1)]
