"""How many of the listed pairs of statements are found, and how many of the reported ones are right.

    uv run python scripts/measure_findings.py [--pairs data/questions/pairs.yaml] [--show] [--save <file>]
    uv run python scripts/measure_findings.py --sample 20 7    warnings to judge by hand: how many of each label, seed

Without --pairs it uses the planted facts of the example company (data/halvenstow/answer-key.yaml). It reads the graph
in the database, so run `python -m stet.graph.build bids hr` first. It prints totals only. Only --show and --sample
print a text or an id, and an error never does without them, so it can be used on a list that must stay sealed.

A listed pair is found when the graph holds the same two sentences, whatever the label. A reader is shown only the
pairs that change what to do (`needed` in src/stet/answer/applies.py). The pairs that matter are the ones with the label
"real conflict", "replaced" or "not in force yet". A reported pair is right when the list has the same two
sentences with the same label. A list cannot hold every pair of the documents, so only
reported pairs between two listed sentences are counted there.
"""

import argparse
import random
from collections import Counter, defaultdict
from datetime import UTC, date, datetime
from itertools import combinations
from pathlib import Path
from typing import NamedTuple

import psycopg
import yaml
from psycopg import Connection

from stet.answer.applies import NO_WARNING, needed, standing
from stet.answer.check import locate
from stet.answer.sentences import whole_sentence
from stet.evaluate.questions import Pair, QuestionError, Right, parse_right, read_pairs, resolve
from stet.evaluate.results import ROOT, destination, write
from stet.graph.compare import MEASURES, editions, on_the_day
from stet.graph.facts import facts
from stet.search.find import details
from stet.settings import settings

LABELS = {"conflict": "real conflict", "old copy": "replaced", "replaced": "replaced", "changed": "replaced", "scope": "different scope",
          "coming": "not in force yet", "agree": "same meaning", "not proof": "not in force yet"}  # fmt: skip
MATTERS = ("real conflict", "replaced", "not in force yet")
FINDINGS = """
SELECT f.label, f.reason, f.kind, f.from_day, f.one_passage, f.one_starts, f.one_ends, f.other_passage, f.other_starts, f.other_ends,
       w.key
FROM stet.findings f JOIN stet.workspaces w ON w.id = f.workspace_id ORDER BY f.id
"""
Place = tuple[int, int, int]


class Reported(NamedTuple):
    label: str
    reason: str
    kind: str
    one: Place
    other: Place
    workspace: str
    # Whether a reader gets it as a warning
    shown: bool


def planted() -> tuple[list[Pair], int]:
    """Each two quotes of a planted fact that hold the same kind of amount, and how many hold no such amount. The rules
    decide what an amount is, so the second number is given too: some of those pairs do disagree."""
    pairs, others = [], 0
    for fact in yaml.safe_load((ROOT / "data/halvenstow/answer-key.yaml").read_text("utf-8")):
        quotes = [parse_right(q) for q in fact["quotes"]]
        for n, (a, b) in enumerate(combinations(quotes, 2)):
            shared = {f.kind for f in facts(a.words)} & {f.kind for f in facts(b.words)} & set(MEASURES)
            others += not shared
            for measure in sorted(shared)[:1]:
                pairs.append(
                    Pair(
                        id=f"{fact['id']}-{n}",
                        label=LABELS[fact["kind"]],
                        measure=measure,
                        about="",
                        a=a,
                        b=b,
                        why="",
                    )
                )
    return pairs, others


def reported(owner: Connection, on: date, today: date) -> list[Reported]:
    rows = owner.execute(FINDINGS).fetchall()
    hits = {h.passage_id: h for h in details(owner, sorted({r[4] for r in rows} | {r[7] for r in rows}))}
    out = []
    for label, reason, kind, since, *places, workspace in rows:
        a, b = hits[places[0]], hits[places[3]]
        shown, because = on_the_day(
            label,
            reason,
            standing(a, on, today),
            standing(b, on, today),
            one_line=editions(a.title, b.title),
            started=not since or since <= on,
        )
        texts = a.body[places[1] : places[2]], b.body[places[4] : places[5]]
        warned = needed(shown, kind, a, b, texts, on, today)
        out.append(Reported(shown, because, kind, tuple(places[:3]), tuple(places[3:]), workspace, warned))
    return out


def sentence_places(owner: Connection, right: Right) -> set[Place]:
    """Every sentence of the documents that holds these words."""
    for (workspace,) in owner.execute("SELECT key FROM stet.workspaces ORDER BY id").fetchall():
        try:
            passages = resolve(owner, workspace, right)
        except QuestionError:
            continue
        places = set()
        for passage in passages:
            [body] = owner.execute("SELECT body FROM stet.passages WHERE id = %s", (passage,)).fetchone() or [
                ""
            ]
            if found := locate(body, right.words):
                places.add((passage, *whole_sentence(body, *found)))
        if places:
            return places
    raise QuestionError("A listed sentence is not in the documents")


