"""Reads what one sentence claims: its numbers, names and verdicts, whether it denies something, and which way it
points. These are plain rules for English. They notice many false sentences and they understand none.
"""

import re
import unicodedata
from decimal import Decimal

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
    "eligible": "eligible|qualify|qualifies|qualified",
    "ineligible": "ineligible",
    "pass": "pass|passes|passed",
    "fail": "fail|fails|failed",
    "satisfy": "satisfy|satisfies|satisfied",
    "violate": "violate|violates|violated|violating",
    "meet": "meet|meets|met",
    "in line": "in line with",
}
# "No later than" and similar words set a limit, they do not deny anything
DENIAL = re.compile(
    r"\b(?:not|never|cannot|none|nobody|nothing|neither|nor|without|no(?! (?:later|longer|more|less|fewer|earlier) than))\b"
    r"|n['’]t\b"
    r"|\b(?:refuse[sd]?|forbid(?:s|den)?|prohibit(?:s|ed)?|banned|excluded|unable)\b",
    re.I,
)
# Two words for amounts that the list above cannot turn into a number
LOOSE = re.compile(r"\b(?:half|quarter|hundred|dozen|twice|double|triple)\b", re.I)
_NEAR = r"\b(?:{}) (?:the )?[£$€]?\d"
OPPOSITES = [
    (re.compile(a, re.I), re.compile(b, re.I))
    for a, b in (
        (
            r"\bmust\b|\bshall\b|\b(?:has|have|need|needs) to\b|\brequired\b",
            r"\bmay\b|\bcan\b|\bcould\b|\boptional\b",
        ),
        (
            r"\bat least\b|\bminimum\b|\bor more\b|\b(?:no|not) (?:less|fewer) than\b|"
            + _NEAR.format("over|above"),
            r"\bat most\b|\bmaximum\b|\bup to\b|\bor (?:less|fewer)\b|\b(?:no|not) more than\b|"
            + _NEAR.format("under|below|within"),
        ),
        (r"\bbefore\b|\bno later than\b|\buntil\b", r"\bafter\b|\bno earlier than\b|\bsince\b"),
        (r"\b(?:larg|high|bigg)est\b", r"\b(?:small|low|few)est\b"),
        (
            r"\bincreas\w+|\br(?:ise[sn]?|ose|ais\w+)\b",
            r"\bdecreas\w+|\breduc\w+|\bf(?:alls?|ell|allen)\b|\bcut\b",
        ),
    )
]
NOT_NEEDED = re.compile(r"\b(?:do|does|did)(?:n['’]t| not) (?:need|have) to\b|\bneed(?:n['’]t| not)\b", re.I)
NEEDED = re.compile(r"\b(?:needs?|ha(?:s|ve)) to\b|\bmust\b", re.I)
SIZES = {"thousand": 1_000, "million": 1_000_000, "billion": 1_000_000_000}
LONGER = {"week": (7, "day"), "year": (12, "month"), "hour": (60, "minute")}
HALF = re.compile(rf"\b(\d+|{'|'.join(UNITS)}) and a half\b", re.I)
# Words of four letters or more that say nothing about the subject
EMPTY = {"about", "also", "been", "does", "each", "every", "from", "have", "here", "into", "must", "only", "shall",
         "some", "such", "than", "that", "their", "them", "then", "there", "these", "they", "this", "those", "were",
         "what", "when", "which", "will", "with", "would", "your"}  # fmt: skip


Quantity = tuple[str, str, frozenset[str]]


def _halves(text: str) -> str:
    text = re.sub(r"\bhalf(?:[\s-]| an )hour\b", "30 minutes", text, flags=re.I)
    return HALF.sub(lambda m: f"{WORD_VALUES.get(m[1].lower(), m[1])}.5", text)


def quantities(text: str) -> set[Quantity]:
    """Each number with its size, such as "million", and its units, such as "£" or "day"."""
    found = set()
    text = _halves(text)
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


def plain(quantity: Quantity) -> tuple[str, frozenset[str]]:
    """The same amount without a size and in the smaller unit: "£15k" is "£15,000" and "3 weeks" is "21 days"."""
    value, size, units = quantity
    amount = Decimal(value) * SIZES.get(size, 1)
    for unit in units & LONGER.keys():
        amount, units = amount * LONGER[unit][0], units - {unit} | {LONGER[unit][1]}
    return f"{amount.normalize():f}", units


def proven(quantity: Quantity, proof: set[Quantity]) -> bool:
    """The proof may leave the unit out, as a table does. It may not have another unit or another size."""
    value, size, units = quantity
    if any(v == value and s == size and (units <= u or not u) for v, s, u in proof):
        return True
    amount, unit = plain(quantity)
    return any(amount == a and (unit <= u or not u) for a, u in map(plain, proof))


def loose_amounts(text: str) -> set[str]:
    return {m[0].lower() for m in LOOSE.finditer(_halves(text))}


def verdicts(text: str) -> set[str]:
    return {
        name for name, words in VERDICTS.items() if re.search(rf"(?<![\w-])(?:{words})(?![\w-])", text, re.I)
    }


def denies(text: str) -> bool:
    return bool(DENIAL.search(text))


def turned_round(text: str, proof: str) -> bool:
    """The sentence says "must" or "at least" where its proof only says "may" or "at most", or the other way."""
    if NOT_NEEDED.search(proof) and NEEDED.search(text) and not NOT_NEEDED.search(text):
        return True
    # "Must not" and "may not" forbid the same thing
    for a, b in OPPOSITES[1:] if denies(text) and denies(proof) else OPPOSITES:
        for one, other in ((a, b), (b, a)):
            if one.search(text) and not other.search(text) and other.search(proof) and not one.search(proof):
                return True
    return False


def names(text: str) -> set[str]:
    """Words with a capital letter, months included. The first word is left out, because it always has one."""
    words = re.findall(r"[^\W\d_]+", text)[1:]
    return {w.lower() for w in words if w[0].isupper() and len(w) > 1}


def subjects(text: str) -> set[str]:
    """The start of each longer word, so that "supplier" and "suppliers" are the same."""
    return {w[:5] for w in re.findall(r"[^\W\d_]{4,}", text.lower()) if w not in EMPTY}


def has_strange_letters(text: str) -> bool:
    """Letters that only look like English ones, and marks that nobody can see."""
    return any(
        unicodedata.category(c) == "Cf"
        or (c.isalpha() and ("LATIN" not in unicodedata.name(c, "") or unicodedata.normalize("NFKC", c) != c))
        for c in text
    )
