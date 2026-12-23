"""Reads what one sentence claims: its numbers, names and verdicts, whether it denies something, and which way it
points. These are plain rules for English. They notice many false sentences and they understand none.
"""

import re
import unicodedata
from decimal import Context, Decimal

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
    r"(?:(?:[\s-]|\b)?(?P<unit>(?:calendar |working |business )?(?:minute|hour|day|week|month|year|mile)s?\b|%|per ?cent\b|pence\b|p\b|pounds?\b|dollars?\b|euros?\b|GBP\b|USD\b|EUR\b))?",
    re.I | re.A,
)
SAME_UNIT = {"bn": "billion", "m": "million", "k": "thousand", "percent": "%", "per cent": "%", "p": "pence", "pounds": "£", "pound": "£",
             "gbp": "£", "dollar": "$", "usd": "$", "euro": "€", "eur": "€",
             "business day": "working day"}  # fmt: skip
# What follows "legal" when it is said about something, and is not part of a name for something
SAID = r"\s*(?:[.,;:!?)]|$)|\s+(?:to|under|in|for|and|or|if|when|unless|because|as|but|since|at|now|today|here|again)\b"
VERDICTS = {
    "comply": "comply|complies|complied|complying|compliant",
    "compliance": "compliance",
    "noncompliant": "non-?compliant|non-?compliance",
    "breach": "breach|breaches|breached|breaching",
    "illegal": "illegal|illegally|unlawful|unlawfully",
    # "It is legal" says what "the legal owner" does not, so the second one cannot prove the first
    "lawful": rf"lawful|lawfully|legally|(?:(?-i:legal)|(?<=\bis )legal|(?<=\bare )legal)(?={SAID})",
    # "Legal advised us" and "legal action" are no verdicts
    "legal": rf"(?-i:legal)(?!{SAID}|\s+(?:action|advice|team|department|fees|costs|claim)\b)",
    "eligible": r"eligible|qualify|qualifies|qualified|qualifying(?=\s+for\b)",
    "qualifying": r"qualifying(?!\s+for\b)",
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
    r"\b(?:not|never|cannot|rather than|none|nobody|nothing|neither|nor|without|no(?! (?:later|longer|more|less|fewer|earlier) than))\b"
    r"|n['’]t\b"
    r"|\b(?:refuse[sd]?|forbid(?:s|den)?|prohibit(?:s|ed)?|banned|excluded|unable)\b",
    re.I,
)
NO_DENIAL = re.compile(
    r"\bnot\b[^,;.]{1,40}\bbut\b|\b(?:not|never)\b(?: \w+){0,3} (?:prevent|stop|exclude|rule out)\b", re.I
)
# Words that deny something without a "not"
HIDDEN_DENIAL = re.compile(
    r"\b(?:free|exempt|too \w+ to|(?:is|are|was|were) down|closed|empty|missing)\b", re.I
)
NOT_MORE = re.compile(r"\b(?:not|never|no)\b(?: \w+){0,3} (?:more|\w{2,}er) than\b", re.I)
A_LIMIT = re.compile(r"\b(?:limit|at most|maximum|up to|within|highest|no more)\b", re.I)
ONLY_IF = re.compile(r"\bonly (?:if|when|after|once|with|some)\b|\b(?:if|when|after|once|with) only\b", re.I)
# Two words for amounts that the list above cannot turn into a number
LOOSE = re.compile(r"\b(?:half|quarter|hundred|dozen|twice|double|triple)\b", re.I)
LARGEST = re.compile(r"\b(?:larg|high|bigg)est\b", re.I)
SMALLEST = re.compile(r"\b(?:small|low|few)est\b", re.I)
NOT_NEEDED = re.compile(r"\b(?:do|does|did)(?:n['’]t| not) (?:need|have) to\b|\bneed(?:n['’]t| not)\b", re.I)
NEEDED = re.compile(r"\b(?:needs?|ha(?:s|ve)) to\b|\bmust\b", re.I)
SIZES = {"thousand": 1_000, "million": 1_000_000, "billion": 1_000_000_000}
LONGER = {"week": (7, "day"), "year": (12, "month"), "hour": (60, "minute")}
HALF = re.compile(rf"\b(\d+|{'|'.join(UNITS)}) and a half\b", re.I)
# "Under 18 may not" is no date, so May needs its capital letter
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
_MONTH = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|(?-i:May|MAY)|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
WHOLE_DATE = re.compile(
    r"\b(?P<y>\d{4})-(?P<m>\d\d)-(?P<d>\d\d)\b"
    rf"|\b(?P<day>\d{{1,2}})(?:st|nd|rd|th)? (?:of )?(?P<month>{_MONTH})\b,?(?: (?P<year>\d{{4}}))?"
    rf"|\b(?P<first>{_MONTH}) (?P<second>\d{{1,2}})(?:st|nd|rd|th)?\b,?(?: (?P<last>\d{{4}}))?"
    r"|\b(?P<e>\d{1,2})[/.](?P<n>\d{1,2})[/.](?P<z>\d{4}|\d\d)\b",
    re.I,
)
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
    # With room for every digit, or two very long numbers are rounded to the same one
    exact = Context(prec=len(value) + 12)
    amount = exact.multiply(Decimal(value), SIZES.get(size, 1))
    for unit in units & LONGER.keys():
        amount, units = exact.multiply(amount, LONGER[unit][0]), units - {unit} | {LONGER[unit][1]}
    return f"{amount.normalize(exact):f}", units


