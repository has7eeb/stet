"""Finds the ways in which a sentence can twist a true quote. It can drop a condition, make the quote wider, turn a
limit or a duty round, exchange two things, tell a plan as done or a possibility as certain, or add a conclusion.
Plain rules for English. They miss a twist that uses none of these words, and they understand none of them.
"""

import re
from collections.abc import Iterator
from itertools import takewhile

from stet.answer.claims import DENIAL, QUANTITY, WORD_VALUES, plain, quantities, subjects
from stet.answer.compare import (
    ARTICLES,
    PEOPLE,
    TIME_UNITS,
    TOKEN,
    VERB,
    closest,
    content,
    content_and_numbers,
    is_number,
    root,
    words,
)

CONDITION = re.compile(
    r"\b(?:if(?! (?:possible|necessary|needed)\b)|unless|once (?!an? (?:hour|day|week|month|year))(?:the|an?|we|you|they|it|all|your|their|our)|only|except"
    r"|until(?! then| now)|provided|subject to|(?:as|so) long as)\b[^,;.|]*",
    re.I,
)
# A sentence can also give a condition as "anyone who", "after" or "when"
KEEPS_CONDITION = re.compile(
    r"\b(?:if|unless|once|only|except|until|provided|subject to|(?:as|so) long as|when|where|who|whose|after|before"
    r"|but|with|without|needs?|requires?|must|reserved|limited)\b",
    re.I,
)
ALL = re.compile(r"\b(?:all|every|each|any|always|whenever|everyone|everybody|anyone)\b", re.I)
_GENERAL = re.compile(rf"{ALL.pattern}|no|per", re.I)
_NARROWS = re.compile(r"about|aged|with|without|who|that|which|whose")
NO_LIMIT = re.compile(
    r"\bas (?:often|many|much|long) as (?:you|they) (?:like|want|wish)\b|\bunlimited\b", re.I
)
SOME = re.compile(
    r"\b(?:some|often|usually|sometimes|normally|typically|generally|may|might|could|many|most|for example|such as"
    r"|only this|this(?: \w+){1,3} only)\b",
    re.I,
)
SHARE = re.compile(
    r"\b(?:some|many|most|few|several|often|usually|sometimes|normally|typically|generally|half|once|twice|first|last)\b",
    re.I,
)
MANY = re.compile(r"\b(?:many|(?<!at )most|majority|mostly|often|frequently)\b", re.I)
PLANNED = re.compile(
    r"\b(?:will|shall|(?:plan|intend|expect|aim|hope)(?:s|ed|ned)? to|planned|planning|due|going to|propos\w+)\b",
    re.I,
)
AIM = re.compile(r"\b(?:aim|hope|plan|intend|expect|try|tries)(?:s|ed|ned)? to\b", re.I)
AIMED = re.compile(r"\b(?:aim\w*|hop\w+|plan\w*|inten\w+|expect\w*|should|goal|target)\b", re.I)
RUNNING = re.compile(r"\b(?:is|are|being) (?:now |still |currently )?[a-z]{2,}ing\b", re.I)
DONE = re.compile(
    r"\b(?:has|have|had) (?:\w+ly |now |just |been |already )*(\w+ed|been|made|taken|given|won|begun|done|paid|set|put|built|sent|chosen)\b"
    r"|\balready\b",
    re.I,
)
ARRIVED = re.compile(r"\b(?:arrived|finished|completed|opened|ended|began|started|came|happened)\b", re.I)
NOW = re.compile(r"\b(?:currently|at present|today|soon|about to|upcoming|under ?way)\b", re.I)
ORDER = re.compile(r"\b(?P<word>before|after)\b", re.I)
RATE = re.compile(r"\b(?:an?|per|each|every|for one) (?P<unit>hour|day|night|week|month|year)\b", re.I)
A_SHARE = re.compile(
    rf"\b(?:\d+|{'|'.join(WORD_VALUES)}|some|most|few|several|half) of (?:the |our |all )*(?:\d+ )?(\w+)|^(?:some|most|few) (\w+)",
    re.I,
)
PART = re.compile(r"[,;:]\s+|\s\|\s|\s+(?:and|but|while|or)\s+", re.I)
RANGE = re.compile(r"\bbetween\s+\S+\s+and\s+\S+|\bfrom\s+\S*\d\S*\s+to\s+\S*\d\S*", re.I)
# "A1" and "3rd" are names and places in a row, not amounts
_CODE = re.compile(r"\b(?:[A-Za-z]+\d+|\d+(?:st|nd|rd|th))\b")
_REST = re.compile(r"\b(?:other|others|else|elsewhere|rest)\b", re.I)
_DAY = re.compile(
    r"\b(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)days?\b"
    r"|(?<!\d )\b(?:January|February|March|April|May|June|July|August|September|October|November|December)\b(?! \d)"
)
_N = rf"(?:[£$€]?\d|(?:{'|'.join(WORD_VALUES)})\b)"
_MORE, _LESS = "more|over|above|longer|older|higher|greater", "less|fewer|under|below|shorter|younger|lower"
_AFTER_NUMBER = rf"{_N}[\w%,.]*(?: [a-z%]+)?"
DIRECTIONS = [
    (re.compile(a, re.I), re.compile(b, re.I))
    for a, b in (
        (
            rf"(?<!no )(?<!not )\b(?:{_MORE}) (?:than )?(?:the )?{_N}|{_AFTER_NUMBER} or (?:{_MORE})\b|\bat least\b|\bminimum\b"
            r"|\bno (?:less|fewer) than\b",
            rf"(?<!no )(?<!not )\b(?:{_LESS}|within) (?:than )?(?:the )?{_N}|{_AFTER_NUMBER} or (?:{_LESS})\b|\bat most\b"
            r"|\bmaximum\b|\bup to\b|\bnot? more than\b",
        ),
        (rf"{_N}[\w%,.]* more\b(?! than {_N})", rf"{_N}[\w%,.]* (?:less|fewer)\b(?! than {_N})"),
        (
            r"\bno later than\b|\buntil\b|\bby (?=\d)|\bwithin\b|\bbefore (?=\d)",
            r"\bafter\b|\bno earlier than\b|\bsince\b",
        ),
    )
]
MUST = re.compile(r"\b(?:must|shall|should|ha(?:s|ve) to|needs? to|required)\b(?! not| never)", re.I)
MAY = re.compile(r"\b(?:may|can|could|optional)\b(?! not| never)", re.I)
UNSURE = re.compile(r"\b(?:may|might|could|can)\b", re.I)
CERTAIN = re.compile(r"\b(?:will|(?:is|are) going to)\b(?! not\b)", re.I)
BECAUSE = re.compile(
    r"(?<=, )as (?!well|long|far|soon|such)|\b(?:because|therefore|so(?! (?:that|long|far|much|many))|thus|hence|as a result|due to|means that|which means|thanks to)\b",
    re.I,
)
ANY_REASON = re.compile(
    rf"{BECAUSE.pattern}|\b(?:so that|to|reasons?|blame\w*|depend\w*|caus\w+|since|if|when|where|after|for|means?|unless|once)\b",
    re.I,
)
# Each of these says that something was settled, so the source has to say it too
DECISIVE = {root(w) for w in ("approve", "approval", "accept", "award", "win", "won", "winner", "guarantee", "prove", "proof", "confirm", "damage", "reject", "agree", "decide")}  # fmt: skip
MORE_WORDS = set(f"{_MORE}|better|larger|bigger|later|faster".split("|"))
LESS_WORDS = set(f"{_LESS}|worse|smaller|earlier|slower|cheaper".split("|"))


