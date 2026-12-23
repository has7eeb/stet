"""Compares ways to search: which models, which lists, with and without the slower second sort.

    uv run python scripts/download_models.py --compare
    uv run python -u scripts/compare_search.py [--save docs/results/phase-3-search-comparison.json]

Every way is tried on all passages and on all four open sets of questions, and each asker finds only what they may
read. It needs a loaded database. Vectors and the scores of the second sort are kept in cache/, so only the first run
is slow. A question counts for a place when one of its right passages stands at that place or before it.
"""

import json
import sys
from pathlib import Path

import numpy as np
import psycopg
from psycopg import Connection
from psycopg_pool import ConnectionPool

from stet.db.session import user_session
from stet.evaluate.questions import read_questions
from stet.evaluate.results import ROOT, destination, write
from stet.evaluate.run import answer_key, readable
from stet.evaluate.scores import changes, first_right, spread
from stet.ingest.__main__ import CachedEmbedder
from stet.models.local import Embedder, Floats, Reranker
from stet.search.find import by_words
from stet.search.merge import merge
from stet.settings import settings

SETS = ("practice", "final", "everyday", "practice-2")
PLACES = (1, 3, 8, 10, 50)
ASKED = "Represent this sentence for searching relevant passages: "
# What each model was trained to see before a question and before a passage, and whether it averages its tokens
MODELS = {
    "bge-small": (ASKED, "", False),
    "arctic-s": (ASKED, "", False),
    "arctic-m": (ASKED, "", False),
    "gte-small": ("", "", True),
    "e5-small": ("query: ", "passage: ", True),
}
NOW = "words + bge-small, sorted again"
SCORES = Path("cache/second-sort.json")


class Candidate(Embedder):
    def __init__(self, name: str) -> None:
        super().__init__(name)
        self._asked, _, self._average = MODELS[name]
        self.size = self._session.get_outputs()[0].shape[-1]

    def _run_batches(self, texts, width: int) -> Floats:
        if not self._average:
            return super()._run_batches(texts, width)
        session = self._session

        class Average:
            """Gives the mean of the tokens as one vector for each text."""

            def run(self, names, feed):
                every, mask = np.asarray(session.run(names, feed)[0]), feed["attention_mask"][..., None]
                return [(every * mask).sum(1) / mask.sum(1)]

        self._session = Average()
        try:
            return super()._run_batches(texts, width)
        finally:
            self._session = session

    def question(self, text: str) -> Floats:
        return self.passages([self._asked + text])[0]


def shorter(vectors: Floats, size: int = 256) -> Floats:
    """This model was trained so that the first numbers of a vector work on their own."""
    cut = vectors[..., :size]
    return cut / np.linalg.norm(cut, axis=-1, keepdims=True)


def main(*args: str) -> None:
    to, urls = destination(args), settings()
    assert urls.owner_url and urls.app_url
    questions = {
        f"{s}/{q.id}": q for s in SETS for q in read_questions(ROOT / f"data/questions/{s}.yaml") if q.right
    }
    with (
        psycopg.connect(urls.owner_url.get_secret_value()) as owner,
        ConnectionPool[Connection](urls.app_url.get_secret_value(), min_size=1, max_size=1) as pool,
    ):
        right = {}
        for s in SETS:
            asked = [q for q in read_questions(ROOT / f"data/questions/{s}.yaml") if q.right]
            right |= {f"{s}/{q}": set().union(*key) for q, key in answer_key(owner, asked).items()}
        rows = owner.execute(
            "SELECT p.id, p.context, p.body, p.access_group_id, w.key FROM stet.passages p"
            " JOIN stet.workspaces w ON w.id = p.workspace_id ORDER BY p.id"
        ).fetchall()
        people = {q.who: readable(owner, q.who) for q in questions.values()}
        users = dict(owner.execute("SELECT key, id FROM stet.users").fetchall())
        workspaces = dict(owner.execute("SELECT key, id FROM stet.workspaces").fetchall())
        words = {}
        for key, q in questions.items():
            with user_session(pool, user_id=users[q.who], workspace_id=workspaces[q.workspace]) as conn:
                words[key] = by_words(conn, q.ask, 50)
    ids = np.array([r[0] for r in rows])
    text_of = {r[0]: f"{r[1]}\n{r[2]}" for r in rows}
    allowed = {
        key: np.array([r[3] in people[q.who] and r[4] == q.workspace for r in rows])
        for key, q in questions.items()
    }
    lists = {"words": words}
    for name in MODELS:
        embed = CachedEmbedder(name)
        embed.model = Candidate(name)
        passages = embed([MODELS[name][1] + text_of[i] for i in ids.tolist()])
        asked = {key: embed.model.question(q.ask) for key, q in questions.items()}
        sizes = {name: (passages, asked)}
        if name == "arctic-m":
            sizes["arctic-m, 256 numbers"] = shorter(passages), {k: shorter(v) for k, v in asked.items()}
        for label, (of_passages, of_questions) in sizes.items():
            lists[label] = {}
            for key in questions:
                close = np.where(allowed[key], of_passages @ of_questions[key], -2)
                lists[label][key] = ids[(-close).argsort(kind="stable")[:50]].tolist()
        print(name, flush=True)
    found = ways(lists, second_sort(questions, lists, text_of))
    write(result(questions, right, found), to)


