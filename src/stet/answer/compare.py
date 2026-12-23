"""Compares a sentence with its source word by word. Where a sentence copies its source and one word in the middle is
another one, that word was exchanged. Where it copies a sentence without the part that limits it, the limit was left
out. A sentence that is built in another way is not judged here, because plain rules cannot tell if it is right.
"""

import re
from collections.abc import Iterator, Sequence
from difflib import SequenceMatcher

from stet.answer.claims import WORD_VALUES

# Words that can stand for each other in everyday English. A word that is missing here costs a right sentence, a word
# too many lets a wrong one through.
ALIKE = """close shut|end finish stop|start begin begun began commence|phone telephone ring|buy bought purchase
|sell sold|pay paid|cost price charge fee|get got receive obtain|give gave given provide offer supply|tell told inform notify
|send sent submit|leave left leaver go went gone|keep kept store retain hold held|make made|do done|choose chose chosen select
|repair mend fix|allow permit|ban forbid forbidden prohibit|help assist support|big large|small little|quick fast
|year yearly annual annually|month monthly|week weekly|day daily|consent agree agreement|mistake error|ill illness sick sickness
|whole full entire complete|stay remain wait|happen occur|check inspect examine|firm company business organisation organization
|child children|man men|woman women|person people|staff employee|see saw seen|take took taken|break broke broken|lose lost
|write wrote written|build built|run ran|meet met|bring brought|hear heard|grow grew grown|show shown display|need require
|cancel cancelled|usual usually normal normally|reach reached arrive come came|swap change|swim swum|answer reply respond
|before ahead|earn earnings|record note|also too"""
# Words that say little by themselves. A new one of these is never a sign that something was exchanged.
_LIGHT = """a an the this that these those it its they them their there he she his her you your yours we our ours us i my me
    one ones who whom whose which what and or but nor so if unless when while where whenever as than then because since
    until before after once during by with without within from to of in on at for into onto over under between about above
    below through up down out off per is are was were be been being am has have had having do does did done will would shall
    should can could may might must need needs needed require requires required not no never none nothing nobody only also too
    very just even still yet already now all any each every some most many more less least fewer few much other another such
    same own both either neither how why cannot let get gets got getting take takes took taken taking make makes made making
    go goes going went gone come comes came coming give gives given put puts keep keeps thing things way ways case cases
    kind type time times place places amount number total maximum minimum possible able allowed longer long shorter around
    everyone everybody anyone anybody someone somebody person people always usually often sometimes instead rather however
    whether against per cent according near anything something everything become becomes became half quarter dozen"""
LIGHT = set(_LIGHT.split())
RELATIVE = r"who|whose|which|that|where"
# Words that begin a part which limits the rest of the sentence
LIMIT = re.compile(
    rf"\b(?:{RELATIVE}|after|before|until|during|within|between|from(?=.*\b(?:to|until)\b)|without|about|aged|in|on|at|for|with|under|over|by)\b",
    re.I,
)
PEOPLE = r"we|you|they|it|he|she"
VERB = re.compile(
    r"\b(?:is|are|was|were|has|have|had|do|does|did|will|shall|should|can|could|may|might|must|needs?|gets?|goes|go)\b"
)
TOKEN = re.compile(r"[£$€]?\d[\d.,:/]*\w*%?|[^\W\d_]+(?:['’][^\W\d_]+)?")
ARTICLES = {"a", "an", "the"}


def root(word: str) -> str:
    """The word without its ending, so that "supplies" and "supplied" are the same."""
    word = re.sub(r"['’]s?$", "", word.lower())
    return _ROOTS.get(word) or _ROOTS.get(_cut(word)) or _cut(word)


def _cut(word: str) -> str:
    if len(word) > 4 and word.endswith(("ies", "ied")):
        return word[:-3] + "y"
    if len(word) > 7 and word.endswith(("tion", "tions")):
        return word.removesuffix("s")[:-3]
    for end in ("ing", "ed", "es", "s", "ly"):
        if word.endswith(end) and len(word) - len(end) >= 3 and not word.endswith("ss"):
            word = word[: -len(end)]
            break
    if len(word) > 3 and word[-1] == word[-2] and word[-1] not in "ls":
        word = word[:-1]
    return word.removesuffix("e")


_ROOTS: dict[str, str] = {}
for _group in ALIKE.replace("\n", "").split("|"):
    _first, *_others = _group.split()
    _ROOTS |= {form: _cut(_first) for w in (_first, *_others) for form in (w, _cut(w))}


