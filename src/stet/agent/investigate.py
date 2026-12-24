"""A small loop that collects more evidence when the first search was not enough.

The model chooses the next step and code does everything else: it runs the tool, counts the steps, the time and the
money, and decides when it is over. The loop returns passages, never an answer. The answer is written and checked in
the same way as every other one. The record of the steps stays in the tools.
"""

import json
import re
import time
from collections.abc import Callable
from importlib.resources import files
from typing import Literal, NamedTuple

from stet.agent.step import Step
from stet.agent.tools import Tools
from stet.answer.gateway import Bounds, Writer
from stet.search.find import Hit

INSTRUCTIONS = files("stet.agent").joinpath("instructions.txt").read_text("utf-8")
MAX_STEPS = 8
MAX_KEPT = 10
STEP_TOKENS = 1_000
STEP_SECONDS = 8.0
Ended = Literal["finished", "steps", "money", "time", "stopped"]

# "What is the difference", "do they agree", "which contracts": one passage can hardly answer these
SEVERAL = re.compile(
    r"\b(?:compar\w+|differ\w*|chang(?:e|es|ed)|versus|vs|both|conflict\w*|contradict\w*|(?:dis)?agree(?:s|d)?(?! to\b)|consistent"
    r"|match(?:es)?|same as|which (?:of )?(?:the |our )?(?:documents|contracts|policies|suppliers|sites|notes|rules))\b",
    re.I,
)


def needs_more(question: str, state: str, why: str | None) -> bool:
    """Whether the simple answer is worth an investigation. One small rule, so that it can be measured on its own."""
    if why in ("switched off", "limit", "unavailable", "not checked"):
        return False
    return state != "answered" or bool(SEVERAL.search(question))


class Investigation(NamedTuple):
    # What the model kept, in the order in which it kept it
    kept: list[Hit]
    ended: Ended


def prompt(tools: Tools, question: str, left: int, kept: list[int], result: str, earlier: list[str]) -> str:
    sent = {
        "today": tools.today.isoformat(),
        "day": tools.on.isoformat(),
        "question": question,
        "steps_left": left,
        "documents": [
            {"document": k, "title": v.title, "version": v.label}
            for k, v in list(tools.versions.items())[-25:]
        ],
        "kept": [tools.passage(tools.passages[n]) for n in kept],
        "earlier_steps": earlier,
        "result": result,
    }
    return json.dumps(sent, ensure_ascii=False)


def _same(step: Step) -> tuple:
    """What makes two steps the same. A field that the tool does not use makes no difference."""
    if step.action == "search":
        return step.action, " ".join(step.text.lower().split())
    return step.action, step.document.upper(), step.place if step.action == "open" else 0


def investigate(
    writer: Writer,
    tools: Tools,
    question_id: int,
    question: str,
    hits: list[Hit],
    *,
    leave: int,
    until: float,
    clock: Callable[[], float] = time.monotonic,
) -> Investigation:
    """`leave` is the money that writing the answer will need, and `until` is the moment at which it has to begin."""
    kept: list[int] = []
    result = tools.list_passages(hits).reply
    asked: set[tuple] = set()
    earlier: list[str] = []
    ended: Ended = "steps"
    for left in range(MAX_STEPS, 0, -1):
        seconds = min(STEP_SECONDS, until - clock())
        if seconds < 1:
            ended = "time"
            break
        text = prompt(tools, question, left, kept, result, earlier)
        reply = writer.write(question_id, INSTRUCTIONS, text, Step, Bounds(STEP_TOKENS, seconds, leave))
        step = reply.draft
        if not step:
            ended = "money" if reply.problem == "limit" else "stopped"
            break
        kept = [n for n in dict.fromkeys(kept + step.keep) if n in tools.passages][:MAX_KEPT]
        if step.action == "finish":
            ended = "finished"
            break
        if left == 1:
            # Nobody would read what one more tool finds
            break
        if until - clock() < 1:
            # The model can have used all of the time
            ended = "time"
            break
        same = _same(step)
        result, found = tools.run(step, repeated=same in asked)
        asked.add(same)
        earlier.append(f"{step.action} {step.document or step.text}: {found}")
    return Investigation([tools.passages[n] for n in kept], ended)
