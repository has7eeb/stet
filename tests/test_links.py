"""Links between documents come from their own sentences."""

from datetime import date

import pytest

from stet.graph.links import Text, codes, links

TITLES = {
    1: "ABC 015: Paying on time",
    2: "ABC 018: Paying on time",
    3: "Supplier Payment Policy",
    4: "Bid notes",
    5: "Guidance: Contract Termination (HTML)",
    6: "Guidance: Exclusions (HTML)",
    7: "River bridge painting: bid summary",
    8: "River bridge painting: risk list",
    9: "Supplier record: Kestrel Lifts",
    10: "Board paper: payment action plan",
    11: "Action Note 09/20: The Building Playbook",
    12: "Site report: Mill House, May 2026",
    13: "Site report: Mill House, June 2026",
    14: "Mill House: services contract",
    15: "Provision of Window Cleaning Services",
    16: "Acme business code (ABC) 04/16: Small contracts",
    17: "Acme policy update: April 2011",
    18: "Grounds Maintenance: 2027-2031",
    19: "Berth prices 2025",
}


def made(document, *bodies, titles=TITLES, groups=None):
    groups = groups or {}
    texts = [Text(n, n, title, "", groups.get(n, 0)) for n, title in titles.items()]
    texts += [
        Text(100 + n, document, titles[document], b, groups.get(document, 0)) for n, b in enumerate(bodies)
    ]
    return sorted(
        ((k.kind, k.from_document, k.to_document, k.from_day) for k in links(texts)), key=lambda k: k[:3]
    )


@pytest.mark.parametrize(
    "body",
    [
        "This note replaces ABC 015 from 1 October 2025.",
        "From 1 October 2025 it replaces ABC 015.",
        "Replaces: ABC 015, with effect from 1 October 2025",
        "ABC 018 replaces ABC 015 from 1 October 2025.",
        "This note will replace ABC 15 from 1 October 2025.",
    ],
)
def test_a_document_that_says_it_replaces_another_gives_the_link_and_its_day(body):
    assert made(2, body) == [("replaces", 2, 1, date(2025, 10, 1))]


def test_replaced_by_turns_the_link_round():
    assert made(1, "This note was replaced by ABC 018.") == [("replaces", 2, 1, None)]


@pytest.mark.parametrize(
    "body",
    [
        "ABC 018 replaces ABC 015 from 1 October 2025.",
        "ABC 015 was replaced by ABC 018 on 1 October 2025.",
    ],
)
def test_what_a_third_document_says_about_two_others_replaces_nothing(body):
    """Anyone could write it, and the document that holds the sentence is not one of the two."""
    assert made(4, body) == [("refers to", 4, 1, None), ("refers to", 4, 2, None)]


@pytest.mark.parametrize(
    "body",
    [
        "This note does not replace ABC 015.",
        "This note no longer replaces ABC 015.",
        "Part 1 replaces ABC 015.",
        "This note replaces the relevant provisions of ABC 015.",
        "This note replaces the guidance on bonds in ABC 015.",
        # Found by review: a condition behind the name
        "This note replaces ABC 015 only for contractors.",
        "This note replaces ABC 015 for contractors.",
        "This note replaces ABC 015 and ABC 16, but only in schools.",
        "This note replaces ABC 015 if the board approves it.",
        "ABC 015 is replaced by this note until the new law starts.",
        "This note replaces our old letter and reflects changes to the law since 2016, including the start of a new body"
        " that looks at large projects, as ABC 015 explains.",
    ],
)
def test_a_part_or_a_denial_does_not_replace_the_whole_document(body):
    assert [kind for kind, *_ in made(2, body)] == ["refers to"]


def test_the_day_on_which_the_old_document_was_issued_is_not_the_day_of_the_change():
    assert made(2, "This note replaces ABC 015 dated 9 May 2012.") == [("replaces", 2, 1, None)]


def test_a_later_sentence_with_a_day_adds_it_and_of_two_different_days_the_later_counts():
    first = "This note replaces ABC 015."
    assert made(2, first, "It replaces ABC 015 from 1 June 2025.") == [("replaces", 2, 1, date(2025, 6, 1))]
    days = "It replaces ABC 015 from 1 July 2025.", "It replaces ABC 015 from 1 June 2025."
    # Only from the later of the two days is it sure that the old one no longer applies
    assert made(2, first, *days) == [("replaces", 2, 1, date(2025, 7, 1))]


