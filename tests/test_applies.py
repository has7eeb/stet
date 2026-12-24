"""The version that applies on the day of the question comes first, with a reason for each one that does not."""

from dataclasses import fields
from datetime import date

import pytest

from stet.answer.applies import bring_applicable, disagreements, question_date, standing, why
from stet.db.session import user_session
from stet.search.find import Hit, details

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
        ("In 2024, what was the limit?", date(2024, 7, 1)),
        ("How many audits were there in the year to March 2025?", None),
        ("What were the sales for the year ending 31 March 2025?", None),
        # The edge of a month or a year is one day
        ("How long did we take to pay at the end of September 2026?", date(2026, 9, 30)),
        ("What must we publish by the end of February 2024?", date(2024, 2, 29)),
        ("What was the limit at the start of March 2025?", date(2025, 3, 1)),
        ("What was the limit at the beginning of 2025?", date(2025, 1, 1)),
        ("What was the limit at the end of 2025?", date(2025, 12, 31)),
        ("What was the limit early in March 2025?", date(2025, 3, 1)),
        ("What was the limit late in March 2025?", date(2025, 3, 31)),
        # The first months of a year are no day, and an end in a later year is often a goal
        ("What was the limit early in 2025?", None),
        ("How many vans will be electric by the end of 2030?", None),
        ("What was the limit at the end of March?", None),
        # Counted from today
        ("What was the limit last month?", date(2026, 11, 15)),
        ("What was the limit at the end of last month?", date(2026, 11, 30)),
        ("What did last year's certificate leave out?", date(2025, 7, 1)),
        ("What was the limit at the end of last year?", date(2025, 12, 31)),
        ("What was the limit in June last year?", date(2025, 6, 15)),
        ("What was the limit at the start of June last year?", date(2025, 6, 1)),
        ("What will the limit be at the start of 2027?", date(2027, 1, 1)),
        # A period or a comparison
        ("How many audits were there in the last year?", None),
        ("Is the limit higher than last year?", None),
        ("What applied in March last year and June last year?", None),
        ("How many audits were there in the year to the end of March 2025?", None),
        ("How many invoices did we pay between July and December 2025?", None),
        ("What was our average for July to December 2025?", None),
        ("What has changed since March 2025?", None),
    ],
)
def test_the_day_that_a_question_names(question, day):
    assert question_date(question, TODAY) == day


def test_last_month_in_january_is_in_the_year_before():
    assert question_date("What was the limit last month?", date(2027, 1, 5)) == date(2026, 12, 15)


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
    axis = "[" + ",".join(["1"] + ["0"] * 767) + "]"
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


def weaker_source(world):
    world.execute(
        "INSERT INTO stet.sources (workspace_id, key, name, kind, authority) VALUES (1, 'chat', 'Chat', 'chat', 5)"
    )
    world.execute("UPDATE stet.documents SET source_id = 3 WHERE id = 2")


def draft(world):
    world.execute("UPDATE stet.document_versions SET publisher_status = 'draft' WHERE id = 2")


def told_by_another_document(world):
    world.execute("UPDATE stet.links SET passage_id = 1")


@pytest.mark.parametrize("make", [weaker_source, draft, told_by_another_document])
def test_a_claim_to_replace_that_nobody_confirmed_changes_no_date(pool, versions, make):
    """Anyone can write "this replaces the policy" in a chat message or a draft."""
    versions.execute("UPDATE stet.document_versions SET publisher_status = 'current' WHERE id = 3")
    make(versions)
    with user_session(pool, user_id=2, workspace_id=1) as conn:
        [hit] = details(conn, [3])
    assert (hit.replaced_by, hit.replaced_from, hit.replaced_claim) == (None, None, "Title 2")
    assert why(hit, TODAY, TODAY) == (
        "The publisher lists this as current. Title 2 says that it replaces this, but that is not confirmed."
    )
    assert shown(pool, [3], TODAY) == [("Title 3", "v1", "current")]


