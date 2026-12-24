"""Works out one sum from two figures that stand in the text, without a model and without a database.

A model says which two figures belong together. It never gives the result. Code reads each figure in its own words,
and refuses the sum when a figure is not there as a whole, when a word beside it makes it something else ("up to £50"),
or when the two do not fit. The arithmetic is exact and nothing is rounded. What code cannot see is whether these are
the right two figures for the question, so the page always shows the working.
"""

import re
from decimal import Context, Decimal, Inexact
from typing import Literal, NamedTuple, get_args

from stet.answer.claims import (
    LONGER,
    QUANTITY,
    SAME_UNIT,
    SIZES,
    TENS,
    UNITS,
    WHOLE_DATE,
    WORD_VALUES,
)
from stet.answer.compare import root

Do = Literal["plus", "minus", "times", "percent of", "less percent", "before", "after"]
EXACT = Context(prec=40, traps=[Inexact])
DAY = 24 * 60
SIGN = {"plus": "+", "minus": "−", "times": "×"}
# A figure is whole when nothing in front of it or behind it makes it longer, or a part of a code or of a range
WHOLE_BEFORE = r"(?<![\w/#@_+~<>≤≥£$€.\-‐‑–−])(?<!\d[,:])(?<!\d [-–−] )"
WHOLE_AFTER = r"(?!\w|/\d|[.,:]\d|\s?[-–−]\s?[£$€]?\d|\+)"
A_RANGE = rf"(?:\d|\b(?:{'|'.join(UNITS)}))%?"
# "Rose from £10 to £12" gives two whole figures, and "takes from 10 to 12 minutes" gives a range
MOVED = re.compile(
    r"\b(?:rose|risen|rises?|rising|rais\w+|increas\w+|grew|grown|went|goes|fell|fallen|falls?|dropp?\w*|cut|reduc\w+"
    r"|chang\w+|moved?|up|down)\b[^.;\n]{0,40}\bfrom (?:[£$€]?\d[\d.,]*%?(?: \w+)? to )?$",
    re.I,
)
# With one of these in front, or the ones below behind it, the figure is a limit, a guess or a part of a longer one
CHANGED = re.compile(
    r"(?:\b(?:up to|(?:more|less|fewer|later|earlier|longer|shorter|greater|higher|lower|other) than|at (?:least|most)"
    r"|over|under|above|below|about|around|approximately|approx\.?|roughly|nearly|almost|some|circa|between|within|not"
    r"|exceed(?:s|ed|ing)?|(?:max|min)imum(?: of)?|estimated(?: at)?|minus|hundred(?: and)?|thousand and|and a|in every|half|quarters? of"
    rf"|as (?:much|many|little|few) as|{'|'.join(TENS)})|{A_RANGE} (?:to|and|or))[:\s]*$",
    re.I,
)
CHANGED_BEHIND = re.compile(
    r"\s*(?:,\s*)?(?:or (?:more|less|fewer|over|under|above|below|so|longer|earlier|later)\b|and (?:over|above|under|a half)\b"
    r"|at (?:least|most)\b|hundred\b|dozen\b|thirds?\b|quarters\b|fifths?\b|tenths?\b|(?:\w+ )?(?:to|or) [£$€]?\d)",
    re.I,
)
# "Clause 4", "Version 3" and "ISO 9001" are names and not amounts
A_NAME = re.compile(
    r"(?:(?-i:\b[A-Z][A-Z\d]+)|\b(?:version|issue|edition|clause|section|paragraph|para|page|rule|regulation|article|part|lot|step"
    r"|table|figure|appendix|annex|schedule|chapter|number|nos?|ref(?:erence)?|room|route|class|level|january|february|march"
    r"|april|may|june|july|august|september|october|november|december))\.?\s*$",
    re.I,
)
NUMBERED = re.compile(r"(?:^|\n)\s*\(?$")
CLOCK = re.compile(
    r"(?P<h>[01]?\d|2[0-3])(?:(?P<sep>[:.])(?P<m>[0-5]\d))?(?P<space>\s?)(?P<half>[ap])\.?m\b\.?"
    r"|(?P<h24>[01]?\d|2[0-3])(?P<sep24>[:.])(?P<m24>[0-5]\d)|(?P<word>noon|midday|midnight)",
    re.I,
)
SHARE = re.compile(r"(?:a |one )?(half)|(?:a|one) quarter", re.I)
# "Half an hour" and "a quarter past" are no shares
NO_SHARE = re.compile(
    r"[\s-]*(?:(?:of )?an?\b|hour|day|week|month|year|term|time|way|past|to\b|dozen|million|\d)", re.I
)
PART_OF_TIME = re.compile(r"\b(?:first|second|last|next|other|each|every|per|this|and a) $", re.I)
HOUR = re.compile(r"(?:an?|one) ((?:minute|hour|day|week|month|year)s?)", re.I)
HALF_HOUR = re.compile(r"(?:a )?half(?:[\s-]| an )hour", re.I)
HALVES = re.compile(rf"(\d+|{'|'.join(UNITS)}) and a half (\w+)", re.I)
HOURS_AND_MINUTES = re.compile(r"(\S+) hours?,?(?: and)? (\S+) minutes?", re.I)
RATE = re.compile(
    r"\s*(?:/\s?|(?:per|an?|for each|for every|each|every|(?:[a-z]+ ){1,3}per)\s+)([a-z]+(?: [a-z]+)?)", re.I
)
RATES = {"hourly": "hour", "daily": "day", "weekly": "week", "monthly": "month", "yearly": "year", "annual": "year"}  # fmt: skip
# "£12.50", and not "£3.2 million"
PENCE = re.compile(rf"\.\d\d(?!\d| ?(?:{'|'.join(SIZES)})\b)", re.I)
PEOPLE = {"person", "people", "head"}
LENGTHS = {"minute", "hour", "day", "working day", "week", "month", "year"}
# The words behind a number that name what it counts end here
ENDS = re.compile(
    r"\b(?:in|on|at|to|of|for|from|with|by|per|an?|the|and|or|but|than|that|which|who|is|are|was|were|be|can|could|may|might"
    r"|must|will|would|should|have|has|had|left|during|each|every|aboard|only|more|less|fewer|not|no|if|when|as|so|there|here"
    r"|before|after|until|over|under|out|up|then|now|(?<=\w )\w+ing)\b",
    re.I,
)  # fmt: skip


