"""Links between documents come from their own sentences."""

from datetime import date

from stet.graph.links import Text, codes, links

TITLES = {
    1: "ABC 015: Paying on time",
    2: "ABC 018: Paying on time",
    3: "Supplier Payment Policy",
    4: "Bid notes",
}


def made(document, body):
    texts = [Text(n, n, title, "") for n, title in TITLES.items()] + [
        Text(9, document, TITLES[document], body)
    ]
    return [(k.kind, k.from_document, k.to_document, k.from_day) for k in links(texts)]


def test_a_sentence_that_says_replaces_gives_the_link_and_its_day():
    assert made(2, "This note replaces ABC 015 from 1 October 2025.") == [
        ("replaces", 2, 1, date(2025, 10, 1))
    ]


def test_replaced_by_turns_the_link_round():
    assert made(1, "This note was replaced by ABC 018.") == [("replaces", 2, 1, None)]


def test_a_name_alone_is_only_a_reference():
    assert made(4, "See the Supplier Payment Policy for the terms.") == [("refers to", 4, 3, None)]


def test_a_document_does_not_link_to_itself_and_a_code_in_a_word_is_not_a_name():
    assert made(1, "ABC 015 is short. XABC 018 and ABC 0181 are other things.") == []


def test_the_strongest_kind_is_kept_with_its_own_sentence():
    texts = [Text(n, n, t, "") for n, t in TITLES.items()]
    [link] = links([*texts, Text(9, 2, TITLES[2], "See ABC 015. This note replaces ABC 015.")])
    assert (link.kind, link.start) == ("replaces", 13)


def test_a_code_written_in_full_is_the_same_code():
    assert codes("Acme business code 05/11")[0][0] == codes("ABC 05/11")[0][0]
