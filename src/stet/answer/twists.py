"""Finds the ways in which a sentence can twist a true quote: it drops a condition, makes the quote wider, exchanges
two numbers or tells a plan as done. Plain rules for English. They miss a twist that uses none of these words.
"""

import re

from stet.answer.claims import QUANTITY, plain, quantities, subjects

CONDITION = re.compile(
    r"\b(?:if|unless|once (?!an? (?:hour|day|week|month|year))(?:the|an?|we|you|they|it|all|your|their|our)|only|except"
    r"|until(?! then| now)|provided|subject to|(?:as|so) long as)\b[^,;.|]*",
    re.I,
)
# A sentence can also give a condition as "anyone who", "after" or "when"
KEEPS_CONDITION = re.compile(
    r"\b(?:if|unless|once|only|except|until|provided|subject to|(?:as|so) long as|when|where|who|whose|after|before"
    r"|but|with|without|needs?|requires?|must|reserved|limited)\b",
    re.I,
)
ALL = re.compile(r"\b(?:all|every|each|per|any|always|whenever|everyone|anyone)\b", re.I)
SOME = re.compile(
    r"\b(?:some|often|usually|sometimes|normally|typically|generally|may|might|could|many|most|for example|such as"
    r"|only this|this(?: \w+){1,3} only)\b",
    re.I,
)
PLANNED = re.compile(
    r"\b(?:will|shall|(?:plan|intend|expect|aim|hope)(?:s|ed|ned)? to|planned|planning|due to|going to|propos\w+)\b",
    re.I,
)
DONE = re.compile(
    r"\b(?:has|have|had) (?:\w+ly |now |just |been )*(?:\w+ed|been|made|taken|given|won|begun|done|paid|set|put|built|sent)\b"
    r"|\balready\b",
    re.I,
)
NOW = re.compile(r"\b(?:currently|at present|today|soon|about to|upcoming|under ?way)\b", re.I)
PART = re.compile(r"[,;:]\s+|\s\|\s|\s+(?:and|but|while|or)\s+", re.I)
RANGE = re.compile(r"\bbetween\s+\S+\s+and\s+\S+", re.I)


def _amounts(text: str) -> set[str]:
    return {plain(q)[0] for q in quantities(text)}


def drops_condition(text: str, source: str) -> bool:
    known, amounts = subjects(text), _amounts(text)
    for m in CONDITION.finditer(source):
        about = subjects(m[0])
        told = bool(about & known or _amounts(m[0]) & amounts) or not about
        if not (KEEPS_CONDITION.search(text) and told):
            return True
    return False


def widens(text: str, source: str) -> bool:
    if not ALL.search(text) or ALL.search(source):
        return False
    return bool({m[0].lower() for m in SOME.finditer(source)} - {m[0].lower() for m in SOME.finditer(text)})


def tells_plan_as_done(text: str, source: str) -> bool:
    if NOW.search(text) and not NOW.search(source):
        return True
    return bool(
        PLANNED.search(source) and DONE.search(text) and not PLANNED.search(text) and not DONE.search(source)
    )


def _by_amount(text: str) -> dict[str, set[str]]:
    """The words that stand with each amount, for the parts of the sentence that hold exactly one."""
    text = RANGE.sub(" ", text)
    found = {}
    for part in PART.split(text):
        if len(amounts := _amounts(part)) == 1:
            found.setdefault(amounts.pop(), set()).update(subjects(part))
    return found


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


def exchanges_amounts(text: str, source: str) -> bool:
    (old, new), (old_there, new_there) = _old_and_new(text), _old_and_new(source)
    if (old & new_there) - old_there and (new & old_there) - new_there:
        return True
    here, there, all_here, all_there = _by_amount(text), _by_amount(source), subjects(text), subjects(source)
    return any(
        (here[a] - there[a]) & all_there and (there[a] - here[a]) & all_here
        for a in here.keys() & there.keys()
    )
