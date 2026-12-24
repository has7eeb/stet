"""Answers one question for one person: search, write, check, and show only what passed the check.

When the model is switched off, over its limit or not reachable, the person still gets the closest passages. When
investigations are switched on and the first answer does not cover the question, an investigation collects more
passages, and the answer is written and checked again in the same way.
"""

import hashlib
import json
import logging
import re
import time
from collections import Counter
from collections.abc import Callable, Iterable
from datetime import UTC, date, datetime
from functools import partial
from importlib.resources import files
from typing import Literal, NamedTuple

import psycopg
from psycopg import Connection
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool
from pydantic import BaseModel

from stet.agent.investigate import Ended, investigate, needs_more
from stet.agent.tools import Done, Tools
from stet.answer.applies import DOES_NOT_APPLY, conflicts, question_date
from stet.answer.check import Kept, check, locate
from stet.answer.claims import quantities
from stet.answer.draft import Draft, Sum
from stet.answer.evidence import (
    Disagreement,
    Evidence,
    Quote,
    Session,
    Source,
    full_title,
    gather,
    look,
    quote,
)
from stet.answer.gateway import FULL, Bounds, Reply, Writer, finish
from stet.answer.nearby import limits_of
from stet.answer.second import NOT_CONFIRMED, Claim, SecondCheck
from stet.answer.sentences import before, in_context, in_full, sentences, whole_sentence
from stet.answer.sums import places, work_out
from stet.dates import Status
from stet.db.session import user_session
from stet.graph.facts import dates
from stet.search.find import Hit, PassageScorer, Search, details
from stet.search.limits import limits_elsewhere

log = logging.getLogger(__name__)
INSTRUCTIONS = files("stet.answer").joinpath("instructions.txt").read_text("utf-8")
# Every file that decides what an answer says. A saved answer is used only while all of them are the same.
# shortcut: a new model under the name of an old one is not noticed before the next day, give it a name of its own
REVISION = hashlib.sha256(
    b"".join(f.read_bytes() for f in sorted(files("stet.answer").iterdir(), key=str) if f.is_file())
).hexdigest()
# The server stops a request after 60 seconds. An investigation has to end early enough to write, to check and to
# reply: 35 seconds, then at most 12 for the answer and 5 for the second check.
STEPS_END = 35.0
LAST = Bounds(seconds=12.0)
# The longest prompt for an answer, in bytes, and the most that a call with it can cost, in millionths of a dollar. An
# investigation leaves this much. tests/test_investigate.py works it out from the real prices.
LONGEST, FOR_THE_ANSWER = 24_000, 5_200


class Limit(BaseModel):
    """A line of the same document that limits a sentence, word for word. No model chose it."""

    source: int
    # None when the line stands in the quoted passage itself
    heading: str | None = None
    text: str


class Line(BaseModel):
    # "written" by the model and checked, the words of a "document" in the place of a sentence that was removed, or a
    # "sum" that code has worked out
    kind: Literal["written", "document", "sum"] = "written"
    text: str
    quotes: list[Quote]
    # The weakest standing among the versions it is quoted from
    standing: Status
    limits: list[Limit] = []
    # The figures of a sum that come from the question and from no document
    asked: list[str] = []


class Answer(BaseModel):
    # "passages only" means that no answer was written. `why` says what stopped it.
    state: Literal["answered", "answered in part", "not in the documents", "passages only"]
    why: (
        Literal["switched off", "limit", "unavailable", "unusable", "not checked", "nothing passed the check"]
        | None
    ) = None
    # The day that the answer is about
    on: date
    lines: list[Line] = []
    # The words of the question that the answer leaves open, when the model has named them
    left_open: str = ""
    # The sentence in each of the first passages that is closest to the question. Only used when there are no lines.
    closest: list[Quote] = []
    sources: list[Source]
    # Known differences between a sentence that is shown and another one
    disagreements: list[Disagreement] = []
    # What is not known about this answer, in fixed sentences
    notes: list[str] = []
    # How the investigation ended, when there was one, and its steps. It can end before the first step.
    investigation: Ended | None = None
    trail: list[Done] = []
    removed: dict[str, int] = {}
    # Whether a second checker read the sentences that passed the rules
    second_check: Literal["off", "done"] = "off"
    checked_on: date
    milliseconds: int


