"""How the rules label two statements that are close in meaning. A warning must be right, so doubt is "unclear"."""

from datetime import date

import numpy as np
import pytest

from stet.graph.compare import BOTH, Statement, editions, label, near, on_the_day
from stet.graph.facts import facts, first_day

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
        (PAY.format(60), "We pay every supplier within 60 days."),
        # Several figures, and the same words
        ("The adult fee is £40 and the child fee is £10.", "The adult fee is £40 and the  child fee is £10."),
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
        # The same figures in other places. Only a reader can tell which figure belongs to what.
        ("The adult fee is £40 and the child fee is £10.", "The adult fee is £10 and the child fee is £40."),
        ("The child fee is £40.", "The adult fee is £40 and the child fee is £10."),
        ("The deposit must be at least £500.", "The deposit must be at most £500."),
        # Ten working days are often 14 days, and not always
        ("Your repair is ready within 10 working days.", "Your repair is ready within 14 days."),
        # Found by review: the same figure, and another price
        ("The yearly fee is £100 including VAT.", "The yearly fee is £100 excluding VAT."),
    ],
)
def test_what_may_be_two_questions_is_unclear(one, other):
    assert related(one, other) == "unclear"


@pytest.mark.parametrize(
    ("one", "other", "shown"),
    [
        ("The deposit must be at least £500.", "The deposit must be at most £300.", "real conflict"),
        ("The deposit must be at least £300.", "The deposit must be at most £500.", "different scope"),
        ("Reply no earlier than 1 June 2026.", "Reply no later than 1 May 2026.", "real conflict"),
        # Which figure is the limit here?
        ("The deposit must be at least £500, or £900 for a flat.", "The deposit must be at most £700.", "unclear"),
    ],
)  # fmt: skip
def test_a_least_and_a_most_agree_only_when_something_fits_between_them(one, other, shown):
    assert related(one, other) == shown


def test_sentences_that_are_not_close_enough_are_unclear():
    assert related(PAY.format(60), PAY.format(45), close=0.75) == "unclear"


def test_a_short_rule_whose_words_all_stand_in_a_longer_one_may_be_less_close():
    """The addition pulls the longer sentence away. Two shared words are too few for that: see PAY above."""
    short = "Urgent roof repairs: attend within 3 hours."
    longer = "Urgent roof repairs: attend within 2 hours on term days, and within 4 hours at other times."
    assert related(short, longer, close=0.75) == "real conflict"
    assert related(short, longer.replace("roof", "lift"), close=0.75) == "unclear"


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


def test_two_customers_that_share_one_of_their_figures_still_differ():
    """The first says 2 hours by day. "Both give the same figure" would hide that."""
    one = statement("At Harbour Mill we attend within 2 hours by day and within 4 hours at night.")
    other = statement("We attend within 4 hours, by day and at night.", document=2, title="Notes for buyers")
    assert label(one, other, 0.9, NAMES, lambda *_: False)[0] == "different scope"
    # The same two figures. The rules do not see which one is for the day, so they do not say that both agree.
    same = statement(
        "We attend within 2 hours by day and within 4 hours at night.", document=2, title="Notes"
    )
    assert label(one, same, 0.9, NAMES, lambda *_: False)[0] == "unclear"


def test_a_field_of_a_record_belongs_to_its_own_case():
    one, other = "Closing date: 2026-10-27", "Closing date: 2027-01-22"
    assert related(one, other, publisher=7) == "different scope"
    assert related("Contract: works; Threshold: £500", "Contract: works; Threshold: £900") == "real conflict"


@pytest.mark.parametrize(
    ("one", "other"),
    [
        ("Contract: works; Threshold: £5,372,609", "Contract: cleaning; Threshold: £663,540"),
        ("Works, all sectors - £4,322,012", "Services, all sectors - £328,352"),
        # A row that lost its heading says nothing about what its figure is for
        ("- £66,672", "- £111,676"),
        ("- £66,672", "The limit for small lots is £62,842."),
    ],
)
def test_a_row_of_a_table_is_compared_with_the_same_row_only(one, other):
    assert related(one, other) == "unclear"


def test_a_unit_is_not_a_subject():
    """Both sentences have "working days" and nothing else in common."""
    assert (
        related("The review takes up to 15 working days.", "We have 10 working days to send a reply.")
        == "unclear"
    )
    # "Before" is no subject either
    assert related("The buyer reads our reports 6 days before closing.", "Send questions 9 days before closing.") == "unclear"  # fmt: skip


def test_what_a_document_says_about_its_own_place_in_the_line_is_not_compared():
    a = statement("This note replaces note 3 from 1 April 2024.", title="Note 4")
    b = statement("This note replaces note 4 from 1 April 2025.", title="Note 9", document=2)
    assert label(a, b, 0.95, NAMES, lambda *_: False, replaced=True)[0] == "unclear"