def test_the_sentence_that_gives_the_day_is_the_proof():
    """Without it the day would stay when that sentence is gone."""
    says = (
        "This note replaces ABC 015.",
        "This note replaces ABC 015 from 1 June 2027.",
        "It replaces ABC 015.",
    )
    texts = [Text(1, 1, TITLES[1], ""), *(Text(n, 2, TITLES[2], s) for n, s in enumerate(says, 10))]
    assert [(k.passage_id, k.from_day) for k in links(texts)] == [(11, date(2027, 6, 1))]


@pytest.mark.parametrize(
    "body",
    [
        "This note replaces our old letter and refers to ABC 015.",
        "This note replaces ABC 018 and refers to ABC 015.",
        "This note replaces our old letter and should be read with ABC 015.",
        "This note replaces our old letter, which ABC 018 explains, and supports ABC 015.",
    ],
)
def test_a_second_statement_after_replaces_is_about_something_else(body):
    assert ("refers to", 4, 1, None) in made(4, body)


def test_a_name_alone_is_only_a_reference():
    assert made(4, "See the supplier payment policy for the terms.") == [("refers to", 4, 3, None)]


@pytest.mark.parametrize(
    "body", ["ABC 018 applies to this bid.", "We bid under ABC 018.", "It follows ABC 018."]
)
def test_a_rule_that_applies_here_is_linked_from_the_rule(body):
    assert made(4, body) == [("applies to", 2, 4, None)]


def test_a_document_that_says_what_it_applies_to():
    assert made(2, "This note applies to the Mill House contract.") == [("applies to", 2, 14, None)]


def test_a_note_that_tells_when_another_note_of_its_series_applies_is_not_a_case_of_it():
    assert made(1, "If the notice was published in 2026, ABC 018 applies.") == [("refers to", 1, 2, None)]


def test_a_rule_that_does_not_apply_is_only_a_reference():
    assert made(4, "ABC 018 does not apply to this bid.") == [("refers to", 4, 2, None)]
    # Found by review
    assert made(4, "This bid does not apply to ABC 018.") == [("refers to", 4, 2, None)]
    assert made(4, "We do not bid under ABC 018.") == [("refers to", 4, 2, None)]


@pytest.mark.parametrize(
    ("body", "others"),
    [
        ("See the guidance on contract termination for more.", {5}),
        ("See guidance on exclusions.", {6}),
        ("Exclusions are rare.", set()),
        ("The board approved the payment action plan.", {10}),
        ("We owe money to Kestrel Lifts.", {9}),
        ("Read the Building Playbook first.", {11}),
        ("See ABC 15 and 18.", {1}),
        ("See ABCs 015, ABC 018.", {1, 2}),
        ("The provision of window cleaning services is rare.", set()),
        ("The Provision of Window Cleaning Services is out.", {15}),
        # Two papers are about the same job, and the name does not say which one is meant
        ("The river bridge bid is out.", {7, 8}),
        # The contract is called after the customer. The reports only mention the customer in their titles.
        ("The boiler at Mill House is out.", {14}),
        # What sort of paper it is, or an ordinary piece of work, does not name one paper
        ("This Acme business code (ABC) covers grounds maintenance and Acme policy.", set()),
        ("See ABC 04/16.", {16}),
        # The subject of a guide is a subject. Only "guidance on" it means the guide.
        ("Contract Termination needs a notice.", set()),
        ("A supplier payment policy helps every buyer.", set()),
        # The year of an edition can stand in front or behind
        ("This notice replaces the berth prices of 2025.", {19}),
        ("The 2025 berth prices are out.", {19}),
        ("The berth prices went up in 2025.", set()),
    ],
)
def test_the_names_that_a_document_goes_by(body, others):
    assert {to for _, _, to, _ in made(4, body)} == others


def test_a_list_of_codes_names_each_one():
    titles = {1: "ABC 04/23: Steel", 2: "ABC 11/16: Steel in projects", 3: "ABC 010: Steel again"}
    assert [k[:3] for k in made(3, "This note replaces ABCs 04/23 and 11/16.", titles=titles)] == [
        ("replaces", 3, 1), ("replaces", 3, 2),
    ]  # fmt: skip


def test_a_document_does_not_link_to_itself_and_a_code_in_a_word_is_not_a_name():
    assert made(1, "ABC 015 is short. XABC 018 and ABC 0181 are other things.") == []


