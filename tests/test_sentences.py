import pytest

from stet.answer.sentences import before, in_context, in_full, more_than_one, sentences, whole_sentence


def cut(body):
    return [body[a:b] for a, b in sentences(body)]


def test_text_is_cut_at_the_end_of_sentences_and_lines():
    assert cut("Pay in 60 days. Is that all? Yes\n- one item\n- another") == [
        "Pay in 60 days.",
        "Is that all?",
        "Yes",
        "- one item",
        "- another",
    ]


def test_short_forms_and_list_numbers_do_not_end_a_sentence():
    for whole in (
        "Suppliers must hold e.g. ISO 9001 or approx. £5 million of cover.",
        "See para. 4 and No. 7 of the note, i.e. the last ones.",
        "12. Buyers must pay on time.",
        "a) Mr. Price signs, etc. and then the board.",
    ):
        assert cut(whole) == [whole]
    assert cut("The answer is no. We pay later.") == ["The answer is no.", "We pay later."]


def test_a_quote_over_two_sentences_gets_both():
    body = "One. Two is here. Three is there. Four."
    a, b = whole_sentence(body, body.index("is here"), body.index("is there"))
    assert body[a:b] == "Two is here. Three is there."


def test_a_sentence_in_context_has_the_two_before_it_and_the_line_above_its_list():
    body = "One. Two. Three. They must sign it."
    assert in_context(body, body.index("They"), len(body)) == "Two. Three. They must sign it."
    assert in_context(body, 0, 4) == "One."
    body = "Zero. One. Two.\nYou must not:\n- smoke\n- run"
    assert in_context(body, body.index("- run"), len(body)) == "One. Two. You must not: - run"


WRAPPED = """You must not:
- Copy records for
  outside use.
- Edit records at the
Head Office.
- Publish records.
- Delete records."""


@pytest.mark.parametrize("words", ["- Delete records.", "- Publish records.", "  outside use."])
def test_a_line_that_goes_on_inside_a_list_does_not_hide_the_line_above_the_list(words):
    start = WRAPPED.index(words)
    assert in_full(WRAPPED, start, start + len(words)) == f"You must not: {words}"


def test_a_new_line_above_a_list_counts_and_so_does_a_paragraph_inside_it():
    body = "You must:\n- sign it.\nYou must not:\n- run.\nStaff may ask for help.\n- walk."
    assert before(body, body.index("- run")) == "You must: - sign it. You must not:"
    assert in_full(body, body.index("- walk"), len(body)) == "- walk."


@pytest.mark.parametrize(
    ("text", "several"),
    [
        ("b. where it is urgent, the period may be 10 days.", False),
        ("3. where it is urgent, the period may be 10 days.", False),
        ("Pay now. where it is urgent, the period may be 10 days.", True),
        ("Choose b. where it is urgent, the period may be 10 days.", True),
    ],
)
def test_the_letter_of_a_list_item_is_no_sentence_of_its_own(text, several):
    assert more_than_one(text) == several


def test_each_row_of_a_table_is_a_sentence_of_its_own():
    """The names of the columns can start with a small letter, and then the whole table was one sentence."""
    rows = ["route: Sound; fare: £12.00; notes: Adult", "route: Outer; fare: £43.00; notes: Car over 5 m"]
    body = "\n".join(rows)
    assert [body[a:b] for a, b in sentences(body)] == rows
    wrapped = "Pay is monthly, and\nnote: this line goes on."
    assert len(sentences(wrapped)) == 1
