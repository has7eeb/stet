"""A small experiment: does following a graph find more of the evidence than the search alone, on 100 documents?

    uv run python scripts/graph_experiment.py [--save docs/results/phase-3-graph.json]

Four ways are compared on questions that need several documents:
  search        passages by meaning, as the live search does it
  typed links   the search, plus the best passage of each document that the live graph links to the first ones found
  names         the search, plus a walk over a graph of passages and the names and codes that they share
  model graph   the same walk over names and relations that a paid model took out of each document. It only runs when
                scripts/extract_graph.py has made its file

Each way is counted twice: in its own order, and after the reranker of the live search has put its first 50 passages in
order. The second one is what a graph would change for the reader.

Every graph holds only what the person may read, so this experiment cannot show hidden documents. It is not part of the
live server. Run `python -m stet.graph.build bids` first.
"""

import json
import re
import sys
import time
from collections import Counter, defaultdict
from fnmatch import fnmatchcase

import numpy as np
import psycopg

from stet.evaluate.questions import Question, read_questions
from stet.evaluate.results import ROOT, destination, write
from stet.evaluate.run import answer_key, readable
from stet.graph.compare import Words
from stet.graph.links import codes
from stet.models.local import Embedder, Floats, Reranker
from stet.search.merge import merge
from stet.settings import settings

DOCUMENTS = ROOT / "data/questions/graph-documents.txt"
EXTRACTED = ROOT / "cache/graph-extraction.json"
PASSAGES = """
SELECT p.id, v.document_id, p.body, p.embedding::text, d.key, p.context FROM stet.passages p
JOIN stet.document_versions v ON v.id = p.version_id JOIN stet.documents d ON d.id = v.document_id
WHERE d.key = ANY(%(keys)s) AND p.access_group_id = ANY(%(groups)s) ORDER BY p.id
"""
# The links of the live server, as this person sees them: both documents and the proof can be opened
LINKS = """
SELECT DISTINCT k.from_document, k.to_document FROM stet.links k JOIN stet.passages p ON p.id = k.passage_id
JOIN stet.documents a ON a.id = k.from_document JOIN stet.documents b ON b.id = k.to_document
WHERE a.key = ANY(%(keys)s) AND b.key = ANY(%(keys)s) AND a.access_group_id = ANY(%(groups)s)
  AND b.access_group_id = ANY(%(groups)s) AND p.access_group_id = ANY(%(groups)s)
"""
WORD = re.compile(r"[^\W\d_]{3,}")
FIRST, SEEDS, STAY = (8, 12), 10, 0.5


def walk(weights: Floats, seeds: Floats, steps: int = 20) -> Floats:
    """Personalised PageRank: a reader starts at the passages found, follows shared names, and often starts again."""
    spread = weights / np.maximum(weights.sum(0, keepdims=True), 1e-9)
    back = (weights / np.maximum(weights.sum(1, keepdims=True), 1e-9)).T
    at = start = seeds / max(seeds.sum(), 1e-9)
    for _ in range(steps):
        at = STAY * start + (1 - STAY) * (spread @ (back @ at))
    return at


def shared(names: list[set[str]]) -> Floats:
    """Passages by names. A name on many passages says little, so it weighs less. A name on one passage links nothing."""
    count = Counter(n for found in names for n in found)
    kept = {n: i for i, n in enumerate(sorted(n for n, c in count.items() if c > 1))}
    weights = np.zeros((len(names), max(len(kept), 1)), dtype=np.float32)
    for row, found in enumerate(names):
        for name in found & kept.keys():
            weights[row, kept[name]] = np.log(len(names) / count[name])
    return weights


