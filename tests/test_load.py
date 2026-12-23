from types import SimpleNamespace

import numpy as np
import psycopg
import pytest
from pydantic import SecretStr

from stet.db.session import user_session
from stet.ingest import __main__ as command
from stet.ingest.load import LoadError, load, setup_workspaces
from stet.ingest.model import Block, Document, Version
from stet.ingest.passages import make_passages


def fake_embed(texts):
    return np.ones((len(texts), 384), dtype=np.float32) / np.sqrt(384)


def doc(key="pay", text="Pay in 60 days.", group="everyone", source="files"):
    version = Version(label="v1", blocks=[Block(heading="Terms", text=text)])
    return Document(key=key, title=f"Title {key}", source=source, access_group=group, versions=[version])


def run(world, *docs, workspace="bids"):
    return load(world, workspace, list(docs), fake_embed, model="fake")


def texts(pool, user_id=1):
    with user_session(pool, user_id=user_id, workspace_id=1) as conn:
        return {r[0] for r in conn.execute("SELECT body FROM stet.passages")}


def test_a_loaded_document_can_be_read_by_its_group_only(pool, world):
    run(world, doc(text="for the board", group="board"))
    assert texts(pool, user_id=2) == {"for the board"}
    assert texts(pool, user_id=1) == set()


def test_loading_the_same_documents_twice_changes_nothing(world):
    assert run(world, doc()).added == 1
    before = world.execute("SELECT id FROM stet.passages ORDER BY id").fetchall()
    report = run(world, doc())
    assert (report.added, report.changed, report.unchanged) == (0, 0, 1)
    assert world.execute("SELECT id FROM stet.passages ORDER BY id").fetchall() == before


def test_a_changed_document_replaces_the_old_one(pool, world):
    run(world, doc())
    assert run(world, doc(text="Pay in 30 days.")).changed == 1
    assert texts(pool) == {"Pay in 30 days."}


def test_a_changed_access_group_counts_as_a_change(pool, world):
    run(world, doc())
    run(world, doc(group="board"))
    assert texts(pool) == set()


def test_a_document_missing_from_its_source_is_removed(pool, world):
    run(world, doc("a", "one"), doc("b", "two"))
    assert run(world, doc("a", "one")).removed == 1
    assert texts(pool) == {"one"}


def test_a_source_that_became_empty_is_emptied_here_too(pool, world):
    """Found by review: the load used to look only at sources that still had documents."""
    world.execute(
        "INSERT INTO stet.sources (workspace_id, key, name, kind, authority) VALUES (1, 'wiki', 'Wiki', 'wiki', 4)"
    )
    run(world, doc("a", "one"), doc("b", "two", source="wiki"))
    assert run(world, doc("a", "one")).removed == 1
    assert texts(pool) == {"one"}


def test_loading_one_workspace_leaves_the_other_alone(pool, world):
    run(world, doc())
    with user_session(pool, user_id=2, workspace_id=2) as conn:
        assert conn.execute("SELECT count(*) FROM stet.passages").fetchone()[0] == 1


def test_an_unknown_access_group_stops_the_whole_load(pool, world):
    run(world, doc("a", "one"))
    with pytest.raises(LoadError, match="nobody"):
        run(world, doc("a", "changed"), doc("b", "two", group="nobody"))
    assert texts(pool) == {"one"}


def test_a_group_from_another_workspace_is_refused(world):
    with pytest.raises(LoadError, match="hr-staff"):
        run(world, doc(group="hr-staff"))


def test_the_same_key_twice_is_refused(world):
    with pytest.raises(LoadError, match="twice"):
        run(world, doc(), doc())


CONFIG = {
    "workspaces": {
        "w": {
            "name": "W",
            "groups": {"all": "All", "few": "Few"},
            "sources": {"s": {"name": "S", "kind": "files", "authority": 2}},
        }
    },
    "people": {"ann": {"name": "Ann", "role": "Boss", "groups": ["all", "few"]}},
}


def member_of(world):
    return {
        r[0]
        for r in world.execute(
            "SELECT g.key FROM stet.memberships m JOIN stet.access_groups g ON g.id = m.access_group_id"
            " JOIN stet.users u ON u.id = m.user_id WHERE u.key = 'ann'"
        )
    }


def test_workspaces_can_be_set_up_twice_and_removed_access_is_removed(world):
    setup_workspaces(world, CONFIG)
    assert member_of(world) == {"all", "few"}
    changed = CONFIG | {"people": {"ann": {"name": "Ann", "role": "Boss", "groups": ["all"]}}}
    setup_workspaces(world, changed)
    assert member_of(world) == {"all"}


def test_a_person_removed_from_the_file_is_removed(world):
    setup_workspaces(world, CONFIG)
    setup_workspaces(world, CONFIG | {"people": {}})
    assert world.execute("SELECT count(*) FROM stet.users").fetchone()[0] == 0


def test_a_person_in_an_unknown_group_is_refused(world):
    with pytest.raises(LoadError, match="typo"):
        setup_workspaces(
            world, CONFIG | {"people": {"ann": {"name": "Ann", "role": "Boss", "groups": ["typo"]}}}
        )


def test_a_new_way_of_making_passages_is_loaded(world, monkeypatch):
    """Otherwise a fix in that code would look done and never reach the database."""
    doc = Document(key="k", title="T", source="files", access_group="everyone",
                   versions=[Version(blocks=[Block(text="one two"), Block(text="three four")])])  # fmt: skip
    load(world, "bids", [doc], fake_embed, "m")
    assert load(world, "bids", [doc], fake_embed, "m").unchanged == 1
    monkeypatch.setattr(
        "stet.ingest.load.make_passages", lambda blocks: [p for b in blocks for p in make_passages([b])]
    )
    assert load(world, "bids", [doc], fake_embed, "m").changed == 1


def test_no_transaction_is_open_while_vectors_are_made(owner_url, world):
    """A hosted database closes a transaction that waits for minutes, and the first load makes thousands of vectors."""
    seen = []
    with psycopg.connect(owner_url, autocommit=True) as conn:

        def slow(texts):
            seen.append(conn.info.transaction_status.name)
            return fake_embed(texts)

        doc = Document(key="k", title="T", source="files", access_group="everyone",
                       versions=[Version(blocks=[Block(text="one two")])])  # fmt: skip
        load(conn, "bids", [doc], slow, "m")
    assert seen == ["IDLE"]


@pytest.mark.parametrize("words", [("load", "bids"), ("load",), ("setup",), ("nothing",)])
def test_a_command_with_something_missing_changes_nothing(world, owner_url, monkeypatch, words):
    monkeypatch.setattr(
        command, "settings", lambda: SimpleNamespace(owner_url=SecretStr(owner_url), app_url=None)
    )
    before = world.execute("SELECT count(*) FROM stet.documents").fetchone()
    with pytest.raises(SystemExit):
        command.main(*words)
    assert world.execute("SELECT count(*) FROM stet.documents").fetchone() == before
