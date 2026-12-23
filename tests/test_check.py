"""Nothing the model writes is shown until this code has found its proof in a document."""

import pytest

from stet.answer.check import check, locate
from stet.answer.draft import Draft, Quote, Statement

PAY = "2.1 Our standard terms are 60 days from receipt\nof a valid invoice.\n2.2 Small suppliers are paid within 30 days."
NOTE = "The supplier has paid all of its invoices in an average of 45 days or fewer."
SOURCES = [("Payment Policy Version 3", PAY), ("PPN 018", NOTE)]


def draft(text, *quotes):
    return Draft(
        statements=[Statement(text=text, quotes=[Quote(passage=n, words=w) for n, w in quotes])], covers="all"
    )


def reasons(d, sources=SOURCES):
    return [r.reason for r in check(d, sources).removed]


def test_a_quote_is_found_across_a_line_break_and_returned_in_the_words_of_the_document():
    start, end = locate(PAY, "60 days from receipt of a valid invoice")
    assert PAY[start:end] == "60 days from receipt\nof a valid invoice"


@pytest.mark.parametrize(
    ("body", "quote"),
    [
        ("four weeks’ notice in writing", "four weeks' notice"),
        ("a five‑year – or longer – term", "five-year - or longer - term"),
        ("limit is £250,000 a year", "limit is £250,000"),
    ],
)
def test_different_marks_for_the_same_character_still_match(body, quote):
    assert locate(body, quote)


@pytest.mark.parametrize(
    ("body", "quote"),
    [
        ("paid within 45 days of the invoice", "5 days of the invoice"),
        ("costs £25,000 in total", "000 in total"),
        ("costs £5,000,000 in total", "costs £5,000"),
        ("pay in 60 days", "pay in 60 working days"),
        ("Pay in 60 days", "pay in 6"),
        ("the policy applies", "policy"),
        ("anything", "   "),
    ],
)
def test_part_of_a_number_a_changed_word_or_a_single_word_is_not_a_quote(body, quote):
    assert locate(body, quote) is None


def test_a_supported_statement_is_kept_with_its_place_in_the_passage():
    result = check(draft("Suppliers are paid in 60 days.", (1, "Our standard terms are 60 days")), SOURCES)
    [kept] = result.kept
    [(source, start, end)] = kept.quotes
    assert (source, PAY[start:end]) == (0, "Our standard terms are 60 days")
    assert not result.removed


def test_an_invented_quote_removes_the_statement():
    assert reasons(draft("We pay in 20 days.", (1, "Our standard terms are 20 days"))) == ["quote not found"]


def test_a_real_quote_with_the_wrong_passage_number_is_not_accepted():
    assert reasons(draft("The average is 45 days.", (1, "an average of 45 days"))) == ["quote not found"]
    assert reasons(draft("The average is 45 days.", (9, "an average of 45 days"))) == ["quote not found"]


def test_a_statement_with_no_quote_is_removed():
    assert reasons(draft("Everything is fine.")) == ["no quote"]


def test_one_good_quote_does_not_excuse_a_bad_one():
    d = draft("The limit is 45 days.", (2, "an average of 45 days"), (1, "Our limit is 45 days"))
    assert reasons(d) == ["quote not found"]


@pytest.mark.parametrize(
    "text",
    [
        "The limit is 54 days.",
        "The limit is fifty-four days.",
        "It has been 45 days since 2024.",
        "It is 45.5 days.",
    ],
)
def test_a_number_that_is_not_in_the_quotes_removes_the_statement(text):
    assert reasons(draft(text, (2, "an average of 45 days"))) == ["number not in the quote"]


@pytest.mark.parametrize(
    "text",
    [
        "Version 3 of the policy gives 60 days.",
        "The terms are sixty days.",
        "One rule applies: 60 days.",
        "The limit is 60.",
    ],
)
def test_numbers_may_also_come_from_the_title_or_be_written_as_words(text):
    assert reasons(draft(text, (1, "Our standard terms are 60 days"))) == []


def test_a_number_from_the_question_is_not_proof():
    """Otherwise a question with a false number in it would get that number confirmed."""
    assert reasons(draft("Yes, payment takes 10 days.", (1, "Our standard terms are 60 days"))) == [
        "number not in the quote"
    ]


