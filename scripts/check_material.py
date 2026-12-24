"""Checks questions and claims against the documents: every quoted word must be there, and every asker must be
allowed to read the evidence. It prints ids and never the material, so held-back files stay unread.

    uv run python scripts/check_material.py data/held-back/questions.yaml data/held-back/claims.yaml
"""

import sys
from pathlib import Path

import psycopg

from stet.evaluate.questions import Question, QuestionError, read_claims, read_pairs, read_questions, resolve
from stet.evaluate.run import readable
from stet.settings import settings


def fault(owner: psycopg.Connection, q: Question) -> str | None:
    if not owner.execute("SELECT 1 FROM stet.users WHERE key = %s", (q.who,)).fetchone():
        return "unknown person"
    if (q.expect == "not found") == bool(q.right):
        return "evidence and expected result do not fit"
    if q.right and not q.facts:
        return "no facts"
    try:
        for right in q.right:
            groups = owner.execute(
                "SELECT DISTINCT access_group_id FROM stet.passages WHERE id = ANY(%s)",
                (list(resolve(owner, q.workspace, right)),),
            )
            if not {g for (g,) in groups} <= readable(owner, q.who):
                return "evidence that the asker cannot read"
    except QuestionError:
        return "words not found"
    return None


def main(*files: str, workspace: str = "ferries") -> None:
    url = settings().owner_url
    if not url:
        raise SystemExit("Set STET_OWNER_URL first. See .env.example.")
    with psycopg.connect(url.get_secret_value()) as owner:
        for name in files:
            bad = {}
            if "claims" in name:
                items = read_claims(Path(name))
                for c in items:
                    try:
                        resolve(owner, "bids", c.proof)
                    except QuestionError:
                        try:
                            resolve(owner, "hr", c.proof)
                        except QuestionError:
                            bad[c.id] = "words not found"
            elif "disagreements" in name:
                items = read_pairs(Path(name))
                for p in items:
                    try:
                        for side in (p.a, p.b):
                            resolve(owner, workspace, side)
                    except QuestionError:
                        bad[p.id] = "words not found"
            else:
                items = read_questions(Path(name))
                bad = {q.id: why for q in items if (why := fault(owner, q))}
            print(f"{Path(name).name}: {len(items)} items, {len(bad)} to repair", bad)


if __name__ == "__main__":
    main(*sys.argv[1:])