def second_sort(questions: dict, lists: dict, text_of: dict[int, str]) -> dict[str, dict[int, float]]:
    """The score of the slower model for each passage that any of the lists has for a question."""
    known = json.loads(SCORES.read_text()) if SCORES.exists() else {}
    reranker = Reranker()
    for n, (key, q) in enumerate(questions.items()):
        have = known.setdefault(key, {})
        new = sorted({p for found in lists.values() for p in found[key]} - {int(p) for p in have})
        if new:
            scores = reranker.score(q.ask, [text_of[p] for p in new])
            have |= {str(p): round(float(s), 5) for p, s in zip(new, scores, strict=True)}
            SCORES.write_text(json.dumps(known))
            print(f"  {n + 1} of {len(questions)}, {len(new)} new scores", flush=True)
    return {key: {int(p): s for p, s in have.items()} for key, have in known.items()}


def ways(lists: dict, score: dict[str, dict[int, float]]) -> dict[str, dict[str, list[int]]]:
    """Each way to search, with the first fifty passages for each question."""

    def sort_again(found: dict[str, list[int]], pool: int = 50) -> dict[str, list[int]]:
        return {k: sorted(v[:pool], key=lambda p: -score[k][p]) for k, v in found.items()}

    def together(*several: dict[str, list[int]]) -> dict[str, list[int]]:
        return {k: merge([one[k] for one in several])[:50] for k in several[0]}

    words, out = lists["words"], dict(lists)
    out["words, sorted again"] = sort_again(words)
    for name in list(lists)[1:]:
        both = together(words, lists[name])
        out[f"{name}, sorted again"] = again = sort_again(lists[name])
        out[f"words + {name}"] = both
        out[f"words + {name}, sorted again"] = best = sort_again(both)
        out[f"words + {name}, first 20 sorted again"] = sort_again(both, 20)
        # The second sort gets one vote and not the last word
        out[f"{name} + its own second sort"] = together(lists[name], again)
        out[f"words + {name} + second sort of both"] = together(words, lists[name], best)
        out[f"{name} twice + words"] = together(lists[name], lists[name], words)
        out[f"{name} + second sort of both"] = together(lists[name], best)
    for one, other in (("bge-small", "arctic-m"), ("arctic-s", "arctic-m"), ("gte-small", "arctic-m")):
        out[f"{one} + {other}"] = together(lists[one], lists[other])
        out[f"words + {one} + {other}, sorted again"] = sort_again(together(words, lists[one], lists[other]))
    return out


def result(questions: dict, right: dict[str, set[int]], found: dict) -> dict:
    places = {way: {k: first_right(of[k], right[k]) for k in questions} for way, of in found.items()}
    of_set = {s: [k for k in questions if k.startswith(f"{s}/")] for s in SETS}
    count = lambda way, keys, n: sum((places[way][k] or 99) <= n for k in keys)  # noqa: E731
    now = [places[NOW][k] for k in questions]
    return {
        "questions": {s: len(keys) for s, keys in of_set.items()},
        "passages": "all, and for each question only those that its asker may read",
        "ways": {
            way: {
                "within": {str(n): count(way, questions, n) for n in PLACES},
                "within_8_by_set": {s: count(way, keys, 8) for s, keys in of_set.items()},
                "95%_interval_of_8": [round(x, 3) for x in spread(count(way, questions, 8), len(questions))],
                "against_today_in_8": changes(now, [of[k] for k in questions], within=8),
            }
            for way, of in places.items()
        },
        "places": places,
    }


if __name__ == "__main__":
    main(*sys.argv[1:])
