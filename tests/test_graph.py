"""The build job: what it keeps, what a person sees of it, and that hidden documents never show through."""

import hashlib
from datetime import date

import numpy as np
import psycopg
import pytest

from stet.answer.applies import disagreements
from stet.db.session import user_session
from stet.graph.build import build
from stet.search.find import details

PRIYA, MARCUS = 1, 2  # Marcus also reads the board papers, group 3


def embed(texts):
    """Sentences that share words get close vectors, and each one depends on its own text only."""
    out = np.zeros((len(texts), 384), dtype=np.float32)
    for row, text in zip(out, texts, strict=True):
        for word in text.lower().split():
            row[int(hashlib.sha256(word.strip(".,").encode()).hexdigest(), 16) % 384] += 1
    return out / np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-9)


def add(owner, key, group, title, *bodies, label="v1", start=None, status=None, authority=3, source="files"):
    [source_id] = owner.execute(
        "INSERT INTO stet.sources (workspace_id, key, name, kind, authority) VALUES (1, %s, 'S', %s, %s) RETURNING id",
        (f"source-{key}", source, authority),
    ).fetchone()
    [document] = owner.execute(
        "INSERT INTO stet.documents (workspace_id, source_id, access_group_id, key, title) VALUES (1, %s, %s, %s, %s)"
        " RETURNING id",
        (source_id, group, key, title),
    ).fetchone()
    add_version(owner, document, group, label, start, status, *bodies)
    return document


def add_version(owner, document, group, label, start, status, *bodies):
    [version] = owner.execute(
        "INSERT INTO stet.document_versions (document_id, workspace_id, access_group_id, label, valid_from, publisher_status)"
        " VALUES (%s, 1, %s, %s, %s, %s) RETURNING id",
        (document, group, label, start, status),
    ).fetchone()
    for n, body in enumerate(bodies):
        owner.execute(
            "INSERT INTO stet.passages (version_id, workspace_id, access_group_id, ordinal, heading, body)"
            " VALUES (%s, 1, %s, %s, '', %s)",
            (version, group, n, body),
        )


def seen(pool, user):
    """Everything that this person can read of the graph, without the numbers of the rows."""
    with user_session(pool, user_id=user, workspace_id=1) as conn:
        facts = conn.execute(
            "SELECT p.body, f.kind, f.amounts, f.starts_at, f.ends_at FROM stet.facts f JOIN stet.passages p ON p.id = f.passage_id"
        ).fetchall()
        links = conn.execute(
            "SELECT k.kind, a.key, b.key, p.body, k.starts_at, k.ends_at, k.from_day FROM stet.links k"
            " JOIN stet.documents a ON a.id = k.from_document JOIN stet.documents b ON b.id = k.to_document"
            " JOIN stet.passages p ON p.id = k.passage_id"
        ).fetchall()
        findings = conn.execute(
            "SELECT f.label, f.kind, f.reason, a.body, b.body FROM stet.findings f"
            " JOIN stet.passages a ON a.id = f.one_passage JOIN stet.passages b ON b.id = f.other_passage"
        ).fetchall()
    return {"facts": sorted(facts), "links": sorted(links, key=str), "findings": sorted(findings)}


PAY = "We pay each supplier within {} days of the invoice."


def visible(owner):
    add(owner, "pay-policy", 1, "ABC 12: Paying suppliers", PAY.format(60), start="2025-01-01")
    add(
        owner,
        "pay-guide",
        2,
        "Guide to paying",
        PAY.format(45),
        "This guide replaces ABC 12.",
        "ABC 12 applies.",
    )
    add(owner, "pay-letter", 1, "Letter to Fenwick", "Fenwick Tiles: " + PAY.format(30))
    add(owner, "pay-notes", 2, "Notes on paying", PAY.format(60), "See the Letter to Fenwick.")


def hidden(owner):
    """Board papers made to push the visible rows aside: closer sentences, the same code and name, small letters."""
    for n in range(5):
        add(owner, f"board-{n}", 3, f"ABC 12: Board paper {n}", PAY.format(70 + n))
    add(
        owner,
        "board-name",
        3,
        "Letter to Fenwick",
        "A fenwick letter, guide or notes on paying abc suppliers of tiles. It replaces ABC 12.",
    )
    add(owner, "board-longer", 3, "Letter to Fenwick and others", "Pay within 5 days.")


def test_a_person_sees_the_same_graph_with_and_without_documents_that_are_hidden(world, pool):
    visible(world)
    build(world, "bids", embed)
    before = seen(pool, PRIYA)
    assert before["links"] and {f[0] for f in before["findings"]} >= {
        "same meaning",
        "real conflict",
        "different scope",
    }

    world.execute("DELETE FROM stet.documents WHERE workspace_id = 1 AND key NOT LIKE 'doc-%%'")
    world.execute("DELETE FROM stet.sources WHERE key LIKE 'source-%%'")
    hidden(world)
    visible(world)
    build(world, "bids", embed)
    assert seen(pool, PRIYA) == before
    assert len(seen(pool, MARCUS)["findings"]) > len(before["findings"])