@pytest.mark.parametrize("make", [weaker_source, draft, told_by_another_document])
def test_an_unconfirmed_claim_does_not_bring_its_own_document_forward(pool, versions, make):
    make(versions)
    assert shown(pool, [3], TODAY) == [("Title 3", "v1", "replaced")]


@pytest.mark.parametrize(
    ("newer", "today", "before"),
    [
        # The publisher lists the newer one as current, so the change has happened. Nobody says on which day.
        ("current", "replaced", "unknown"),
        ("out of date", "replaced", "unknown"),
        (None, "unknown", "unknown"),
    ],
)
def test_a_replacement_without_a_day_counts_today_when_the_newer_one_is_in_use(
    pool, versions, newer, today, before
):
    versions.execute("UPDATE stet.links SET from_day = NULL")
    versions.execute("UPDATE stet.document_versions SET publisher_status = NULL WHERE id = 3")
    versions.execute(
        "UPDATE stet.document_versions SET publisher_status = %s, valid_from = NULL WHERE id = 2", (newer,)
    )
    with user_session(pool, user_id=2, workspace_id=1) as conn:
        [hit] = details(conn, [3])
    assert hit.replaced_from is None
    assert standing(hit, TODAY, TODAY) == today
    assert standing(hit, date(2024, 6, 1), TODAY) == before
    if today == "replaced":
        assert why(hit, TODAY, TODAY) == "This was replaced by Title 2."


def test_a_stronger_source_may_replace_a_weaker_one(pool, versions):
    versions.execute(
        "INSERT INTO stet.sources (workspace_id, key, name, kind, authority) VALUES (1, 'law', 'Law', 'web', 1)"
    )
    versions.execute("UPDATE stet.documents SET source_id = 3 WHERE id = 2")
    assert shown(pool, [3], TODAY)[0] == ("Title 2", "v1", "current")


def test_a_claim_from_a_hidden_document_is_not_seen_either(pool, versions):
    versions.execute("UPDATE stet.links SET from_document = 3, to_document = 2, passage_id = 3")
    versions.execute("UPDATE stet.document_versions SET publisher_status = 'draft' WHERE id = 3")
    for user, claim in ((1, None), (2, "Title 3")):
        with user_session(pool, user_id=user, workspace_id=1) as conn:
            assert details(conn, [2])[0].replaced_claim == claim


def test_the_reason_is_made_from_dates_and_links(pool, versions):
    with user_session(pool, user_id=2, workspace_id=1) as conn:
        old, new, gone = (details(conn, [n])[0] for n in (1, 5, 3))
    assert (
        why(old, TODAY, TODAY)
        == "This ended on 31 December 2024 and was replaced by v2, so it does not apply today."
    )
    assert why(new, TODAY, TODAY) == "This applies from 1 January 2025 to 31 December 2026."
    assert (
        why(new, date(2024, 5, 1), TODAY)
        == "This starts on 1 January 2025, so it does not apply on 1 May 2024."
    )
    assert (
        why(gone, TODAY, TODAY)
        == "This ended on 30 September 2025 and was replaced by Title 2, so it does not apply today."
    )


def new_document(world, number, *versions, group=1):
    """A document with one passage for each version, each given as (label, valid_from, valid_to, published_on, status)."""
    world.execute(
        "INSERT INTO stet.documents (id, workspace_id, source_id, access_group_id, key, title) OVERRIDING SYSTEM VALUE"
        " VALUES (%s, 1, 1, %s, %s, %s)",
        (number, group, f"doc-{number}", f"Title {number}"),
    )
    axis = "[" + ",".join(["1"] + ["0"] * 767) + "]"
    made = []
    for label, *dates, status in versions:
        [version] = world.execute(
            "INSERT INTO stet.document_versions (document_id, workspace_id, access_group_id, label, valid_from, valid_to,"
            " published_on, publisher_status) VALUES (%s, 1, %s, %s, %s, %s, %s, %s) RETURNING id",
            (number, group, label, *dates, status),
        ).fetchone()
        [passage] = world.execute(
            "INSERT INTO stet.passages (version_id, workspace_id, access_group_id, ordinal, heading, body, embedding,"
            " embedding_model) VALUES (%s, 1, %s, 0, '', 'some words', %s::vector, 'fake') RETURNING id",
            (version, group, axis),
        ).fetchone()
        made.append(passage)
    return made