class TooManyQuestions(Exception):
    pass


ORDER: list[Status] = ["current", "unknown", "not yet in force", "replaced", "draft"]
STATES = ["answered", "answered in part", "not in the documents", "passages only"]
SUM_REFUSED = "a sum that code could not check"
ENDED: dict[Ended, str] = {
    "finished": "",
    "steps": "The investigation reached its largest number of steps, so there may be more in the documents.",
    "money": "The investigation reached its limit on cost, so there may be more in the documents.",
    "time": "The investigation ran out of time, so there may be more in the documents.",
    "stopped": "The investigation stopped early, so there may be more in the documents.",
}


class Asked(NamedTuple):
    """Who asks what, and about which day."""

    question_id: int
    question: str
    workspace_id: int
    session: Session
    on: date
    today: date


class Saved(BaseModel):
    """A draft, and why the second checker refused each sentence that passed the rules, in the same order. It judged a
    sentence together with its quotes, so the same words with other quotes are another sentence."""

    draft: Draft
    judged: list[str] | None = None


def prompt(question: str, sources: list[Source], on: date, today: date, known: list[Disagreement]) -> str:
    """JSON keeps the text of a document inside its own string, so it cannot end the passage and start speaking."""
    passages = [
        {
            "passage": n,
            "document": s.title,
            "version": s.version,
            "source": s.source_name,
            "status": s.status,
            "why": s.reason,
            "heading": s.heading,
            "text": s.text,
        }
        for n, s in enumerate(sources, 1)
    ]
    pairs = [
        {
            "state": d.state,
            "why": d.reason,
            "between": [
                {"passage": q.source + 1, "text": sources[q.source].text[q.start : q.end]}
                for q in (d.one, d.other)
            ],
        }
        for d in known
    ]
    sent = {
        "today": today.isoformat(),
        "day": on.isoformat(),
        "question": question,
        "passages": passages,
        "disagreements": pairs,
    }
    return json.dumps(sent, ensure_ascii=False)