def test_what_a_person_may_not_read_is_not_in_the_graph_that_this_person_sees(world, pool):
    visible(world)
    hidden(world)
    build(world, "bids", embed)
    graph = str(seen(pool, PRIYA))
    assert "70 day" not in graph and "board" not in graph
    assert "70 day" in str(seen(pool, MARCUS))


def test_what_replaces_what_is_hidden_with_its_documents(world, pool):
    add(world, "old", 1, "ABC 10: Orders", "We deliver in 9 days.")
    add(world, "new", 3, "ABC 11: Orders", "This replaces ABC 10.")
    build(world, "bids", embed)
    for user, known in ((PRIYA, 0), (MARCUS, 1)):
        with user_session(pool, user_id=user, workspace_id=1) as conn:
            assert conn.execute("SELECT count(*) FROM stet.replacements WHERE confirmed").fetchone() == (
                known,
            )


def test_an_approved_version_confirms_what_its_draft_said_first(world, pool):
    """The draft is loaded before the approved version and gives another day."""
    says = "This replaces the Travel and expenses policy 2023 from 1 June {}."
    add(world, "old", 1, "Travel and expenses policy 2023", "Old words.")
    new = add(world, "new", 1, "Travel rules 2025", says.format(2030), label="draft", status="draft")
    build(world, "bids", embed)
    claim = "SELECT confirmed, from_day FROM stet.replacements"
    assert world.execute(claim).fetchall() == [(False, date(2030, 6, 1))]

    add_version(world, new, 1, "v1", "2025-06-01", None, says.format(2025))
    build(world, "bids", embed)
    with user_session(pool, user_id=PRIYA, workspace_id=1) as conn:
        assert conn.execute(claim).fetchall() == [(True, date(2025, 6, 1))]


def test_one_odd_title_does_not_stop_the_build(world, pool):
    add(world, "odd", 1, ": terms of the works", PAY.format(60))
    visible(world)
    build(world, "bids", embed)
    assert seen(pool, PRIYA)["links"]


def test_a_public_page_cannot_replace_a_paper_of_the_organisation(world, pool):
    """Public pages have the strongest source, so a chance match of words would count as confirmed."""
    add(world, "own", 1, "Health and safety policy", "Own words.")
    add(
        world,
        "page",
        1,
        "Public advice",
        "This replaces the health and safety policy.",
        authority=1,
        source="web",
    )
    build(world, "bids", embed)
    assert world.execute("SELECT count(*) FROM stet.links").fetchone() == (0,)


def rows(owner):
    return [
        owner.execute(f"SELECT count(*) FROM stet.{t}").fetchone()[0] for t in ("facts", "links", "findings")
    ]


def test_removing_a_document_removes_what_was_found_in_it(world, pool):
    add(world, "a", 1, "First notes on paying", PAY.format(60))
    b = add(
        world,
        "b",
        1,
        "Second notes on paying",
        PAY.format(60),
        PAY.format(45),
        "See the First notes on paying.",
    )
    build(world, "bids", embed)
    assert all(rows(world))
    world.execute("DELETE FROM stet.documents WHERE id = %s", (b,))
    assert rows(world)[1:] == [0, 0]
    assert {f[0] for f in seen(pool, PRIYA)["facts"]} == {PAY.format(60)}


def test_two_documents_that_repeat_each_other_are_linked_by_both_sentences(world, pool):
    add(world, "a", 1, "First notes", PAY.format(60))
    add(world, "b", 1, "Second notes", PAY.format(60), "Other words.")
    build(world, "bids", embed)
    [link] = seen(pool, PRIYA)["links"]
    assert link[:3] == ("repeats", "a", "b")
    # A new version of the second document no longer says it
    world.execute("DELETE FROM stet.passages WHERE body = %s AND version_id > 5", (PAY.format(60),))
    assert seen(pool, PRIYA)["links"] == []


def test_building_twice_gives_the_same_rows(world, pool):
    visible(world)
    build(world, "bids", embed)
    first = seen(pool, MARCUS)
    build(world, "bids", embed)
    assert seen(pool, MARCUS) == first


