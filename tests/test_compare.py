"""How the rules label two statements that are close in meaning. A warning must be right, so doubt is "unclear"."""

from datetime import date

import pytest

from stet.graph.compare import Statement, label, on_the_day
from stet.graph.facts import facts

NAMES = {"harbour", "mill", "lane", "owen"}


def statement(sentence, *, document=1, title="Payment terms", kind=None, publisher=None):
    fact = next(f for f in facts(sentence) if f.kind == kind or (kind is None and f.kind != "duty"))
    return Statement(1, document, 1, title, "v1", "", sentence, fact, None, False, publisher)


def related(one, other, *, close=0.9, old=(), **more):
    a, b = statement(one, **more), statement(other, **({"document": 2, "title": "Notes for buyers"} | more))
    return label(a, b, close, NAMES, lambda copy, rule: (copy.sentence, rule.sentence) in old)[0]


PAY = "We pay each supplier within {} days."


def test_two_sources_that_answer_one_question_differently_are_in_conflict():
    assert related(PAY.format(60), PAY.format(45)) == "real conflict"
    assert related("Records are kept for seven years after a contract ends.", "Keep each record for six years after the contract ends.") == "real conflict"  # fmt: skip


@pytest.mark.parametrize(
    ("one", "other"),
    [
        (PAY.format(60), PAY.format(60)),
        # One adds a figure to the one that they share
        ("The wait is eight working days.", "The wait is eight working days and not 10 days as before."),
    ],
)
def test_the_same_figure_is_no_conflict(one, other):
    assert related(one, other) == "same meaning"


@pytest.mark.parametrize(
    ("one", "other"),
    [
        # Few words in common: two rules about two things
        ("We confirm a complaint within one working day.", "Hold a review with the customer after 30 days."),
        # The words agree and what is counted does not
        ("Each bid needs 3 references from customers.", "Each bid needs 2 signatures from customers."),
    ],
)
def test_what_may_be_two_questions_is_unclear(one, other):
    assert related(one, other) == "unclear"


def test_sentences_that_are_not_close_enough_are_unclear():
    assert related(PAY.format(60), PAY.format(45), close=0.75) == "unclear"


@pytest.mark.parametrize(
    ("one", "other", "titles"),
    [
        # The customer is named on one side only
        ("At Harbour Mill we attend within 4 hours.", "We attend within 2 hours.", ("Rules", "Notes")),
        ("Owen agreed a margin of 5% for this bid only.", "We agreed a margin of 6%.", ("Rules", "Notes")),
        # A form that is filled in for each case
        ("The closing date is 8 January 2027.", "The closing date is 9 March 2027.", ("Rail depot: bid summary", "Court repairs: bid summary")),
        ("We had 35 calls in August 2026.", "We had 33 calls in October 2026.", ("Rules", "Notes")),
        ("Give at least 5 days of notice.", "Give notice of up to 20 days.", ("Rules", "Notes")),
    ],
)  # fmt: skip
def test_both_can_be_true(one, other, titles):
    kind = "number" if "calls" in one else None
    a, b = (
        statement(s, document=n, title=t, kind=kind)
        for n, (s, t) in enumerate(zip((one, other), titles, strict=True))
    )
    assert label(a, b, 0.9, NAMES, lambda *_: False)[0] == "different scope"


def test_a_field_of_a_record_belongs_to_its_own_case():
    one, other = "Closing date: 2026-10-27", "Closing date: 2027-01-22"
    assert related(one, other, publisher=7) == "different scope"
    rows = "Contract: works; Threshold: £5,372,609", "Contract: cleaning; Threshold: £663,540"
    assert related(*rows) == "different scope"
    assert related("Contract: works; Threshold: £500", "Contract: works; Threshold: £900") == "real conflict"


def test_months_and_the_name_of_a_speaker_are_not_the_subject():
    names = NAMES | {"january", "dan", "foster"}
    a = statement("Dan Foster: we pay each supplier within 60 days since January.", kind="duration")
    b = statement(PAY.format(45), document=2, title="Notes for buyers")
    assert label(a, b, 0.9, names, lambda *_: False)[0] == "real conflict"


def test_two_texts_of_one_outside_publisher_are_left_open():
    """Its own dates and notes tell what replaced what. Two of its guides are mostly about two different things."""
    assert related(PAY.format(60), PAY.format(45), publisher=7) == "unclear"


def test_a_figure_that_the_other_side_has_replaced_is_an_old_copy():
    assert related(PAY.format(60), PAY.format(45), old={(PAY.format(60), PAY.format(45))}) == "replaced"


ON = date(2026, 12, 23)


@pytest.mark.parametrize(
    ("label", "states", "same_document", "shown"),
    [
        ("real conflict", ("current", "unknown"), False, "real conflict"),
        ("real conflict", ("current", "replaced"), False, "replaced"),
        ("different scope", ("draft", "current"), False, "not in force yet"),
        ("real conflict", ("not yet in force", "current"), False, "not in force yet"),
        ("same meaning", ("replaced", "current"), False, "same meaning"),
        # What the rules left open stays open. Only two versions of one document are surely about the same thing.
        ("unclear", ("replaced", "current"), False, "unclear"),
        ("unclear", ("replaced", "current"), True, "replaced"),
    ],
)
def test_the_label_on_a_day(label, states, same_document, shown):
    assert on_the_day(label, "r", *states, same_document=same_document)[0] == shown
