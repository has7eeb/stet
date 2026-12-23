"""Reads the question files and works out which passages are right, from the exact words given for each question."""

from pathlib import Path
from typing import NamedTuple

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


def parse_right(text: str) -> Right:
    document, version, words = (part.strip() for part in text.split("|", 2))
    if not words:
        raise QuestionError(f"{text}: there are no words to look for")
    return Right(document, version, words)


def read_questions(path: Path) -> list[Question]:
    items = yaml.safe_load(path.read_text("utf-8"))
    questions = [
        Question(workspace=q.pop("in", "bids"), right=[parse_right(r) for r in q.pop("right")], **q)
        for q in items
    ]
    if len({q.id for q in questions}) != len(questions):
        raise QuestionError(f"{path.name} uses the same id twice")
    return questions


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