def replaces(world, new, old, proof, day=None):
    world.execute(
        "INSERT INTO stet.links (workspace_id, kind, from_document, to_document, passage_id, starts_at, ends_at, from_day)"
        " VALUES (1, 'replaces', %s, %s, %s, 0, 4, %s)",
        (new, old, proof, day),
    )


@pytest.fixture
def chain(versions):
    """Document 10 was replaced by 11 in 2024, and 11 by 12 in 2025. None of them says itself when it applies."""
    first, second, third = (
        new_document(versions, n, ("v", None, None, "2020-01-01", None)) for n in (10, 11, 12)
    )
    replaces(versions, 11, 10, second[0], "2024-01-01")
    replaces(versions, 12, 11, third[0], "2025-01-01")
    return versions, (first[0], second[0], third[0])


@pytest.mark.parametrize(
    ("on", "applies"), [(date(2023, 5, 1), 10), (date(2024, 5, 1), 11), (date(2025, 5, 1), 12), (TODAY, 12)]
)
def test_a_chain_of_replacements_is_followed_to_the_one_that_applies(pool, chain, on, applies):
    _, passages = chain
    for found in passages:
        title, _, state = shown(pool, [found], on)[0]
        assert (title, state) == (f"Title {applies}", "current")


def test_links_that_go_round_in_a_circle_end(pool, chain):
    world, passages = chain
    replaces(world, 10, 12, passages[0], "2026-01-01")
    assert len(shown(pool, [passages[1]], TODAY)) <= 2


def test_of_two_successors_the_one_that_applies_on_the_day_is_brought(pool, versions):
    [old] = new_document(versions, 10, ("v", None, None, None, None))
    [one] = new_document(versions, 11, ("v", "2024-01-01", "2024-12-31", None, None))
    [two] = new_document(versions, 12, ("v", "2025-01-01", None, None, None))
    replaces(versions, 11, 10, one, "2024-01-01")
    replaces(versions, 12, 10, two)
    assert shown(pool, [old], date(2024, 6, 1))[0][0] == "Title 11"
    assert shown(pool, [old], TODAY)[0][0] == "Title 12"


def test_the_earlier_of_two_ends_counts(pool, versions):
    versions.execute(
        "UPDATE stet.document_versions SET valid_to = '2026-12-31', publisher_status = NULL WHERE id = 3"
    )
    assert shown(pool, [3], date(2025, 12, 1))[0] == ("Title 2", "v1", "current")


def test_a_version_ends_when_the_next_one_of_the_same_document_starts(pool, versions):
    """Many documents give a first day and no last day."""
    one, two = new_document(
        versions, 10, ("v1", "2020-01-01", None, None, None), ("v2", "2024-01-01", None, None, None)
    )
    for found in (one, two):
        assert shown(pool, [found], TODAY)[0] == ("Title 10", "v2", "current")
        assert shown(pool, [found], date(2022, 1, 1))[0] == ("Title 10", "v1", "current")
    with user_session(pool, user_id=2, workspace_id=1) as conn:
        assert why(details(conn, [one])[0], TODAY, TODAY) == (
            "This ended on 31 December 2023 and was replaced by v2, so it does not apply today."
        )


def test_a_draft_of_the_next_version_ends_nothing_and_brings_the_approved_one(pool, versions):
    approved, draft = new_document(
        versions, 10, ("v1", "2020-01-01", None, None, None), ("v2", "2024-01-01", None, None, "draft")
    )
    assert shown(pool, [draft], TODAY) == [("Title 10", "v1", "current"), ("Title 10", "v2", "draft")]
    assert shown(pool, [approved], TODAY) == [("Title 10", "v1", "current")]


