"""Compares search models and word-search formulas on the practice questions. Nothing here uses the final questions.

    uv run python scripts/download_models.py --compare
    uv run python scripts/compare_models.py [name of an embedding model ...]
Vectors are kept in cache/embeddings, so only the first run is slow.
"""

import json
import math
import sys
from pathlib import Path

import numpy as np
import psycopg
from psycopg_pool import ConnectionPool

from stet.db.session import user_session
from stet.evaluate.questions import read_questions
from stet.evaluate.run import ROOT, answer_key, readable
from stet.evaluate.scores import first_right, share
from stet.ingest.__main__ import CachedEmbedder
from stet.models.local import MODELS, Floats, Reranker
from stet.search.find import by_words
from stet.search.merge import merge
from stet.settings import settings

EMBEDDERS = ("granite-small", "granite-small-fp32", "bge-small")
RERANKERS = ("ettin-32m", "ettin-32m-int8", "minilm-l6")
# What PostgreSQL offers without extra work, kept here for comparison
BUILT_IN_SQL = """
WITH asked AS (
  SELECT string_agg(quote_literal(lexeme), ' | ')::tsquery AS query FROM unnest(to_tsvector('english', %s))
)
SELECT p.id FROM stet.passages p, asked WHERE p.words @@ asked.query
ORDER BY ts_rank_cd(p.words, asked.query, 1) DESC, p.id LIMIT 50
"""


erf = np.vectorize(math.erf, otypes=[np.float32])


def _read_weights(path: Path) -> dict[str, Floats]:
    """The safetensors format: the length of a JSON header, the header, then the raw numbers."""
    data = path.read_bytes()
    start = 8 + int.from_bytes(data[:8], "little")
    header = json.loads(data[8:start])
    header.pop("__metadata__", None)
    return {
        name: np.frombuffer(
            data[start + t["data_offsets"][0] : start + t["data_offsets"][1]], dtype=np.float32
        ).reshape(t["shape"])
        for name, t in header.items()
    }


class Ettin(Reranker):
    """The published ONNX file stops before the last three small layers, so they are applied here."""

    def __init__(self, name: str) -> None:
        super().__init__(name)
        self._head = [
            _read_weights(MODELS / name / p / "model.safetensors")
            for p in ("2_Dense", "3_LayerNorm", "4_Dense")
        ]

    def score(self, question: str, passages: list[str]) -> Floats:
        dense, norm, final = self._head
        x = self._run([(question, p) for p in passages], 384) @ dense["linear.weight"].T
        x = 0.5 * x * (1 + erf(x / math.sqrt(2)))
        x = (x - x.mean(axis=1, keepdims=True)) / np.sqrt(x.var(axis=1, keepdims=True) + 1e-5)
        x = x * norm["norm.weight"] + norm["norm.bias"]
        return (x @ final["linear.weight"].T + final["linear.bias"])[:, 0].astype(np.float32)


def main(*embedders: str) -> None:
    embedders = embedders or EMBEDDERS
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
    text_of = dict(zip(ids.tolist(), texts, strict=True))
    results: dict[str, dict[str, list[int]]] = {"words: built-in ranking": {}, "words: BM25": {}}
    with ConnectionPool(urls.app_url.get_secret_value(), min_size=1, max_size=1) as pool:
        for q in questions:
            with user_session(pool, user_id=user_ids[q.who], workspace_id=workspaces[q.workspace]) as conn:
                results["words: built-in ranking"][q.id] = [
                    r[0] for r in conn.execute(BUILT_IN_SQL, (q.ask,))
                ]
                results["words: BM25"][q.id] = by_words(conn, q.ask, 50)
    for model in embedders:
        embed = CachedEmbedder(model)
        vectors = embed(texts)
        for q in questions:
            allowed = np.array([r[3] in people[q.who] and r[4] == q.workspace for r in rows])
            scores = np.where(allowed, vectors @ embed.model.question(q.ask), -2)
            results.setdefault(f"meaning: {model}", {})[q.id] = [
                int(ids[i]) for i in (-scores).argsort()[:50] if allowed[i]
            ]
        for words in ("built-in ranking", "BM25"):
            results[f"merged: {words} + {model}"] = {
                q.id: merge([results[f"words: {words}"][q.id], results[f"meaning: {model}"][q.id]])[:50]
                for q in questions
            }
        for name in RERANKERS:
            rerank, merged = (
                (Ettin if name.startswith("ettin") else Reranker)(name),
                results[f"merged: BM25 + {model}"],
            )
            out = results.setdefault(f"reranked: BM25 + {model}, {name}", {})
            for q in questions:
                scores = rerank.score(q.ask, [text_of[p] for p in merged[q.id]])
                out[q.id] = [merged[q.id][i] for i in (-scores).argsort(kind="stable")]

    print(f"{len(questions)} questions, {len(rows)} passages\n{'':54}  top 1  top 5 top 10 top 50")
    for method, found in results.items():
        places = [first_right(found[q.id], set().union(*key[q.id])) for q in questions]
        print(f"{method:54}" + "".join(f"{share(places, n):7.1%}" for n in (1, 5, 10, 50)))


if __name__ == "__main__":
    main(*sys.argv[1:])