def test_the_strongest_kind_is_kept_with_its_own_sentence():
    texts = [Text(n, n, t, "") for n, t in TITLES.items()]
    [link] = links([*texts, Text(99, 2, TITLES[2], "See ABC 015. This note replaces ABC 015.")])
    assert (link.kind, link.start) == ("replaces", 13)


def test_a_code_written_in_full_or_with_a_zero_is_the_same_code():
    assert codes("Acme business code 05/11")[0][0] == codes("ABC 05/11")[0][0] == codes("ABC 5/11")[0][0]


def test_a_hidden_document_with_the_same_code_does_not_take_a_link_away():
    """Group 1 may read documents 1 and 2. Document 3 has the same code as document 1 and only group 2 may read it."""
    titles = {1: "ABC 12: Policy", 2: "Travel rules", 3: "ABC 12: Schedule of hidden things"}
    body = "This replaces ABC 12 from 1 June 2025."
    groups = {1: 1, 2: 1, 3: 2}
    seen = made(2, body, titles={1: titles[1], 2: titles[2]}, groups=groups)
    assert seen == [("replaces", 2, 1, date(2025, 6, 1))]
    both = made(2, body, titles=titles, groups=groups)
    assert [k for k in both if k[2] != 3] == seen


def test_a_longer_hidden_title_does_not_cover_a_shorter_one():
    titles = {1: "Travel Cost Policy", 2: "Bid notes", 3: "Travel Cost Policy for Directors"}
    body = "See the Travel Cost Policy for Directors."
    groups = {1: 1, 2: 1, 3: 2}
    seen = made(2, body, titles={1: titles[1], 2: titles[2]}, groups=groups)
    assert (
        [k for k in made(2, body, titles=titles, groups=groups) if k[2] != 3]
        == seen
        == [("refers to", 2, 1, None)]
    )


@pytest.mark.parametrize(
    "odd",
    [
        "",
        " ",
        ": terms of the works",
        "* * *",
        "Guide: , notes",
        "Guide:  and more",
        " - ",
        ": ",
        "(HTML)",
        "The: The ",
    ],
)
def test_an_odd_title_does_not_stop_the_other_documents(odd):
    """One badly titled document once stopped the build of a whole workspace."""
    body = "See the supplier payment policy and the guide on paying, notes * * * and more."
    assert made(4, body, titles={**TITLES, 99: odd}) == [("refers to", 4, 3, None)]


NEW, OLD = "Travel rules 2025", "Travel and expenses policy 2023"
SAYS = f"This replaces the {OLD} from 1 June {{}}."


def with_draft(*texts):
    return [
        (k.kind, k.passage_id, k.from_day)
        for k in links(
            [Text(1, 1, OLD, ""), *(Text(n, 2, NEW, b, draft=d) for n, (b, d) in enumerate(texts, 2))]
        )
    ]


def test_the_proof_and_the_day_come_from_the_approved_version_and_not_from_its_draft():
    draft, approved = (SAYS.format(2030), True), (SAYS.format(2025), False)
    assert with_draft(draft, approved) == [("replaces", 3, date(2025, 6, 1))]
    assert with_draft(approved, draft) == [("replaces", 2, date(2025, 6, 1))]
    # The approved version gives no day, so nobody approved one
    assert with_draft(draft, (f"This replaces the {OLD}.", False)) == [("replaces", 3, None)]
    # Only the draft says it. The link stays, and its proof shows that it is a claim.
    assert with_draft(draft) == [("replaces", 2, date(2030, 6, 1))]


def test_an_outside_publisher_does_not_know_the_papers_of_the_organisation():
    """Its ordinary words can be a title here: "a statement of health and safety policy", "schemes like ISO 14001"."""
    own = [
        Text(1, 1, "Health and safety policy", "ABC 018 applies to this site."),
        Text(2, 2, "ISO 14001 certificate", ""),
    ]
    public = "Send a statement of health and safety policy. Schemes like ISO14001 help. It replaces ISO 14001. See ABC 015."
    outside = [
        Text(3, 3, "ABC 018: Buying", public, outside=True),
        Text(4, 4, "ABC 015: Selling", "", outside=True),
    ]
    # The organisation can name an outside document, and one outside document can name another
    assert sorted(k[:3] for k in links([*own, *outside])) == [("applies to", 3, 1), ("refers to", 3, 4)]