class Refused(Exception):
    pass


class Amount(NamedTuple):
    kind: Literal["money", "share", "clock", "length", "count"]
    value: Decimal
    # The figure as it stands in the text, with its unit
    shown: str
    # "£", the unit of a length of time, or the words for what is counted
    unit: str = ""
    # What a rate is for, such as "hour" in "£12 per hour"
    per: str = ""


class Result(NamedTuple):
    # The result with its unit, and the whole line for the page. Both are empty when the sum is refused.
    text: str = ""
    working: str = ""
    refused: str = ""


def work_out(do: str, first: str, second: str, first_words: str, second_words: str) -> Result:
    """`first` and `second` are the figures as they stand in `first_words` and `second_words`, the words of a document
    or of the question."""
    try:
        if do not in get_args(Do):
            raise Refused("no such operation")
        one, other = _read(first, first_words, do), _read(second, second_words, do)
        text, line = _SUMS.get(do, _count)(do, one, other)
        return Result(text, f"{line} = {text}")
    except Refused as why:
        return Result(refused=str(why))
    except Inexact:
        return Result(refused="the number is too long")


def _read(figure: str, words: str, do: str) -> Amount:
    figure, words = " ".join(figure.split()), re.sub(r"[^\S\n]+", " ", words)
    if not re.search(r"\w", figure):
        raise Refused("there is no figure")
    lines = r"\s+".join(map(re.escape, figure.split()))
    places = [m.span() for m in re.finditer(rf"{WHOLE_BEFORE}(?:[£$€]\s?)?{lines}{WHOLE_AFTER}", words, re.I)]
    if not places:
        raise Refused("a figure does not stand in its words as a whole")
    read = [_amount(words, a, b, do) for a, b in places]
    if any(amount != read[0] for amount in read):
        raise Refused("the figure stands there more than once with another meaning")
    return read[0]