def parts(source: str) -> list[str]:
    return [p for p in PART.split(source) if content(p)] or [source]


def _amounts(text: str) -> set[str]:
    return {plain(q)[0] for q in quantities(text)}


def drops_condition(text: str, source: str) -> bool:
    known, amounts = subjects(text), _amounts(text)
    for m in CONDITION.finditer(source):
        about, inside = subjects(m[0]), _amounts(m[0])
        # A word that is in the rest of the source too does not show that the condition was told
        if m[0].lower().startswith(("if", "unless")):
            about -= subjects(f"{source[: m.start()]} | {source[m.end() :]}")
        told = bool(about & known or inside & amounts) or not (about or inside)
        if not (KEEPS_CONDITION.search(text) and told):
            return True
    return False


def turns_condition(text: str, source: str) -> bool:
    """ "Unless" for "if", when the rest of the sentence was not turned too."""
    has = [bool(re.search(rf"\b{w}\b", t, re.I)) for t in (text, source) for w in ("if", "unless")]
    return has in ([False, True, True, False], [True, False, False, True]) and (
        bool(DENIAL.search(text)) == bool(DENIAL.search(source))
    )


def _shares(found: list[str]) -> set[str]:
    """The words and numbers that name a part of a group, such as "some" or "nine" of the lamps."""
    return {
        str(WORD_VALUES.get(w, w))
        for w in found
        if SHARE.fullmatch(w) or (is_number(w) and w[0] not in "£$€")
    }