def test_a_version_published_after_the_day_did_not_apply_and_the_one_before_it_is_brought(pool, versions):
    old, new = new_document(
        versions,
        10,
        ("v1", None, None, "2023-01-01", "out of date"),
        ("v2", None, None, "2024-06-01", "current"),
    )
    for found in (old, new):
        assert shown(pool, [found], date(2024, 1, 1))[0] == ("Title 10", "v1", "current")
        assert shown(pool, [found], TODAY)[0] == ("Title 10", "v2", "current")


def about(world, passage, title, label):
    world.execute(
        "UPDATE stet.documents d SET title = %s FROM stet.document_versions v, stet.passages p"
        " WHERE p.id = %s AND v.id = p.version_id AND d.id = v.document_id",
        (title, passage),
    )
    world.execute(
        "UPDATE stet.document_versions v SET label = %s FROM stet.passages p WHERE p.id = %s AND v.id = p.version_id",
        (label, passage),
    )


def test_a_report_about_a_time_that_is_still_to_come_has_not_started(pool, versions):
    [report] = new_document(versions, 10, ("v", None, None, "2026-10-12", None))
    about(versions, report, "Site report: Riverside Hospital, September 2026", "Record")
    with user_session(pool, user_id=2, workspace_id=1) as conn:
        [hit] = details(conn, [report])
    assert standing(hit, date(2026, 6, 1), TODAY) == "not yet in force"


def test_a_draft_that_came_first_is_nothing_that_applied_before(pool, versions):
    _, report = new_document(
        versions, 10, ("d", None, None, "2026-09-20", "draft"), ("v", None, None, "2026-10-12", None)
    )
    about(versions, report, "Site report: Riverside Hospital, September 2026", "Record")
    with user_session(pool, user_id=2, workspace_id=1) as conn:
        [hit] = details(conn, [report])
    assert standing(hit, date(2026, 9, 30), TODAY) == "unknown"


@pytest.mark.parametrize(
    ("title", "label"),
    [
        ("Suppliers we paid latest in 2026", "At 30 September 2026"),
        ("Site report: Riverside Hospital, September 2026", "Record"),
        ("Customer review: Eastgate College, July to September 2026", "Record"),
    ],
)
@pytest.mark.parametrize(("publisher", "state"), [("current", "current"), (None, "unknown")])
def test_a_report_about_an_earlier_time_is_no_rule_that_has_not_started(
    pool, versions, title, label, publisher, state
):
    [report] = new_document(versions, 10, ("v", None, None, "2026-10-12", publisher))
    about(versions, report, title, label)
    with user_session(pool, user_id=2, workspace_id=1) as conn:
        [hit] = details(conn, [report])
    assert standing(hit, date(2026, 9, 30), TODAY) == state
    assert why(hit, date(2026, 9, 30), TODAY) == "This is a record of an earlier time."
    assert why(hit, TODAY, TODAY) != "This is a record of an earlier time."


@pytest.mark.parametrize(
    ("title", "label"),
    [
        ("Guidance on open book contracts", "Published version"),
        ("Prices", "Reported 12 October 2026"),
        ("Budget for October 2026", "Approved"),
        ("New limits 2026", "Published version"),
        ("Modern Slavery Statement 2026", "Year to March 2026"),
    ],
)
def test_guidance_that_was_published_later_is_not_the_rule_of_an_earlier_day(pool, versions, title, label):
    [later] = new_document(versions, 10, ("v", None, None, "2026-10-12", "current"))
    about(versions, later, title, label)
    with user_session(pool, user_id=2, workspace_id=1) as conn:
        [hit] = details(conn, [later])
    assert standing(hit, date(2026, 9, 30), TODAY) == "not yet in force"
    assert "so it does not apply on 30 September 2026" in why(hit, date(2026, 9, 30), TODAY)


