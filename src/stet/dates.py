"""What we can say about a version of a document on a given day, using dates and the publisher's own words."""

from datetime import date
from typing import Literal

Status = Literal["current", "replaced", "not yet in force", "draft", "unknown"]


def status(
    *,
    on: date,
    valid_from: date | None = None,
    valid_to: date | None = None,
    replaced_from: date | None = None,
    publisher_status: str | None = None,
    today: date | None = None,
) -> Status:
    """A draft never counts as current, whatever its dates say. Then the dates decide, then the publisher's label.
    `valid_to` is the last day and `replaced_from` is the first day of what came after, and the earlier one counts.
    The label "out of date" is about `today`. For a day before that, a known end after the day shows that the version
    still applied, and without one the honest answer is 'unknown'."""
    if publisher_status == "draft":
        return "draft"
    if valid_from and valid_from > on:
        return "not yet in force"
    if (valid_to and valid_to < on) or (replaced_from and replaced_from <= on):
        return "replaced"
    past = today is not None and on < today
    if publisher_status == "out of date" and not past:
        return "replaced"
    if past and (valid_to or replaced_from):
        return "current"
    if publisher_status != "out of date" and (valid_from or publisher_status == "current"):
        return "current"
    return "unknown"
