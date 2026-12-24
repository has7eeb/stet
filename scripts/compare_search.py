"""Compares ways to search: which models, which lists, with and without the slower second sort.

    uv run python scripts/download_models.py --compare
    uv run python -u scripts/compare_search.py [--save docs/results/phase-3-search-comparison-2.json]

Every way is tried on all passages and on all five open sets of questions, and each asker finds only what they may
read. It needs a loaded database. Vectors and the scores of the second sort are kept in cache/, so only the first run
is slow. A question counts for a place when one of its right passages stands at that place or before it.

The open questions hardly ever name a document by its code, and people do. So a second list has one made-up question
for each code that stands in one title only: "What does ABC 012 ask us to do?" It is counted apart. The same questions
with the code in another form, "ABC 12", are counted apart too.
"""

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import psycopg
from psycopg import Connection
from psycopg_pool import ConnectionPool

from stet.db.session import user_session
from stet.evaluate.questions import Question, read_questions
from stet.evaluate.results import ROOT, destination, write, write_whole
from stet.evaluate.run import answer_key, readable
from stet.evaluate.scores import changes, first_right, spread
from stet.graph.links import codes
from stet.ingest.__main__ import CachedEmbedder
from stet.models.local import EMBEDDING_MODEL, Embedder, Floats, Reranker
from stet.search.find import CLOSENESS, EXACT, by_words
from stet.search.merge import merge
from stet.settings import settings

SETS = ("practice", "final", "everyday", "practice-2", "everyday-2-tuning")
# Put aside while the search was changed, and used once: for the way that was in use before and the one that replaced it
ASIDE = ("everyday-2-aside",)
PLACES = (1, 3, 8, 10, 50)
POOLS = (20, 30, 40, 50)
ASKED = "Represent this sentence for searching relevant passages: "
# What each model was trained to see before a question and before a passage, and whether it averages its tokens
MODELS = {
    "bge-small": (ASKED, "", False),
    "arctic-s": (ASKED, "", False),
    "arctic-m": (ASKED, "", False),
    "gte-small": ("", "", True),
    "e5-small": ("query: ", "passage: ", True),
}
NOW = "words + bge-small, best 50 sorted again"
CHOSEN = "words + bge-small, best 40 sorted again"
# The score of the second sort plus the closeness in meaning, times a weight
WEIGHTS = (2, 5, 8, 10, 12, 15, 20)
NEW = f"words + arctic-m, best 40 sorted again + {CLOSENESS} x closeness"
ALONE = f"arctic-m, best 40 sorted again + {CLOSENESS} x closeness"
# The search of Phase 3.1. docs/decisions/0015 has the rule that chose it.
TODAY = f"{ALONE}, words for a number or a quotation"
# Each part of the search, or change to it, with it and without it. The rule: at least three more fixed than broken,
# or clearly cheaper and none broken (docs/plans/phase-3.md).
PARTS = {
    "Phase 3.1: words for a number or a quotation only": (TODAY, NEW),
    "Phase 3.1: words for a number or a quotation only, no second sort": (
        "arctic-m, words for a number or a quotation",
        NEW,
    ),
    "Phase 3.1: never the words": (ALONE, NEW),
    "Phase 3.1: never the words, no second sort": ("arctic-m", NEW),
    "second sort": (CHOSEN, "words + bge-small"),
    "search by meaning": (CHOSEN, "words, best 40 sorted again"),
    "search by words": (CHOSEN, "bge-small, best 40 sorted again"),
    "40 passages for the second sort, not 50": (CHOSEN, NOW),
    "30 passages, not 40": ("words + bge-small, best 30 sorted again", CHOSEN),
    "arctic-m, not bge-small": ("words + arctic-m, best 40 sorted again", CHOSEN),
    "arctic-m cut to 256 numbers, not bge-small": (
        "words + arctic-m, 256 numbers, best 40 sorted again",
        CHOSEN,
    ),
    "gte-small, not bge-small": ("words + gte-small, best 40 sorted again", CHOSEN),
    "e5-small, not bge-small": ("words + e5-small, best 40 sorted again", CHOSEN),
    "arctic-s, not bge-small": ("words + arctic-s, best 40 sorted again", CHOSEN),
    "arctic-m alone, not words + bge-small": ("arctic-m, best 40 sorted again", CHOSEN),
    "arctic-m alone, not Phase 2": ("arctic-m, best 40 sorted again", NOW),
    "search by words beside arctic-m": (
        "words + arctic-m, best 40 sorted again",
        "arctic-m, best 40 sorted again",
    ),
    "arctic-m and closeness, not bge-small": (NEW, CHOSEN),
    "closeness, with arctic-m": (NEW, "words + arctic-m, best 40 sorted again"),
    "closeness, with bge-small": (f"{CHOSEN} + {CLOSENESS} x closeness", CHOSEN),
    "search by words, with arctic-m and closeness": (
        NEW,
        f"arctic-m, best 40 sorted again + {CLOSENESS} x closeness",
    ),
}
# The lists that the questions about a code are asked of. More would take hours.
FOR_CODES = ("words", "bge-small", "arctic-m")
SCORES = Path("cache/second-sort.json")


