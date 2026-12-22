import numpy as np
import pytest

from stet.db.session import user_session
from stet.ingest.load import load
from stet.ingest.model import Block, Document, Version
from stet.search.find import Search, by_meaning, by_words

TEXTS = {
    "pay": "Our standard terms are 60 days from receipt of a valid invoice.",
    "note": "Procurement note PPN 018 sets an average of 45 days.",
    "height": "A ladder may be used for light work.",
    "secret": "The board approved a plan to pay invoices in 44 days.",
}


class Fake:
    """Stands in for the two models. A passage is close to the question when they share a chosen word."""

    WORDS = ("invoice", "ppn", "ladder", "plan")

    def passages(self, texts):
        out = np.full((len(texts), 384), 0.001, dtype=np.float32)
        for row, text in zip(out, texts, strict=True):
            for n, word in enumerate(self.WORDS):
                row[n] = float(word in text.lower())
        return out / np.linalg.norm(out, axis=1, keepdims=True)

    def question(self, text):
        return self.passages([text])[0]

    def score(self, question, passages):
        return np.array(
            [sum(w in p.lower() for w in question.lower().split()) for p in passages], dtype=np.float32
        )


@pytest.fixture
def searchable(world):
    docs = [
        Document(key=k, title=k, source="files", access_group="board" if k == "secret" else "everyone",
                 versions=[Version(label="v1", blocks=[Block(text=t)])])
        for k, t in TEXTS.items()
    ]  # fmt: skip
    load(world, "bids", docs, Fake().passages, "fake")
    return world


@pytest.fixture
def search():
    fake = Fake()
    return Search(fake, fake)


def keys(pool, search, question, user_id=1):
    with user_session(pool, user_id=user_id, workspace_id=1) as conn:
        return [hit.document for hit in search(conn, question).kept]


def test_word_search_finds_any_of_the_words_and_ignores_their_endings(pool, searchable):
    with user_session(pool, user_id=1, workspace_id=1) as conn:
        found = by_words(conn, "Which ladders were used for the invoices?", 10)
    assert len(found) == 2


@pytest.mark.parametrize(
    "question", ["", "the of and", "!!! & | ( ) ' :* <->", "'; DROP TABLE stet.passages; --"]
)
def test_word_search_accepts_anything_a_person_types(pool, searchable, question):
    with user_session(pool, user_id=1, workspace_id=1) as conn:
        assert by_words(conn, question, 10) == []


def test_meaning_search_puts_the_closest_first(pool, searchable):
    with user_session(pool, user_id=1, workspace_id=1) as conn:
        first = by_meaning(conn, Fake().question("ladder"), 10)[0]
        assert (
            "ladder" in conn.execute("SELECT body FROM stet.passages WHERE id = %s", (first,)).fetchone()[0]
        )


def test_the_best_passage_comes_back_with_its_source(pool, searchable, search):
    with user_session(pool, user_id=1, workspace_id=1) as conn:
        hit = search(conn, "PPN 018 average").kept[0]
    assert (hit.document, hit.version, hit.source_name) == ("note", "v1", "Files")
    assert hit.body == TEXTS["note"]


def test_a_hidden_passage_never_reaches_a_person_without_access(pool, searchable, search):
    assert "secret" in keys(pool, search, "plan to pay invoices", user_id=2)
    assert "secret" not in keys(pool, search, "plan to pay invoices", user_id=1)


def test_the_number_kept_is_limited(pool, searchable, search):
    with user_session(pool, user_id=2, workspace_id=1) as conn:
        assert len(search(conn, "invoice ladder ppn plan", keep=2).kept) == 2