def _describes(word: str) -> bool:
    """Whether a word in front of a thing belongs to it, as in "nine of the twelve red lamps"."""
    joins = word in ARTICLES | {"of", "these", "our"} or _GENERAL.fullmatch(word)
    return not VERB.fullmatch(word) and bool(joins or content([word]) or _shares([word]))


def _group_is_limited(noun: str, said: list[str], source: list[str]) -> bool:
    """Whether the source speaks of a part of the group only: "short films", "two of the films", "films about war"."""
    limited, told = False, content(said)
    for n, word in enumerate(source):
        if root(word) != noun:
            continue
        before = list(takewhile(_describes, reversed(source[max(n - 5, 0) : n])))
        general = next((i for i, w in enumerate(before) if _GENERAL.fullmatch(w)), None)
        near, after = before[:general], source[n + 1 : n + 6]
        narrowed = bool(
            _shares(near) - _shares(said)
            or content(near[:1]) - told
            or (after and _NARROWS.fullmatch(after[0]) and not content(after[1:]) & told)
        )
        if general is not None and not narrowed and not ("of" in before and _shares(before) - _shares(said)):
            return False
        limited |= narrowed
    return limited


def widens(text: str, source: str) -> bool:
    said, there = ([w.lower() for w in TOKEN.findall(t)] for t in (text, source))
    if NO_LIMIT.search(text) and not NO_LIMIT.search(source):
        return True
    share = A_SHARE.search(source)
    if share and root(share[1] or share[2]) in content(text) and not (_shares(said) or SOME.search(text) or "%" in text):  # fmt: skip
        return True
    if MANY.search(text) and not (MANY.search(source) or SHARE.search(source) or "%" in source):
        return True
    for n, word in enumerate(said):
        if not ALL.fullmatch(word):
            continue
        noun = next((root(w) for w in said[n + 1 : n + 6] if content([w]) & content(there)), None)
        if noun in TIME_UNITS:
            continue
        if noun and _group_is_limited(noun, said, there):
            return True
        if word in {"everyone", "everybody", "always"} and not ALL.search(source) and _shares(there) - _shares(said):  # fmt: skip
            return True
    if not ALL.search(text) or ALL.search(source) or re.search(r"\bper\b", source, re.I):
        return False
    return bool({m[0].lower() for m in SOME.finditer(source)} - {m[0].lower() for m in SOME.finditer(text)})


