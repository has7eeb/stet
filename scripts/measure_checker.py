"""Measures the checker on pairs of a claim and the words given as its proof. No paid model is used.

uv run python scripts/measure_checker.py data/questions/claims-practice.yaml [--list] [--save FILE]
uv run python scripts/measure_checker.py data/questions/claims-own.yaml tuning|aside [--list] [--save FILE]

The files claims-own.yaml and claims-own-2.yaml hold their own sources and need no database. Its sources are split in two by a fingerprint of their
text, so nobody can choose which ones are easy: "tuning" was used to improve the rules and "aside" was not.
"""

import hashlib
import sys
from collections import Counter
from pathlib import Path
from typing import NamedTuple

import psycopg
import yaml

from stet.answer.check import check
from stet.answer.draft import Draft, Quote, Statement
from stet.evaluate.questions import QuestionError, read_claims, resolve
from stet.evaluate.results import destination, write
from stet.settings import settings


class Case(NamedTuple):
    id: str
    fault: str
    claim: str
    words: str
    source: tuple[str, str]


def own(path: Path, part: str) -> list[Case]:
    return [
        Case(f"{source['title'].split(' >')[0]} {n}", fault, claim, words, (source["title"], source["text"]))
        for source in yaml.safe_load(path.read_text("utf-8"))
        if part == ("aside" if hashlib.sha256(source["text"].encode()).digest()[0] % 2 else "tuning")
        for n, (fault, words, claim) in enumerate(source["claims"], 1)
    ]


def passages(owner: psycopg.Connection, claims) -> dict[str, tuple[str, str]]:
    """The title and the text of the passage that holds the proof of each claim."""
    found = {}
    for c in claims:
        for workspace in ("bids", "hr"):
            try:
                ids = resolve(owner, workspace, c.proof)
            except QuestionError:
                continue
            title, label, heading, body = owner.execute(
                "SELECT d.title, v.label, p.heading, p.body FROM stet.passages p JOIN stet.document_versions v"
                " ON v.id = p.version_id JOIN stet.documents d ON d.id = v.document_id WHERE p.id = %s",
                (min(ids),),
            ).fetchone()  # pyright: ignore[reportGeneralTypeIssues]
            found[c.id] = (f"{title} {label} {heading}", body)
            break
    return found


def practice(path: Path) -> list[Case]:
    claims = read_claims(path)
    url = settings().owner_url
    if not url:
        raise SystemExit("Set STET_OWNER_URL first. See .env.example.")
    with psycopg.connect(url.get_secret_value()) as owner:
        sources = passages(owner, claims)
    return [Case(c.id, c.fault, c.claim, c.proof.words, sources[c.id]) for c in claims]


def main(name: str, *rest: str) -> None:
    part = rest[0] if rest[:1] in (("tuning",), ("aside",)) else None
    to = destination(rest[1:] if part else rest)
    good, total, reasons = Counter(), Counter(), Counter()
    for c in own(Path(name), part) if part else practice(Path(name)):
        statement = Statement(text=c.claim, quotes=[Quote(passage=1, words=c.words)])
        result = check(Draft(covers="all", statements=[statement]), [c.source])
        supported = c.fault == "none"
        total[c.fault] += 1
        good[c.fault] += bool(result.kept) == supported
        if supported and result.removed:
            reasons[result.removed[0].reason] += 1
        if "--list" in rest and bool(result.kept) != supported:
            print(c.id, c.fault, [r.reason for r in result.removed], "|", c.claim, "|", c.words)
    right, wrong = total["none"], total.total() - total["none"]
    write(
        {
            "claims": f"{Path(name).stem} {part or ''}".strip(),
            "right sentences kept": f"{good['none']} of {right}",
            "wrong sentences removed": f"{good.total() - good['none']} of {wrong}",
            "removed by kind of mistake": {
                k: f"{good[k]} of {n}" for k, n in sorted(total.items()) if k != "none"
            },
            "why right sentences were removed": dict(reasons.most_common()),
        },
        to,
    )


if __name__ == "__main__":
    main(*sys.argv[1:])