def test_what_followed_something_else_started_when_it_was_published(pool, versions):
    """Its label names an earlier month, but another version or another document applied until then."""
    _, second = new_document(
        versions,
        10,
        ("v1", None, None, "2026-01-01", None),
        ("At 1 August 2026", None, None, "2026-10-12", None),
    )
    new_document(versions, 11, ("v", None, None, "2026-01-01", None))
    [new] = new_document(versions, 12, ("At 1 August 2026", None, None, "2026-10-12", None))
    replaces(versions, 12, 11, new)
    for found in (second, new):
        with user_session(pool, user_id=2, workspace_id=1) as conn:
            [hit] = details(conn, [found])
        assert standing(hit, date(2026, 9, 30), TODAY) == "not yet in force"


def test_a_document_starts_on_the_day_from_which_it_replaces_another(pool, versions):
    """It was published on 1 September 2025 and says that it replaces document 3 from 1 October 2025."""
    assert shown(pool, [2], date(2025, 9, 15)) == [
        ("Title 3", "v1", "current"), ("Title 2", "v1", "not yet in force"),
    ]  # fmt: skip


def test_a_document_without_any_date_stays_where_the_search_put_it(pool, versions):
    [plain] = new_document(versions, 10, ("v", None, None, None, None))
    assert [s for *_, s in shown(pool, [plain, 5], TODAY)] == ["unknown", "current"]


def test_a_label_of_today_says_nothing_about_an_earlier_day(pool, versions):
    [gone] = new_document(versions, 10, ("v", None, None, "2024-01-01", "out of date"))
    assert shown(pool, [gone], date(2025, 1, 1)) == [("Title 10", "v", "unknown")]
    with user_session(pool, user_id=2, workspace_id=1) as conn:
        [hit] = details(conn, [gone])
    assert why(hit, date(2025, 1, 1), TODAY) == (
        "The publisher marks this as out of date now, and does not say when it ended."
    )


def test_the_reason_does_not_claim_more_than_the_publisher_said(pool, versions):
    [gone] = new_document(versions, 10, ("v", None, "2025-12-31", None, "out of date"))
    with user_session(pool, user_id=2, workspace_id=1) as conn:
        [hit] = details(conn, [gone])
    assert why(hit, date(2025, 6, 1), TODAY) == "This applied until 31 December 2025."


def test_a_replacement_on_the_first_day_of_the_calendar_is_not_an_error(pool, versions):
    versions.execute("UPDATE stet.links SET from_day = '0001-01-01'")
    with user_session(pool, user_id=2, workspace_id=1) as conn:
        [hit] = details(conn, [3])
    assert standing(hit, TODAY, TODAY) == "replaced"
    assert why(hit, TODAY, TODAY) == "The publisher marks this as out of date. It was replaced by Title 2."


def test_a_finding_is_only_seen_by_someone_who_may_read_both_sides(pool, versions):
    versions.execute(
        "INSERT INTO stet.findings (workspace_id, label, kind, reason, decided_by, one_passage, one_starts, one_ends,"
        " other_passage, other_starts, other_ends) VALUES (1, 'real conflict', 'money', 'r', 'rules', 1, 0, 4, 3, 0, 4)"
    )
    for user, count in ((1, 0), (2, 1)):
        with user_session(pool, user_id=user, workspace_id=1) as conn:
            assert conn.execute("SELECT count(*) FROM stet.findings").fetchone() == (count,)
            # Both applied on this day
            assert len(disagreements(conn, details(conn, [1, 3]), date(2024, 6, 1), TODAY)) == count


@pytest.mark.parametrize(
    ("on", "label"),
    [(date(2023, 5, 1), "real conflict"), (TODAY, "replaced"), (date(2021, 5, 1), "not in force yet")],
)
def test_how_two_sources_differ_depends_on_the_day(pool, versions, on, label):
    """The first applied from 2022 to 2024. Document 2 was published in 2020 and has no end."""
    versions.execute(
        "UPDATE stet.document_versions SET published_on = '2020-01-01', valid_from = '2020-01-01' WHERE id = 2"
    )
    [ended] = new_document(versions, 10, ("v", "2022-01-01", "2024-12-31", None, None))
    finding(versions, "real conflict", ended, 2)
    assert warned(pool, [ended, 2], on) == [label]