def share(right: int, of: int) -> str:
    return f"{right} of {of}" + (f" ({100 * right / of:.0f}%)" if of else "")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pairs", type=Path)
    parser.add_argument("--show", action="store_true")
    parser.add_argument("--sample", nargs=2, type=int)
    parser.add_argument("--save")
    args = parser.parse_args()
    path = destination(("--save", args.save) if args.save else ())
    secret, today = settings().owner_url, datetime.now(UTC).date()
    assert secret
    try:
        with psycopg.connect(secret.get_secret_value()) as owner:
            found = reported(owner, today, today)
            if args.sample:
                return sample(owner, found, *args.sample)
            listed, others = (read_pairs(args.pairs), None) if args.pairs else planted()
            result = measure(owner, listed, found, show=args.show)
            if others is not None:
                result["pairs_of_quotes_without_an_amount_that_the_rules_read"] = others
    except Exception as error:
        if args.show or args.sample:
            raise
        raise SystemExit(f"It stopped with {type(error).__name__}. Use --show to see why.") from None
    write(result, path)


def measure(owner: Connection, listed: list[Pair], found: list[Reported], *, show: bool) -> dict:
    # A pair of the list about words and not about an amount is outside of what the rules compare
    amounts = [p for p in listed if p.measure != "text"]
    places = {p.id: (sentence_places(owner, p.a), sentence_places(owner, p.b)) for p in amounts}
    by_places: dict[tuple[frozenset[Place], str], list[Reported]] = defaultdict(list)
    for f in found:
        by_places[frozenset((f.one, f.other)), f.kind].append(f)
    # A reader gets one warning about two sentences, whatever kind of amount it came from
    warned = {(frozenset((f.one, f.other)), f.label) for f in found if f.shown}
    hit, labelled, total = Counter(), Counter(), Counter(p.label for p in amounts)
    shown, told = 0, Counter()
    expected: dict[tuple[frozenset[Place], str], str] = {}
    for p in amounts:
        both = [(frozenset((a, b)), p.measure) for a in places[p.id][0] for b in places[p.id][1]]
        expected |= dict.fromkeys(both, p.label)
        same = [f for pair in both for f in by_places.get(pair, [])]
        labels = {f.label for f in same}
        hit[p.label] += bool(labels)
        # Only a warning reaches the reader, so a pair that says the same is not in this figure
        seen = {label for pair, _ in both for label in total if (pair, label) in warned}
        shown += p.label not in NO_WARNING and bool(labels and seen)
        labelled[p.label] += p.label in labels
        told[p.label] += p.label in labels and p.label in seen
        if show and p.label not in labels:
            print(f"{p.id}: {p.label}, reported as {sorted(labels) or 'nothing'}: {p.a.words} | {p.b.words}")
        elif show and p.label in MATTERS and not seen:
            print(f"{p.id}: {p.label}, found and not shown: {p.a.words} | {p.b.words}")
    known = {place for pair, _ in expected for place in pair}
    between = [f for f in found if f.one in known and f.other in known]
    warnings = [f for f in between if f.shown]
    right = lambda pairs: sum(expected.get((frozenset((f.one, f.other)), f.kind)) == f.label for f in pairs)  # noqa: E731
    return {
        "listed": len(amounts),
        "listed_about_words_only": len(listed) - len(amounts),
        "found": share(hit.total(), len(amounts)),
        "found_and_shown": share(shown, sum(p.label not in NO_WARNING for p in amounts)),
        "pairs_that_matter_shown_with_the_right_label": share(
            sum(told[k] for k in MATTERS), sum(total[k] for k in MATTERS)
        ),
        "found_with_the_right_label": share(labelled.total(), len(amounts)),
        "found_by_label": {k: share(hit[k], n) for k, n in sorted(total.items())},
        "right_label_by_label": {k: share(labelled[k], n) for k, n in sorted(total.items())},
        "warnings_between_listed_sentences_and_right": share(right(warnings), len(warnings)),
        **{
            name: {
                w: dict(Counter(f.label for f in some if f.workspace == w).most_common())
                for w in sorted({f.workspace for f in found})
            }
            for name, some in (
                ("reported_in_all_documents", found),
                ("shown_in_all_documents", [f for f in found if f.shown]),
            )
        },
    }


def sample(owner: Connection, found: list[Reported], size: int, seed: int) -> None:
    chosen = random.Random(seed)  # noqa: S311
    warnings = defaultdict(list)
    for f in found:
        if f.shown:
            warnings[f.label].append(f)
    for f in [
        f for _, group in sorted(warnings.items()) for f in chosen.sample(group, min(size, len(group)))
    ]:
        print(f"{f.label}, {f.kind} ({f.workspace}): {f.reason}")
        for passage, start, end in (f.one, f.other):
            [title, label, text] = owner.execute(
                "SELECT d.title, v.label, substr(p.body, %s, %s) FROM stet.passages p JOIN stet.document_versions v"
                " ON v.id = p.version_id JOIN stet.documents d ON d.id = v.document_id WHERE p.id = %s",
                (start + 1, end - start, passage),
            ).fetchone() or ("", "", "")
            print(f"   [{title[:60]} {label[:12]}] {' '.join(text.split())[:260]}")


if __name__ == "__main__":
    main()