class Ask:
    def __init__(
        self,
        pool: ConnectionPool[Connection],
        search: Search,
        scorer: PassageScorer,
        writer: Writer | None = None,
        second: SecondCheck | None = None,
        investigations: bool = False,
        today: Callable[[], date] = lambda: datetime.now(UTC).date(),
    ) -> None:
        self._pool, self._search, self._scorer, self._today = pool, search, scorer, today
        self._writer, self._second, self._investigations = writer, second, investigations
        self._for_the_check = second.leave if second else 0

    def __call__(
        self, question: str, *, user_id: int, workspace_id: int, visitor: str, on: date | None = None
    ) -> Answer:
        started, today = time.monotonic(), self._today()
        with self._pool.connection() as conn:
            row = conn.execute("SELECT stet.start_question(%s)", (visitor,)).fetchone()
        if not (row and row[0]):
            raise TooManyQuestions
        asked = Asked(
            question_id=row[0],
            question=question,
            workspace_id=workspace_id,
            session=partial(user_session, self._pool, user_id=user_id, workspace_id=workspace_id),
            on=on or question_date(question, today) or today,
            today=today,
        )
        outcome = "failed"
        try:
            evidence = gather(asked.session, self._search(asked.session(), question).kept, asked.on, today)
            answer, outcome = self._written(asked, evidence, FULL)
            tools = Tools(asked.session, self._search, asked.on, today)
            if self._writer and self._investigations and needs_more(question, answer.state, answer.why):
                until = started + STEPS_END
                try:
                    evidence, answer, outcome = self._look_further(
                        self._writer, tools, asked, evidence, answer, outcome, until
                    )
                except psycopg.Error:
                    # The first answer is ready, so a fault while looking further must not take it away
                    log.exception("an investigation stopped")
                    answer.investigation = "stopped"
                    answer.notes.append(ENDED["stopped"])
            # Everything is read once more, because a document can move or change while the model works. A sentence
            # about one document can name another one, so the same passages are not enough.
            with asked.session() as conn:
                still = details(conn, evidence.passages)
                # The model has read what the steps found, so an answer after an investigation rests on all of it
                same = tools.unchanged(conn) and look(conn, still, asked.on, today) == evidence
                if same:
                    answer.trail = tools.steps
                    _add_limits(conn, evidence.passages, answer)
                    _add_conflicts(conn, asked, still, answer)
            if not same:
                # Then nothing is shown of the old answer or its steps. The choice of the passages can come from an
                # investigation that has read the hidden document, so they are searched again too.
                found = self._search(asked.session(), question).kept
                evidence = gather(asked.session, found, asked.on, today)
                answer, outcome = self._unwritten(asked, evidence, "unusable"), "passages only"
            named = set(dates(question))
            if not on and answer.on == today and len(named) > 1:
                answer.notes.append("The question names more than one date, so this answer is about today.")
            elif not on and any(len(d) == 4 and int(d) > today.year for d in named):
                # shortcut: a later year is often a goal and no day to ask about, ask the reader when that is measured
                answer.notes.append(
                    "The question names a later year. This answer is about today. Choose a day to see what applies then."
                )
            answer.milliseconds = round((time.monotonic() - started) * 1000)
        finally:
            finish(self._pool, asked.question_id, outcome, round((time.monotonic() - started) * 1000))
        return answer

    def _look_further(
        self,
        writer: Writer,
        tools: Tools,
        asked: Asked,
        evidence: Evidence,
        first: Answer,
        outcome: str,
        until: float,
    ) -> tuple[Evidence, Answer, str]:
        with asked.session() as conn:
            hits = details(conn, evidence.passages)
        # shortcut: the steps are not saved, so the same question costs them again, save them when many people ask the same
        found = investigate(
            writer,
            tools,
            asked.question_id,
            asked.question,
            hits,
            leave=FOR_THE_ANSWER + self._for_the_check,
            until=until,
        )
        # What the model kept comes first, then what the first answer quoted, then the rest of the first search
        quoted = [evidence.passages[q.source] for line in first.lines for q in line.quotes]
        ids = list(dict.fromkeys([h.passage_id for h in found.kept] + quoted + evidence.passages))
        with asked.session() as conn:
            hits = details(conn, ids)
        more = gather(asked.session, hits, asked.on, asked.today)
        best = first
        if set(more.passages) != set(evidence.passages):
            longer, its_outcome = self._written(asked, more, LAST)
            # The first answer stays when the second one says less
            says_less = STATES.index(longer.state) > STATES.index(first.state)
            if not says_less and (longer.lines or not first.lines):
                evidence, best, outcome = more, longer, its_outcome
        # What is known against a sentence counts whichever answer won, also when the other side was too long to send
        with asked.session() as conn:
            hits = details(conn, list(dict.fromkeys(evidence.passages + more.passages + ids)))
            wider = look(conn, hits, asked.on, asked.today)
        if wider.sources[: len(evidence.sources)] == evidence.sources and all(
            d in wider.disagreements for d in evidence.disagreements
        ):
            evidence = wider
            best.sources, best.disagreements = wider.sources, _known(best, wider)
        best.investigation = found.ended
        if note := ENDED[found.ended]:
            best.notes.append(note)
        return evidence, best, outcome

    def _written(self, asked: Asked, evidence: Evidence, bounds: Bounds) -> tuple[Answer, str]:
        """An answer from this evidence, and what to call it in the table of questions."""
        if not self._writer:
            return self._unwritten(asked, evidence, "switched off"), "passages only"
        key = self._key(self._writer, asked, evidence)
        saved = self._saved(key)
        reply = Reply(saved.draft) if saved else self._draft(self._writer, asked, evidence, bounds)
        if not reply.draft:
            return self._unwritten(asked, evidence, reply.problem), "passages only"
        found = self._checked(asked, evidence, reply.draft, saved, key)
        answer = self._answer(asked, evidence, **found)
        if not evidence.sources:
            # No model was asked
            return answer, "passages only"
        return answer, "saved answer" if saved else "written"

    def _unwritten(self, asked: Asked, evidence: Evidence, why: str | None) -> Answer:
        return self._answer(asked, evidence, state="passages only", why=why)

    def _answer(self, asked: Asked, evidence: Evidence, **found) -> Answer:
        sources = evidence.sources
        answer = Answer(on=asked.on, sources=sources, checked_on=asked.today, milliseconds=0, **found)
        if not answer.lines:
            answer.closest = self._closest(asked.question, sources)
        answer.disagreements = _known(answer, evidence)
        shown = _shown(answer)
        if shown and all(sources[q.source].status in DOES_NOT_APPLY for q in shown):
            answer.notes.append("Nothing that is quoted here applies on the day of the question.")
        return answer

    def _draft(self, writer: Writer, asked: Asked, evidence: Evidence, bounds: Bounds) -> Reply[Draft]:
        if not evidence.sources:
            return Reply(Draft(covers="none", statements=[]))
        text = self._prompt(asked, evidence)
        if len(text.encode()) > LONGEST:
            return Reply(None, "unusable")
        # An answer that cannot be checked is not shown, so it is not paid for either
        bounds = bounds._replace(leave=self._for_the_check)
        return writer.write(asked.question_id, INSTRUCTIONS, text, Draft, bounds)

    @staticmethod
    def _prompt(asked: Asked, evidence: Evidence) -> str:
        """The disagreements that matter most come first. When there are too many, the model does not get the last ones,
        and the page still shows them."""
        known = list(evidence.disagreements)
        while True:
            text = prompt(asked.question, evidence.sources, asked.on, asked.today, known)
            if len(text.encode()) <= LONGEST or not known:
                return text
            known.pop()

    def _key(self, writer: Writer, asked: Asked, evidence: Evidence) -> str:
        """Everything that the answer was made from: both days, every passage in full with its standing, and every
        known disagreement. A change in any of them gives another key. So do other rights, even when the passages are
        the same."""
        with asked.session() as conn:
            row = conn.execute("SELECT stet.readable_groups()").fetchone()
        parts = [
            writer.name,
            REVISION,
            self._second.name if self._second else None,
            asked.workspace_id,
            sorted(row[0] or []) if row else [],
            self._prompt(asked, evidence),
        ]
        return hashlib.sha256(json.dumps(parts).encode()).hexdigest()

    def _saved(self, key: str) -> Saved | None:
        with self._pool.connection() as conn:
            row = conn.execute("SELECT stet.saved_answer(%s)", (key,)).fetchone()
        return Saved.model_validate(row[0]) if row and row[0] else None

    def _checked(self, asked: Asked, evidence: Evidence, draft: Draft, saved: Saved | None, key: str) -> dict:
        """The parts of the answer that come from the draft, after both checks."""
        sources = evidence.sources
        texts = [(full_title(s), s.text) for s in sources]
        checked = check(draft, texts, self._second.rules if self._second else None)
        judged = saved.judged if saved else self._judged(asked, checked.kept, sources)
        if self._second and len(judged or []) != len(checked.kept):
            return {"state": "passages only", "why": "not checked"}
        # It can only remove, and it is asked only about what the rules let through
        refused = judged or [""] * len(checked.kept)
        removed = Counter(r.reason for r in checked.removed) + Counter(filter(None, refused))
        passed = {k.place: k for k, reason in zip(checked.kept, refused, strict=True) if not reason}
        instead = {r.place: r.quotes for r in (*checked.removed, *checked.kept) if r.place not in passed}
        given = [q for k in passed.values() for q in k.quotes]
        told = {k.text for k in passed.values()}
        lines: list[Line] = []
        for place, statement in enumerate(draft.statements):
            if place in passed:
                lines.append(_line(sources, "written", passed[place].text, passed[place].quotes))
            for n, start, end in instead.get(place, ()):
                for span in _not_given(sources[n].text, start, end, [(a, b) for m, a, b in given if m == n]):
                    given.append((n, *span))
                    line = _line(sources, "document", in_full(sources[n].text, *span), [(n, *span)])
                    # Two versions can say the same. Both stay as sources, because a contradiction can hang on one.
                    if same := next((x for x in lines if (x.kind, x.text) == (line.kind, line.text)), None):
                        same.quotes += line.quotes
                        same.standing = min(same.standing, line.standing, key=ORDER.index)
                    elif line.text not in told:
                        lines.append(line)
            if statement.sum:
                line = _worked_out(asked.question, sources, statement.sum, passed.get(place))
                if not line:
                    removed[SUM_REFUSED] += 1
                elif line not in lines:
                    lines.append(line)
        # The words of a document are no answer that Stet has written
        written = any(line.kind != "document" for line in lines)
        # What no longer applies, or does not yet, is no full answer, whatever the model says
        today = [[sources[q.source].status not in DOES_NOT_APPLY for q in line.quotes] for line in lines]
        # A sum with one figure that no longer applies is no sum of today
        applies = any(map(any, today)) and all(
            all(some) for line, some in zip(lines, today, strict=True) if line.kind == "sum"
        )
        left_open = _own_words(asked.question, draft.left_open) if written else ""
        if written:
            whole = draft.covers == "all" and not left_open and applies and not removed
            state, why = ("answered" if whole else "answered in part"), None
        elif removed:
            state, why = "passages only", "nothing passed the check"
        else:
            state, why = "not in the documents", None
        if written and not saved:
            record = Jsonb(Saved(draft=draft, judged=judged).model_dump())
            with self._pool.connection() as conn:
                conn.execute("SELECT stet.save_answer(%s, %s)", (key, record))
        return {
            "state": state,
            "why": why,
            "lines": lines,
            "left_open": left_open,
            "removed": dict(removed),
            "second_check": "off" if judged is None else "done",
        }

    def _judged(self, asked: Asked, kept: list[Kept], sources: list[Source]) -> list[str] | None:
        """Why the second checker refuses each sentence, or nothing. None when it is off or did not run."""
        if not self._second or not kept:
            return None
        claims = [
            Claim(
                k.text,
                # Two quotes from one sentence are one source
                tuple(
                    dict.fromkeys(
                        (full_title(sources[s]), in_context(sources[s].text, a, b)) for s, a, b in k.quotes
                    )
                ),
                k.rests_on,
                k.doubt,
            )
            for k in kept
        ]
        said = self._second.judge(claims, asked.question_id).judgements
        if said is None or len(said) != len(kept):
            return None
        return ["" if j.keep else j.reason or NOT_CONFIRMED for j in said]

    def _closest(self, question: str, sources: list[Source]) -> list[Quote]:
        """What applies on the day already stands first in the sources, so old versions only fill the places left. Four
        passages show the right words for three more of the 117 open questions than three do."""
        spans = [(n, a, b) for n, s in enumerate(sources[:4]) for a, b in sentences(s.text)]
        if not spans:
            return []
        scores = self._scorer.score(question, [sources[n].text[a:b] for n, a, b in spans])
        best: dict[int, int] = {}
        for i, (n, _, _) in enumerate(spans):
            if n not in best or scores[i] > scores[best[n]]:
                best[n] = i
        return [quote(sources, *spans[i]) for i in best.values()]


