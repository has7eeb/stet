from stet.answer.sentences import in_context, sentences, whole_sentence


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
