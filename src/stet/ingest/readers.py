"""Readers for each kind of file. They keep the words, the headings and the page numbers, and nothing else."""

import csv
import email
import email.policy
import email.utils
import io
import json
import logging
import re
from datetime import date, datetime
from itertools import zip_longest
from statistics import median

import docx
import pypdfium2 as pdfium
from bs4 import BeautifulSoup, Tag
from bs4.element import NavigableString
from docx.table import Table

from stet.ingest.model import Block, Version

log = logging.getLogger(__name__)

WEB_HEADINGS = {"h1": 1, "h2": 2, "h3": 3, "h4": 4, "h5": 5, "h6": 6}
BULLET = re.compile(r"[•●▪◦○■\uf0b7–-]\s?")
MARKS = re.compile(r"\*\*|__|`")


def _tidy(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _without_numbers(text: str) -> str:
    return re.sub(r"\d+", "#", _tidy(text))


def _long_date(d: date) -> str:
    return f"{d.day} {d:%B %Y}"


class _Headings:
    """Remembers the headings above the current line, for example 'Timing > Older work'."""

    def __init__(self) -> None:
        self._open: list[tuple[int, str]] = []

    def add(self, level: int, text: str) -> None:
        self._open = [h for h in self._open if h[0] < level] + [(level, text)]

    def __str__(self) -> str:
        return " > ".join(text for _, text in self._open)


def _rows(rows: list[list[str]]) -> list[str]:
    """Write each table row with its column names, so a row still makes sense on its own."""
    if len(rows) < 2 or not any(rows[0]):
        return ["; ".join(filter(None, row)) for row in rows if any(row)]
    names = rows[0]
    return [
        "; ".join(f"{n}: {v}" if n else v for n, v in zip_longest(names[: len(row)], row) if v)
        for row in rows[1:]
        if any(row)
    ]


def _grid(table: Tag) -> list[list[str]]:
    """A cell that covers several columns or rows is repeated in each, so every value stays under its own name."""
    grid: list[dict[int, str]] = []
    waiting: dict[tuple[int, int], str] = {}
    for y, tr in enumerate(table.find_all("tr")):
        row = {x: text for (at, x), text in waiting.items() if at == y}
        x = 0
        for cell in tr.find_all(["th", "td"]):
            while x in row:
                x += 1
            wide, tall = (
                int(n) if (n := str(cell.get(k, "1"))).isdigit() else 1 for k in ("colspan", "rowspan")
            )
            for column in range(x, x + min(max(wide, 1), 50)):
                row[column] = _tidy(cell.get_text(" "))
                for below in range(y + 1, y + min(max(tall, 1), 500)):
                    waiting[below, column] = row[column]
        grid.append(row)
    return [[row.get(x, "") for x in range(max(row, default=-1) + 1)] for row in grid]


def read_html(html: str) -> list[Block]:
    soup = BeautifulSoup(html, "html.parser")
    for junk in soup.select(
        "script, style, template, [hidden], sup a.footnote, sup a[role=doc-noteref], a[role=doc-backlink]"
    ):
        junk.decompose()
    for line_break in soup.find_all("br"):
        line_break.replace_with(" ")
    headings, blocks = _Headings(), []

    def add(text: str) -> None:
        if text := _tidy(text):
            blocks.append(Block(heading=str(headings), text=text))

    def walk(node: Tag) -> None:
        for child in node.children:
            if type(child) is NavigableString:  # not its subclasses, such as comments, which no reader sees
                add(str(child))
            elif not isinstance(child, Tag):
                continue
            elif child.name in WEB_HEADINGS:
                headings.add(WEB_HEADINGS[child.name], _tidy(child.get_text()))
            elif child.name == "table":
                for row in _rows(_grid(child)):
                    add(row)
            elif child.name == "li":
                nested = [inner.extract() for inner in child.find_all(["ul", "ol"], recursive=False)]
                add(child.get_text())
                for inner in nested:
                    walk(inner)
            elif child.name in {"p", "dt", "dd", "pre", "figcaption", "address"}:
                add(child.get_text())
            else:
                walk(child)

    walk(soup)
    return blocks


def _is_bold(page: pdfium.PdfTextPage, index: int) -> bool:
    if not (obj := page.get_textobj(index)):
        return False
    font = obj.get_font()
    return font.get_weight() >= 600 or "bold" in font.get_base_name().lower()


def read_pdf(data: bytes) -> list[Block]:
    """Read lines with their size and weight, drop repeated headers and footers, and rebuild paragraphs."""
    lines: list[
        tuple[int, str, float, bool, float]
    ] = []  # page, text, size, bold, distance from the line above
    margin: set[int] = set()  # places in `lines`
    edges: dict[str, set[int]] = {}  # lines in the page margins, numbers removed, and the pages they are on
    pdf = pdfium.PdfDocument(data)
    try:
        for number, page in enumerate(pdf, start=1):
            text_page, above = page.get_textpage(), None
            # pdfium writes U+FFFE for a hyphen at the end of a line
            whole, at, height = text_page.get_text_range().replace("\ufffe", "-"), 0, page.get_height()
            for raw in whole.split("\n"):
                text, start = raw.strip(), at + len(raw) - len(raw.lstrip())
                at += len(raw) + 1
                if not text:
                    continue
                _, bottom, _, top = text_page.get_charbox(start, loose=True)
                # The whole line must be bold. A bold number at the start does not make a heading.
                last = start + len(text) - 1
                bold = all(_is_bold(text_page, at) for at in {start, (start + last) // 2, last})
                lines.append(
                    (
                        number,
                        _tidy(text),
                        round(top - bottom, 1),
                        bold,
                        (above - top) if above is not None else 0,
                    )
                )
                above = bottom
                if bottom > height * 0.92 or top < height * 0.08:
                    margin.add(len(lines) - 1)
                    edges.setdefault(_without_numbers(text), set()).add(number)
            if not whole.strip():
                log.warning("page %s has no text. A scanned page needs text recognition first", number)
    finally:
        pdf.close()
    if not lines:
        return []

    pages = max(line[0] for line in lines)
    repeated = {text for text, on in edges.items() if pages >= 3 and len(on) >= pages * 0.6}
    page_number = re.compile(r"(page )?\d+( of \d+)?", re.I)
    lines = [
        line
        for n, line in enumerate(lines)
        if n not in margin or not (_without_numbers(line[1]) in repeated or page_number.fullmatch(line[1]))
    ]
    if not lines:
        return []
    body_size = median(size for _, text, size, *_ in lines for _ in text.split())
    # A small number on its own line marks a footnote. A figure of the usual size is part of the text.
    lines = [line for line in lines if not (re.fullmatch(r"\d{1,2}", line[1]) and line[2] < body_size * 0.8)]

    headings, blocks = _Headings(), []
    previous: tuple | None = None
    for page, text, size, bold, gap in lines:
        big = size > body_size * 1.12
        looks_like_text = BULLET.match(text) or text[0].islower() or text.endswith((".", ";", ","))
        is_heading = (big or bold) and len(text.split()) <= 14 and not looks_like_text
        if is_heading:
            level = 1 if size > body_size * 1.5 else 2 if big else 3
            if previous and previous[0] == "heading" and previous[1] == level and 0 <= gap < size * 0.6:
                text = f"{previous[2]} {text}"
            headings.add(level, text)
            previous = ("heading", level, text)
            continue
        new_item = BULLET.match(text) or re.match(r"(\d+(\.\d+)*[.)]?|\(?[a-z]\)|[a-z]\.)\s", text)
        continues = (
            previous and previous[0] == "text" and not new_item and (gap < size * 0.75 or page != previous[1])
        )
        if continues and not (page != previous[1] and blocks[-1].text.endswith((".", ":"))):  # pyright: ignore[reportOptionalSubscript]
            joiner = "" if blocks[-1].text.endswith("-") else " "
            blocks[-1].text += joiner + text
        else:
            blocks.append(Block(heading=str(headings), text=text, page=page))
        previous = ("text", page)
    return blocks


def read_docx(data: bytes) -> list[Block]:
    headings, blocks = _Headings(), []
    for item in docx.Document(io.BytesIO(data)).iter_inner_content():
        if isinstance(item, Table):
            rows = _rows([[_tidy(c.text) for c in row.cells] for row in item.rows])
            blocks += [Block(heading=str(headings), text=row) for row in rows]
        elif text := _tidy(item.text):
            style = (item.style.name if item.style else "") or ""
            if match := re.match(r"Heading (\d)", style):
                headings.add(int(match[1]), text)
            elif style == "Title":
                headings.add(0, text)
            else:
                blocks.append(Block(heading=str(headings), text=text))
    return blocks


def read_email(data: bytes) -> list[Block]:
    message = email.message_from_bytes(data, policy=email.policy.default)
    names = [email.utils.parseaddr(str(message[k] or ""))[0] or "unknown" for k in ("From", "To")]
    sent = email.utils.parsedate_to_datetime(str(message["Date"]))
    part = message.get_body(("plain",))
    lines = [_tidy(line) for line in (part.get_content() if part else "").splitlines()]
    heading = f"Email from {names[0]} to {names[1]}, {_long_date(sent)}: {message['Subject']}"
    text = "\n".join(filter(None, lines))
    return [Block(heading=heading, text=text)] if text else []


def read_chat(raw: str) -> list[Block]:
    data, days = json.loads(raw), {}
    for m in data["messages"]:
        day = datetime.fromisoformat(m["at"]).date()
        days.setdefault(day, []).append(f"{m['from']}: {_tidy(m['text'])}")
    return [
        Block(heading=f"Chat in {data['channel']}, {_long_date(day)}", text="\n".join(said))
        for day, said in days.items()
    ]


def read_markdown(raw: str) -> list[Block]:
    headings, blocks, paragraph = _Headings(), [], []

    def flush() -> None:
        if text := _tidy(" ".join(paragraph)):
            blocks.append(Block(heading=str(headings), text=text))
        paragraph.clear()

    for line in [*raw.splitlines(), ""]:
        text = MARKS.sub("", line).strip()
        if match := re.match(r"(#+)\s+(.*)", text):
            flush()
            headings.add(len(match[1]), match[2])
        elif match := re.match(r"(?:[-*]|\d+\.)\s+(.*)", text):
            flush()
            paragraph.append(match[1])
        elif text:
            paragraph.append(text)
        else:
            flush()
    return blocks


def read_wiki(raw: str) -> list[Version]:
    """A wiki page keeps its history. Each edit becomes one version of the document."""
    return [
        Version(
            label=f"Edit {r['id']}",
            file_changed_on=date.fromisoformat(r["edited"]),
            blocks=read_markdown(r["text"]),
        )
        for r in json.loads(raw)["revisions"]
    ]


def read_csv(raw: str, title: str) -> list[Block]:
    rows = [[_tidy(v) for v in row] for row in csv.reader(io.StringIO(raw.removeprefix("\ufeff")))]
    if not rows:
        return []
    rows[0] = [name.replace("_", " ") for name in rows[0]]
    return [Block(heading=title, text=row) for row in _rows(rows)]