def tells_plan_as_done(text: str, source: str) -> bool:
    if NOW.search(text) and not (NOW.search(source) or RUNNING.search(source)):
        return True
    if AIM.search(source) and not (PLANNED.search(text) or AIMED.search(text) or UNSURE.search(text)):
        return True
    if PLANNED.search(text) or DONE.search(source):
        return False
    done, arrived = DONE.search(text), {root(m[0]) for m in ARRIVED.finditer(text)}
    if (PLANNED.search(source) or RUNNING.search(source)) and (done or arrived - content(source)):
        return True
    # A plain rule or fact does not say that something has happened
    return bool(
        done
        and done[1]
        and not re.search(
            r"\b(?:did|was|were|[a-z]{2,}ed)\b", re.sub(r"\b(?:is|are|be) \w+ed\b", " ", source)
        )
        and not re.search(r"\b(?:once|if|when|after|until|who|that)\b", text[: done.start()], re.I)
    )


def tells_as_certain(text: str, source: str) -> bool:
    if not (said := CERTAIN.search(text)) or CERTAIN.search(source) or UNSURE.search(text):
        return False
    after = next((root(w) for w in words(text[said.end() :]) if content([w])), None)
    return bool(UNSURE.search(source)) or bool(
        after and after not in content(source) and not PLANNED.search(source) and not MUST.search(source)
    )


def adds_conclusion(text: str, source: str) -> bool:
    if BECAUSE.search(text) and not ANY_REASON.search(source):
        return True
    return bool(DECISIVE & {root(w) for w in words(text)} - {root(w) for w in words(source)})


def _order(text: str) -> tuple[set[str], set[str]] | None:
    """What comes first and what comes later, in a sentence with one "before" or "after"."""
    found = list(ORDER.finditer(text))
    if len(found) != 1:
        return None
    [m] = found
    left, right = text[: m.start()], text[m.end() :]
    if not content(left):
        # "After X, Y" and "After X we do Y". Without such a mark nobody can say where X ends.
        if not (cut := re.search(rf",|\b(?={PEOPLE}\b)", right)):
            return None
        right, left = right[: cut.start()], right[cut.end() :]
    first, later = (left, right) if m["word"].lower() == "before" else (right, left)
    return content_and_numbers(first), content_and_numbers(later)


def turns_order(text: str, source: str) -> bool:
    here, there = _order(text), _order(source)
    if not here or not there:
        return False
    straight = len(here[0] & there[0]) + len(here[1] & there[1])
    return len(here[0] & there[1]) + len(here[1] & there[0]) > straight


def turns_direction(text: str, source: str) -> bool:
    """ "Less" for "more", "after" for "before", or "must" for "may" in the part of the source that is told."""
    if turns_order(text, source):
        return True
    for a, b in DIRECTIONS:
        for one, other in ((a, b), (b, a)):
            if one.search(text) and not other.search(text) and other.search(source) and not one.search(source):  # fmt: skip
                return True
    pieces = parts(source)
    for part in parts(text):
        near = closest(part, pieces)
        if 2 * len(content(part) & content(near)) < len(content(part)):
            continue
        for one, other in ((MUST, MAY), (MAY, MUST)):
            if one.search(part) and not other.search(part) and other.search(near) and not one.search(near):
                return True
    return False


def _told(text: str) -> set[str]:
    rates = {f"per {m['unit'].lower()}" for m in RATE.finditer(text)}
    return content(text) | rates | ({"the rest"} if _REST.search(text) else set())


def _ties(text: str) -> Iterator[tuple[set[str], set[str]]]:
    """Each amount or day with the words of its own part of the sentence, when the part holds exactly one."""
    text = _CODE.sub(" ", RANGE.sub(" ", text))
    for part in PART.split(text):
        days = {root(m[0]) for m in _DAY.finditer(part)}
        found = quantities(part)
        about = _told(part) - TIME_UNITS
        if len(found) == 1:
            [q] = found
            yield {plain(q)[0], *([] if q[1] else [q[0]])}, about
        if len(days) == 1:
            yield days, about - days


