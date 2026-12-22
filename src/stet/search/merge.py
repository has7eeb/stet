"""Joins the results of several searches into one list."""

from collections.abc import Sequence


def merge(lists: Sequence[Sequence[int]], k: int = 60) -> list[int]:
    """Reciprocal rank fusion. Each search gives a passage 1 / (k + its position), and the points are added up.

    Only positions are used. The two searches score on different scales, so their raw scores cannot be added.
    `k` softens the lead of first place. 60 is the value from the original paper.
    """
    points: dict[int, float] = {}
    for found in lists:
        for position, passage in enumerate(dict.fromkeys(found), start=1):
            points[passage] = points.get(passage, 0) + 1 / (k + position)
    return sorted(points, key=lambda passage: -points[passage])
