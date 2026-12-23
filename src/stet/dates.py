"""What we can say about a version of a document on a given day, using dates and the publisher's own words."""

from datetime import date
from typing import Literal

Status = Literal["current", "replaced", "not yet in force", "draft", "unknown"]


def status(
    *,
    on: date,
    valid_from: date | None = None,
    valid_to: date | None = None,
    publisher_status: str | None = None,
) -> Status:
    """A draft or a version marked as out of date never counts as current, whatever its dates say. Then the dates
    decide, then the publisher's label. With none of these, the honest answer is 'unknown'."""
    if publisher_status == "draft":
        return "draft"
    if valid_from and valid_from > on:
        return "not yet in force"
    if (valid_to and valid_to < on) or publisher_status == "out of date":
        return "replaced"
    if valid_from or publisher_status == "current":
        return "current"
    return "unknown"
