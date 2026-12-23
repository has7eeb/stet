"""Finds where sentences start and end in the text of a document."""

import re
from itertools import pairwise

_STOP = re.compile(r"[.!?](?=\s|$)|\n(?![a-z])")
_SHORT = {"approx", "art", "cf", "dr", "e.g", "etc", "i.e", "mr", "mrs", "ms", "st", "vs"}
# These end a sentence too, so they only count as short forms when a number follows
_BEFORE_NUMBER = {"art", "no", "nos", "p", "para", "paras", "pp", "reg", "s"}
_LIST_NUMBER = re.compile(r"\s*\(?(?:\d{1,3}|[a-z]|[ivx]{1,4})", re.I)
_LIST_ITEM = re.compile(r"\s*(?:[•●▪◦○■\uf0b7–-]|\(?[a-z0-9]{1,3}[.)])\s", re.I)


def _goes_on(body: str, at: int) -> bool:
    """Whether the full stop at this place is inside a sentence."""
    line = body[body.rfind("\n", 0, at) + 1 : at]
    word = line.split()[-1].lower().lstrip("(") if line.split() else ""
    after = body[at + 1 :].lstrip(" ")[:1]
    return bool(
        _LIST_NUMBER.fullmatch(line)
        or word in _SHORT
        or after.islower()
        or (word in _BEFORE_NUMBER and after.isdigit())
    )


def _ends(body: str) -> list[int]:
    return [m.end() for m in _STOP.finditer(body) if not (m[0] == "." and _goes_on(body, m.start()))]


def _trim(body: str, start: int, end: int) -> tuple[int, int]:
    text = body[start:end]
    return start + len(text) - len(text.lstrip()), end - len(text) + len(text.rstrip())


def sentences(body: str) -> list[tuple[int, int]]:
    edges = [0, *_ends(body), len(body)]
    return [(a, b) for a, b in (_trim(body, *pair) for pair in pairwise(edges)) if a < b]


def more_than_one(text: str) -> bool:
    """Stricter than `sentences`, for a text that a model wrote: a small letter after a full stop hides nothing."""
    hidden = re.finditer(r"(\S+)[.!?]\s+(?=[a-z])", text)
    return len(sentences(text)) > 1 or any(m[1].lower().lstrip("(") not in _SHORT for m in hidden)


def whole_sentence(body: str, start: int, end: int) -> tuple[int, int]:
    """The sentence, or the sentences, that a part of the text belongs to."""
    ends = _ends(body)
    return _trim(
        body,
        max((e for e in ends if e <= start), default=0),
        min((e for e in ends if e >= end), default=len(body)),
    )


def lead_in(body: str, start: int) -> str:
    """The line above a list, such as "You must not:". It belongs to every item of the list."""
    lines, here = body.split("\n"), body[:start].count("\n")
    n = here
    while n > 0 and (_LIST_ITEM.match(lines[n]) or not lines[n].strip()):
        n -= 1
    return lines[n].strip() if n < here and lines[n].rstrip().endswith(":") else ""


def in_full(body: str, start: int, end: int) -> str:
    """A whole sentence as a reader needs it, with the line above the list when it is an item of one."""
    return f"{lead_in(body, start)} {body[start:end]}".strip()


def in_context(body: str, start: int, end: int) -> str:
    """With the two sentences before it, which say what a word such as "they" is about."""
    lead = lead_in(body, start)
    first = body.rfind(lead, 0, start) if lead else start
    before = [body[a:b] for a, b in sentences(body) if b <= first][-2:]
    return " ".join([*before, in_full(body, start, end)])