def _old_and_new(text: str) -> tuple[set[str], set[str]]:
    old, new = set(), set()
    for m in QUANTITY.finditer(text):
        before = text[: m.start()].lower().split()[-1:]
        amounts = _amounts(m[0])
        if before in (["from"], ["was"], ["were"], ["previously"]):
            old |= amounts
        elif before in (["to"], ["now"]):
            new |= amounts
    return old, new


def _heads(text: str) -> dict[str, set[str]]:
    """The thing that each number counts, such as "adult" in "one adult"."""
    found: dict[str, set[str]] = {}
    low = [w.lower() for w in TOKEN.findall(text)]
    for n, word in enumerate(low):
        if is_number(word):
            thing = next((root(w) for w in low[n + 1 : n + 4] if content([w]) - TIME_UNITS), None)
            if thing and low[n + 1] not in {"more", "other", "further", "in"}:
                found.setdefault(thing, set()).add(str(WORD_VALUES.get(word, word)))
    return found


def exchanges_amounts(text: str, source: str) -> bool:
    (old, new), (old_there, new_there) = _old_and_new(text), _old_and_new(source)
    if (old & new_there) - old_there and (new & old_there) - new_there:
        return True
    here, there = _heads(text), _heads(source)
    told = {str(WORD_VALUES.get(w.lower(), w)) for w in words(text) if is_number(w)}
    if any(not here[t] & there[t] and there[t] & told for t in here.keys() & there.keys()):
        return True
    ties, told_ties = list(_ties(source)), list(_ties(text))
    # There must be a second amount to exchange it with
    if len(ties) < 2 and not re.search(r"\bone\b(?! (?:in|of)\b)|\btwice\b", source, re.I):
        return False
    for amount, about in told_ties:
        own = set().union(*(a for v, a in ties if v & amount))
        if not own:
            continue
        if (about - own) & _told(source) and (own - about) & _told(text):
            return True
        for value, others in ties:
            rightly = set().union(*(a for v, a in told_ties if v & value))
            taken = about & others - own - rightly
            # The words of the sentence stand with another amount, and the words of this amount are not told
            if not value & amount and taken and own - _told(text) and len(about & others) >= len(about & own):  # fmt: skip
                return True
    return False


def _denied(text: str) -> set[str]:
    """The words of each part of a sentence that has a "not"."""
    pieces = re.split(
        rf"{PART.pattern}|\b(?:unless|if|when|that|who|because|until|rather than)\b", text, flags=re.I
    )
    return set().union(
        *(content(p) for p in pieces if p and re.search(r"\b(?:not|never|cannot)\b|n['’]t\b", p, re.I))
    )


def _moves(text: str) -> set[tuple[str, str]]:
    return {
        (root(m[1]), root(m[2])) for m in re.finditer(r"\bfrom (?:the )?(\w+) to (?:the )?(\w+)", text, re.I)
    }


def _direction(side: str) -> int:
    said = {w.lower() for w in words(side)}
    return bool(said & MORE_WORDS) - bool(said & LESS_WORDS)


def exchanges_things(text: str, source: str) -> bool:
    here, there = _denied(text), _denied(source)
    if not here & there and here & content(source) and there & content(text):
        return True
    if any((b, a) in _moves(source) and (a, b) not in _moves(source) for a, b in _moves(text)):
        return True
    if " than " in text and " than " in source:
        (a, b), (c, d) = text.split(" than ", 1), source.split(" than ", 1)
        crossed = (content(a) - content(b)) & content(d) and (content(b) - content(a)) & content(c)
        if crossed and _direction(a) == _direction(c) != 0:
            return True
    pieces = parts(source)
    pairs = [(content(p), content(closest(p, pieces))) for p in parts(text)]
    return any(
        (one & its_other) - its_own and (two & its_own) - its_other
        for n, (one, its_own) in enumerate(pairs)
        for two, its_other in pairs[n + 1 :]
        if its_own != its_other
    )
