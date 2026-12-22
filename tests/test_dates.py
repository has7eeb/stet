from datetime import date

import pytest

from stet.dates import status

TODAY = date(2026, 12, 22)


@pytest.mark.parametrize(
    ("version", "expected"),
    [
        ({"valid_from": date(2026, 2, 2)}, "current"),
        ({"valid_from": date(2024, 1, 1), "valid_to": date(2026, 2, 1)}, "replaced"),
        ({"valid_from": date(2026, 1, 1), "valid_to": TODAY}, "current"),
        ({"valid_from": date(2027, 1, 1), "publisher_status": "current"}, "not yet in force"),
        ({"publisher_status": "out of date"}, "replaced"),
        ({"publisher_status": "draft"}, "draft"),
        ({"publisher_status": "current"}, "current"),
        ({}, "unknown"),
    ],
)
def test_status_on_a_day(version, expected):
    assert status(**version, on=TODAY) == expected
