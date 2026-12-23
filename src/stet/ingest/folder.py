"""Reads a folder of files. `index.yaml` names every file and says who may read it.

Nothing is guessed. A file that the index does not name, or names without an access group, stops the import.
"""

from pathlib import Path

import yaml
from pydantic import ValidationError

from stet.ingest import readers
from stet.ingest.model import Block, Document, Version


class FolderError(Exception):
    pass


def _read_file(path: Path, title: str) -> list[Block] | list[Version]:
    name = path.name.lower()
    if name.endswith(".wiki.json"):
        versions = readers.read_wiki(path.read_text("utf-8"))
        for old in versions[:-1]:
            old.publisher_status, old.publisher_note = "out of date", "Replaced by a later edit"
        return versions
    if name.endswith(".chat.json"):
        return readers.read_chat(path.read_text("utf-8"))
    match path.suffix.lower():
        case ".pdf":
            return readers.read_pdf(path.read_bytes())
        case ".docx":
            return readers.read_docx(path.read_bytes())
        case ".eml":
            return readers.read_email(path.read_bytes())
        case ".csv":
            return readers.read_csv(path.read_text("utf-8"), title)
        case ".md":
            return readers.read_markdown(path.read_text("utf-8"))
        case ".html":
            return readers.read_html(path.read_text("utf-8"))
        case other:
            raise FolderError(f"{path.name}: there is no reader for {other or 'this kind of file'}")


def read_folder(folder: Path) -> list[Document]:
    folder = folder.resolve()
    index = yaml.safe_load((folder / "index.yaml").read_text("utf-8"))
    ignored = set(index.get("ignore_lines", []))
    documents, used = [], {folder / "index.yaml"}
    for entry in index["documents"]:
        versions = []
        for item in entry.get("versions", []):
            path = (folder / item["file"]).resolve()
            if not path.is_relative_to(folder):
                raise FolderError(f"{item['file']}: the file is outside the folder")
            if path in used:
                raise FolderError(f"{item['file']}: the file is listed more than once")
            used.add(path)
            details, blocks = {k: v for k, v in item.items() if k != "file"}, []
            for part in _read_file(path, entry.get("title", "")):
                if isinstance(part, Version):
                    versions.append(part)
                elif part.text not in ignored:
                    blocks.append(part)
            if blocks:
                versions.append({**details, "blocks": blocks})
        try:
            documents.append(Document.model_validate({**entry, "versions": versions}))
        except ValidationError as error:
            problems = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in error.errors()[:3])
            raise FolderError(
                f"{entry.get('key', 'a document without a key')} was refused. {problems}"
            ) from error
    if missing := sorted(
        str(p.relative_to(folder)) for p in folder.rglob("*") if p.is_file() and p not in used
    ):
        raise FolderError(
            f"These files are not in index.yaml, so nobody knows who may read them: {', '.join(missing)}"
        )
    return documents