def _amount(words: str, start: int, end: int, do: str) -> Amount:
    # A line can break anywhere in a sentence. Only a rule number and the name of a column need the start of a line.
    flat = words.replace("\n", " ")
    before, piece, behind = flat[:start], flat[start:end], flat[end:]
    lowest = piece[0] in "£$€" and re.search(r"\bfrom $", before, re.I)
    if not MOVED.search(before) and (lowest or CHANGED.search(before) or CHANGED_BEHIND.match(behind)):
        raise Refused("a word beside a figure makes it a limit, a guess or a part of another one")
    if any(m.start() < end and start < m.end() for m in WHOLE_DATE.finditer(flat)):
        raise Refused("a figure is a part of a date")
    if (clock := CLOCK.fullmatch(piece)) and not re.match(r"\s*(?:hours|minutes|metres|%|per ?cent)", behind):
        # "16.40" can be a time or a number, and only these two show which one it is
        if clock["sep24"] == "." and do not in ("before", "after"):
            raise Refused("it is not clear if a figure is a time")
        return Amount("clock", Decimal(_minutes(clock)), piece)
    if share := SHARE.fullmatch(piece):
        other_quarter = not share[1] and not re.match(r" (?:of|off)\b", behind)
        if other_quarter or NO_SHARE.match(behind) or PART_OF_TIME.search(before):
            raise Refused("it is not clear what a half or a quarter is")
        return Amount("share", Decimal(50 if share[1] else 25), piece, "%")
    if HALF_HOUR.fullmatch(piece):
        return Amount("length", Decimal(30), piece, "minute")
    if both := HOURS_AND_MINUTES.fullmatch(piece):
        hours, minutes = (_number(part) for part in both.groups())
        return Amount("length", hours * 60 + minutes, piece, "minute")
    told = HOUR.sub(r"1 \1", HALVES.sub(lambda m: f"{WORD_VALUES.get(m[1].lower(), m[1])}.5 {m[2]}", piece))
    found = QUANTITY.match(told)
    # What is left is a second number, or the end of "1st"
    if not found or re.search(r"^\w|\d", told[found.end() :]):
        raise Refused("a figure is not one number")
    # The unit can stand just behind the figure that was given. A size, such as "million", would change it.
    rest = QUANTITY.match(flat, start) if told == piece else None
    if rest and (rest["size"] or "") != (found["size"] or ""):
        raise Refused("a figure is a part of a larger one")
    if rest and rest["unit"] and rest.end() > end:
        end, found = rest.end(), rest
        told = piece = flat[start:end]
    if re.match(r",? (?:and )?\S+ minutes?\b", flat[end:]) and re.fullmatch(
        "hours?", found["unit"] or "", re.I
    ):
        raise Refused("a figure is a part of a longer time")
    return _with_unit(found, told[found.end() :] + words[end:], piece, words[:start])


def _with_unit(found: re.Match[str], behind: str, shown: str, before: str) -> Amount:
    value = _number(found["digits"] or found["word"] or f"{found['tens']} {found['rest'] or ''}")
    size = (found["size"] or "").lower()
    value = EXACT.multiply(value, SIZES.get(SAME_UNIT.get(size, size), 1))
    unit = " ".join((found["unit"] or "").lower().split()).removeprefix("calendar ").removesuffix("s")
    unit = SAME_UNIT.get(unit, unit)
    money = (found["money"] or "").strip()
    rate = RATE.match(behind)
    per = _phrase(rate[1]) if rate else ""
    if unit in LENGTHS:
        return Amount("length", value, shown, unit, per)
    if unit == "%":
        return Amount("share", value, shown, "%")
    if money or unit in ("£", "$", "€", "pence"):
        value = EXACT.divide(value, 100) if unit == "pence" else value
        per = per or next((RATES[w] for w in re.findall(r"\w+", before.lower()) if w in RATES), "")
        return Amount("money", value, shown, money or ("£" if unit == "pence" else unit), per)
    digits = found["digits"] or ""
    numbered = NUMBERED.search(before) and re.match(r"[.)]? [A-Z]", behind)
    if size in ("m", "k") or A_NAME.search(before) or numbered:
        raise Refused("a figure is the name or the number of something")
    if re.fullmatch(r"(?:19|20)\d\d", digits):
        raise Refused("a figure looks like a year")
    return Amount("count", value, shown, unit or _noun(behind) or _label(before), per)