TIME_UNITS = {root(w) for w in ("minute", "hour", "day", "week", "month", "year")}


def words(text: str) -> list[str]:
    return [w for w in TOKEN.findall(text) if w.lower() not in ARTICLES]


def _actions(text: str) -> list[bool]:
    """For each of the words, whether it stands where an action stands: after "must" or "it", or before "a"."""
    raw, found = TOKEN.findall(text), []
    for n, word in enumerate(raw):
        if word.lower() in ARTICLES:
            continue
        before = [w.lower() for w in raw[max(n - 2, 0) : n]]
        while before and before[-1] in {"not", "only", "also", "been", "be"}:
            before.pop()
        after = raw[n + 1].lower() if n + 1 < len(raw) else ""
        starts = bool(before) and bool(
            VERB.fullmatch(before[-1]) or re.fullmatch(rf"to|{PEOPLE}", before[-1])
        )
        found.append(
            starts
            or after in ARTICLES
            or after[:1] in ("£", "$", "€")
            or (word.lower().endswith("ing") and before[-1:] != [])
        )
    return found


def is_number(word: str) -> bool:
    return any(c.isdigit() for c in word) or word.lower() in WORD_VALUES


def content(text: str | list[str]) -> set[str]:
    """The words that carry the meaning, without numbers, which are checked on their own."""
    found = words(text) if isinstance(text, str) else text
    return {root(w) for w in found if w.lower() not in LIGHT and not is_number(w) and len(w) > 1}


def closest(text: str, source: list[str]) -> str:
    """The part of the source that shares most words with the text."""
    here = content(text)
    return max(source, key=lambda s: (len(here & content(s)), -len(s)), default="")


def _copied(here: list[str], there: list[str]) -> tuple[Sequence[tuple[str, int, int, int, int]], float]:
    """How one list of words changes into the other, and how much of the new one was copied in the same order."""
    match = SequenceMatcher(None, [root(w) for w in there], [root(w) for w in here], autojunk=False)
    same = sum(b.size for b in match.get_matching_blocks())
    return match.get_opcodes(), same / max(len(here), 1)


def exchanged_word(text: str, source: str) -> bool:
    """A thing in the source is another thing in the text. Actions are left out, because they have too many synonyms."""
    here, there, action = words(text), words(source), _actions(text)
    steps, share = _copied(here, there)
    all_here, all_there = content(text), content(source)
    for step, a, b, c, d in steps:
        if step != "replace" or max(b - a, d - c) > 3 or any(action[c:d]):
            continue
        old, new = content(there[a:b]) - all_here, content(here[c:d]) - all_there
        if any(map(is_number, there[a:b])):
            old, new = old - TIME_UNITS, new - TIME_UNITS
        if old and new and share >= (0.6 if len(old) == len(new) else 0.75):
            return True
    return False


def _limits(part: str) -> Iterator[str]:
    """The pieces of a sentence that begin with a word such as "after" or "who", up to the next person or verb."""
    starts = [m.start() for m in LIMIT.finditer(part)]
    for start, end in zip(starts, [*starts, len(part)][1:], strict=True):
        piece = part[start:end]
        first = piece.split()[0]
        stop = re.search(rf"(?<=\s)(?:{VERB.pattern}|(?:{PEOPLE})\b)", piece[len(first) + 1 :])
        yield piece[: len(first) + 1 + stop.start()] if stop else piece


def leaves_out_limit(text: str, source: str, pieces: list[str]) -> bool:
    """A sentence that copies the source but not the piece that says when, where or for whom it holds."""
    here = words(text)
    all_here = content_and_numbers(text)
    shared = [len(content(text) & content(p)) for p in pieces]
    told = [p for p, n in zip(pieces, shared, strict=True) if n == max(shared)]
    # "Only the words with a meaning" too, because a small addition must not hide what is missing
    meant = [w for w in here if content([w])]
    if max(_copied(h, words(t))[1] for t in (source, *told) for h in (here, meant)) < 0.75:
        return False
    return any((limit := content_and_numbers(p)) and not limit & all_here for t in told for p in _limits(t))


def content_and_numbers(text: str) -> set[str]:
    return content(text) | {str(WORD_VALUES.get(w.lower(), w.lower())) for w in words(text) if is_number(w)}
