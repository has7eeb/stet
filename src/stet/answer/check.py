"""Checks every sentence the model wrote against the documents, without using a model.

A sentence is kept only when all of these hold:
1. It has a quote, and every quote is in the passage it names, word for word.
2. Every number in it is also in one of its quotes, in the title of the document, or in the question.
3. It gives no verdict, such as "you comply", unless a quote uses that word.
4. It has no "not" or "never" unless a quote has one too.

This proves that the words exist. It does not prove that the sentence reads them correctly, so the page
always shows the quote next to the sentence.
"""

import re
from dataclasses import dataclass, field

from stet.answer.draft import Draft

SAME = ("'‘’ʼ`´", '"“”„', "-‐‑‒–—−")
NUMBER = re.compile(r"\d+(?:,\d{3})*(?:\.\d+)?")
UNITS = [
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "eleven",
    "twelve",
    "thirteen",
    "fourteen",
    "fifteen",
    "sixteen",
    "seventeen",
    "eighteen",
    "nineteen",
]
TENS = ["twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
WORD_VALUES = {w: n for n, w in enumerate(UNITS, 1)} | {w: n * 10 for n, w in enumerate(TENS, 2)}
SPELLED = re.compile(
    rf"\b({'|'.join(TENS)})(?:[\s-]({'|'.join(UNITS[:9])}))?\b|\b({'|'.join(UNITS)})\b", re.I
)
VERDICT = re.compile(
    r"\b(compl(?:y|ies|ied|iant|iance)|noncompliant|breach|illegal|unlawful|lawful|eligible|ineligible|pass|fail)",
    re.I,
)

# "No later than" and similar words set a limit, they do not deny anything
DENIAL = re.compile(
    r"\b(?:not|never|cannot|none|nobody|nothing|neither|nor|without|no(?! (?:later|longer|more|less|fewer|earlier) than))\b"
    r"|n['’]t\b",
    re.I,
)


@dataclass(frozen=True)
class Kept:
    text: str
    # The number of the source, and where the quote starts and ends in its text
    quotes: tuple[tuple[int, int, int], ...]


@dataclass(frozen=True)
class Removed:
    reason: str


@dataclass
class Checked:
    kept: list[Kept] = field(default_factory=list)
    removed: list[Removed] = field(default_factory=list)


def _pattern(quote: str) -> str:
    out = []
    for piece in re.findall(r"\s+|\S", quote):
        same = next((group for group in SAME if piece in group), None)
        out.append(r"\s+" if piece.isspace() else f"[{re.escape(same)}]" if same else re.escape(piece))
    return "".join(out)


def locate(body: str, quote: str) -> tuple[int, int] | None:
    """Where the quote is in the text. Spacing and the style of quotation marks and dashes may differ, nothing else."""
    quote = quote.strip()
    if len(quote.split()) < 2:
        return None
    # The quote must not start or end in the middle of a word or a number: "5 days" is not in "45 days"
    found = re.search(rf"(?<!\w)(?<!\d[.,]){_pattern(quote)}(?!\w)(?![.,]\d)", body)
    return found.span() if found else None


def numbers(text: str) -> set[str]:
    found = {n.replace(",", "") for n in NUMBER.findall(text)}
    for tens, unit, single in SPELLED.findall(text):
        found.add(str(WORD_VALUES[(tens or single).lower()] + (WORD_VALUES[unit.lower()] if unit else 0)))
    return found


def verdicts(text: str) -> set[str]:
    return {v.lower()[:5] for v in VERDICT.findall(text)}


def check(draft: Draft, sources: list[tuple[str, str]], question: str) -> Checked:
    """`sources` holds the title and the text of each passage, in the order the model saw them."""
    result = Checked()
    for statement in draft.statements:
        quotes = []
        for q in statement.quotes:
            span = locate(sources[q.passage - 1][1], q.words) if 1 <= q.passage <= len(sources) else None
            quotes.append((q.passage - 1, *span) if span else None)
        good = tuple(q for q in quotes if q)
        proof = " ".join(sources[s][1][a:b] for s, a, b in good)
        titles = " ".join(sources[s][0] for s, _, _ in good)
        # "One" is left out because it is mostly used as an ordinary word
        unproven = numbers(statement.text) - numbers(f"{proof} {titles} {question}") - {"1"}
        if not quotes:
            reason = "no quote"
        elif len(good) < len(quotes):
            reason = "quote not found"
        elif unproven:
            reason = "number not in the quote"
        elif verdicts(statement.text) - verdicts(proof):
            reason = "verdict not in the quote"
        # shortcut: a "not" that the sentence leaves out is not caught, add a second reader model in Phase 3
        elif DENIAL.search(statement.text) and not DENIAL.search(proof):
            reason = "a 'not' that is not in the quote"
        else:
            result.kept.append(Kept(statement.text.strip(), good))
            continue
        result.removed.append(Removed(reason))
    return result