def test_an_average_and_a_limit_for_each_case_can_both_be_true():
    average = "We pay suppliers within an average of 40 days."
    assert related("We pay suppliers within 60 days.", average) == "different scope"
    assert related("We pay suppliers within an average of 55 days.", average) == "real conflict"


def test_a_document_and_the_one_it_replaced_are_about_the_same_thing():
    """Each names its own first year, and one publisher wrote both. The day decides which one applies."""
    one = statement(
        "From 2024 we pay each supplier within 60 days.", kind="duration", title="Note 4", publisher=7
    )
    other = statement(
        "From 2025 we pay each supplier within 45 days.",
        kind="duration",
        title="Note 9",
        publisher=7,
        document=2,
    )
    never = lambda *_: False  # noqa: E731
    assert label(one, other, 0.9, NAMES, never)[0] == "different scope"
    assert label(one, other, 0.9, NAMES, never, replaced=True)[0] == "real conflict"


def test_a_sentence_is_compared_with_its_counterpart_and_not_with_the_neighbour_of_it():
    """The new version gives 30 days to central bodies, as the old one did. The 90 days are for somebody else."""
    old = [statement(f"{who} bodies publish within {n} days.") for who, n in (("Central", 30), ("Local", 90))]
    new = [
        statement(f"{who} bodies publish within {n} days.", document=2)
        for who, n in (("Central", 30), ("Local", 60))
    ]
    # Central, Local, Central, Local: near to each other, and nearest to their own counterpart
    vectors = np.array([[1, 0], [0.9, 0.436], [1, 0.01], [0.9, 0.43]], dtype=np.float32)
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
    assert [pair[:2] for pair in near([*old, *new], vectors, [0, 1, 2, 3])] == [(0, 2), (1, 3)]


def test_two_versions_that_changed_a_rule():
    version = {"document": 1, "title": "Payment terms"}
    assert related(PAY.format(60), PAY.format(45), **version) == "real conflict"
    assert related(PAY.format(60), "The buyer reviews this policy every two years.", **version) == "unclear"


def test_months_and_the_name_of_a_speaker_are_not_the_subject():
    names = NAMES | {"january", "dan", "foster"}
    a = statement("Dan Foster: we pay each supplier within 60 days since January.", kind="duration")
    b = statement(PAY.format(45), document=2, title="Notes for buyers")
    assert label(a, b, 0.9, names, lambda *_: False)[0] == "real conflict"


def test_who_wrote_and_who_got_an_email_are_not_its_subject():
    a = statement(PAY.format(60))._replace(
        heading="Email from Owen Mill to Dan Lane, 24 November 2026: New terms"
    )
    b = statement(PAY.format(45), document=2, title="Notes for buyers")
    assert label(a, b, 0.9, NAMES, lambda *_: False)[0] == "real conflict"
    about = a._replace(heading="Email from Dan Lane to Owen, 24 November 2026: Harbour")
    assert label(about, b, 0.9, NAMES, lambda *_: False)[0] == "different scope"


def test_two_texts_of_one_outside_publisher_are_left_open():
    """Its own dates and notes tell what replaced what. Two of its guides are mostly about two different things."""
    assert related(PAY.format(60), PAY.format(45), publisher=7) == "unclear"


def test_a_name_does_not_part_two_notes_of_one_outside_publisher():
    """Its notes are for everybody. A name in one of them is an example or a law, not the customer it is about."""
    one, other = "At Harbour Mill we attend within 4 hours.", "We attend within 2 hours."
    assert related(one, other) == "different scope"
    assert related(one, other, publisher=7) == "unclear"


def test_two_notes_on_one_subject_are_not_two_cases():
    """Only the code in front differs, so the later one is a new edition and not a form for another case."""
    figures = "Each buyer publishes contracts over £10,000.", "Each buyer publishes contracts over £12,000."
    titles = "ABC 09/21: Publishing contracts", "ABC 019: Publishing contracts"
    a, b = (
        statement(s, document=n, title=t, publisher=7)
        for n, (s, t) in enumerate(zip(figures, titles, strict=True))
    )
    assert label(a, b, 0.9, NAMES, lambda *_: False)[0] == "unclear"