@pytest.mark.parametrize(
    ("text", "body"),
    [
        ("The terms are 60 months.", "Our standard terms are 60 days."),
        ("The terms are £60.", "Our standard terms are 60 days."),
        ("Pay within 5 days.", "Pay within 5 working days."),
        ("The cover is £5 billion.", "The cover is £5 million."),
        ("The cover is £5.", "The cover is £5 million."),
        ("The cover is £5bn.", "The cover is £5m."),
        ("It takes 1 month.", "It takes 2 months."),
        ("It costs £1.", "It costs very little here."),
        ("Notice is one month.", "Notice is one week."),
        ("The rate is 4%.", "The rate is 4 miles."),
    ],
)
def test_the_same_number_with_another_unit_is_not_proof(text, body):
    assert reasons(draft(text, (1, body)), [("Rules", body)]) == ["number not in the quote"]


@pytest.mark.parametrize(
    ("text", "body"),
    [
        ("The cover is £5 million.", "The cover is £5m."),
        ("The fine is 4 per cent.", "The fine is 4% of turnover."),
        ("The average was 51 days.", "average days to pay: 51"),
        ("Notice is one month.", "Notice is 1 month."),
        ("There is a 45-day limit.", "There is a limit of 45 days."),
        ("The limit is 60 days.", "The limit is 60 calendar days."),
        ("It starts on 1 January 2027.", "It applies on or after 1 January 2027."),
    ],
)
def test_the_same_quantity_in_another_form_is_proof(text, body):
    assert reasons(draft(text, (1, body)), [("Rules", body)]) == []


def test_strange_letters_do_not_stop_the_check():
    assert reasons(draft("The limit is \u017fix days.", (2, "an average of 45 days"))) == []


@pytest.mark.parametrize(
    "verdict",
    ["You comply with the rule.", "We would fail this check.", "This is a breach.", "We are not compliant."],
)
def test_a_verdict_that_no_source_gives_is_removed(verdict):
    assert reasons(draft(verdict, (2, "an average of 45 days"))) == ["verdict not in the quote"]


def test_a_verdict_in_the_words_of_the_source_is_kept():
    body = "A supplier that fails this test will fail the stage."
    d = draft("A supplier that misses the limit will fail the stage.", (1, "will fail the stage"))
    assert check(d, [("Rules", body)]).kept


@pytest.mark.parametrize(
    "opposite",
    [
        "The limit is not an average of 45 days.",
        "Suppliers never need an average of 45 days.",
        "It isn't an average of 45 days.",
        "Nobody has to show an average of 45 days.",
    ],
)
def test_a_not_that_no_quote_has_is_removed(opposite):
    assert reasons(draft(opposite, (2, "an average of 45 days"))) == ["a 'not' that is not in the quote"]


def test_a_not_from_the_source_is_kept():
    body = "Until then we do not have a valid certificate."
    d = draft("There is no valid certificate yet.", (1, "we do not have a valid certificate"))
    assert check(d, [("Email", body)]).kept


def test_no_later_than_is_a_limit_and_not_a_denial():
    assert not reasons(draft("Pay no later than an average of 45 days.", (2, "an average of 45 days")))


@pytest.mark.parametrize(
    ("text", "body"),
    [
        ("You pass the check.", "This passage explains the check."),
        ("You comply with the rule.", "Compliance with the rule is checked each year."),
        ("The bid is eligible.", "Bidders that are ineligible are told in writing."),
    ],
)
def test_a_word_that_only_looks_like_a_verdict_is_not_proof_of_one(text, body):
    assert reasons(draft(text, (1, body)), [("Rules", body)]) == ["verdict not in the quote"]


def test_a_not_that_the_sentence_leaves_out_removes_it():
    body = "Employees must not attend the site alone."
    sources = [("Rules", body)]
    assert reasons(draft("Employees must attend the site alone.", (1, body)), sources) == [
        "a 'not' in the quote is missing"
    ]
    assert reasons(draft("Employees may never attend the site alone.", (1, body)), sources) == []


def test_two_sentences_cannot_share_one_quote():
    text = "The average is 45 days. The supplier is well run."
    assert reasons(draft(text, (2, "an average of 45 days"))) == ["more than one sentence"]
