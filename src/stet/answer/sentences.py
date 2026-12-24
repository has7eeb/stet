"""Finds where sentences start and end in the text of a document."""

import re
from itertools import pairwise

# A small letter goes on with the sentence of the line above, but not in a row of a table, such as "fee: £4; from: May"
_STOP = re.compile(r"[.!?](?=\s|$)|\n(?![a-z])|\n(?=[a-z][^:;.\n]{0,40}: [^;\n]*; [^:;\n]{1,40}: )")
_SHORT = {"approx", "art", "cf", "dr", "e.g", "etc", "i.e", "mr", "mrs", "ms", "st", "vs"}
# These end a sentence too, so they only count as short forms when a number follows
_BEFORE_NUMBER = {"art", "no", "nos", "p", "para", "paras", "pp", "reg", "s"}
_LIST_NUMBER = re.compile(r"\s*\(?(?:\d{1,3}|[a-z]|[ivx]{1,4})", re.I)
_LIST_ITEM = re.compile(r"\s*(?:[•●▪◦○■*\uf0b7–-]|\(?[a-z0-9]{1,3}[.)])\s", re.I)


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
    # "b. where it is urgent" starts with the letter of a list item
    text = re.sub(r"^\s*(?:[a-z]|\d{1,2})[.]\s+(?=[a-z])", "", text)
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


def _goes_on_from_above(lines: list[str], n: int, here: int) -> bool:
    """Whether this line is the rest of a list item that was too long for one line. A line with a capital letter could
    also be a new paragraph, so it counts only between the items of a list."""
    above, line = lines[n - 1].rstrip(), lines[n].rstrip()
    if not above or line.endswith(":"):
        return False
    return line[0].isspace() or line[0].islower() or (n != here and above[-1] not in ".!?:;")


def _above_the_list(body: str, start: int) -> tuple[int, int]:
    """Where the line above a list starts and ends, or twice the start of the quote when there is none."""
    lines, here = body.split("\n"), body[:start].count("\n")
    n = here
    while n > 0 and (
        _LIST_ITEM.match(lines[n]) or not lines[n].strip() or _goes_on_from_above(lines, n, here)
    ):
        n -= 1
    if n == here or not lines[n].rstrip().endswith(":"):
        return start, start
    end = sum(len(line) + 1 for line in lines[:n]) + len(lines[n].rstrip())
    return whole_sentence(body, end - 1, end)[0], end


def lead_in(body: str, start: int) -> str:
    """The line above a list, such as "You must not:". It belongs to every item of the list."""
    a, b = _above_the_list(body, start)
    return body[a:b]


def before(body: str, start: int) -> str:
    """What a reader needs in front of a quote: the two sentences before it, which say what a word such as "they" is
    about, and the line above its list."""
    a, b = _above_the_list(body, start)
    return " ".join([*[body[x:y] for x, y in sentences(body) if y <= a][-2:], body[a:b]]).strip()


def in_full(body: str, start: int, end: int) -> str:
    """A whole sentence as a reader needs it, with the line above the list when it is an item of one."""
    return f"{lead_in(body, start)} {body[start:end]}".strip()


def in_context(body: str, start: int, end: int) -> str:
    """What the second check reads and what the reader sees, word for word the same."""
    return f"{before(body, start)} {body[start:end]}".strip()