def test_a_guide_that_repeats_a_replaced_figure_is_an_old_copy(world, pool):
    policy = add(world, "policy", 1, "Payment terms", PAY.format(45), start="2022-01-01")
    add_version(world, policy, 1, "v2", "2024-01-01", None, PAY.format(60))
    add(world, "guide", 1, "Notes for buyers", PAY.format(45))
    add(world, "other", 1, "ABC 10: Orders", "We deliver each order within 9 days.")
    add(world, "newer", 1, "ABC 11: Orders", "We deliver each order within 7 days.", "It replaces ABC 10.")
    add(world, "copy", 1, "Notes for sellers", "We deliver each order within 9 days.")
    build(world, "bids", embed)
    labels = {(a, b): label for label, _, _, a, b in seen(pool, PRIYA)["findings"]}
    assert labels[PAY.format(60), PAY.format(45)] == "replaced"
    order = "We deliver each order within {} days."
    assert labels[order.format(7), order.format(9)] == "replaced"


def test_two_versions_that_differ_are_stored_as_a_conflict_that_their_dates_decide(world, pool):
    policy = add(world, "policy", 1, "Payment terms", PAY.format(45), start="2022-01-01")
    add_version(world, policy, 1, "v2", "2024-01-01", None, PAY.format(60))
    build(world, "bids", embed)
    [finding] = seen(pool, PRIYA)["findings"]
    assert finding[0] == "real conflict"


def a_copy_of_a_replaced_figure(world):
    """The guide gives the figure of ABC 10. Only ABC 11 and ABC 10 together tell that the figure is an old one."""
    order = "We deliver each order within {} days."
    old = add(world, "old", 1, "ABC 10: Orders", order.format(9))
    add(
        world,
        "new",
        1,
        "ABC 11: Orders",
        order.format(7),
        "It replaces ABC 10 from 1 January 2027.",
        start="2025-01-01",
    )
    add(world, "copy", 1, "Notes for sellers", order.format(9), start="2025-01-01")
    build(world, "bids", embed)
    return old


def labels(pool, on, user=PRIYA):
    """How the guide and ABC 11 differ for a reader on a day."""
    with user_session(pool, user_id=user, workspace_id=1) as conn:
        ids = [
            p
            for (p,) in conn.execute(
                "SELECT p.id FROM stet.passages p JOIN stet.document_versions v ON v.id = p.version_id"
                " JOIN stet.documents d ON d.id = v.document_id WHERE d.key IN ('new', 'copy')"
            )
        ]
        return [p.label for p in disagreements(conn, details(conn, ids), on, date(2026, 12, 23))]


def test_a_figure_that_will_be_replaced_later_is_not_an_old_copy_yet(world, pool):
    a_copy_of_a_replaced_figure(world)
    assert labels(pool, date(2026, 6, 1)) == ["not in force yet"]
    assert labels(pool, date(2027, 6, 1)) == ["replaced"]


@pytest.mark.parametrize(
    "gone",
    [
        "UPDATE stet.documents SET access_group_id = 3 WHERE id = %s",
        "DELETE FROM stet.documents WHERE id = %s",
    ],
)
def test_nothing_is_kept_that_was_learned_from_a_document_that_a_person_can_no_longer_read(world, pool, gone):
    old = a_copy_of_a_replaced_figure(world)
    assert labels(pool, date(2027, 6, 1)) == ["replaced"]
    world.execute(gone, (old,))
    assert labels(pool, date(2027, 6, 1)) == []
    # The next build works it out again from what this group can read
    build(world, "bids", embed)
    [label] = labels(pool, date(2027, 6, 1))
    assert label != "replaced"


def test_a_document_that_moves_takes_nothing_away_from_other_groups(world, pool):
    visible(world)
    add(world, "board-a", 3, "First board paper", PAY.format(20))
    moved = add(world, "board-b", 3, "Second board paper", PAY.format(20))
    build(world, "bids", embed)
    before = seen(pool, PRIYA)
    world.execute("DELETE FROM stet.documents WHERE id = %s", (moved,))
    assert seen(pool, PRIYA) == before


def test_a_passage_cannot_have_another_access_group_than_its_document(world):
    """So the second proof of a link is as readable as the document that holds it."""
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        world.execute("UPDATE stet.passages SET access_group_id = 3 WHERE id = 1")


def test_a_word_that_a_title_writes_in_small_letters_is_not_the_name_of_a_customer(world, pool):
    add(world, "a", 1, "Notes for managers", PAY.format(60), "Managers sign.")
    add(world, "b", 1, "Notes on paying", PAY.format(45))
    build(world, "bids", embed)
    [finding] = seen(pool, PRIYA)["findings"]
    assert finding[0] == "real conflict"


