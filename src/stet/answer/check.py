"""Checks every sentence the model wrote against the documents, without using a model.

First each quote must be in the passage it names, word for word. Then the quote is widened to its whole sentence,
because a cut quote can leave out a "not" or a condition. The sentence of the model is removed when it

- has a number, unit or size that is not in the quote or the title. A number that is only in the question does not
  count, because the question may be wrong,
- gives a verdict, such as "you comply", that the quote does not give,
- says "not" where the source does not, or leaves out a "not" that the source has,
- turns a limit or a duty round, such as "at most" for "at least" or "must" for "may",
- leaves out a condition or a limit, says "all" for "some", exchanges two numbers or two things, or puts another word
  in the place of one in the quote,
- tells a plan as done or a possibility as certain, or draws a conclusion that the quote does not give,
- uses a name that is not in the source, or shares no subject with it,
- is more than one sentence, or has letters or links that do not belong there.

This proves that the words exist and removes many false sentences. It does not prove that the sentence reads its
source correctly, so the page always shows the whole source sentence next to it.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass, field

from stet.answer.claims import (
    Quantity,
    adds_denial,
    below_zero,
    drops_denial,
    has_strange_letters,
    loose_amounts,
    names,
    plain,
    proven,
    quantities,
    subjects,
    turned_round,
    verdicts,
    whole_dates,
)
from stet.answer.compare import content_and_numbers, exchanged_word, leaves_out_limit, root
from stet.answer.draft import Draft
from stet.answer.sentences import lead_in, more_than_one, sentences, whole_sentence
from stet.answer.twists import (
    adds_conclusion,
    drops_condition,
    exchanges_amounts,
    exchanges_things,
    parts,
    tells_as_certain,
    tells_plan_as_done,
    turns_condition,
    turns_direction,
    widens,
)

# These compare words, numbers, dates, names and verdicts with the source, and no model may overrule them. Every other
# reason in `problems` comes from a softer rule about the meaning of a sentence.
HARD = frozenset(
    {
        "letters or links that are not allowed",
        "more than one sentence",
        "number not in the quote",
        "name not in the quote",
        "verdict not in the quote",
    }
)
SAME = ("'‘’ʼ`´", '"“”„', "-‐‑‒–—−")
# The numbers of a version and of a heading, such as "Version 2" and "> 4.1 Payment"
VERSION = re.compile(r"\bversion \d+(?:\.\d+)*", re.I)
LABEL = re.compile(r"\bversion \d+(?:\.\d+)*|(?:^|[>|] ?)\d+(?:\.\d+)*\.? (?=[^\W\d_])", re.I)
# The number of a rule, such as "2.1 " in front of its text, is not an amount
NUMBERING = re.compile(r"\A\(?\d+(?:\.\d+)*[.)]? (?=[^\W\d_]{2,} )")
# What stands behind a semicolon can still limit what stands in front of it
GOES_ON = re.compile(r"\s*(?:and |or )?(?:but|only|unless|except|provided|if|subject to|however)\b", re.I)
POINTS_BACK = re.compile(
    r"(?:this|that|these|those|it|but|only|however|except|unless|if|otherwise|provided|subject)\b", re.I
)
LINK = re.compile(r"\S*(?:@|://|www\.)\S*")


@dataclass(frozen=True)
class Kept:
    text: str
    # The number of the source, and where the quote starts and ends in its text
    quotes: tuple[tuple[int, int, int], ...]
    # The sentences of the source that it needs, and whether it seems to leave out a condition in them. The second
    # check decides.
    rests_on: str = ""
    doubt: bool = False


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


def _part_of_date(quantity: Quantity, day: tuple[int, ...]) -> bool:
    """A date is compared as one, so its numbers are not looked up one by one."""
    value, size, units = quantity
    return not size and not units and value.isdigit() and int(value) in {*day, day[-1] % 100}


def _numbers_are_proven(text: str, quoted: str, source: str, titles: str) -> bool:
    # "Version 2" in a sentence names the document, when a title has the same words. The "2" proves nothing else.
    named = {label.lower() for label in VERSION.findall(titles)}
    said = VERSION.sub(lambda m: " " if m[0].lower() in named else m[0], text)
    in_titles = quantities(LABEL.sub(" ", titles))
    # The unit may stand just outside the quote, so it is taken from the whole sentence
    numbers = {q[:2] for q in quantities(quoted)}
    known = {q for q in quantities(source) if q[:2] in numbers} | quantities(quoted)
    known = {q for q in known if q[2] or not any(k[:2] == q[:2] and k[2] for k in known)}
    dates = whole_dates(source) | whole_dates(titles)
    amounts = {q for q in quantities(said) if not any(_part_of_date(q, day) for day in whole_dates(said))}
    return (
        all(proven(q, known) or q in in_titles for q in amounts)
        and not loose_amounts(text) - loose_amounts(quoted)
        and all(any(day[:3] == d[: len(day)] for d in dates) for day in whole_dates(said))
        and below_zero(text) == below_zero(source) & {plain(q)[0] for q in amounts}
    )


def _links(text: str) -> set[str]:
    """Whole links. A part of an address is another address."""
    return {link.strip(".,;:!?()[]<>\"'“”‘’") for link in LINK.findall(text)}


def clause(body: str, start: int, end: int) -> str:
    """The part of a long sentence that a quote belongs to, from one semicolon to the next, with what stands in front
    of a list. A condition in another part is about something else."""
    first, last = whole_sentence(body, start, end)
    a = body.rfind(";", first, start) + 1 or first
    b = body.find(";", end, last)
    while b > 0 and GOES_ON.match(body, b + 1):
        b = body.find(";", b + 1, last)
    above = body[first : body.rfind(":", first, a) + 1]
    return " ".join(
        [lead_in(body, first), above, NUMBERING.sub("", body[a : b if b > 0 else last]).strip()]
    ).strip()


def needed(text: str, clauses: list[str]) -> list[str]:
    """The quoted sentences that a sentence rests on. One is not needed when another one has all that the two share,
    unless it speaks about the one before it, as "This only counts after a year" does."""
    each = list(dict.fromkeys(c[a:b] for c in clauses for a, b in sentences(c)))
    shared = [content_and_numbers(text) & content_and_numbers(c) for c in each]
    return [c for n, c in enumerate(each) if POINTS_BACK.match(c) or not any(shared[n] < s for s in shared)]


def leaves_condition_out(text: str, clauses: list[str]) -> bool:
    source = " | ".join(needed(text, clauses))
    return drops_condition(text, source) or leaves_out_limit(text, source, parts(source))


def problems(text: str, quoted: str, source: str, titles: str, clauses: list[str]) -> Iterator[str]:
    """Every reason why a sentence cannot be shown. `quoted` is the quote itself, `source` the whole sentences around
    it, and `clauses` the parts of them that the quote belongs to."""
    if has_strange_letters(text) or _links(text) - _links(source):
        yield "letters or links that are not allowed"
    if more_than_one(text):
        yield "more than one sentence"
    if not _numbers_are_proven(text, quoted, source, titles):
        yield "number not in the quote"
    if verdicts(text) - verdicts(source):
        yield "verdict not in the quote"
    if adds_denial(text, source):
        yield "a 'not' that is not in the quote"
    if drops_denial(text, source):
        yield "a 'not' in the quote is missing"
    if turned_round(text, source) or turns_direction(text, source) or turns_condition(text, source):
        yield "a limit or a duty is turned round"
    if exchanges_amounts(text, source):
        yield "numbers are exchanged"
    if exchanges_things(text, source):
        yield "two things are exchanged"
    if widens(text, source):
        yield "wider than the quote"
    if tells_plan_as_done(text, source):
        yield "a plan is told as done"
    if tells_as_certain(text, source):
        yield "a possibility is told as certain"
    if leaves_condition_out(text, clauses):
        yield "a condition in the quote is missing"
    if adds_conclusion(text, source):
        yield "a conclusion that is not in the quote"
    if {root(n) for n in names(text)} - {root(w) for w in re.findall(r"[^\W\d_]+", f"{source} {titles}")}:
        yield "name not in the quote"
    if exchanged_word(text, source):
        yield "a word in the quote is exchanged"
    # A sentence with a proven number is already tied to its quote
    if not quantities(text) and (about := subjects(text)) and not about & subjects(f"{source} {titles}"):
        yield "not about the quote"


def check(draft: Draft, sources: list[tuple[str, str]], only: frozenset[str] | None = None) -> Checked:
    """`sources` holds the title and the text of each passage, in the order the model saw them. `only` names the rules
    that count when something better than the others looks at the meaning. The rules about the quote always count, and
    a condition that seems to be missing is then a doubt."""
    result = Checked()
    for statement in draft.statements:
        quoted, source, titles, spans, near = [], [], [], [], []
        for q in statement.quotes:
            title, body = sources[q.passage - 1] if 1 <= q.passage <= len(sources) else ("", "")
            if not (found := locate(body, q.words)):
                break
            start, end = whole_sentence(body, *found)
            quoted.append(body[slice(*found)])
            source.append(f"{lead_in(body, start)} {NUMBERING.sub('', body[start:end])}".strip())
            near.append(clause(body, *found))
            titles.append(title)
            spans.append((q.passage - 1, start, end))
        text = statement.text.strip()
        if not statement.quotes:
            reason = "no quote"
        elif len(spans) < len(statement.quotes):
            reason = "quote not found"
        else:
            reasons = problems(text, " | ".join(quoted), " | ".join(source), " | ".join(titles), near)
            reason = next((r for r in reasons if only is None or r in only), None)
        if reason:
            result.removed.append(Removed(reason))
        else:
            doubt = only is not None and leaves_condition_out(text, near)
            result.kept.append(Kept(text, tuple(spans), " ".join(needed(text, near)), doubt))
    return result
