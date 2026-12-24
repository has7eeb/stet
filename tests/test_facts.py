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
        ("Bring it back within a fortnight.", "duration", ("14 day",)),
        ("Use at least 14 characters.", "number", ("14 characters",)),
        ("A passenger may bring one bicycle free of charge.", "money", ("0 £",)),
        ("There is no extra fare for a bicycle.", "money", ("0 £",)),
        ("A bicycle costs £3 and there is no extra charge for a helmet.", "money", ("3 £",)),
        ("A parcel may weigh 15kg at most.", "number", ("15 kg",)),
        ("A parcel may weigh 15.0 kg at most.", "number", ("15 kg",)),
        ("A lorry may weigh 1,500 kg at most.", "number", ("1500 kg",)),
        ("You may take 2 10 kg parcels.", "number", ("10 kg", "2 parcels")),
        ("We take two bags of no more than 12.5 kilograms.", "number", ("12.5 kg",)),
        ("We would maintain 38 court buildings in the north.", "number", ("38 buildings",)),
        ("The bid covers fourteen rail depots and 1,200 staff.", "number", ("1200 staff", "14 depots")),
        # A number that starts a sentence is not the number of a paragraph
        ("30 days are allowed.", "duration", ("30 day",)),
        ("1. 30 days are allowed.", "duration", ("30 day",)),
        ("1 June 2025 is the last day.", "date", ("2025-06-01",)),
        ("It starts on 1 October 2025.", "date", ("2025-10-01",)),
        ("Net zero by 2040.", "date", ("2040",)),
        ("You must not share a password.", "duty", ("must not",)),
        ("The annual return was −5%.", "percentage", ("-5 %",)),
        ("The balance was -£5k in the end.", "money", ("-5000 £",)),
        ("A charge of 5-10% is usual.", "percentage", ("10 %",)),
        ("The deadline is one hundred and twenty days.", "duration", ("120 day",)),
        ("Pay within a hundred days.", "duration", ("100 day",)),
        ("It lasts between one hundred and two hundred days.", "duration", ("200 day",)),
        ("The limit is two hundred and fifty thousand pounds.", "money", ("250000 £",)),
        ("It takes one thousand two hundred and five days.", "duration", ("1205 day",)),
        ("The bid covers one hundred and five depots.", "number", ("105 depots",)),
    ],
)
def test_facts_are_found_in_a_form_that_can_be_compared(text, kind, amounts):
    [fact] = [f for f in facts(text) if f.kind == kind]
    assert fact.amounts == amounts


def test_a_fact_is_a_place_in_the_text_and_not_new_words():
    body = "1.1 We pay in 60 days.\n1.2 Small suppliers wait 30 days."
    assert [body[f.start : f.end] for f in facts(body)] == body.split("\n")


@pytest.mark.parametrize(
    "text",
    [
        "4.2 Doors open early.",
        "2 - The note is short.",
        "7. Suppliers sign the form.",
        "Section 12 tells suppliers what to send.",
        "Regulation 113 sets out payment terms.",
        "See PPN 02/20 and questions 4 and 5.",
        "The Regulations 2015 replaced earlier rules.",
        "Form 27 lists sites.",
        "There are 3.",
        "Tier 1 suppliers sign first.",
        "1 https://example.org/Search",
        "Give the share for each of the two previous six month reporting periods.",
    ],
)
def test_a_number_that_counts_nothing_is_not_a_fact(text):
    assert [f for f in facts(text) if f.kind == "number"] == []


def test_not_free_of_charge_is_no_price_of_nothing():
    assert facts("Delivery is not free of charge.") == []
    assert facts("Delivery is no longer free of charge.") == []


def test_the_month_of_may_is_not_a_permission():
    assert [f.kind for f in facts("The report of 3 May 2026 is short.")] == ["date"]
    assert [f.kind for f in facts("Doors open in May.")] == []
    assert [f.kind for f in facts("You may leave early.")] == ["duty"]


@pytest.mark.parametrize(
    ("text", "duty"),
    [
        ("Buyers do not need to publish this.", None),
        ("You don't have to reply.", None),
        ("It may not be possible to check this.", None),
        ("The cost cannot be compared.", None),
        ("You should not wait.", None),
        ("You must reply, but you do not need to sign.", "must"),
        ("You cannot claim twice.", "must not"),
        ("Staff are not allowed to share a password.", "must not"),
    ],
)
def test_what_is_only_not_needed_or_not_possible_is_not_forbidden(text, duty):
    assert [f.amounts for f in facts(text) if f.kind == "duty"] == ([(duty,)] if duty else [])


def test_an_amount_with_a_space_after_its_commas_is_one_amount():
    assert [f.amounts for f in facts("Works in all sectors: £4, 322, 012")] == [("4322012 £",)]


def test_a_web_address_holds_no_percentage_and_per_annum_is_not_pence():
    assert facts("See www.example.org/The%20Plan%201.65%209.pdf") == []
    assert [f.amounts for f in facts("Contracts over £5m p.a. need approval.")] == [("5000000 £",)]


def test_the_number_of_a_paragraph_and_the_time_of_day_are_not_amounts():
    assert facts("4.2 Doors open at 7am.") == []


def test_dates_in_other_forms():
    assert dates("From 2026-01-31, 3/4/2026, 1st June 2024 and May 2025") == [
        "2026-01-31", "2026-04-03", "2024-06-01", "2025-05",
    ]  # fmt: skip