class Candidate(Embedder):
    def __init__(self, name: str) -> None:
        super().__init__(name)
        self._asked, _, self._average = MODELS[name]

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


def candidate(name: str) -> CachedEmbedder:
    # The vectors of the search come from the same place as in a load. Those of the others stay apart.
    folder = "cache/passages" if name == EMBEDDING_MODEL else "cache/embeddings"
    embed = CachedEmbedder(name, Path(folder))
    embed.model = Candidate(name)
    return embed


def shorter(vectors: Floats, size: int = 256) -> Floats:
    """This model was trained so that the first numbers of a vector work on their own."""
    cut = vectors[..., :size]
    return cut / np.linalg.norm(cut, axis=-1, keepdims=True)


def material(
    owner: Connection, sets: tuple[str, ...] = SETS
) -> tuple[dict[str, Question], dict[str, set[int]], list, dict[str, np.ndarray]]:
    """The questions, the right passages of each, all passages, and which of those the asker of each may read."""
    questions, right = {}, {}
    for s in sets:
        asked = [q for q in read_questions(ROOT / f"data/questions/{s}.yaml") if q.right]
        questions |= {f"{s}/{q.id}": q for q in asked}
        right |= {f"{s}/{q}": set().union(*key) for q, key in answer_key(owner, asked).items()}
    about_codes, of_code = named_by_code(owner)
    questions, right = questions | about_codes, right | of_code
    rows = owner.execute(
        "SELECT p.id, p.context, p.body, p.access_group_id, w.key FROM stet.passages p"
        " JOIN stet.workspaces w ON w.id = p.workspace_id ORDER BY p.id"
    ).fetchall()
    people = {q.who: readable(owner, q.who) for q in questions.values()}
    allowed = {
        key: np.array([r[3] in people[q.who] and r[4] == q.workspace for r in rows])
        for key, q in questions.items()
    }
    return questions, right, rows, allowed


def main(*args: str) -> None:
    aside = args[:1] == ("--aside",)
    sets = ASIDE if aside else SETS
    to, urls = destination(args[1:] if aside else args), settings()
    assert urls.owner_url and urls.app_url
    with (
        psycopg.connect(urls.owner_url.get_secret_value()) as owner,
        ConnectionPool[Connection](urls.app_url.get_secret_value(), min_size=1, max_size=1) as pool,
    ):
        questions, right, rows, allowed = material(owner, sets)
        users = dict(owner.execute("SELECT key, id FROM stet.users").fetchall())
        workspaces = dict(owner.execute("SELECT key, id FROM stet.workspaces").fetchall())
        words = {}
        for key, q in questions.items():
            with user_session(pool, user_id=users[q.who], workspace_id=workspaces[q.workspace]) as conn:
                words[key] = by_words(conn, q.ask, 50)
    ids = np.array([r[0] for r in rows])
    text_of = {r[0]: f"{r[1]}\n{r[2]}" for r in rows}
    lists, near = {"words": words}, {}
    for name in MODELS:
        embed = candidate(name)
        passages = embed([MODELS[name][1] + text_of[i] for i in ids.tolist()])
        asked = {key: embed.model.question(q.ask) for key, q in questions.items()}
        sizes = {name: (passages, asked)}
        if name == "arctic-m":
            sizes["arctic-m, 256 numbers"] = shorter(passages), {k: shorter(v) for k, v in asked.items()}
        for label, (of_passages, of_questions) in sizes.items():
            lists[label], near[label] = {}, {}
            for key in questions:
                close = of_passages @ of_questions[key]
                lists[label][key] = nearest(ids, close, allowed[key], 50)
                near[label][key] = dict(zip(ids.tolist(), close.tolist(), strict=True))
        print(name, flush=True)
    found = ways(lists, second_sort(questions, lists, text_of), near)
    # The words are only asked when the question holds a number or a quotation
    for alone, both in ((ALONE, NEW), ("arctic-m", "words + arctic-m")):
        found[f"{alone}, words for a number or a quotation"] = {
            k: found[both if EXACT.search(q.ask) else alone][k] for k, q in questions.items()
        }
    if aside:
        found = {way: found[way] for way in (CHOSEN, NEW)}
        parts = {"arctic-m and closeness, not bge-small": (NEW, CHOSEN)}
        return write(result(questions, right, found, parts, CHOSEN, sets), to)
    write(result(questions, right, found), to)