@pytest.mark.parametrize("other", [2, 3])
def test_what_the_rules_could_not_decide_is_no_warning(pool, versions, other):
    """It stays in the graph for a judge. A person sees only what is probably right."""
    versions.execute(
        "INSERT INTO stet.findings (workspace_id, label, kind, reason, decided_by, one_passage, one_starts, one_ends,"
        " other_passage, other_starts, other_ends) VALUES (1, 'unclear', 'money', 'r', 'rules', 1, 0, 4, %s, 0, 4)",
        (other,),
    )
    with user_session(pool, user_id=2, workspace_id=1) as conn:
        assert disagreements(conn, details(conn, [1, other]), TODAY, TODAY) == []


def test_a_later_version_ends_the_one_before_it_also_when_that_one_gives_a_later_end(pool, versions):
    one, two = new_document(
        versions,
        10,
        ("v1", "2025-01-01", "2026-12-31", None, None),
        ("v2", "2026-07-01", None, None, None),
    )
    for found in (one, two):
        assert shown(pool, [found], date(2026, 8, 1)) == [
            ("Title 10", "v2", "current"), ("Title 10", "v1", "replaced"),
        ][: 1 if found == two else 2]  # fmt: skip
        assert shown(pool, [found], date(2026, 6, 1))[0] == ("Title 10", "v1", "current")


def test_an_old_version_of_the_newer_document_does_not_show_that_the_change_has_happened(pool, versions):
    """Only the version that starts in 2027 says "This replaces title 10"."""
    [old] = new_document(versions, 10, ("v", None, None, None, "current"))
    _, new = new_document(
        versions,
        11,
        ("v1", None, None, None, "out of date"),
        ("v2", "2027-01-01", None, None, None),
    )
    replaces(versions, 11, 10, new)
    assert shown(pool, [old], TODAY) == [("Title 10", "v", "current")]
    assert shown(pool, [old], date(2027, 2, 1))[0] == ("Title 11", "v2", "current")


def test_the_reason_does_not_say_replaced_before_the_day_of_the_replacement(pool, versions):
    [old] = new_document(versions, 10, ("v", "2020-01-01", "2025-12-31", None, None))
    [new] = new_document(versions, 11, ("v", "2027-01-01", None, None, None))
    replaces(versions, 11, 10, new, "2027-01-01")
    with user_session(pool, user_id=2, workspace_id=1) as conn:
        [hit] = details(conn, [old])
    assert (
        why(hit, date(2026, 6, 1), TODAY)
        == "This ended on 31 December 2025, so it does not apply on 1 June 2026."
    )
    assert "was replaced by Title 11" in why(hit, date(2027, 6, 1), TODAY)


def test_a_document_that_ended_is_not_called_replaced_before_the_next_one_starts():
    empty = dict.fromkeys(f.name for f in fields(Hit))
    dates = {"valid_from": date(2025, 1, 1), "valid_to": date(2026, 1, 31), "replaced_from": date(2026, 7, 1)}
    ended = Hit(**empty | dates | {"replaced_by": "New travel policy"})
    in_the_gap = why(ended, date(2026, 3, 1), date(2026, 12, 23))
    assert "ended on 31 January 2026" in in_the_gap and "replaced" not in in_the_gap
    assert "replaced by New travel policy" in why(ended, date(2026, 8, 1), date(2026, 12, 23))


