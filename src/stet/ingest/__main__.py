"""Command line for preparing a database.

python -m stet.ingest migrate
python -m stet.ingest setup path/to/workspaces.yaml
python -m stet.ingest load <workspace> <folder or file> ...
"""

import gzip
import hashlib
import sys
import time
from pathlib import Path

import numpy as np
import psycopg
import yaml
from psycopg.conninfo import conninfo_to_dict

from stet.db.migrate import migrate
from stet.ingest.folder import read_folder
from stet.ingest.load import load, setup_workspaces
from stet.ingest.model import Document
from stet.models.local import EMBEDDING_MODEL, Embedder, Floats
from stet.settings import settings


class CachedEmbedder:
    """Keeps vectors on disk, because making thousands of them takes minutes and the text rarely changes.

    One text at a time. The vector of a compressed model changes with the other texts in its batch, so a load would not
    give the same result twice, and a hidden passage could move a visible one.
    """

    def __init__(
        self, name: str = EMBEDDING_MODEL, folder: Path = Path("cache/passages"), batch: int = 1
    ) -> None:
        self.model, self._path = Embedder(name, batch=batch), folder / f"{name}.npz"
        self._known: dict[str, Floats] = {}
        if self._path.exists():
            with np.load(self._path) as saved:
                self._known = dict(zip(saved["keys"].tolist(), saved["vectors"], strict=True))

    def __call__(self, texts: list[str]) -> Floats:
        keys = [hashlib.sha256(t.encode()).hexdigest() for t in texts]
        new = {k: t for k, t in zip(keys, texts, strict=True) if k not in self._known}
        for start in range(0, len(new), 1024):
            part = list(new.items())[start : start + 1024]
            self._known |= dict(
                zip((k for k, _ in part), self.model.passages([t for _, t in part]), strict=True)
            )
            print(f"  {min(start + 1024, len(new))} of {len(new)} new passages", flush=True)
        if new:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            np.savez(
                self._path, keys=np.array(list(self._known)), vectors=np.stack(list(self._known.values()))
            )
        return np.stack([self._known[k] for k in keys]) if keys else self.model.passages([])


def read(path: Path) -> list[Document]:
    if path.is_dir():
        return read_folder(path)
    with gzip.open(path, "rt", encoding="utf-8") as lines:
        return [Document.model_validate_json(line) for line in lines]


def password_in(url: str) -> str | None:
    return conninfo_to_dict(url).get("password")  # pyright: ignore[reportReturnType]


def main(command: str, *args: str) -> None:
    if not (secret := settings().owner_url):
        raise SystemExit("Set STET_OWNER_URL first. See .env.example.")
    url, started = secret.get_secret_value(), time.monotonic()
    if command == "migrate":
        app = settings().app_url
        print("applied:", migrate(url, password_in(app.get_secret_value()) if app else None) or "nothing new")
        return
    if command not in ("setup", "load") or not args:
        raise SystemExit(__doc__)
    # Each step opens its own transaction, so none stays open while vectors are made
    with psycopg.connect(url, autocommit=True) as conn:
        if command == "setup":
            setup_workspaces(conn, yaml.safe_load(Path(args[0]).read_text("utf-8")))
        else:
            if len(args) < 2:
                raise SystemExit("Name the files to load. A load replaces everything in the workspace.")
            documents = [d for path in args[1:] for d in read(Path(path))]
            embed = CachedEmbedder()
            print(load(conn, args[0], documents, embed, embed.model.name))
    print(f"done in {time.monotonic() - started:.0f} s")


if __name__ == "__main__":
    main(*(sys.argv[1:] or ["help"]))