def named_by_code(owner: Connection) -> tuple[dict[str, Question], dict[str, set[int]]]:
    rows = owner.execute(
        "SELECT d.title, array_agg(p.id) FROM stet.documents d JOIN stet.document_versions v ON v.document_id = d.id"
        " JOIN stet.passages p ON p.version_id = v.id JOIN stet.workspaces w ON w.id = d.workspace_id"
        " JOIN stet.access_groups g ON g.id = p.access_group_id WHERE w.key = 'bids' AND g.key = 'everyone'"
        " AND g.id = ANY(%s) GROUP BY d.id, d.title",
        (list(readable(owner, "priya")),),
    ).fetchall()
    owners: dict[str, list[tuple[str, list[int]]]] = {}
    for title, passages in rows:
        for code, form in {code: title[start:end] for code, start, end in codes(title) if start < 40}.items():
            owners.setdefault(code, []).append((form, passages))
    asked, right = {}, {}
    for code, of in sorted(owners.items()):
        if len(of) > 1:
            continue
        [(written, passages)] = of
        # `codes` drops the zeros in front: "ABC 12" for "ABC 012"
        for key, form in {f"code/{written}": written, f"other form/{code}": code}.items():
            if key.startswith("code/") or form != written:
                ask = f"What does {form} ask us to do?"
                asked[key] = Question(id=form, who="priya", kind="code", ask=ask, right=[])
                right[key] = set(passages)
    return asked, right


def second_sort(
    questions: dict, lists: dict, text_of: dict[int, str], for_codes: tuple[str, ...] = FOR_CODES
) -> dict[str, dict[int, float]]:
    """The score of the slower model for each passage that any of the lists has for a question."""
    known = json.loads(SCORES.read_text()) if SCORES.exists() else {}
    reranker, out = Reranker(), {}
    for n, (key, q) in enumerate(questions.items(), 1):
        asked_of = for_codes if q.kind == "code" else lists
        # Kept under the texts and not under their numbers, which another load gives to other texts
        marks = {
            p: hashlib.sha256(json.dumps([reranker.name, q.ask, text_of[p]]).encode()).hexdigest()
            for p in sorted({p for name in asked_of for p in lists[name][key]})
        }
        if new := [p for p, mark in marks.items() if mark not in known]:
            scores = reranker.score(q.ask, [text_of[p] for p in new])
            known |= {marks[p]: float(s) for p, s in zip(new, scores, strict=True)}
            print(f"  {n} of {len(questions)}, {len(new)} new scores", flush=True)
        if n % 25 == 0 or n == len(questions):
            write_whole(SCORES, json.dumps(known))
        out[key] = {p: known[mark] for p, mark in marks.items()}
    return out


def nearest(ids: np.ndarray, close: Floats, may: np.ndarray, count: int) -> list[int]:
    """Only passages that the asker may read, as the database gives them."""
    return ids[may][(-close[may]).argsort(kind="stable")[:count]].tolist()


