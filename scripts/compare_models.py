"""Compares search models and word-search formulas on the practice questions, outside the database.

    uv run python scripts/download_models.py --compare
    uv run python scripts/compare_models.py
Vectors are kept in cache/embeddings, so only the first run is slow.
"""

import sys

import bm25s
import numpy as np
import psycopg
import Stemmer
from psycopg_pool import ConnectionPool

from stet.db.session import user_session
from stet.evaluate.questions import read_questions
from stet.evaluate.run import ROOT, answer_key, readable
from stet.evaluate.scores import first_right, share
from stet.ingest.__main__ import CachedEmbedder
from stet.models.local import Reranker
from stet.search.find import by_words
from stet.search.merge import merge
from stet.settings import settings

EMBEDDERS = ("granite-small", "granite-small-fp32", "bge-small")
RERANKERS = ("ettin-32m", "ettin-32m-int8", "minilm-l6")


def main(*embedders: str) -> None:
    urls = settings()
    assert urls.owner_url and urls.app_url
    questions = [q for q in read_questions(ROOT / "data/questions/practice.yaml") if q.right]
    with psycopg.connect(urls.owner_url.get_secret_value()) as owner:
        key = answer_key(owner, questions)
        rows = owner.execute(
            "SELECT p.id, p.context, p.body, p.access_group_id, w.key FROM stet.passages p"
            " JOIN stet.workspaces w ON w.id = p.workspace_id ORDER BY p.id"
        ).fetchall()
        people = {q.who: readable(owner, q.who) for q in questions}
        user_ids = dict(owner.execute("SELECT key, id FROM stet.users").fetchall())
        workspaces = dict(owner.execute("SELECT key, id FROM stet.workspaces").fetchall())
    ids = np.array([r[0] for r in rows])
    texts = [f"{r[1]}\n{r[2]}" for r in rows]
    may_read = {
        (q.who, q.workspace): np.array([r[3] in people[q.who] and r[4] == q.workspace for r in rows])
        for q in questions
    }
    results: dict[str, dict[str, list[int]]] = {}

    stem = bm25s.tokenization.Tokenizer(stopwords="en", stemmer=Stemmer.Stemmer("english"))
    index = bm25s.BM25(k1=1.2, b=0.75)
    index.index(stem.tokenize(texts, return_as="ids", show_progress=False), show_progress=False)
    with ConnectionPool(urls.app_url.get_secret_value(), min_size=1, max_size=1) as pool:
        for q in questions:
            with user_session(pool, user_id=user_ids[q.who], workspace_id=workspaces[q.workspace]) as conn:
                results.setdefault("words: Postgres ranking", {})[q.id] = by_words(conn, q.ask, 50)
            tokens = stem.tokenize([q.ask], return_as="tuple", update_vocab=False, show_progress=False)
            scores = np.where(may_read[q.who, q.workspace], index.get_scores(list(tokens.ids[0])), -1)
            results.setdefault("words: BM25", {})[q.id] = [int(i) for i in ids[(-scores).argsort()[:50]]]

    for model in embedders or EMBEDDERS:
        embed = CachedEmbedder(model)
        vectors = embed(texts)
        for q in questions:
            scores = np.where(may_read[q.who, q.workspace], vectors @ embed.model.question(q.ask), -2)
            results.setdefault(f"meaning: {model}", {})[q.id] = [
                int(i) for i in ids[(-scores).argsort()[:50]]
            ]

    for words in ("words: Postgres ranking", "words: BM25"):
        for model in embedders or EMBEDDERS:
            results[f"merged: {words[7:]} + {model}"] = {
                q.id: merge([results[words][q.id], results[f"meaning: {model}"][q.id]])[:50]
                for q in questions
            }
    text_of = dict(zip(ids.tolist(), texts, strict=True))
    best = {w: results[f"merged: {w} + granite-small"] for w in ("Postgres ranking", "BM25")}
    for model in RERANKERS:
        rerank = Reranker(model)
        for words, merged in best.items():
            out = results.setdefault(f"reranked: {words} + granite-small, {model}", {})
            for q in questions:
                scores = rerank.score(q.ask, [text_of[p] for p in merged[q.id]])
                out[q.id] = [merged[q.id][i] for i in (-scores).argsort(kind="stable")]

    print(f"{len(questions)} questions, {len(rows)} passages\n{'':58}  top 1  top 5 top 10 top 50")
    for method, found in results.items():
        places = [first_right(found[q.id], set().union(*key[q.id])) for q in questions]
        print(f"{method:58}" + "".join(f"{share(places, n):7.1%}" for n in (1, 5, 10, 50)))


if __name__ == "__main__":
    main(*sys.argv[1:])
