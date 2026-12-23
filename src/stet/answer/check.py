"""Checks every sentence the model wrote against the documents, without using a model.

First each quote must be in the passage it names, word for word. Then the quote is widened to its whole sentence,
because a cut quote can leave out a "not" or a condition. The sentence of the model is removed when it

- has a number, unit or size that is not in the quote or the title. A number that is only in the question does not
  count, because the question may be wrong,
- gives a verdict, such as "you comply", that the quote does not give,
- says "not" where the source does not, or leaves out a "not" that the source has,
- turns a limit or a duty round, such as "at most" for "at least" or "must" for "may",
- leaves out a condition, says "all" for "some", exchanges two numbers or tells a plan as done,
- uses a name that is not in the source, or shares no subject with it,
- is more than one sentence, or has letters or links that do not belong there.

This proves that the words exist and removes many false sentences. It does not prove that the sentence reads its
source correctly, so the page always shows the whole source sentence next to it.
"""

import re
from dataclasses import dataclass, field

from stet.answer.claims import (
    denies,
    has_strange_letters,
    loose_amounts,
    names,
    proven,
    quantities,
    subjects,
    turned_round,
    verdicts,
)
from stet.answer.draft import Draft
from stet.answer.sentences import lead_in, sentences, whole_sentence
from stet.answer.twists import drops_condition, exchanges_amounts, tells_plan_as_done, widens

SAME = ("'‘’ʼ`´", '"“”„', "-‐‑‒–—−")
# The numbers of a version and of a heading, such as "Version 2" and "> 4.1 Payment"
LABEL = re.compile(r"\bversion \d+(?:\.\d+)*|(?:^|[>|] ?)\d+(?:\.\d+)*\.? (?=[^\W\d_])", re.I)
LINK = re.compile(r"\S*(?:@|://|www\.)\S*")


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


def problem(text: str, quoted: str, source: str, titles: str) -> str | None:
    """Why a sentence cannot be shown. `quoted` is the quote itself and `source` the whole sentences around it."""
    amounts, known = quantities(text), quantities(quoted)
    # The "2" of "Version 2" proves nothing about an amount
    in_titles = quantities(titles if re.search(r"\bversion \d", text, re.I) else LABEL.sub(" ", titles))
    if has_strange_letters(text) or not all(link in source for link in LINK.findall(text)):
        return "letters or links that are not allowed"
    if len(sentences(text)) > 1:
        return "more than one sentence"
    if not all(proven(q, known) or q in in_titles for q in amounts):
        return "number not in the quote"
    if loose_amounts(text) - loose_amounts(quoted):
        return "number not in the quote"
    if verdicts(text) - verdicts(source):
        return "verdict not in the quote"
    if denies(text) and not denies(source):
        return "a 'not' that is not in the quote"
    if denies(source) and not denies(text):
        return "a 'not' in the quote is missing"
    if turned_round(text, source):
        return "a limit or a duty is turned round"
    if exchanges_amounts(text, source):
        return "numbers are exchanged"
    if widens(text, source):
        return "wider than the quote"
    if tells_plan_as_done(text, source):
        return "a plan is told as done"
    if drops_condition(text, source):
        return "a condition in the quote is missing"
    # A sentence with a proven number is already tied to its quote
    if not amounts and (about := subjects(text)) and not about & subjects(f"{source} {titles}"):
        return "not about the quote"
    if names(text) - {w.lower() for w in re.findall(r"[^\W\d_]+", f"{source} {titles}")}:
        return "name not in the quote"
    return None


def check(draft: Draft, sources: list[tuple[str, str]]) -> Checked:
    """`sources` holds the title and the text of each passage, in the order the model saw them."""
    result = Checked()
    for statement in draft.statements:
        quoted, source, titles, spans = [], [], [], []
        for q in statement.quotes:
            title, body = sources[q.passage - 1] if 1 <= q.passage <= len(sources) else ("", "")
            if not (found := locate(body, q.words)):
                break
            start, end = whole_sentence(body, *found)
            quoted.append(body[slice(*found)])
            source.append(f"{lead_in(body, start)} {body[start:end]}")
            titles.append(title)
            spans.append((q.passage - 1, start, end))
        text = statement.text.strip()
        if not statement.quotes:
            reason = "no quote"
        elif len(spans) < len(statement.quotes):
            reason = "quote not found"
        else:
            reason = problem(text, " | ".join(quoted), " | ".join(source), " | ".join(titles))
        if reason:
            result.removed.append(Removed(reason))
        else:
            result.kept.append(Kept(text, tuple(spans)))
    return result
