"""The version that applies on the day of the question comes first, with a reason for each one that does not."""

from datetime import date

import pytest

from stet.answer.applies import bring_applicable, disagreements, question_date, standing, why
from stet.db.session import user_session
from stet.search.find import details

TODAY = date(2026, 12, 22)


@pytest.mark.parametrize(
    ("question", "day"),
    [
        ("What was the limit on 3 May 2025?", date(2025, 5, 3)),
        ("What was the limit in March 2025?", date(2025, 3, 15)),
        ("What was the limit in 2024?", date(2024, 7, 1)),
        ("What changes in January 2027?", date(2027, 1, 15)),
        ("What is the limit in 2026?", None),
        ("What is the limit?", None),
        ("Between 1 May 2025 and 3 June 2025, what changed?", None),
        ("What applied on 31 February 2025?", None),
    ],
)
def test_the_day_that_a_question_names(question, day):
    assert question_date(question, TODAY) == day


@pytest.fixture
def versions(world):
    """Document 1 has three versions. Document 2 replaces document 3 from 1 October 2025. Document 3 is for the board."""
    world.execute(
        "UPDATE stet.document_versions SET label = 'v1', valid_from = '2022-01-01', valid_to = '2024-12-31' WHERE id = 1"
    )
    for label, start, end in (("v2", "2025-01-01", "2026-12-31"), ("v3", "2027-01-01", None)):
        [version] = world.execute(
            "INSERT INTO stet.document_versions (document_id, workspace_id, access_group_id, label, valid_from, valid_to)"
            " VALUES (1, 1, 1, %s, %s, %s) RETURNING id",
            (label, start, end),
        ).fetchone()
        world.execute(
            "INSERT INTO stet.passages (version_id, workspace_id, access_group_id, ordinal, heading, body)"
            " VALUES (%s, 1, 1, 0, '', %s)",
            (version, f"open words {label}"),
        )
    axis = "[" + ",".join(["1"] + ["0"] * 383) + "]"
    world.execute("UPDATE stet.passages SET embedding = %s::vector, embedding_model = 'fake'", (axis,))
    world.execute(
        "UPDATE stet.document_versions SET publisher_status = 'out of date', published_on = '2024-01-01' WHERE id = 3"
    )
    world.execute(
        "UPDATE stet.document_versions SET publisher_status = 'current', published_on = '2025-09-01' WHERE id = 2"
    )
    world.execute(
        "INSERT INTO stet.links (workspace_id, kind, from_document, to_document, passage_id, starts_at, ends_at, from_day)"
        " VALUES (1, 'replaces', 2, 3, 2, 0, 9, '2025-10-01')"
    )
    return world


def shown(pool, passages, on, user_id=2):
    with user_session(pool, user_id=user_id, workspace_id=1) as conn:
        hits = bring_applicable(conn, details(conn, passages), on, TODAY)
    return [(h.title, h.version, standing(h, on, TODAY)) for h in hits]


@pytest.mark.parametrize(("on", "label"), [(date(2023, 5, 1), "v1"), (TODAY, "v2"), (date(2027, 2, 1), "v3")])
def test_the_version_of_that_day_is_first_even_when_the_search_found_another(pool, versions, on, label):
    for found in (1, 5, 6):
        assert shown(pool, [found], on)[0] == ("Title 1", label, "current")


def test_what_replaced_a_document_is_brought_in_and_the_old_one_applies_before_that_day(pool, versions):
    assert shown(pool, [3], TODAY) == [("Title 2", "v1", "current"), ("Title 3", "v1", "replaced")]
    assert shown(pool, [3], date(2025, 6, 1)) == [("Title 3", "v1", "current")]


def test_a_link_from_a_hidden_document_does_not_exist(pool, versions):
    """Priya may not read document 3, so nothing about document 2 may tell her that it exists."""
    versions.execute("UPDATE stet.links SET from_document = 3, to_document = 2, passage_id = 3")
    with user_session(pool, user_id=1, workspace_id=1) as conn:
        [hit] = details(conn, [2])
        assert (hit.replaced_by, hit.replaced_from) == (None, None)
    with user_session(pool, user_id=2, workspace_id=1) as conn:
        assert details(conn, [2])[0].replaced_by == "Title 3"


def test_the_reason_is_made_from_dates_and_links(pool, versions):
    with user_session(pool, user_id=2, workspace_id=1) as conn:
        old, new, gone = (details(conn, [n])[0] for n in (1, 5, 3))
    assert why(old, TODAY, TODAY) == "This ended on 31 December 2024, so it does not apply today."
    assert why(new, TODAY, TODAY) == "This applies from 1 January 2025 to 31 December 2026."
    assert (
        why(new, date(2024, 5, 1), TODAY)
        == "This starts on 1 January 2025, so it does not apply on 1 May 2024."
    )
    assert (
        why(gone, TODAY, TODAY)
        == "This ended on 30 September 2025 and was replaced by Title 2, so it does not apply today."
    )


def test_a_finding_is_only_seen_by_someone_who_may_read_both_sides(pool, versions):
    versions.execute(
        "INSERT INTO stet.findings (workspace_id, label, kind, reason, decided_by, one_passage, one_starts, one_ends,"
        " other_passage, other_starts, other_ends) VALUES (1, 'real conflict', 'money', 'r', 'rules', 1, 0, 4, 3, 0, 4)"
    )
    for user, count in ((1, 0), (2, 1)):
        with user_session(pool, user_id=user, workspace_id=1) as conn:
            assert conn.execute("SELECT count(*) FROM stet.findings").fetchone() == (count,)
            assert len(disagreements(conn, details(conn, [1, 3]))) == count
