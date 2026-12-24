"""Finds the lines elsewhere in the same version that limit a passage.

A passage can say "pay within 30 days" while another section says who the document is for, or in which cases that rule
does not count. Three kinds of lines are taken, and nothing else, because a wrong limit does more harm than none:

1. The line says that a rule does not apply, or only applies, to something, and the passage has all words of that rule.
2. The line stands under "Exceptions" or "Who cannot ..." directly below the heading of the passage, or it says in the
   same section that something is different for some cases.
3. The line says who or what the whole document is for, or not for.
"""

import re
from typing import NamedTuple

from psycopg import Connection

from stet.answer.compare import content
from stet.answer.sentences import in_full, sentences

MOST = 3
APPLIES = re.compile(
    r"\b(?:(?:does|do|will|shall) not (?:\w+ly )?(?:apply|extend)|(?:only |\w+ly )?appl(?:y|ies)(?: only)?(?= (?:to|if|where|when)\b)"
    r"|(?:does not cover|covers)(?= (?:all|any|anyone|every\w*|only)\b))",
    re.I,
)
LIMITS = re.compile(r"\bnot\b|\bonly\b", re.I)
WHOLE = re.compile(
    r"(?:\W*\d+[.)]?\W+)?(?:(?:however|for the avoidance of doubt)\W+)*(?:the (?:contents?|provisions?) of )?this "
    r"(?P<name>(?:[\w/’'-]+ ){0,4})(?:policy|note|guidance|guide|document|procedure|handbook|plan|contract|agreement|(?-i:[A-Z]{2,6}))"
    r"(?: \(\w+\))?(?: \d[\d/]*)?\s*(?:is\s*)?",
    re.I,
)
# Words that only say that there is a rule, and not which one
RULE = content(
    "act provision regulation rule requirement obligation duty law legislation section paragraph schedule measure limit"
    " exemption exception condition clause policy note guidance document contract contracting authority supplier set"
    " accordance"
)
# "This limit does not apply" speaks about the line above it, which only a reader of that passage can see
POINTS = re.compile(r"\b(?:this|these|that|those|such|it|they)\b(?! the\b)", re.I)
# "Section 54 of the Modern Slavery Act" is one rule of many, so its number must be in the passage too
NUMBERED = re.compile(
    r"\b(section|regulation|paragraph|article) (\d+)(?:\(\w+\))*(?: of the [\w ]+)?\s*$", re.I
)
NUMBERS = re.compile(r"\b(section|regulation|paragraph|article)s? (\d+)", re.I)
DIFFERENT = re.compile(r"\b(?:is|are) different(?: (?:if|for|in)\b|\.$)", re.I)
EXCEPTIONS = re.compile(
    r"(?:exceptions|exemptions)\b|(?:who|workers? who|when .*) (?:cannot|do not|does not)\b", re.I
)
ELSEWHERE = """
SELECT p.id, p.version_id, p.heading, p.body, d.title FROM stet.passages p
JOIN stet.document_versions v ON v.id = p.version_id JOIN stet.documents d ON d.id = v.document_id
WHERE p.version_id IN (SELECT version_id FROM stet.passages WHERE id = ANY(%s)) ORDER BY p.version_id, p.ordinal
"""


class Limit(NamedTuple):
    passage_id: int
    heading: str
    # Where the line stands in the body of that passage
    start: int
    end: int
    text: str
    # The same with the line above its list, such as "You must not:"
    full: str


def limits_elsewhere(conn: Connection, passage_ids: list[int]) -> dict[int, list[Limit]]:
    """For each passage at most three lines, the nearest kind first. A passage without one is not in the answer."""
    rows = conn.execute(ELSEWHERE, (passage_ids,)).fetchall()
    asked, lines = set(passage_ids), {}
    for passage, version, heading, body, title in rows:
        for start, end in sentences(body):
            limit = Limit(passage, heading, start, end, body[start:end], in_full(body, start, end))
            lines.setdefault(version, []).append((limit, _rule(limit, title)))
    out = {}
    for passage, version, heading, body, _ in rows:
        if passage in asked:
            here = content(f"{heading}\n{body}") | _numbered(NUMBERS, f"{heading}\n{body}")
            near = [
                (kind, line)
                for line, rule in lines[version]
                if line.passage_id != passage and (kind := _kind(heading, here, line, rule))
            ]
            if near:
                out[passage] = [line for _, line in sorted(near, key=lambda pair: pair[0])[:MOST]]
    return out


def _numbered(words: re.Pattern[str], text: str) -> set[str]:
    """ "section 54", because the 54 of "54 days" is another number."""
    return {f"{kind.lower()} {number}" for kind, number in words.findall(text)}


def _rule(line: Limit, title: str) -> set[str] | None:
    """The words of the rule that the line limits. Empty when it speaks about the whole document."""
    text = line.text
    if text.endswith("?") or not (says := APPLIES.search(text)):
        return None
    before = text[: says.start()]
    if whole := WHOLE.fullmatch(before):
        # "This travel policy" in the travel section of a handbook is that section
        return None if content(whole["name"]) & content(line.heading) - content(title) else set()
    rule = content(before) - RULE | _numbered(NUMBERED, before)
    # One word is too little to tell which rule is meant
    return rule if len(rule) > 1 and LIMITS.search(says[0]) and not POINTS.search(before) else None


def _kind(heading: str, here: set[str], line: Limit, rule: set[str] | None) -> int | None:
    if rule:
        return 1 if rule <= here else None
    above, _, last = line.heading.rpartition(" > ")
    if above and above == heading and EXCEPTIONS.match(last) and line.start == 0:
        return 2
    if above and above in (heading, heading.rpartition(" > ")[0]) and (says := DIFFERENT.search(line.text)):
        subject = content(line.text[: says.start()])
        # A longer one is the row of a table
        if len(line.text) < 200 and not POINTS.search(says.string[: says.start()]):
            return 2 if 2 * len(subject & here) >= len(subject) else None
    return 3 if rule == set() else None
