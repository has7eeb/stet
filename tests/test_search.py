import math
import random
from collections import Counter

import numpy as np
import pytest

from stet.db.session import user_session
from stet.ingest.load import load
from stet.ingest.model import Block, Document, Version
from stet.search.find import Search, WrongModel, by_meaning, by_words, check_model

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
        out = np.full((len(texts), 768), 0.001, dtype=np.float32)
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
    found = search(user_session(pool, user_id=user_id, workspace_id=1), question)
    return [hit.document for hit in found.kept]


def test_only_a_question_with_a_number_or_a_quotation_is_searched_by_its_words_too(
    pool, searchable, search, monkeypatch
):
    asked = []
    monkeypatch.setattr("stet.search.find.by_words", lambda conn, text, k: asked.append(text) or [])
    exact = [
        "What does PPN 018 say?",
        "what does ppn 18 say",
        'Who says "within 30 days"?',
        "Who says “30 days”?",
        "Who says ‘reasonable notice’?",
        "Who says 'reasonable notice'?",
    ]
    for question in (
        "invoice terms",
        "the client's and the buyers' or sellers' terms",
        'a wide" pipe',
        *exact,
    ):
        keys(pool, search, question)
    assert asked == exact


def test_a_rare_word_counts_for_more_than_a_common_one(pool, world):
    common = [f"The contract covers site {n}." for n in range(8)]
    texts = {
        "repeats": "contract contract contract",
        "rare": "A ladder for the contract.",
        **{f"c{n}": t for n, t in enumerate(common)},
    }
    docs = [
        Document(
            key=k,
            title=k,
            source="files",
            access_group="everyone",
            versions=[Version(blocks=[Block(text=t)])],
        )
        for k, t in texts.items()
    ]
    load(world, "bids", docs, Fake().passages, "fake")
    with user_session(pool, user_id=1, workspace_id=1) as conn:
        first = by_words(conn, "ladder contract", 3)[0]
        assert (
            conn.execute("SELECT body FROM stet.passages WHERE id = %s", (first,))
            .fetchone()[0]
            .startswith("A ladder")
        )


def bm25(question: list[str], texts: dict[str, list[str]]) -> list[str]:
    """The published formula, written the slow and obvious way."""
    counts = {key: Counter(words) for key, words in texts.items()}
    average = sum(len(c) for c in counts.values()) / len(counts)
    points: dict[str, float] = {}
    for word in question:
        having = [key for key, c in counts.items() if c[word]]
        rarity = math.log(1 + (len(counts) - len(having) + 0.5) / (len(having) + 0.5))
        for key in having:
            times, size = counts[key][word], len(counts[key])
            points[key] = points.get(key, 0) + rarity * times * 2.2 / (
                times + 1.2 * (0.25 + 0.75 * size / average)
            )
    return sorted(points, key=lambda key: -points[key])


def test_the_query_gives_the_same_order_as_the_published_formula(pool, world):
    pick = random.Random(7)  # noqa: S311
    # Words that the English rules of the database leave as they are
    words = [
        "ladder",
        "roof",
        "boiler",
        "lift",
        "drain",
        "paint",
        "floor",
        "lamp",
        "door",
        "glass",
        "wall",
        "pump",
    ]
    odds = range(len(words), 0, -1)
    texts = {f"d{n}": pick.choices(words, odds, k=pick.randint(5, 60)) for n in range(40)}
    docs = [
        Document(
            key=k,
            title="zz",
            source="files",
            access_group="everyone",
            versions=[Version(label="v1", blocks=[Block(text=" ".join(t))])],
        )
        for k, t in texts.items()
    ]
    load(world, "bids", docs, Fake().passages, "fake")
    # The title is part of what is searched
    whole = {k: [*t, "zz"] for k, t in texts.items()}
    for question in (["pump"], ["ladder", "pump"], ["wall", "glass", "roof"], words):
        with user_session(pool, user_id=1, workspace_id=1) as conn:
            found = by_words(conn, " ".join(question), 50)
            rows = conn.execute(
                "SELECT p.id, d.key FROM stet.passages p JOIN stet.document_versions v ON v.id = p.version_id"
                " JOIN stet.documents d ON d.id = v.document_id"
            )
            key = dict(rows.fetchall())
        assert [key[p] for p in found] == bm25(question, whole)


