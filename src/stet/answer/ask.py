"""Answers one question for one person: search, write, check, and show only what passed the check.

When the model is switched off, over its limit or not reachable, the person still gets the closest passages.
"""

import hashlib
import json
from collections import Counter
from collections.abc import Callable
from datetime import UTC, date, datetime
from importlib.resources import files
from typing import Literal

from psycopg import Connection
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool
from pydantic import BaseModel

from stet.answer.check import check
from stet.answer.draft import Draft
from stet.answer.gateway import Reply, Writer, finish
from stet.answer.sentences import lead_in, sentences
from stet.dates import Status, status
from stet.db.session import user_session
from stet.search.find import Hit, PassageScorer, Search

INSTRUCTIONS = files("stet.answer").joinpath("instructions.txt").read_text("utf-8")


class Quote(BaseModel):
    source: int
    start: int
    end: int
    # The line above a list, such as "You must not:", when the quote is an item of that list
    lead: str = ""


class Line(BaseModel):
    text: str
    quotes: list[Quote]
    # The weakest standing among the versions it is quoted from
    standing: Status


class Source(BaseModel):
    document: str
    title: str
    version: str
    heading: str
    page: int | None
    place: int
    text: str
    source_name: str
    authority: int
    owner: str | None
    url: str | None
    licence: str | None
    synthetic: bool
    published_on: date | None
    file_changed_on: date | None
    valid_from: date | None
    valid_to: date | None
    status: Status
    publisher_note: str | None


class Answer(BaseModel):
    # "passages only" means that no answer was written. `why` says what stopped it.
    state: Literal["answered", "answered in part", "not in the documents", "passages only"]
    why: Literal["switched off", "limit", "unavailable", "unusable", "nothing passed the check"] | None = None
    lines: list[Line] = []
    # The sentence in each of the first passages that is closest to the question. Only used when there are no lines.
    closest: list[Quote] = []
    sources: list[Source]
    removed: dict[str, int] = {}
    checked_on: date
    milliseconds: int


class TooManyQuestions(Exception):
    pass


ORDER: list[Status] = ["current", "unknown", "not yet in force", "replaced", "draft"]


def show(hit: Hit, on: date) -> Source:
    return Source(
        text=hit.body,
        place=hit.ordinal,
        status=status(
            on=on, valid_from=hit.valid_from, valid_to=hit.valid_to, publisher_status=hit.publisher_status
        ),
        **{k: getattr(hit, k) for k in Source.model_fields if k not in ("text", "place", "status")},
    )


def full_title(source: Source) -> str:
    """What the reader sees above a passage. A name or a number from here does not need to stand in the quote too."""
    return f"{source.title} {source.version} {source.heading}"


def prompt(question: str, sources: list[Source], today: date) -> str:
    """JSON keeps the text of a document inside its own string, so it cannot end the passage and start speaking."""
    passages = [
        {
            "passage": n,
            "document": s.title,
            "version": s.version,
            "source": s.source_name,
            "status": s.status,
            "heading": s.heading,
            "text": s.text,
        }
        for n, s in enumerate(sources, 1)
    ]
    return json.dumps(
        {"today": today.isoformat(), "question": question, "passages": passages}, ensure_ascii=False
    )