def _number(text: str) -> Decimal:
    text = text.lower().replace(",", "").strip()
    if re.fullmatch(r"\d+(?:\.\d+)?", text):
        return EXACT.plus(Decimal(text))
    parts = re.split(r"[\s-]+", text)
    if not all(p in WORD_VALUES for p in parts):
        raise Refused("a figure is not one number")
    return Decimal(sum(WORD_VALUES[p] for p in parts))


def _noun(behind: str) -> str:
    """What is counted, such as "foot passengers". A word with a capital letter is a name and ends it."""
    words = re.match(r"(?:[ -][a-z][a-z'’]*){1,4}", behind)
    return _phrase(words[0]) if words else ""


def _phrase(words: str) -> str:
    return " ".join(ENDS.split(words.replace("-", " ").lower())[0].split())


def _key(word: str) -> str:
    return root(word.removesuffix("s"))


def _label(before: str) -> str:
    """The name of the column in a row of a table, such as "summer limit: 94"."""
    label = re.search(r"(?:^|[;\n])\s*([^:;\n]{1,40}): $", before)
    return label[1].lower() if label else ""


def _minutes(clock: re.Match[str]) -> int:
    if clock["word"]:
        return 0 if clock["word"].lower() == "midnight" else 720
    hour, minute = int(clock["h"] or clock["h24"]), int(clock["m"] or clock["m24"] or 0)
    if clock["half"]:
        if not 1 <= hour <= 12:
            raise Refused("a figure is not a time of day")
        hour = hour % 12 + 12 * (clock["half"].lower() == "p")
    return hour * 60 + minute


def _same(one: Amount, other: Amount) -> tuple[Decimal, Decimal, str]:
    """Both values in one unit, or a refusal."""
    if one.kind != other.kind:
        raise Refused("the two figures are not of the same kind")
    if one.per and other.per and not _fits(one.per, other.per):
        raise Refused("the two figures are for different things")
    if one.kind == "count":
        return one.value, other.value, _shared(one, other)
    if one.unit == other.unit:
        return one.value, other.value, one.unit
    if one.kind == "length":
        (a, small), (b, other_small) = _smaller(one), _smaller(other)
        if small == other_small:
            return a, b, small
    raise Refused("the units do not fit")


def _smaller(amount: Amount) -> tuple[Decimal, str]:
    many, unit = LONGER.get(amount.unit, (1, amount.unit))
    return EXACT.multiply(amount.value, many), unit


def _shared(one: Amount, other: Amount) -> str:
    """What both of them count, or nothing when one of them does not say it."""
    a, b = one.unit.split(), other.unit.split()
    if not a or not b:
        return ""
    for word in reversed(a):
        same = next((w for w in b if _key(w) == _key(word)), None)
        if same and (word == a[-1] or same == b[-1]):
            # The word as it stands beside a number that is not one
            return next((w for w, x in ((word, one), (same, other)) if x.value != 1), "")
    raise Refused("the units do not fit")


def _fits(per: str, counted: str) -> bool:
    each, things = {_key(w) for w in per.split()}, {_key(w) for w in counted.split()}
    return bool(each & things or (each & {_key(p) for p in PEOPLE} and not things & LENGTHS))


def _count(do: str, one: Amount, other: Amount) -> tuple[str, str]:
    line = f"{one.shown} {SIGN[do]} {other.shown}"
    if one.kind == other.kind == "clock" and do == "minus":
        if one.value <= other.value:
            raise Refused("the first time is not after the second one")
        return _told(EXACT.subtract(one.value, other.value), "length", "minute"), line
    if "clock" in (one.kind, other.kind):
        raise Refused("a time of day does not fit this operation")
    a, b, unit = _same(one, other)
    result = EXACT.add(a, b) if do == "plus" else EXACT.subtract(a, b)
    pence = one.kind == "money" and any(PENCE.search(x.shown) for x in (one, other))
    if one.kind == "share" and do == "minus":
        return f"{_plain(result)} percentage points", line
    return _told(result, one.kind, unit, pence), line


