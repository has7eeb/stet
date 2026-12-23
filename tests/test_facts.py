"""Every fact is a place in the text, with amounts that can be compared."""

import pytest

from stet.graph.facts import dates, facts


@pytest.mark.parametrize(
    ("text", "kind", "amounts"),
    [
        ("Our standard terms are 60 days from receipt.", "duration", ("60 day",)),
        ("The value is £6.2 million a year.", "money", ("6200000 £",)),
        ("The insurance must be at least £15k.", "money", ("15000 £",)),
        ("2.1 A site manager can approve up to £5,000.", "money", ("5000 £",)),
        ("At least 95% of invoices are paid.", "percentage", ("95 %",)),
        ("Give three weeks of notice.", "duration", ("21 day",)),
        ("Use at least 14 characters.", "number", ("14",)),
        ("It starts on 1 October 2025.", "date", ("2025-10-01",)),
        ("Net zero by 2040.", "date", ("2040",)),
        ("You must not share a password.", "duty", ("must not",)),
    ],
)
def test_facts_are_found_in_a_form_that_can_be_compared(text, kind, amounts):
    [fact] = [f for f in facts(text) if f.kind == kind]
    assert fact.amounts == amounts


def test_a_fact_is_a_place_in_the_text_and_not_new_words():
    body = "1.1 We pay in 60 days.\n1.2 Small suppliers wait 30 days."
    assert [body[f.start : f.end] for f in facts(body)] == body.split("\n")


def test_the_number_of_a_paragraph_and_the_time_of_day_are_not_amounts():
    assert facts("4.2 Doors open at 7am.") == []


def test_dates_in_other_forms():
    assert dates("From 2026-01-31, 3/4/2026, 1st June 2024 and May 2025") == [
        "2026-01-31", "2026-04-03", "2024-06-01", "2025-05",
    ]  # fmt: skip