class Ask:
    def __init__(
        self,
        pool: ConnectionPool[Connection],
        search: Search,
        scorer: PassageScorer,
        writer: Writer | None = None,
        today: Callable[[], date] = lambda: datetime.now(UTC).date(),
    ) -> None:
        self._pool, self._search, self._scorer, self._writer, self._today = (
            pool,
            search,
            scorer,
            writer,
            today,
        )

    def __call__(self, question: str, *, user_id: int, workspace_id: int, visitor: str) -> Answer:
        started, today = datetime.now(UTC), self._today()
        with self._pool.connection() as conn:
            row = conn.execute("SELECT stet.start_question(%s)", (visitor,)).fetchone()
        if not (row and row[0]):
            raise TooManyQuestions
        question_id: int = row[0]
        session = user_session(self._pool, user_id=user_id, workspace_id=workspace_id)
        sources = [show(hit, today) for hit in self._search(session, question).kept]
        reply, saved, key = self._write(question_id, workspace_id, question, sources, today)
        outcome = "saved answer" if saved else "written" if reply and reply.draft else "passages only"
        answer = Answer(
            state="passages only",
            why="switched off",
            sources=sources,
            checked_on=today,
            milliseconds=0,
        )
        if reply and not reply.draft:
            answer = answer.model_copy(update={"why": reply.problem})
        elif reply and reply.draft:
            answer = self._checked(answer, reply.draft)
            if answer.lines and key and not saved:
                with self._pool.connection() as conn:
                    conn.execute("SELECT stet.save_answer(%s, %s)", (key, Jsonb(reply.draft.model_dump())))
        if not answer.lines:
            answer.closest = self._closest(question, sources)
        answer.milliseconds = round((datetime.now(UTC) - started).total_seconds() * 1000)
        finish(self._pool, question_id, outcome, answer.milliseconds)
        return answer

    def _write(
        self, question_id: int, workspace_id: int, question: str, sources: list[Source], today: date
    ) -> tuple[Reply[Draft] | None, bool, str]:
        if not self._writer:
            return None, False, ""
        if not sources:
            return Reply(Draft(covers="none", statements=[])), False, ""
        text = prompt(question, sources, today)
        # The key holds every passage in full, so an answer is only found again by someone who can read them all
        parts = json.dumps([self._writer.name, INSTRUCTIONS, workspace_id, text])
        key = hashlib.sha256(parts.encode()).hexdigest()
        with self._pool.connection() as conn:
            row = conn.execute("SELECT stet.saved_answer(%s)", (key,)).fetchone()
        if row and row[0]:
            return Reply(Draft.model_validate(row[0])), True, key
        return self._writer.write(question_id, INSTRUCTIONS, text, Draft), False, key

    def _checked(self, answer: Answer, draft: Draft) -> Answer:
        sources = answer.sources
        checked = check(draft, [(full_title(s), s.text) for s in sources])
        lines = [
            Line(
                text=kept.text,
                quotes=[self._quote(sources, *place) for place in kept.quotes],
                standing=max((sources[s].status for s, _, _ in kept.quotes), key=ORDER.index),
            )
            for kept in checked.kept
        ]
        removed = dict(Counter(r.reason for r in checked.removed))
        if lines:
            state, why = ("answered" if draft.covers == "all" and not removed else "answered in part"), None
        elif removed:
            state, why = "passages only", "nothing passed the check"
        else:
            state, why = "not in the documents", None
        return answer.model_copy(update={"state": state, "why": why, "lines": lines, "removed": removed})

    def _closest(self, question: str, sources: list[Source]) -> list[Quote]:
        chosen = list(range(min(3, len(sources))))
        applies = [ORDER.index(s.status) <= 1 for s in sources]
        for document in dict.fromkeys(sources[n].document for n in chosen):
            same = [n for n, s in enumerate(sources) if s.document == document and applies[n]]
            # An old version is never shown alone when the search also found the version that applies today
            if same and not set(same) & set(chosen):
                chosen.append(same[0])
        # The reader also sees two passages that apply today, if there are any, even when old ones rank higher
        others = [n for n in range(len(sources)) if applies[n] and n not in chosen]
        chosen += others[: max(0, 2 - sum(applies[n] for n in chosen))]
        spans = [(n, a, b) for n in chosen for a, b in sentences(sources[n].text)]
        if not spans:
            return []
        scores = self._scorer.score(question, [sources[n].text[a:b] for n, a, b in spans])
        best: dict[int, int] = {}
        for i, (n, _, _) in enumerate(spans):
            if n not in best or scores[i] > scores[best[n]]:
                best[n] = i
        # What applies today comes first, then the order of the search
        order = sorted(best, key=lambda n: (not applies[n], n))
        return [self._quote(sources, *spans[best[n]]) for n in order]

    @staticmethod
    def _quote(sources: list[Source], n: int, start: int, end: int) -> Quote:
        return Quote(source=n, start=start, end=end, lead=lead_in(sources[n].text, start))
