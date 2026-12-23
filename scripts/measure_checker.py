"""Measures the checker on pairs of a claim and the words given as its proof. No paid model is used.

uv run python scripts/measure_checker.py data/questions/claims-practice.yaml [--list] [--save FILE]
"""

import sys
from collections import Counter
from pathlib import Path

import psycopg

from stet.answer.check import check
from stet.answer.draft import Draft, Quote, Statement
from stet.evaluate.questions import QuestionError, read_claims, resolve
from stet.evaluate.results import destination, write
from stet.settings import settings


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


def main(name: str, *rest: str) -> None:
    to = destination(rest)
    claims = read_claims(Path(name))
    url = settings().owner_url
    if not url:
        raise SystemExit("Set STET_OWNER_URL first. See .env.example.")
    with psycopg.connect(url.get_secret_value()) as owner:
        sources = passages(owner, claims)
    good, total, reasons = Counter(), Counter(), Counter()
    for c in claims:
        words = Quote(passage=1, words=c.proof.words)
        result = check(
            Draft(covers="all", statements=[Statement(text=c.claim, quotes=[words])]), [sources[c.id]]
        )
        total[c.fault] += 1
        good[c.fault] += bool(result.kept) == c.supported
        if c.supported and result.removed:
            reasons[result.removed[0].reason] += 1
        if "--list" in rest and bool(result.kept) != c.supported:
            print(c.id, c.fault, [r.reason for r in result.removed], "|", c.claim, "|", c.proof.words)
    right, wrong = total["none"], total.total() - total["none"]
    write(
        {
            "claims": Path(name).stem,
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