def test_the_order_of_word_results_does_not_depend_on_hidden_passages(pool, world):
    def order(hidden):
        docs = [
            ("a", "ladder rope", "everyone"),
            ("b", "rope rope chain", "everyone"),
            ("c", "ladder chain chain", "everyone"),
        ]
        docs += [(f"h{n}", "ladder ladder", "board") for n in range(hidden)]
        load(world, "bids", [
            Document(key=k, title="t", source="files", access_group=g, versions=[Version(blocks=[Block(text=t)])]) for k, t, g in docs
        ], Fake().passages, "fake")  # fmt: skip
        with user_session(pool, user_id=1, workspace_id=1) as conn:
            return [
                conn.execute("SELECT body FROM stet.passages WHERE id = %s", (i,)).fetchone()[0]
                for i in by_words(conn, "ladder rope", 9)
            ]

    assert order(0) == order(12) != []


def test_vectors_from_another_model_stop_the_server(pool, searchable):
    with pool.connection() as conn:
        check_model(conn, "fake")
        with pytest.raises(WrongModel, match="fake"):
            check_model(conn, "another")


def test_passages_that_lost_their_vectors_stop_the_server_too(pool, searchable):
    """A change of model empties the vectors. Until the next load a search by meaning would return anything."""
    searchable.execute("UPDATE stet.passages SET embedding = NULL")
    for name in ("another-model", "fake"):
        with user_session(pool, user_id=1, workspace_id=1) as conn, pytest.raises(WrongModel):
            check_model(conn, name)


def test_an_empty_database_is_not_an_error(pool, world):
    with pool.connection() as conn:
        check_model(conn, "fake")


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
    hit = search(user_session(pool, user_id=1, workspace_id=1), "PPN 018 average").kept[0]
    assert (hit.document, hit.version, hit.source_name) == ("note", "v1", "Files")
    assert hit.body == TEXTS["note"]


def test_a_hidden_passage_never_reaches_a_person_without_access(pool, searchable, search):
    assert "secret" in keys(pool, search, "plan to pay invoices", user_id=2)
    assert "secret" not in keys(pool, search, "plan to pay invoices", user_id=1)


def test_closeness_decides_between_passages_that_the_slow_model_scores_alike(pool, searchable):
    """Everyday words share nothing with the document, so the slow model gives everything the same low score."""

    class Unsure(Fake):
        def question(self, text):
            return self.passages(["ladder"])[0]

        def score(self, question, passages):
            return np.full(len(passages), -11, dtype=np.float32)

    # The search by words has another passage first, and it stands in both lists
    assert keys(pool, Search(Unsure(), Unsure()), "invoice receipt")[0] == "height"


def test_the_number_kept_is_limited(pool, searchable, search):
    session = user_session(pool, user_id=2, workspace_id=1)
    assert len(search(session, "invoice ladder ppn plan", keep=2).kept) == 2


def test_the_slow_model_reads_the_best_forty_and_no_more(pool, world):
    """It is most of the time of a search. Fifty found nothing that forty did not (docs/search-phase-3.md)."""
    many = [
        Document(key=f"d{n}", title=f"Rule {n}", source="files", access_group="everyone",
                 versions=[Version(label="v1", blocks=[Block(text=f"The invoice rule number {n}.")])])
        for n in range(60)
    ]  # fmt: skip
    load(world, "bids", many, Fake().passages, "fake")
    fake, read = Fake(), []

    class Counting(Fake):
        def score(self, question, passages):
            read.append(len(passages))
            return super().score(question, passages)

    Search(fake, Counting())(user_session(pool, user_id=1, workspace_id=1), "invoice rule")
    assert read == [40]
