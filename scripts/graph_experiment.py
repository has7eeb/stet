"""A small experiment: does following a graph find more of the evidence than the search alone, on 100 documents?

    uv run python scripts/graph_experiment.py [--save docs/results/phase-3-graph.json]

Four ways are compared on questions that need several documents:
  search        passages by meaning, as the live search does it
  typed links   the search, plus the best passage of each document that is linked to the first ones found
  names         the search, plus a walk over a graph of passages and the names and codes that they share
  model graph   the same walk over names and relations that a paid model took out of each document. It only runs when
                scripts/extract_graph.py has made its file

The graph is built from what the person may read and nothing else, so this experiment cannot show hidden documents.
It is not part of the live server.
"""

import json
import re
import sys
import time
from collections import Counter, defaultdict

import numpy as np
import psycopg

from stet.evaluate.questions import Question, read_questions
from stet.evaluate.results import ROOT, destination, write
from stet.evaluate.run import answer_key, readable
from stet.graph.compare import always_capital
from stet.graph.links import Text, codes, links
from stet.models.local import Embedder, Floats
from stet.search.merge import merge
from stet.settings import settings

DOCUMENTS = ROOT / "data/questions/graph-documents.txt"
EXTRACTED = ROOT / "cache/graph-extraction.json"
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

    def __init__(self, rows: list[tuple], extracted: dict[str, list[str]] | None) -> None:
        self.ids, self.documents = [r[0] for r in rows], [r[1] for r in rows]
        self.vectors = np.stack([np.array(json.loads(r[4]), dtype=np.float32) for r in rows])
        self.place = {p: n for n, p in enumerate(self.ids)}
        start = time.perf_counter()
        texts = [Text(r[0], r[1], r[2], r[3]) for r in rows]
        self.near: dict[int, set[int]] = defaultdict(set)
        for k in links(texts):
            self.near[k.from_document].add(k.to_document)
            self.near[k.to_document].add(k.from_document)
        capital = always_capital([r[3] for r in rows])
        self.names = shared(
            [
                {c for c, _, _ in codes(t.body)} | ({w.lower() for w in WORD.findall(t.body)} & capital)
                for t in texts
            ]
        )
        self.seconds = time.perf_counter() - start
        self.model = None
        if extracted:
            low = {str(r[0]): r[3].lower() for r in rows}
            self.model = shared([{n for n in extracted.get(r[5], []) if n in low[str(r[0])]} for r in rows])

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


def measure(owner: psycopg.Connection, questions: list[Question], embedder: Embedder) -> dict:
    keys = DOCUMENTS.read_text("utf-8").split()
    extracted = json.loads(EXTRACTED.read_text("utf-8")) if EXTRACTED.exists() else None
    right = answer_key(owner, questions)
    people: dict[str, Corpus] = {}
    whole, parts, needed, took = defaultdict(Counter), defaultdict(Counter), Counter(), []
    for q in questions:
        if q.who not in people:
            rows = owner.execute(
                "SELECT p.id, d.id, d.title, p.body, p.embedding::text, d.key FROM stet.passages p"
                " JOIN stet.document_versions v ON v.id = p.version_id JOIN stet.documents d ON d.id = v.document_id"
                " WHERE d.key = ANY(%s) AND p.access_group_id = ANY(%s) ORDER BY p.id",
                (keys, list(readable(owner, q.who))),
            ).fetchall()
            people[q.who] = Corpus(rows, extracted)
        vector, start = embedder.question(q.ask), time.perf_counter()
        ranks = people[q.who].ranks(vector)
        took.append(time.perf_counter() - start)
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
        "seconds to build the free graphs for one person": round(max(c.seconds for c in people.values()), 2),
        "milliseconds to walk them for one question": round(1000 * float(np.mean(took)), 1),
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
        named = {r.document.removesuffix("*") for r in q.right}
        return (
            q.workspace == "bids"
            and len(named) > 1
            and all(any(k.startswith(n) for k in keys) for n in named)
        )

    with psycopg.connect(url.get_secret_value()) as owner:
        write(measure(owner, [q for s in sets for q in s if inside(q)], Embedder()), to)


if __name__ == "__main__":
    main(*sys.argv[1:])