def proven(quantity: Quantity, proof: set[Quantity]) -> bool:
    """The proof may leave the unit out, as a table does. It may not have another unit or another size."""
    value, size, units = quantity
    if any(v == value and s == size and (units <= u or not u) for v, s, u in proof):
        return True
    amount, unit = plain(quantity)
    return any(amount == a and (unit <= u or not u) for a, u in map(plain, proof))


def below_zero(text: str) -> set[str]:
    """The amounts with a minus sign. A dash between two numbers or at the start of a list item is not one."""
    return {
        plain(q)[0]
        for m in re.finditer(
            r"(?:(?<![\w%.,)\]])[-−–](?=[£$€]?\d)|(?<=[£$€])[-−–]|\bminus )[£$€]?\d[\d,.]*", text
        )
        for q in quantities(m[0])
    }


def whole_dates(text: str) -> set[tuple[int, ...]]:
    """Dates with a day and a month, as (month, day) or (month, day, year). "03/04" is read as 3 April."""
    found = set()
    for m in WHOLE_DATE.finditer(text):
        month = m["m"] or m["month"] or m["first"] or m["n"]
        number = int(month) if month.isdigit() else MONTHS.index(month[:3].lower()) + 1
        day, year = m["d"] or m["day"] or m["second"] or m["e"], m["y"] or m["year"] or m["last"] or m["z"]
        # A short year is one of this century
        found.add((number, int(day), *([int(year) if len(year) == 4 else 2000 + int(year)] if year else [])))
    return found


def loose_amounts(text: str) -> set[str]:
    return {m[0].lower() for m in LOOSE.finditer(_halves(text))}


def verdicts(text: str) -> set[str]:
    return {
        name for name, words in VERDICTS.items() if re.search(rf"(?<![\w-])(?:{words})(?![\w-])", text, re.I)
    }


def denies(text: str) -> bool:
    return bool(DENIAL.search(text))


def adds_denial(text: str, source: str) -> bool:
    """ "Do not visit but stay at home" says no more than "stay at home", and "does not prevent" is no denial."""
    return denies(NO_DENIAL.sub(" ", text)) and not denies(source) and not HIDDEN_DENIAL.search(source)


def drops_denial(text: str, source: str) -> bool:
    """ "Only when it is dry" can be right for "not when it rains", and "at most 5" for "not more than 5"."""
    hidden = HIDDEN_DENIAL.search(text)
    # "Not free" does not become true as "free"
    if denies(text) or ONLY_IF.search(text) or (hidden and hidden[0].lower() not in source.lower()):
        return False
    if A_LIMIT.search(text):
        source = NOT_MORE.sub(" ", source)
    # What follows "and" is a statement of its own. The sentence may leave it out when it says nothing about it.
    return any(denies(p) and subjects(p) & subjects(text) for p in re.split(r"\s+and\s+|;\s", source)) or (
        denies(re.split(r"\s+and\s+|;\s", source)[0])
    )


def turned_round(text: str, proof: str) -> bool:
    """The sentence says "must" for "need not", or "largest" for "smallest". The rest is in `turns_direction`."""
    if NOT_NEEDED.search(proof) and NEEDED.search(text) and not NOT_NEEDED.search(text):
        return True
    return any(
        one.search(text) and not other.search(text) and other.search(proof) and not one.search(proof)
        for one, other in ((LARGEST, SMALLEST), (SMALLEST, LARGEST))
    )


def names(text: str) -> set[str]:
    """Words with a capital letter. The first word is left out, because it always has one. So is a month in a whole
    date, because dates are compared on their own."""
    words = re.findall(r"[^\W\d_]+", WHOLE_DATE.sub(" x ", text))[1:]
    return {w.lower() for w in words if w[0].isupper() and len(w) > 1}


def subjects(text: str) -> set[str]:
    """The start of each longer word, so that "supplier" and "suppliers" are the same."""
    return {w[:5] for w in re.findall(r"[^\W\d_]{4,}", text.lower()) if w not in EMPTY}


def has_strange_letters(text: str) -> bool:
    """Letters and digits that only look like English ones, and marks that nobody can see."""
    return any(
        unicodedata.category(c) == "Cf"
        or (c.isalpha() and ("LATIN" not in unicodedata.name(c, "") or unicodedata.normalize("NFKC", c) != c))
        or (c.isdecimal() and not c.isascii())
        for c in text
    )
