"""Takes the plain facts out of a passage: amounts, percentages, lengths of time, dates, counts and duties.

A fact is a place in the text and never a new sentence, so it can always be shown in the words of the document.
"""

import re
from datetime import date
from typing import Literal, NamedTuple

from stet.answer.claims import TENS, UNITS, WORD_VALUES, below_zero, plain, quantities
from stet.answer.sentences import sentences

Kind = Literal["money", "percentage", "duration", "date", "number", "duty"]
MONTHS = {
    name: n
    for n, name in enumerate(
        [
            "january",
            "february",
            "march",
            "april",
            "may",
            "june",
            "july",
            "august",
            "september",
            "october",
            "november",
            "december",
        ],
        1,
    )
}
DATE = re.compile(
    rf"\b(?:(\d{{1,2}})(?:st|nd|rd|th)? (?:of )?)?({'|'.join(MONTHS)}) (\d{{4}})\b"
    r"|\b(\d{4})-(\d{2})-(\d{2})\b|\b(\d{1,2})/(\d{1,2})/(\d{4})\b",
    re.I | re.A,
)
FROM = re.compile(r"\b(?:from|effective|as of|starting|commencing)(?: on)?\s+$", re.I)
# "The price will rise in March 2027"
CHANGES_IN = re.compile(
    r"\bwill (?:be|become|change|start|begin|rise|fall|drop|increase|decrease|go (?:up|down))\b.*\bin\s+$",
    re.I,
)
UNTIL = re.compile(r"\b(?:until|till)(?: and including)?\s+$", re.I)
YEAR = re.compile(r"\b(?:by|in|to|until|from|since) ((?:19|20)\d\d)\b", re.I | re.A)
ADDRESS = re.compile(r"\S*(?:://|www\.|%[0-9A-F]{2})\S*")
CLOCK = re.compile(r"\b\d{1,2}(?:[:.]\d{2})? ?[ap]\.?m\b", re.I)
TIME = {"minute", "hour", "day", "month", "week", "year", "working day"}
# "1.", "(1)", "1.2 Title" and "1 - ", but not "30 days are allowed"
NUMBERING = re.compile(r"^\s*(?:\(?\d+(?:\.\d+)*[.)]\s+|\d+(?:\.\d+)+\s+(?=[A-Z])|\d+ [-–] )")
# A number is worth keeping when it counts something: "14 rail depots", but not "section 12" or "note 02/20"
COUNTED = re.compile(
    rf"(?<![\w/.,£$€-])(?P<number>\d+(?:,\d{{3}})*(?:\.\d+)?|{'|'.join(WORD_VALUES)}) "
    r"(?:(?!and |or |to |of |in |for |the |is |are |was |has |months? |weeks? |days? |years? )[a-z][a-z-]* ){0,2}?"
    r"(?P<what>people|staff|children|[a-z]{3,}[^su\W\d_]s)\b(?!:)"
)
FREE = re.compile(
    r"(?<!not )(?<!never )(?<!no longer )\bfree of charge\b|\b(?:no|without)(?: (?:extra|additional|further))? (?:charge|fare|fee|cost)\b",
    re.I,
)
WEIGHT = re.compile(r"(?<![\w.,-])(\d+(?:,\d{3})*(?:\.\d+)?) ?(?:kg|kilos?|kilograms?)\b ?", re.I)
# The words in front of a number that is a name: "section 12 tells suppliers"
NAMED = re.compile(
    r"\b(?:sections?|regulations?|articles?|annex(?:es)?|parts?|paragraphs?|schedules?|clauses?|pages?|notes?|versions?"
    r"|tables?|lots?|steps?|questions?|figures?|chapters?|stages?|phases?|numbers?|no\.?|appendix|rules?|forms?|levels?"
    r"|groups?|acts?|tiers?|scopes?|(?-i:[A-Z]{2,}))(?: \d+,?)*(?: and)? $",
    re.I,
)
VERB = {
    "applies",
    "lists",
    "provides",
    "requires",
    "sets",
    "tells",
    "includes",
    "contains",
    "states",
    "does",
    "says",
}
# "Do not need to", "may not be possible" and "should not" neither order nor forbid anything
NO_DUTY = re.compile(
    r"\b(?:do|does|did)(?: not|n['’]t) (?:need|have) to\b|\b(?:not required to|need not|may not|should not|cannot be)\b",
    re.I,
)
DUTY = (
    (
        re.compile(r"\b(?:must|shall) not\b|\bcannot\b|\bnever\b|\bnot (?:allowed|permitted)\b", re.I),
        "must not",
    ),
    (re.compile(r"\bmust\b|\bshall\b|\bneeds? to\b|\bhas to\b|\bhave to\b|\brequired to\b", re.I), "must"),
    # Something is allowed or possible. Small letters only, because May is also a month.
    (re.compile(r"\bmay\b|\bcan\b"), "may"),
)


