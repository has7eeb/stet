"""The build job: what it keeps, what a person sees of it, and that hidden documents never show through."""

import hashlib

import numpy as np
import psycopg
import pytest

from stet.db.session import user_session
from stet.graph.build import build

PRIYA, MARCUS = 1, 2  # Marcus also reads the board papers, group 3


def embed(texts):
    """Sentences that share words get close vectors, and each one depends on its own text only."""
    out = np.zeros((len(texts), 384), dtype=np.float32)
    for row, text in zip(out, texts, strict=True):
        for word in text.lower().split():
            row[int(hashlib.sha256(word.strip(".,").encode()).hexdigest(), 16) % 384] += 1
    return out / np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-9)


def add(owner, key, group, title, *bodies, label="v1", start=None, status=None, authority=3):
    [source] = owner.execute(
        "INSERT INTO stet.sources (workspace_id, key, name, kind, authority) VALUES (1, %s, 'S', 'files', %s) RETURNING id",
        (f"source-{key}", authority),
    ).fetchone()
    [document] = owner.execute(
        "INSERT INTO stet.documents (workspace_id, source_id, access_group_id, key, title) VALUES (1, %s, %s, %s, %s)"
        " RETURNING id",
        (source, group, key, title),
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


def test_two_versions_of_one_document_that_differ_are_left_to_their_dates(world, pool):
    policy = add(world, "policy", 1, "Payment terms", PAY.format(45), start="2022-01-01")
    add_version(world, policy, 1, "v2", "2024-01-01", None, PAY.format(60))
    build(world, "bids", embed)
    [finding] = seen(pool, PRIYA)["findings"]
    assert finding[0] == "unclear"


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
