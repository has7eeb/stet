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


@pytest.mark.parametrize(
    ("on", "expected"),
    [
        (date(2025, 6, 1), "current"),
        (date(2025, 9, 30), "current"),
        (date(2025, 10, 1), "replaced"),
        (TODAY, "replaced"),
    ],
)
def test_a_version_that_is_out_of_date_now_did_apply_before_it_ended(on, expected):
    ended = {"publisher_status": "out of date", "valid_to": date(2025, 9, 30)}
    assert status(**ended, on=on, today=TODAY) == expected


def test_a_version_ends_on_the_day_before_another_one_replaces_it():
    replaced = {
        "valid_from": date(2020, 1, 1),
        "valid_to": date(2026, 12, 31),
        "replaced_from": date(2026, 6, 1),
    }
    assert status(**replaced, on=date(2026, 5, 31)) == "current"
    assert status(**replaced, on=date(2026, 6, 1)) == "replaced"


def test_a_label_of_today_does_not_decide_about_an_earlier_day():
    assert status(publisher_status="out of date", on=date(2025, 6, 1), today=TODAY) == "unknown"
    assert status(publisher_status="out of date", on=TODAY, today=TODAY) == "replaced"