def finding(world, label, one, other, *, kind="money", reason="r", says=None):
    """`says` gives both passages a sentence of their own, and the finding is then about the whole of it."""
    for passage, text in zip((one, other), says or (), strict=False):
        world.execute("UPDATE stet.passages SET body = %s WHERE id = %s", (text, passage))
    world.execute(
        "INSERT INTO stet.findings (workspace_id, label, kind, reason, decided_by, one_passage, one_starts, one_ends,"
        " other_passage, other_starts, other_ends) VALUES (1, %s, %s, %s, 'rules', %s, 0, %s, %s, 0, %s)",
        (label, kind, reason, one, len(says[0]) if says else 4, other, len(says[1]) if says else 4),
    )


def warned(pool, passages, on=TODAY):
    with user_session(pool, user_id=2, workspace_id=1) as conn:
        return [p.label for p in disagreements(conn, details(conn, passages), on, TODAY)]


def test_two_records_of_one_source_are_two_cases_and_no_warning(pool, versions):
    """Two ships, two months, two tenders. A contract against the general rules is another matter."""
    versions.execute(
        "INSERT INTO stet.sources (workspace_id, key, name, kind, authority) VALUES (1, 'contracts', 'C', 'files', 3)"
    )
    [ship] = new_document(versions, 10, ("v", None, None, None, None))
    [other_ship] = new_document(versions, 11, ("v", None, None, None, None))
    [contract] = new_document(versions, 12, ("v", None, None, None, "current"))
    versions.execute("UPDATE stet.documents SET source_id = 3 WHERE id = 12")
    finding(versions, "different scope", ship, other_ship)
    assert warned(pool, [ship, other_ship]) == []
    finding(versions, "different scope", ship, contract)
    assert warned(pool, [ship, contract]) == ["different scope"]
    versions.execute(
        "UPDATE stet.document_versions SET publisher_status = 'out of date' WHERE document_id = 12"
    )
    assert warned(pool, [ship, contract]) == []


@pytest.fixture
def three(versions):
    """A version that ended, today's, the next one and a draft."""
    return new_document(
        versions,
        10,
        ("v0", "2020-01-01", None, None, None),
        ("v1", "2022-01-01", None, None, None),
        ("v2", "2025-01-01", None, None, None),
        ("v3", "2027-02-01", None, None, None),
        ("v4", None, None, None, "draft"),
    )


def test_what_has_ended_is_not_held_against_what_does_not_apply_either(pool, versions, three):
    older, old, now, coming, draft = three
    for other in (older, coming, draft):
        finding(versions, "real conflict", old, other)
        assert warned(pool, [old, other]) == []
    for other, label in ((old, "replaced"), (coming, "not in force yet"), (draft, "not in force yet")):
        finding(versions, "real conflict", now, other)
        assert warned(pool, [now, other]) == [label]
    # On a day when the older one applied it is another matter
    assert warned(pool, [old, older], date(2023, 5, 1)) == ["replaced"]


def test_what_has_ended_is_held_against_the_next_one_when_nothing_applies_in_between(pool, versions):
    old, coming = new_document(
        versions,
        10,
        ("v1", "2022-01-01", "2025-12-31", None, None),
        ("v2", "2027-01-01", None, None, None),
    )
    finding(versions, "real conflict", old, coming)
    assert warned(pool, [old, coming]) == ["not in force yet"]


def test_two_sentences_that_differ_in_two_kinds_of_amount_are_one_warning(pool, versions, three):
    _, old, now, *_ = three
    finding(versions, "real conflict", old, now)
    finding(versions, "real conflict", old, now, kind="duration")
    assert warned(pool, [old, now]) == ["replaced"]


def test_a_day_that_has_passed_can_still_decide_a_case(pool, versions):
    says = "This note counts from 1 April 2024.", "This note counts from 1 October 2025."
    finding(versions, "real conflict", 2, 3, kind="date", says=says)
    assert warned(pool, [2, 3]) == ["replaced"]


def test_a_date_that_changed_between_two_versions_is_a_warning(pool, versions, three):
    _, old, now, *_ = three
    says = "Send it by 31 March 2025.", "Send it by 30 April 2025."
    finding(versions, "real conflict", old, now, kind="date", says=says)
    assert warned(pool, [old, now]) == ["replaced"]