def _times(do: str, one: Amount, other: Amount) -> tuple[str, str]:
    if "share" in (one.kind, other.kind):
        return _part("percent of", one, other)
    line = f"{one.shown} × {other.shown}"
    # The rate or the amount first, then how many
    if other.kind == "money" or (
        one.kind == "count" and (other.kind == "length" or (other.per and not one.per))
    ):
        one, other = other, one
    if one.kind == "money" and other.kind == "length":
        if one.per != other.unit:
            raise Refused("the rate is not for this unit of time")
    elif one.kind not in ("money", "length", "count") or other.kind != "count":
        raise Refused("these two cannot be multiplied")
    elif one.per and other.unit and not _fits(one.per, other.unit):
        raise Refused("the rate is for something else")
    unit = one.unit if one.kind != "count" or one.per or not other.unit else "" if one.unit else other.unit
    if one.kind == "count":
        unit = unit.split()[-1] if unit and other.value != 1 != one.value else ""
    return _told(EXACT.multiply(one.value, other.value), one.kind, unit, bool(PENCE.search(one.shown))), line


def _part(do: str, one: Amount, other: Amount) -> tuple[str, str]:
    share, whole = (one, other) if one.kind == "share" else (other, one)
    if share.kind != "share" or whole.kind not in ("money", "length", "count"):
        raise Refused("this needs one share and one amount")
    if do == "less percent" and share.value > 100:
        raise Refused("nothing can be more than 100% less")
    percent = share.value if do == "percent of" else 100 - share.value
    result = EXACT.divide(EXACT.multiply(whole.value, percent), 100)
    line = f"{share.shown} of {whole.shown}" if do == "percent of" else f"{whole.shown} less {share.shown}"
    unit = whole.unit.split()[-1] if whole.kind == "count" and whole.unit and whole.value != 1 else whole.unit
    return _told(result, whole.kind, unit, bool(PENCE.search(whole.shown))), line


def _moved(do: str, one: Amount, other: Amount) -> tuple[str, str]:
    clock, length = (one, other) if one.kind == "clock" else (other, one)
    if (
        clock.kind != "clock"
        or length.kind != "length"
        or length.per
        or length.unit not in ("minute", "hour")
    ):
        raise Refused("this needs a time of day and a number of minutes or hours")
    minutes, _ = _smaller(length)
    if minutes != int(minutes) or minutes >= DAY:
        raise Refused("this is not a whole number of minutes in one day")
    total = int(clock.value) + int(minutes) * (1 if do == "after" else -1)
    how = CLOCK.fullmatch(clock.shown)
    if not how or (
        # "1.10" can be in the night or in the afternoon, which only matters when the result passes noon or midnight
        re.match(r"[1-9][:.]", clock.shown) and not how["half"] and not 60 <= total < 13 * 60
    ):
        raise Refused("it is not clear if a time is in the morning or in the afternoon")
    hour, minute = divmod(total % DAY, 60)
    sep = how["sep"] or how["sep24"] or ("." if how["half"] else ":")
    if how["half"]:
        text = f"{hour % 12 or 12}{f'{sep}{minute:02}' if minute or how['sep'] else ''}{how['space']}{'pm' if hour > 11 else 'am'}"
    else:
        text = f"{hour}{sep}{minute:02}" if re.match(r"\d[:.]", clock.shown) else f"{hour:02}{sep}{minute:02}"
    text += " the day before" if total < 0 else " the next day" if total >= DAY else ""
    return text, f"{length.shown} {do} {clock.shown}"


def _plain(value: Decimal, places: int = 0) -> str:
    places = max(places, -int(EXACT.normalize(value).as_tuple().exponent))
    return f"{value:,.{places}f}"


def _told(value: Decimal, kind: str, unit: str, pence: bool = False) -> str:
    if kind == "money":
        whole = value == value.to_integral_value()
        return f"{'-' if value < 0 else ''}{unit}{_plain(abs(value), 0 if whole and not pence else 2)}"
    if kind == "share":
        return f"{_plain(value)}%"
    if kind == "length":
        return f"{_plain(value)} {unit}{'' if abs(value) == 1 else 's'}"
    # The name of a column, such as "limit", does not fit behind a number
    many = unit if re.search(r"[^s]s$", unit) else ""
    return f"{_plain(value)} {many.removesuffix('s') if abs(value) == 1 else many}".strip()


_SUMS = {"times": _times, "percent of": _part, "less percent": _part, "before": _moved, "after": _moved}
