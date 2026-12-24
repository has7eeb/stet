"""Reads the question files and works out which passages are right, from the exact words given for each question."""

from datetime import date
from pathlib import Path
from typing import Literal, NamedTuple

import yaml
from psycopg import Connection
from pydantic import BaseModel, ConfigDict


class QuestionError(Exception):
    pass


class Right(NamedTuple):
    document: str
    version: str
    words: str


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    who: str
    workspace: str = "bids"
    kind: str
    ask: str
    right: list[Right]
    # The day that the person asks about, when it is not today
    on: date | None = None
    # Each inner list is one fact. The answer must hold at least one of its texts.
    facts: list[list[str]] = []
    # Texts that would be wrong if the answer gave them as the rule for that day
    outdated: list[str] = []
    expect: Literal["answered", "disputed", "not found"] = "answered"
    # Texts from a document that this person may not open
    hidden: list[str] = []


class Claim(BaseModel):
    """A sentence that an assistant could write, and the words that it gives as proof."""

    model_config = ConfigDict(extra="forbid")

    id: str
    proof: Right
    claim: str
    supported: bool
    fault: str


def parse_right(text: str) -> Right:
    document, version, words = (part.strip() for part in text.split("|", 2))
    if not words:
        raise QuestionError(f"{text}: there are no words to look for")
    return Right(document, version, words)


def _once[T: Question | Pair | Claim](path: Path, items: list[T]) -> list[T]:
    if len({i.id for i in items}) != len(items):
        raise QuestionError(f"{path.name} uses the same id twice")
    return items


def read_questions(path: Path) -> list[Question]:
    # YAML reads the bare word `on` as "true"
    items = [
        {"on" if k is True else k: v for k, v in q.items()} for q in yaml.safe_load(path.read_text("utf-8"))
    ]
    for q in items:
        if q["kind"] == "no evidence":
            # The oldest files do not say what they expect of such a question
            q.setdefault("expect", "not found")
    questions = [
        Question(workspace=q.pop("in", "bids"), right=[parse_right(r) for r in q.pop("right")], **q)
        for q in items
    ]
    return _once(path, questions)


class Pair(BaseModel):
    """Two statements about the same thing, and how they relate."""

    model_config = ConfigDict(extra="forbid")

    id: str
    label: Literal[
        "same meaning", "replaced", "different scope", "not in force yet", "real conflict", "unclear"
    ]
    measure: Literal["money", "percentage", "duration", "date", "number", "text"]
    about: str
    a: Right
    b: Right
    why: str


def read_pairs(path: Path) -> list[Pair]:
    items = yaml.safe_load(path.read_text("utf-8"))
    return _once(path, [Pair(a=parse_right(p.pop("a")), b=parse_right(p.pop("b")), **p) for p in items])


def read_claims(path: Path) -> list[Claim]:
    items = yaml.safe_load(path.read_text("utf-8"))
    return _once(path, [Claim(proof=parse_right(c.pop("from")), **c) for c in items])


def resolve(owner: Connection, workspace: str, right: Right) -> set[int]:
    """Needs the owner's connection, because it must see every passage to check the answer key."""
    rows = owner.execute(
        r"""SELECT p.id FROM stet.passages p
            JOIN stet.document_versions v ON v.id = p.version_id
            JOIN stet.documents d ON d.id = v.document_id
            JOIN stet.workspaces w ON w.id = d.workspace_id
            WHERE w.key = %(workspace)s AND (%(version)s = '' OR v.label = %(version)s)
              AND CASE WHEN %(prefix)s THEN starts_with(d.key, %(document)s) ELSE d.key = %(document)s END
              AND strpos(regexp_replace(p.body, '\s+', ' ', 'g'), %(words)s) > 0""",
        {
            "workspace": workspace,
            "version": right.version,
            "prefix": right.document.endswith("*"),
            "document": right.document.removesuffix("*"),
            "words": " ".join(right.words.split()),
        },
    ).fetchall()
    if not rows:
        raise QuestionError(f"No passage in {right.document} {right.version} contains: {right.words}")
    return {row[0] for row in rows}
