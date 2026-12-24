"""Finds the lines of the same passage that limit a sentence, such as "This applies to contracts over £5 million".

Nothing is removed because of such a line. Plain words cannot show whether a limit matters for the question, so the
reader gets the line itself, word for word from the document, beside the sentence.
"""

import re

from stet.answer.claims import plain, quantities
from stet.answer.compare import content, content_and_numbers
from stet.answer.sentences import in_full, sentences

MOST = 2
# Another case at the start of a line: "After five years ...", "For office cleaning ..."
CASE = re.compile(
    r"\s*(?:[•●–-]\s*|\(?[\w.]{1,4}[.)]?\s+)?(?:if|for|after|before|until|under|where|when|unless|except|once"
    r"|in (?:exceptional|some|these|certain)|from|prior to|on or after|but|however|although|to)\b",
    re.I,
)
LIMITS = re.compile(
    r"\b(?:unless|except(?:ions?)?|only|(?:does|do|will) not (?:apply|extend)|exempt\w*|excluded|instead|depend(?:s|ing) on"
    r"|(?:this|these|it|which) (?:\w+ ){0,2}appl(?:y|ies)|prior to|regardless|however)\b",
    re.I,
)
# A line that points back is about the line before it, so it needs no word of the sentence
POINTS_BACK = re.compile(r"\s*(?:(?:however,?|but|although) )?(?:this|these|they|it|that)\b", re.I)
# Small words that change what a sentence says. The list of words with a meaning leaves them out.
STRICT = re.compile(r"\b(?:only|not|never|cannot|no|none|unless|except)\b", re.I)
EXAMPLE = re.compile(r"\s*for example\b", re.I)


def _another_amount(line: str, text: str) -> bool:
    """The same kind of amount with another value, such as 28 days beside 25 days."""
    told = {plain(q) for q in quantities(text)}
    units = {unit for _, unit in told if unit}
    return any(q[1] in units and q not in told for q in map(plain, quantities(line)))


def _adds(line: str, text: str) -> bool:
    """Whether the line says something that the sentence does not."""
    strict = {w.lower() for w in STRICT.findall(line)} - {w.lower() for w in STRICT.findall(text)}
    return bool(strict or content_and_numbers(line) - content_and_numbers(text))


def _weight(line: str, text: str) -> int:
    """How much this line looks like a limit of the sentence. 0 means that it does not."""
    if EXAMPLE.match(line) or not _adds(line, text):
        return 0
    shared, limits, case = len(content(line) & content(text)), LIMITS.search(line), CASE.match(line)
    amount = _another_amount(line, text)
    if not ((limits and (shared or POINTS_BACK.match(line))) or (case and (shared > 1 or amount))):
        return 0
    return 2 + 4 * bool(limits) + 2 * bool(case) + 2 * amount + min(shared, 4)


def nearby(text: str, body: str, quoted: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Where the lines stand that limit the sentence, beside the ones that it quotes. At most two, the likeliest."""
    found = []
    for a, b in sentences(body):
        if any(a < end and start < b for start, end in quoted) or not (weight := _weight(body[a:b], text)):
            continue
        away = min(abs(a - end) if a >= end else start - b for start, end in quoted)
        found.append((-weight, away, a, b))
    return sorted((a, b) for *_, a, b in sorted(found)[:MOST])


def limits_of(
    text: str, body: str, quoted: list[tuple[int, int]], elsewhere: list[tuple[str, str]]
) -> list[tuple[str | None, str]]:
    """The heading and the words of each line that limits the sentence and that it does not tell. There is no heading
    for a line of the quoted passage."""
    return [
        *((None, in_full(body, a, b)) for a, b in nearby(text, body, quoted)),
        *((heading, line) for heading, line in elsewhere if _adds(line, text)),
    ]
