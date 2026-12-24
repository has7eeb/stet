"""Turns the written Markdown into real files: PDF, Word, email, chat, wiki and table exports.

The readers then have to do real work on real formats, as they would in a company.
    uv run python scripts/build_halvenstow.py
    uv run python scripts/build_halvenstow.py --from data/held-back/org --to cache/held-back ferries
"""

import csv
import io
import json
import shutil
import sys
from datetime import date, datetime
from email.message import EmailMessage
from email.utils import format_datetime
from html import escape
from pathlib import Path

import docx
import yaml
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

ROOT = Path(__file__).resolve().parents[1]
SOURCE, OUT = ROOT / "data/halvenstow", ROOT / "cache/halvenstow"
NOTICE = "Invented document. Halvenstow is a fictional company with no link to any government body."
DETAILS = ("published_on", "valid_from", "valid_to", "publisher_status")


def parse(path: Path) -> tuple[dict, str]:
    _, head, body = path.read_text("utf-8").split("---\n", 2)
    return yaml.safe_load(head), body.strip()


def blocks(body: str) -> list[tuple[bool, str]]:
    return [(line.startswith("# "), line.removeprefix("# ")) for line in body.splitlines() if line.strip()]


def pdf(meta: dict, body: str) -> bytes:
    out, styles = io.BytesIO(), getSampleStyleSheet()
    story = [Paragraph(escape(meta["title"]), styles["Title"])]
    for heading, text in blocks(body):
        story += [Paragraph(escape(text), styles["Heading2" if heading else "BodyText"]), Spacer(1, 6)]
    story.append(Paragraph(NOTICE, styles["BodyText"]))
    SimpleDocTemplate(out, pagesize=A4, title=meta["title"], subject=NOTICE, invariant=1).build(story)
    return out.getvalue()


def word(meta: dict, body: str) -> bytes:
    file, out = docx.Document(), io.BytesIO()
    file.core_properties.title, file.core_properties.comments = meta["title"], NOTICE
    file.sections[0].footer.paragraphs[0].text = NOTICE
    file.add_heading(meta["title"], 0)
    for heading, text in blocks(body):
        if heading:
            file.add_heading(text, 1)
        else:
            file.add_paragraph(text)
    file.save(out)
    return out.getvalue()


def split_fields(body: str) -> tuple[dict[str, str], list[str]]:
    lines, fields = body.splitlines(), {}
    while (
        lines and ": " in lines[0] and lines[0].split(":")[0] in ("from", "to", "subject", "date", "channel")
    ):
        name, value = lines.pop(0).split(": ", 1)
        fields[name] = value
    return fields, lines


def mail(_meta: dict, body: str) -> bytes:
    fields, lines = split_fields(body)
    message = EmailMessage()
    for name in ("from", "to"):
        message[name.title()] = f"{fields[name]} <{fields[name].split()[0].lower()}@halvenstow.example>"
    message["Subject"], message["Date"] = (
        fields["subject"],
        format_datetime(datetime.fromisoformat(fields["date"] + ":00+00:00")),
    )
    message["X-Notice"] = NOTICE
    message.set_content("\n\n".join(lines))
    return message.as_bytes()


def chat(_meta: dict, body: str) -> bytes:
    fields, lines = split_fields(body)
    said = [dict(zip(("at", "from", "text"), line.split(" | ", 2), strict=True)) for line in lines]
    for m in said:
        m["at"] += ":00Z"
    return json.dumps({"notice": NOTICE, "channel": fields["channel"], "messages": said}, indent=1).encode()


def table(_meta: dict, body: str) -> bytes:
    rows = list(csv.reader(io.StringIO(body)))
    assert len({len(r) for r in rows}) == 1, "every row needs the same number of columns"
    return body.encode()


WRITERS = {
    "pdf": (pdf, ".pdf"),
    "docx": (word, ".docx"),
    "email": (mail, ".eml"),
    "chat": (chat, ".chat.json"),
    "csv": (table, ".csv"),
}


def build(workspace: str) -> int:
    if workspace not in {p.name for p in SOURCE.iterdir() if p.is_dir()}:
        raise SystemExit(f"{workspace!r} is not a workspace in {SOURCE}")
    out = OUT / workspace
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    entries: dict[str, dict] = {}
    wikis: dict[str, list[dict]] = {}
    for path in sorted((SOURCE / workspace).rglob("*.md")):
        meta, body = parse(path)
        shared = {k: meta[k] for k in ("key", "title", "source", "access_group", "owner")}
        entry = entries.setdefault(meta["key"], {**shared, "synthetic": True, "versions": []})
        if any(entry[k] != v for k, v in shared.items()):
            raise SystemExit(
                f"{path.name}: the versions of one document must have the same title, source, group and owner"
            )
        if meta["format"] == "wiki":
            edit = {
                "id": int(meta["version"]),
                "edited": meta["published_on"],
                "editor": meta["owner"],
                "text": body,
            }
            wikis.setdefault(meta["key"], []).append(edit)
            continue
        write, suffix = WRITERS[meta["format"]]
        name = f"{path.stem}{suffix}"
        if (out / name).exists():
            raise SystemExit(f"{path}: another document already made {name}. File names must be different.")
        (out / name).write_bytes(write(meta, body))
        dates = {
            k: date.fromisoformat(v) if k != "publisher_status" else v for k in DETAILS if (v := meta.get(k))
        }
        entry["versions"].append({"file": name, "label": meta["version"], **dates})
    for key, edits in wikis.items():
        data = {
            "notice": NOTICE,
            "title": entries[key]["title"],
            "revisions": sorted(edits, key=lambda e: e["id"]),
        }
        (out / f"{key}.wiki.json").write_text(
            json.dumps(data, indent=1, ensure_ascii=False), "utf-8", newline="\n"
        )
        entries[key]["versions"].append({"file": f"{key}.wiki.json"})
    index = {"notice": NOTICE, "ignore_lines": [NOTICE], "documents": list(entries.values())}
    (out / "index.yaml").write_text(
        yaml.safe_dump(index, sort_keys=False, allow_unicode=True), "utf-8", newline="\n"
    )
    return len(entries)


if __name__ == "__main__":
    args = sys.argv[1:]
    if args[:1] == ["--from"]:
        SOURCE, OUT, args = ROOT / args[1], ROOT / args[3], args[4:]
        NOTICE = "Invented document. This company is fictional."
    print({name: build(name) for name in args or ("bids", "hr")})