class Corpus:
    """The passages of the 100 documents that one person may read."""

    def __init__(
        self, rows: list[tuple], linked: list[tuple[int, int]], extracted: dict[str, list[str]] | None
    ) -> None:
        self.ids, self.documents = [r[0] for r in rows], [r[1] for r in rows]
        self.texts = {r[0]: f"{r[5]}\n{r[2]}" for r in rows}
        self.vectors = np.stack([np.array(json.loads(r[3]), dtype=np.float32) for r in rows])
        self.near: dict[int, set[int]] = defaultdict(set)
        for one, other in linked:
            self.near[one].add(other)
            self.near[other].add(one)
        start = time.perf_counter()
        words = Words(r[2] for r in rows)
        capital = words.always_capital(words)
        self.names = shared(
            [
                {c for c, _, _ in codes(r[2])} | ({w.lower() for w in WORD.findall(r[2])} & capital)
                for r in rows
            ]
        )
        self.seconds = time.perf_counter() - start
        self.model = None
        if extracted:
            self.model = shared([{n for n in extracted.get(r[4], []) if n in r[2].lower()} for r in rows])

    def ranks(self, question: Floats) -> dict[str, list[int]]:
        score = self.vectors @ question
        order = np.argsort(-score, kind="stable")
        search = [self.ids[i] for i in order[:50]]
        first = list(dict.fromkeys(self.documents[i] for i in order[:SEEDS]))[:4]
        beside = set().union(*(self.near[d] for d in first)) - set(first)
        best: dict[int, int] = {}
        for i in order:
            if self.documents[i] in beside:
                best.setdefault(self.documents[i], self.ids[i])
        found = {"search": search, "typed links": merge([search, list(best.values())])}
        seeds = np.zeros(len(self.ids), dtype=np.float32)
        seeds[order[:SEEDS]] = np.maximum(score[order[:SEEDS]], 0)
        for name, weights in (("names", self.names), ("model graph", self.model)):
            if weights is not None:
                walked = [self.ids[i] for i in np.argsort(-walk(weights, seeds), kind="stable")[:50]]
                found[name] = merge([search, walked])
        return found


def measure(
    owner: psycopg.Connection, questions: list[Question], embedder: Embedder, reranker: Reranker
) -> dict:
    keys = DOCUMENTS.read_text("utf-8").split()
    extracted = None
    if EXTRACTED.exists():
        extracted = {k: v["names"] for k, v in json.loads(EXTRACTED.read_text("utf-8")).items()}
    right = answer_key(owner, questions)
    people: dict[str, Corpus] = {}
    whole, parts, needed, took = defaultdict(Counter), defaultdict(Counter), Counter(), []
    for q in questions:
        if q.who not in people:
            who = {"keys": keys, "groups": list(readable(owner, q.who))}
            rows = owner.execute(PASSAGES, who).fetchall()
            people[q.who] = Corpus(rows, owner.execute(LINKS, who).fetchall(), extracted)
        vector, start = embedder.question(q.ask), time.perf_counter()
        ranks = people[q.who].ranks(vector)
        took.append(time.perf_counter() - start)
        texts = people[q.who].texts
        pool = list({p for order in ranks.values() for p in order[:50]})
        score = dict(zip(pool, reranker.score(q.ask, [texts[p] for p in pool]), strict=True))
        for name, order in list(ranks.items()):
            ranks[f"{name}, then the reranker"] = sorted(order[:50], key=lambda p: -score[p])
        for kind in (q.kind, "all"):
            needed[kind, "questions"] += 1
            needed[kind, "passages"] += len(right[q.id])
        for name, order in ranks.items():
            for first in FIRST:
                hits = sum(bool(p & set(order[:first])) for p in right[q.id])
                for kind in (q.kind, "all"):
                    whole[name][kind, first] += hits == len(right[q.id])
                    parts[name][kind, first] += hits
    kinds = sorted({k for k, _ in needed})
    return {
        "documents": len(keys),
        "questions": {k: needed[k, "questions"] for k in kinds},
        "all of the evidence in the first": {
            name: {f"{n}, {k}": f"{c[k, n]} of {needed[k, 'questions']}" for k in kinds for n in FIRST}
            for name, c in whole.items()
        },
        "pieces of evidence in the first": {
            name: {f"{n}, {k}": f"{c[k, n]} of {needed[k, 'passages']}" for k in kinds for n in FIRST}
            for name, c in parts.items()
        },
        "seconds to build the graph of shared names for one person": round(
            max(c.seconds for c in people.values()), 2
        ),
        "milliseconds for one question, all ways together, without the reranker": round(
            1000 * float(np.mean(took)), 1
        ),
    }


def main(*args: str) -> None:
    to = destination(args)
    if not (url := settings().owner_url):
        raise SystemExit("Set STET_OWNER_URL first. See .env.example.")
    sets = [
        read_questions(ROOT / f"data/questions/{n}.yaml")
        for n in ("graph", "practice", "final", "practice-2")
    ]
    keys = DOCUMENTS.read_text("utf-8").split()

    def inside(q: Question) -> bool:
        named = {r.document for r in q.right}
        return (
            q.workspace == "bids"
            and len(named) > 1
            and all(any(fnmatchcase(k, n) for k in keys) for n in named)
        )

    with psycopg.connect(url.get_secret_value()) as owner:
        write(measure(owner, [q for s in sets for q in s if inside(q)], Embedder(), Reranker()), to)


if __name__ == "__main__":
    main(*sys.argv[1:])
