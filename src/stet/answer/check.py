"""Checks every sentence the model wrote against the documents, without using a model.

A sentence is kept only when all of these hold:
1. It has a quote, and every quote is in the passage it names, word for word.
2. Every number in it is also in one of its quotes or in the title of the document, and has the same unit there.
   A number that is only in the question does not count, because the question may be wrong.
3. It gives no verdict, such as "you comply", unless a quote uses that word.
4. It has no "not" or "never" unless a quote has one too.

This proves that the words exist. It does not prove that the sentence reads them correctly, so the page
always shows the quote next to the sentence.
"""

import re
from dataclasses import dataclass, field

from stet.answer.draft import Draft

SAME = ("'‘’ʼ`´", '"“”„', "-‐‑‒–—−")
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
# A number, with the currency in front of it and the word after it that gives it a size or a unit
QUANTITY = re.compile(
    r"(?P<money>[£$€]\s?)?(?:(?P<digits>\d+(?:,\d{3})*(?:\.\d+)?)"
    rf"|\b(?P<tens>{'|'.join(TENS)})(?:[\s-](?P<rest>{'|'.join(UNITS[:9])}))?\b|\b(?P<word>{'|'.join(UNITS)})\b)"
    r"(?:[\s-]?(?P<size>million|billion|thousand|bn|m|k)\b)?"
    r"(?:(?:[\s-]|\b)?(?P<unit>(?:calendar |working |business )?(?:minute|hour|day|week|month|year|mile)s?\b|%|per ?cent\b|pence\b|p\b|pounds?\b))?",
    re.I | re.A,
)
SAME_UNIT = {"bn": "billion", "m": "million", "k": "thousand", "percent": "%", "per cent": "%", "p": "pence", "pounds": "£", "pound": "£",
             "business day": "working day"}  # fmt: skip
VERDICTS = {
    "comply": "comply|complies|complied|complying|compliant",
    "compliance": "compliance",
    "noncompliant": "non-?compliant|non-?compliance",
    "breach": "breach|breaches|breached|breaching",
    "illegal": "illegal|illegally|unlawful|unlawfully",
    "lawful": "lawful|lawfully|legal|legally",
    "eligible": "eligible",
    "ineligible": "ineligible",
    "pass": "pass|passes|passed",
    "fail": "fail|fails|failed",
}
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


Quantity = tuple[str, str, frozenset[str]]


def quantities(text: str) -> set[Quantity]:
    """Each number with its size, such as "million", and its units, such as "£" or "day"."""
    found = set()
    for m in QUANTITY.finditer(text):
        unit = " ".join((m["unit"] or "").lower().split()).removeprefix("calendar ")
        unit = SAME_UNIT.get(unit, SAME_UNIT.get(unit.removesuffix("s"), unit.removesuffix("s")))
        if m["word"] and m["word"].lower() == "one" and not (unit or m["size"]):
            continue  # mostly used as an ordinary word
        value = (m["digits"] or "").replace(",", "") or str(
            WORD_VALUES[(m["tens"] or m["word"]).lower()]
            + (WORD_VALUES[m["rest"].lower()] if m["rest"] else 0)
        )
        size = (m["size"] or "").lower()
        found.add(
            (value, SAME_UNIT.get(size, size), frozenset(filter(None, ((m["money"] or "").strip(), unit))))
        )
    return found


def proven(quantity: Quantity, proof: set[Quantity]) -> bool:
    """The proof may leave the unit out, as a table does. It may not have another unit or another size."""
    value, size, units = quantity
    return any(v == value and s == size and (units <= u or not u) for v, s, u in proof)


def verdicts(text: str) -> set[str]:
    return {
        name for name, words in VERDICTS.items() if re.search(rf"(?<![\w-])(?:{words})(?![\w-])", text, re.I)
    }


def check(draft: Draft, sources: list[tuple[str, str]]) -> Checked:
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
        known = quantities(f"{proof} | {titles}")
        unproven = [q for q in quantities(statement.text) if not proven(q, known)]
        if not quotes:
            reason = "no quote"
        elif len(good) < len(quotes):
            reason = "quote not found"
        elif unproven:
            reason = "number not in the quote"
        elif verdicts(statement.text) - verdicts(proof):
            reason = "verdict not in the quote"
        elif DENIAL.search(statement.text) and not DENIAL.search(proof):
            reason = "a 'not' that is not in the quote"
        elif DENIAL.search(proof) and not DENIAL.search(statement.text):
            reason = "a 'not' in the quote is missing"
        elif re.search(r"[.!?]\s+[A-Z]", statement.text.strip()):
            reason = "more than one sentence"
        # shortcut: a true quote with a sentence that says something else in ordinary words is not caught, add a
        # second model that compares the two in Phase 3
        else:
            result.kept.append(Kept(statement.text.strip(), good))
            continue
        result.removed.append(Removed(reason))
    return result
