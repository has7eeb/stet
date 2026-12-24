"""The lines elsewhere in the same version that limit a passage."""

import pytest

from stet.db.session import user_session
from stet.search.limits import limits_elsewhere

SCOPE = "2. This note applies to central government departments only."


def put(owner, *passages, document=1, group=1):
    """Replaces the passages of a document of `world` and gives their numbers."""
    owner.execute("DELETE FROM stet.passages WHERE version_id = %s", (document,))
    return [
        owner.execute(
            "INSERT INTO stet.passages (version_id, workspace_id, access_group_id, ordinal, heading, body)"
            " VALUES (%s, 1, %s, %s, %s, %s) RETURNING id",
            (document, group, n, heading, body),
        ).fetchone()[0]
        for n, (heading, body) in enumerate(passages)
    ]


def found(pool, passages, user=1):
    with user_session(pool, user_id=user, workspace_id=1) as conn:
        return limits_elsewhere(conn, passages)


def texts(pool, passage):
    return [limit.text for limit in found(pool, [passage]).get(passage, [])]


def test_who_the_whole_document_is_for_limits_every_other_passage(pool, world):
    scope, rule = put(
        world, ("Note > Scope", f"1. Read this first.\n{SCOPE}"), ("Note > Action", "Pay within 30 days.")
    )
    [limit] = found(pool, [scope, rule])[rule]
    assert (limit.passage_id, limit.heading, limit.text) == (scope, "Note > Scope", SCOPE)
    body = f"1. Read this first.\n{SCOPE}"
    assert body[limit.start : limit.end] == limit.text
    assert scope not in found(pool, [scope, rule])


def test_a_document_may_call_itself_by_an_abbreviation(pool, world):
    line = "This SOP applies to drivers only."
    _, rule = put(world, ("Vans > Scope", line), ("Vans > Keys", "Hand in the keys by 6pm."))
    assert texts(pool, rule) == [line]


def test_a_rule_that_does_not_apply_to_something_limits_the_passages_about_that_rule(pool, world):
    line = "The duty to publish a payment notice does not apply to schools."
    rule, other, _ = put(
        world,
        ("Guide > Notices", "An authority must publish a payment notice every six months."),
        ("Guide > Visits", "An authority may visit the site."),
        ("Guide > Law", line),
    )
    assert texts(pool, rule) == [line]
    assert texts(pool, other) == []


def test_exceptions_below_the_same_heading_limit_the_passage(pool, world):
    rest, _, unrelated = put(
        world,
        ("Overview", "You cannot be made to work more than 48 hours a week."),
        ("Overview > Exceptions", "You may have to work more if you work in a job:\nwith 24-hour staffing"),
        ("Holiday", "You get 28 days."),
    )
    assert texts(pool, rest) == ["You may have to work more if you work in a job:\nwith 24-hour staffing"]
    assert texts(pool, unrelated) == []


def test_another_rule_for_some_cases_limits_the_passages_of_that_section(pool, world):
    line = "For overseas adoptions, the notice period is different."
    period, _, other = put(
        world,
        ("Adoption > Notice > Leave", "Give notice within 7 days."),
        ("Adoption > Notice > Overseas adoptions", line),
        ("Pay > Rates", "The rate is £10."),
    )
    assert texts(pool, period) == [line]
    assert texts(pool, other) == []


def test_a_numbered_section_limits_only_passages_that_name_it(pool, world):
    line = "Section 54 of the Modern Slavery Act only applies to large companies."
    names_it, about_the_same, _ = put(
        world,
        ("Guide > A", "Section 54 of the Modern Slavery Act asks for a statement."),
        ("Guide > B", "Modern slavery is a crime."),
        ("Guide > C", line),
    )
    assert texts(pool, names_it) == [line]
    assert texts(pool, about_the_same) == []


def test_the_number_of_a_section_is_not_any_number(pool, world):
    """Found by review."""
    line = "Section 54 of the Modern Slavery Act does not apply to charities."
    other, _ = put(
        world,
        ("Guide > A", "Section 12 of the Modern Slavery Act gives you 54 days."),
        ("Guide > C", line),
    )
    assert texts(pool, other) == []


def test_one_policy_in_a_handbook_is_not_the_whole_handbook(pool, world):
    """Found by review."""
    sick, _ = put(
        world,
        ("Handbook > Sick pay", "Sick pay starts on the fourth day."),
        ("Handbook > Travel", "This travel policy applies only to directors."),
    )
    assert texts(pool, sick) == []
    world.execute("UPDATE stet.documents SET title = 'Travel policy' WHERE id = 1")
    assert texts(pool, sick) == ["This travel policy applies only to directors."]


def test_an_exception_that_names_another_rule_is_not_for_this_one(pool, world):
    """Found by review."""
    hotel, _ = put(
        world,
        ("Expenses", "A hotel may cost £120 a night."),
        ("Expenses > Exceptions", "The limit on mileage claims does not apply to volunteers."),
    )
    assert texts(pool, hotel) == []


@pytest.mark.parametrize(
    "line",
    [
        "This guidance covers how to assess a bid.",
        "The rules that apply to this contract are in annex A.",
        "This does not apply to schools.",
        "Does this note apply to schools?",
    ],
)
def test_a_line_that_sets_no_limit_or_does_not_say_which_is_left_out(pool, world, line):
    rule, _ = put(world, ("Note > Action", "Pay within 30 days."), ("Note > Scope", line))
    assert texts(pool, rule) == []


def test_at_most_three_and_the_nearest_first(pool, world):
    near = "The duty to pay within 30 days does not apply to schools."
    rule, *_ = put(
        world,
        ("Note > Action", "The duty is to pay within 30 days."),
        *[(f"Note > Scope {n}", f"This note does not apply to group {n}.") for n in range(4)],
        ("Note > Law", near),
    )
    assert texts(pool, rule) == [
        near,
        "This note does not apply to group 0.",
        "This note does not apply to group 1.",
    ]


def test_a_line_of_another_document_or_of_a_hidden_one_is_never_given(pool, world):
    rule, _ = put(
        world, ("Paper > Action", "Pay within 30 days."), ("Paper > Scope", SCOPE), document=3, group=3
    )
    [open_rule] = put(world, ("Note > Action", "Pay within 30 days."))
    # The first person may not read the paper of the board, the second one may
    assert found(pool, [rule, open_rule], user=1) == {}
    assert list(found(pool, [rule, open_rule], user=2)) == [rule]