def test_a_copy_of_the_figure_in_the_plan_of_last_year_is_an_old_copy(world, pool):
    """No plan says that it replaces the one of the year before. The titles do."""
    goal = "We reach net zero for all our sites by {}."
    add(world, "copy", 1, "Notes for bids", goal.format(2045))
    add(world, "new", 1, "Carbon plan 2026", goal.format(2040))
    add(world, "old", 1, "Carbon plan 2025", goal.format(2045))
    build(world, "bids", embed)
    found = {frozenset((a, b)): label for label, _, _, a, b in seen(pool, PRIYA)["findings"]}
    assert found[frozenset((goal.format(2045), goal.format(2040)))] == "replaced"
    rows = world.execute(
        "SELECT f.label FROM stet.findings f JOIN stet.passages a ON a.id = f.one_passage JOIN stet.passages b"
        " ON b.id = f.other_passage JOIN stet.document_versions v ON v.id = a.version_id JOIN stet.document_versions w"
        " ON w.id = b.version_id JOIN stet.documents d ON d.id = v.document_id JOIN stet.documents e ON e.id = w.document_id"
        " WHERE 'copy' IN (d.key, e.key) AND 'new' IN (d.key, e.key)"
    ).fetchall()
    assert rows == [("replaced",)]


def test_a_sentence_that_says_from_which_day_it_counts_is_no_conflict_before_that_day(world, pool):
    add(world, "new", 1, "Notes on the law", "From 1 January 2027 we pay each supplier within 30 days.")
    add(world, "copy", 1, "Notes on paying", "We pay each supplier within 60 days.")
    build(world, "bids", embed)
    assert labels(pool, date(2026, 12, 23)) == ["not in force yet"]
    assert labels(pool, date(2027, 6, 1)) == ["real conflict"]


def test_a_sentence_that_says_until_which_day_it_counts_is_no_conflict_after_that_day(world, pool):
    add(world, "copy", 1, "Notes on paying", "Until 30 June 2026 we pay each supplier within 60 days.")
    add(world, "new", 1, "Payment rules", "We pay each supplier within 30 days.")
    build(world, "bids", embed)
    assert labels(pool, date(2026, 12, 23)) == ["replaced"]
    # The day named is the last one. Nothing says that the other figure starts after it, so on that day both count.
    assert labels(pool, date(2026, 6, 30)) == ["real conflict"]


def test_the_last_day_of_the_calendar_does_not_stop_the_build(world, pool):
    """Found by review: a document can hold any date."""
    add(world, "copy", 1, "Notes on paying", "Until 31 December 9999 we pay each supplier within 60 days.")
    add(world, "new", 1, "Payment rules", "We pay each supplier within 30 days.")
    build(world, "bids", embed)
    assert labels(pool, date(2026, 12, 23)) == ["real conflict"]


def test_a_load_waits_until_the_graph_is_built(world, owner_url):
    """Found by review: what was read before a load could be written after it, and tell of a document that is private
    by now."""

    def meanwhile(texts):
        with psycopg.connect(owner_url) as other, pytest.raises(psycopg.errors.LockNotAvailable):
            other.execute("SELECT id FROM stet.workspaces WHERE id = 1 FOR UPDATE NOWAIT")
        return embed(texts)

    add(world, "new", 1, "Payment rules", "We pay each supplier within 30 days.")
    assert build(world, "bids", meanwhile).facts == 1


class Scripted:
    name = "scripted"

    def __init__(self):
        self.asked = []

    def __call__(self, one, other):
        self.asked.append((one.sentence, other.sentence))
        return "different scope", "The judge says so."


def test_a_judge_is_asked_only_about_what_the_rules_leave_open(world, pool):
    add(world, "a", 1, "First notes", PAY.format(60))
    add(world, "b", 1, "Second notes", PAY.format(45))
    add(world, "c", 1, "Third notes", PAY.format(60))
    judge = Scripted()
    build(world, "bids", embed, judge)
    assert sorted(judge.asked) == [(PAY.format(45), PAY.format(60)), (PAY.format(60), PAY.format(45))]
    found = world.execute(
        "SELECT label, decided_by, count(*) FROM stet.findings GROUP BY 1, 2 ORDER BY 1"
    ).fetchall()
    assert found == [("different scope", "scripted", 2), ("same meaning", "rules", 1)]


def test_an_owner_whose_rows_are_filtered_may_not_build(world, app_url):
    with psycopg.connect(app_url) as conn, pytest.raises(RuntimeError, match="BYPASSRLS"):
        build(conn, "bids", embed)


def test_a_link_is_hidden_when_only_its_second_proof_is_hidden(world, pool):
    add(world, "a", 1, "First notes", PAY.format(60))
    add(world, "b", 1, "Second notes", PAY.format(60))
    add(world, "c", 3, "Board notes", "Something for the board only.")
    build(world, "bids", embed)
    assert seen(pool, PRIYA)["links"]
    world.execute(
        "UPDATE stet.links SET other_passage ="
        " (SELECT id FROM stet.passages WHERE body = 'Something for the board only.') WHERE kind = 'repeats'"
    )
    assert seen(pool, PRIYA)["links"] == [] != seen(pool, MARCUS)["links"]