SMALL = rf"(?:(?:{'|'.join(TENS)})(?:[ -](?:{'|'.join(UNITS[:9])}))?|{'|'.join(UNITS)})"
HUNDREDS = re.compile(rf"\b(a|{SMALL}) hundred(?:(?: and)? ({SMALL})(?! hundred))?\b", re.I)
THOUSANDS = re.compile(
    rf"\b(a|{SMALL}|\d+) thousand(?: and)? (\d{{1,3}}|{SMALL})\b(?! (?:hundred|thousand))", re.I
)


class Fact(NamedTuple):
    kind: Kind
    # The amounts in a form that can be compared: "£15k" and "£15,000" are both "15000 £"
    amounts: tuple[str, ...]
    start: int
    end: int


def dates(text: str) -> list[str]:
    """Each date as 2026-01-31, or as 2026-01 or 2026 when the text gives no more. A day that no calendar has is left
    out."""
    found = []
    for m in DATE.finditer(text):
        day, month, year, y, mo, d, d2, mo2, y2 = m.groups()
        try:
            exact = date(
                int(year or y or y2),
                MONTHS[month.lower()] if month else int(mo or mo2),
                int(day or d or d2 or 1),
            )
        except ValueError:
            continue
        found.append(exact.isoformat() if day or not month else f"{exact:%Y-%m}")
    return found + YEAR.findall(DATE.sub(" ", text))


def first_day(sentence: str, words: re.Pattern[str] = FROM) -> date | None:
    """The day after "from", or after `words`. Another date in the sentence can be the day on which something was
    issued. A month alone starts on its first day. When it ends something, nobody knows on which day."""
    starts = words is FROM
    days = {
        d if len(d) == 10 else f"{d}-01"
        for m in DATE.finditer(sentence)
        if words.search(before := sentence[: m.start()]) or (starts and CHANGES_IN.search(before))
        for d in dates(m[0])
        if len(d) == 10 or starts
    }
    return date.fromisoformat(days.pop()) if len(days) == 1 else None


def _value(words: str | None) -> int:
    parts = re.split(r"[ -]", (words or "").lower())
    return sum(int(w) if w.isdigit() else WORD_VALUES.get(w, w == "a") for w in parts)


def _in_digits(text: str) -> str:
    """ "One hundred and twenty days" as "120 days". Without this only the "twenty days" would be read."""
    text = re.sub(r"\ba fortnight\b", "14 days", text, flags=re.I)
    text = HUNDREDS.sub(lambda m: str(100 * _value(m[1]) + _value(m[2])), text)
    return THOUSANDS.sub(lambda m: str(1000 * _value(m[1]) + _value(m[2])), text)


def _kind(units: frozenset[str]) -> Kind | None:
    if units & {"£", "$", "€", "pence"}:
        return "money"
    if "%" in units:
        return "percentage"
    return "duration" if units & TIME else None


def _counts(text: str) -> set[str]:
    found = {f"{plain((m[1].replace(',', ''), '', frozenset()))[0]} kg" for m in WEIGHT.finditer(text)}
    for m in COUNTED.finditer(text := WEIGHT.sub("", text)):
        what, value = m["what"], m["number"].replace(",", "")
        if what in VERB or NAMED.search(text[: m.start()]) or re.fullmatch(r"(?:19|20)\d\d", value):
            continue
        if what.removesuffix("s") not in TIME | {"pound", "mile"}:
            found.add(f"{WORD_VALUES.get(value.lower(), value)} {what}")
    return found


def facts(body: str) -> list[Fact]:
    found = []
    for start, end in sentences(body):
        text = _in_digits(ADDRESS.sub(" ", NUMBERING.sub("", body[start:end])))
        if "£" in text:
            text = re.sub(r"£\d{1,3}(?:, \d{3})+\b", lambda m: m[0].replace(" ", ""), text)
        by_kind: dict[Kind, set[str]] = {}
        if days := dates(text):
            by_kind["date"] = set(days)
        rest = CLOCK.sub(" ", YEAR.sub(" ", DATE.sub(" ", text)))
        # shortcut: "from -5% to 5%" keeps only the negative one, read each amount at its place when that matters
        negative = below_zero(rest)
        for quantity in quantities(rest):
            value, units = plain(quantity)
            if plain((quantity[0], "", frozenset()))[0] in negative:
                value = f"-{value}"
            if "£" in units:
                units = frozenset({"£"})  # "£5m p.a." is not in pence
            if kind := _kind(units):
                by_kind.setdefault(kind, set()).add(" ".join([value, *sorted(units)]))
        if "money" not in by_kind and FREE.search(rest):
            by_kind["money"] = {"0 £"}
        if counts := _counts(rest):
            by_kind["number"] = counts
        orders = NO_DUTY.sub(" ", rest)
        if duty := next((name for words, name in DUTY if words.search(orders)), None):
            by_kind["duty"] = {duty}
        found += [Fact(kind, tuple(sorted(amounts)), start, end) for kind, amounts in by_kind.items()]
    return found