@pytest.mark.parametrize(
    ("one", "other", "shown"),
    [
        ("The boiler costs £1,200 including VAT.", "The boiler costs £1,000.", "unclear"),
        ("The boiler costs £1,200 including VAT.", "The boiler costs £1,000 plus VAT.", "unclear"),
        ("The boiler costs £1,200 including VAT.", "The boiler costs £1,500 with VAT.", "real conflict"),
        ("The boiler costs £1,200 excluding VAT.", "The boiler costs £1,000 plus VAT.", "real conflict"),
    ],
)
def test_two_prices_are_compared_only_when_both_say_the_same_about_vat(one, other, shown):
    a, b = statement(one), statement(other, document=2, title="Notes for buyers")
    assert label(a, b, 0.9, NAMES | {"vat"}, lambda *_: False)[0] == shown


def test_a_figure_that_the_other_side_has_replaced_is_an_old_copy():
    assert related(PAY.format(60), PAY.format(45), old={(PAY.format(60), PAY.format(45))}) == "replaced"


ON = date(2026, 12, 23)


@pytest.mark.parametrize(
    ("label", "states", "one_line", "shown"),
    [
        ("real conflict", ("current", "unknown"), False, "real conflict"),
        ("real conflict", ("current", "replaced"), False, "replaced"),
        # Two different cases stay two cases when one of them has ended
        ("different scope", ("draft", "current"), False, "different scope"),
        ("different scope", ("replaced", "current"), False, "different scope"),
        ("different scope", ("replaced", "current"), True, "different scope"),
        ("real conflict", ("not yet in force", "current"), False, "not in force yet"),
        ("same meaning", ("replaced", "current"), False, "same meaning"),
        ("unclear", ("replaced", "current"), False, "unclear"),
        ("unclear", ("replaced", "current"), True, "unclear"),
    ],
)
def test_the_label_on_a_day(label, states, one_line, shown):
    assert on_the_day(label, "r", *states, one_line=one_line)[0] == shown


def test_the_periods_of_two_editions_are_no_two_cases():
    reason = "They are about different periods."
    assert on_the_day("different scope", reason, "replaced", "current", one_line=True)[0] == "replaced"
    assert (
        on_the_day("different scope", reason, "replaced", "current", one_line=False)[0] == "different scope"
    )


def test_a_figure_is_not_an_old_copy_before_the_day_on_which_it_was_replaced():
    both = "current", "current"
    for stored in ("replaced", "real conflict"):
        assert on_the_day(stored, "r", *both, one_line=False, started=False)[0] == "not in force yet"
    assert on_the_day("replaced", "r", *both, one_line=False, started=True) == ("replaced", "r")


def test_a_conflict_with_a_source_that_gives_no_dates_does_not_say_that_both_apply():
    assert on_the_day("real conflict", BOTH, "current", "unknown", one_line=False) == (
        "real conflict",
        "They give different figures, and one of the two does not say when it applies.",
    )


@pytest.mark.parametrize(
    ("one", "other", "same"),
    [
        ("Insurance certificate 2025", "Insurance certificate 2026", True),
        ("Insurance certificate 2025 to 2026", "Insurance certificate 2026 to 2027", True),
        # Each of these covers its own months, and a later one does not replace an earlier one
        ("Payment record, January to June 2024", "Payment record, January to June 2026", False),
        ("Payment policy", "Payment policy, draft of version 4", True),
        ("Site report: Harbour, May 2026", "Site report: Mill Lane, May 2026", False),
        ("Note 04/11: Yearly figures", "Note 08/13: Yearly figures", False),
    ],
)
def test_two_editions_of_one_paper(one, other, same):
    assert editions(one, other) == same


def test_a_rule_for_another_case_is_no_old_copy():
    """Found by review: the South depot has the figure that the North depot had last year."""
    words = "The daily allowance of the depot is £{}."
    a = statement(words.format(40), title="South depot: bid summary")
    b = statement(words.format(60), title="North depot: bid summary", document=2)
    assert label(a, b, 0.95, NAMES, lambda *_: True)[0] == "different scope"


def test_two_papers_of_one_place_are_not_two_cases():
    """Found by the pairs that were put aside: a price list and a guide of one barn answer the same question."""
    words = "Pay {}% of the price when you book the barn."
    a = statement(words.format(25), title="Wedding barn: booking conditions")
    b = statement(words.format(20), title="Wedding barn: guide for the office", document=2)
    assert label(a, b, 0.95, NAMES, lambda *_: False)[0] == "real conflict"


@pytest.mark.parametrize(
    ("sentence", "day"),
    [
        ("The price of a school meal will rise to £2.95 in March 2027.", date(2027, 3, 1)),
        ("From March 2027 a school meal costs £2.95.", date(2027, 3, 1)),
        # What happened in a month is no first day
        ("A school meal cost £2.95 on average in March 2026.", None),
        ("We will report the £2.95 that we paid in March 2026.", None),
    ],
)
def test_a_month_can_be_the_first_day(sentence, day):
    assert first_day(sentence) == day
