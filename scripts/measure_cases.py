"""How many invented pairs of documents get the right label. Each case is loaded alone into an empty database.

    uv run python scripts/measure_cases.py data/questions/disagreements-2-tuning.yaml [--show] [--save <file>]

It makes a database of its own on the server of STET_OWNER_URL and removes it at the end. Without --show it prints
totals only, so it can be used on a file that is put aside.
"""

import argparse
import os
from collections import Counter
from collections.abc import Sequence
from datetime import UTC, date, datetime
from pathlib import Path

import psycopg
import yaml
from psycopg import Connection, sql
from psycopg.conninfo import make_conninfo

from measure_findings import reported, share
from stet.answer.applies import NO_WARNING
from stet.db.migrate import migrate
from stet.evaluate.answers import stands_in
from stet.evaluate.results import destination, write
from stet.graph.build import build
from stet.graph.compare import MODEL
from stet.ingest.load import load, setup_workspaces
from stet.ingest.model import Document
from stet.models.local import Embedder
from stet.settings import settings

# The strength of each kind of source is the one of the example company
SOURCES = {"policies": 3, "records": 4, "wiki": 5, "messages": 4}
PLACE = {
    "workspaces": {
        "cases": {
            "name": "Cases",
            "groups": {"everyone": "Everyone", "staff": "Staff"},
            "sources": {k: {"name": k, "kind": "files", "authority": a} for k, a in SOURCES.items()},
        }
    },
    "people": {},
}


def documents(case: dict) -> list[Document]:
    """The two documents, or the two versions of one."""
    made = {}
    for d in (case["a"], case["b"]):
        version = {k: d.get(k) for k in ("published_on", "valid_from", "valid_to", "publisher_status")}
        version |= {"label": d["version"], "blocks": d["sections"]}
        own = {k: d[k] for k in ("key", "title", "source", "access_group")}
        made.setdefault(d["key"], {**own, "versions": []})["versions"].append(version)
    return [Document.model_validate(d) for d in made.values()]


def same(words: Sequence[str], texts: Sequence[str]) -> bool:
    """Whether the two sentences are the two statements of the case, in any order."""
    return any(stands_in(one, words[0]) and stands_in(other, words[1]) for one, other in (texts, texts[::-1]))


def told(labels: Sequence[str]) -> str:
    """Two sentences can hold two kinds of amount, with a label for each. A person is told about the warning."""
    return min(labels, key=lambda x: (x in ("same meaning", "unclear"), x), default="nothing")


def label(conn: Connection, case: dict, today: date) -> tuple[str, bool]:
    """How the two statements differ, or "nothing" when they were not compared, and whether a reader is shown it."""
    flat = lambda text: " ".join(text.split())  # noqa: E731
    words, found = [flat(case[side]["words"]) for side in ("a", "b")], []
    for f in reported(conn, today, today):
        texts = []
        for passage, start, end in (f.one, f.other):
            row = conn.execute("SELECT body FROM stet.passages WHERE id = %s", (passage,)).fetchone()
            texts.append(flat(row[0][start:end]) if row else "")
        if same(words, texts):
            found.append(f)
    return told([f.label for f in found]), any(f.shown for f in found)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("cases", type=Path)
    parser.add_argument("--show", action="store_true")
    parser.add_argument("--save")
    args = parser.parse_args()
    path = destination(("--save", args.save) if args.save else ())
    secret, today = settings().owner_url, datetime.now(UTC).date()
    embedder, statements = Embedder(), Embedder(MODEL)
    assert secret
    server, name = secret.get_secret_value(), f"stet_cases_{os.getpid()}"
    cases = yaml.safe_load(args.cases.read_text("utf-8"))
    got = {}
    with psycopg.connect(server, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        try:
            url = make_conninfo(server, dbname=name)
            migrate(url, None)
            with psycopg.connect(url, autocommit=True) as conn:
                setup_workspaces(conn, PLACE)
                for case in cases:
                    # A load replaces everything in the workspace
                    load(conn, "cases", documents(case), embedder.passages, embedder.name)
                    build(conn, "cases", statements.passages)
                    got[case["id"]] = label(conn, case, today)
        finally:
            admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))
    shown = {key: seen for key, (_, seen) in got.items()}
    got = {key: found for key, (found, _) in got.items()}
    warned = [c for c in cases if shown[c["id"]]]
    if args.show:
        for c in cases:
            print(
                f"{c['id']}: {c['label']}, reported as {got[c['id']]}, {'' if shown[c['id']] else 'not '}shown: {c['a']['words']} | {c['b']['words']}"
            )
    differ = [c for c in cases if c["label"] not in NO_WARNING]
    right = lambda some: sum(c["label"] == got[c["id"]] for c in some)  # noqa: E731
    total, same = (
        Counter(c["label"] for c in cases),
        Counter(c["label"] for c in cases if c["label"] == got[c["id"]]),
    )
    write(
        {
            "cases": args.cases.name,
            "right_label": share(right(cases), len(cases)),
            "pairs_that_differ_and_are_shown": share(sum(c in warned for c in differ), len(differ)),
            "warnings_with_the_right_label": share(right(warned), len(warned)),
            "right_label_by_label": {k: share(same[k], n) for k, n in total.items()},
            "reported": dict(Counter(got.values())),
        },
        path,
    )


if __name__ == "__main__":
    main()