def ways(lists: dict, score: dict[str, dict[int, float]], near: dict) -> dict[str, dict[str, list[int]]]:
    """Each way to search, with the first fifty passages for each question that it was asked."""

    def sort_again(
        found: dict[str, list[int]], pool: int = 50, by: str = "", weight: int = 0
    ) -> dict[str, list[int]]:
        def points(k: str, p: int) -> float:
            return score[k][p] + (weight * near[by][k][p] if weight else 0)

        known = {k: v for k, v in found.items() if set(v[:pool]) <= score[k].keys()}
        return {k: sorted(v[:pool], key=lambda p: -points(k, p)) for k, v in known.items()}

    def together(*several: dict[str, list[int]], pool: int = 50) -> dict[str, list[int]]:
        # The real search asks for lists as long as the pool. Longer ones, cut after the merge, give another order.
        return {k: merge([one[k][:pool] for one in several])[:pool] for k in several[-1]}

    words, out = lists["words"], dict(lists)
    for pool in POOLS:
        out[f"words, best {pool} sorted again"] = sort_again(words, pool)
    for name in list(lists)[1:]:
        one, both = lists[name], together(words, lists[name])
        out[f"words + {name}"] = both
        for pool in POOLS:
            out[f"{name}, best {pool} sorted again"] = sort_again(one, pool)
            out[f"words + {name}, best {pool} sorted again"] = sort_again(together(words, one, pool=pool))
        for weight in WEIGHTS if name in ("bge-small", "arctic-m") else ():
            for label, pool in ((name, one), (f"words + {name}", together(words, one, pool=40))):
                out[f"{label}, best 40 sorted again + {weight} x closeness"] = sort_again(
                    pool, 40, name, weight
                )
        # Five places are kept for the words, and the rest are the best by meaning
        kept = {k: list(dict.fromkeys(one[k][:40] + words[k][:5])) for k in one}
        out[f"{name} with 5 places for the words, sorted again"] = sort_again(kept)
        # The second sort gets one vote and not the last word
        out[f"{name} + its own second sort"] = together(one, sort_again(one))
        out[f"words + {name} + second sort of both"] = together(words, one, sort_again(both))
        out[f"{name} twice + words"] = together(one, one, words)
        out[f"{name} + second sort of both"] = together(one, sort_again(both))
    for one, other in (("bge-small", "arctic-m"), ("arctic-s", "arctic-m"), ("gte-small", "arctic-m")):
        out[f"{one} + {other}"] = together(lists[one], lists[other])
        out[f"words + {one} + {other}, best 50 sorted again"] = sort_again(
            together(words, lists[one], lists[other])
        )
    return out


def result(
    questions: dict,
    right: dict[str, set[int]],
    found: dict,
    parts: dict = PARTS,
    today: str = NOW,
    sets: tuple[str, ...] = SETS,
) -> dict:
    written = [k for k in questions if k.startswith("code/")]
    other_form = [k for k in questions if k.startswith("other form/")]
    questions = {k: q for k, q in questions.items() if q.kind != "code"}
    places = {way: {k: first_right(v, right[k]) for k, v in of.items()} for way, of in found.items()}
    of_set = {s: [k for k in questions if k.startswith(f"{s}/")] for s in sets}
    count = lambda way, keys, n: sum((places[way][k] or 99) <= n for k in keys)  # noqa: E731
    now = [places[today][k] for k in questions]
    return {
        "questions": {s: len(keys) for s, keys in of_set.items()},
        "questions_that_name_a_code": {"as_in_the_title": len(written), "in_another_form": len(other_form)},
        "passages": "all, and for each question only those that its asker may read",
        "ways": {
            way: {
                "within": {str(n): count(way, questions, n) for n in PLACES},
                "within_8_by_set": {s: count(way, keys, 8) for s, keys in of_set.items()},
                "within_10_by_set": {s: count(way, keys, 10) for s, keys in of_set.items()},
                "95%_interval_of_8": [round(x, 3) for x in spread(count(way, questions, 8), len(questions))],
                "against_today_in_8": changes(now, [of[k] for k in questions], within=8),
                "against_today_in_10": changes(now, [of[k] for k in questions], within=10),
                # None when this way was not asked
                "code_as_in_the_title_within_8": count(way, written, 8) if of.keys() >= {*written} else None,
                "code_in_another_form_within_8": count(way, other_form, 8)
                if of.keys() >= {*other_form}
                else None,
            }
            for way, of in places.items()
        },
        "parts": {
            part: {
                f"in_{n}": changes(
                    [places[old][k] for k in questions], [places[new][k] for k in questions], n
                )
                for n in (8, 10)
            }
            for part, (new, old) in parts.items()
        },
        # Question by question for the parts only, because the whole list has twenty thousand lines
        "places": {way: places[way] for way in sorted({way for pair in parts.values() for way in pair})},
    }


if __name__ == "__main__":
    main(*sys.argv[1:])