def _line(
    sources: list[Source],
    kind: Literal["written", "document", "sum"],
    text: str,
    quotes: Iterable[tuple[int, int, int]],
) -> Line:
    shown = [Quote(source=s, start=a, end=b, lead=before(sources[s].text, a)) for s, a, b in quotes]
    return Line(
        kind=kind,
        text=text,
        quotes=shown,
        standing=max((sources[q.source].status for q in shown), key=ORDER.index),
    )


def _not_given(body: str, start: int, end: int, given: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """The parts of a quote that the reader does not see yet. Sentences that follow each other are one part."""
    parts: list[tuple[int, int]] = []
    goes_on = False
    for a, b in sentences(body):
        new = start <= a and b <= end and not any(x <= a and b <= y for x, y in given)
        if new and goes_on:
            parts[-1] = (parts[-1][0], b)
        elif new:
            parts.append((a, b))
        goes_on = new
    return parts


def _worked_out(question: str, sources: list[Source], asked: Sum, said: Kept | None) -> Line | None:
    """The line for a sum, or nothing. `said` is the sentence that tells what the two figures are. It has passed both
    checks, it names every figure of a document, and it quotes the place. Without that, a sum with the fare of an adult
    could answer a question about a child. Each figure is read in its whole sentence, so a model cannot cut off the "up
    to" in front of it."""
    if not said:
        return None
    named = {q[:2] for q in quantities(said.text)}
    words, quotes, from_question = [], [], []
    for figure in (asked.first, asked.second):
        n = figure.passage - 1
        body = question if n == -1 else sources[n].text if 0 <= n < len(sources) else ""
        found = locate(body, figure.words)
        if not found or not places(figure.figure, body[slice(*found)]):
            return None
        span = whole_sentence(body, *found)
        words.append(in_full(body, *span))
        if n == -1:
            from_question.append(figure.figure)
        elif {q[:2] for q in quantities(figure.figure)} <= named and any(
            m == n and a <= span[0] and span[1] <= b for m, a, b in said.quotes
        ):
            quotes.append((n, *span))
        else:
            return None
    result = work_out(asked.do, asked.first.figure, asked.second.figure, *words)
    if result.refused or not quotes:
        return None
    line = _line(sources, "sum", result.working, dict.fromkeys(quotes))
    line.asked = from_question
    return line


def _own_words(question: str, words: str) -> str:
    """These words as they stand in the question, or nothing. So no other text can be shown as a part of it."""
    found = re.search(rf"(?<!\w){r'\s+'.join(map(re.escape, words.split()))}(?!\w)", question, re.I)
    return found[0] if found and words.strip() else ""


def _shown(answer: Answer) -> list[Quote]:
    return [q for line in answer.lines for q in line.quotes] + answer.closest


def _known(answer: Answer, evidence: Evidence) -> list[Disagreement]:
    """The known disagreements about a sentence that the reader sees."""
    shown = _shown(answer)
    return [
        d
        for d in evidence.disagreements
        if any(_overlap(q, side) for q in shown for side in (d.one, d.other))
    ]


def _add_limits(conn: Connection, passages: list[int], answer: Answer) -> None:
    """What the same document says about when a sentence does not hold. Each line is given once, and not when the answer
    tells it or quotes it. It never removes a sentence, so a false limit in a document can only show itself."""
    quotes = [q for line in answer.lines for q in line.quotes]
    if not quotes:
        return
    elsewhere = limits_elsewhere(conn, list({passages[q.source] for q in quotes}))
    given = {in_full(answer.sources[q.source].text, q.start, q.end) for q in quotes}
    for line in answer.lines:
        for n in dict.fromkeys(q.source for q in line.quotes):
            spans = [(q.start, q.end) for q in line.quotes if q.source == n]
            far = [(f.heading, f.full) for f in elsewhere.get(passages[n], [])]
            for heading, text in limits_of(line.text, answer.sources[n].text, spans, far):
                if text not in given:
                    given.add(text)
                    line.limits.append(Limit(source=n, heading=heading, text=text))


def _add_conflicts(conn: Connection, asked: Asked, hits: list[Hit], answer: Answer) -> None:
    """A sentence that the reader sees can be contradicted by a passage that the search did not find."""
    known = [h.passage_id for h in hits]
    others = details(conn, conflicts(conn, [known[q.source] for q in _shown(answer)], known))
    for other in others:
        wider = look(conn, [*hits, other], asked.on, asked.today)
        found = [
            d
            for d in _known(answer, wider)
            if d.state == "conflicting" and len(hits) in (d.one.source, d.other.source)
        ]
        if found:
            hits.append(other)
            answer.sources = wider.sources
            answer.disagreements = found + answer.disagreements


def _overlap(a: Quote, b: Quote) -> bool:
    return a.source == b.source and a.start < b.end and b.start < a.end
