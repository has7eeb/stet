"""Shows a result and saves it with the name of the code that made it, so anyone can run the same code again."""

import json
import subprocess
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, cwd=ROOT, check=True).stdout.strip()


def destination(args: Sequence[str]) -> tuple[Path, str] | None:
    """The file named after `--save`, and the commit. Asked for before the work starts, because it can take minutes."""
    if args[:1] != ("--save",) or len(args) != 2:
        return None
    if _git("status", "--porcelain", "--", ".", ":!docs/results"):
        raise SystemExit("Commit your changes first. A saved result must name the code that made it.")
    return Path(args[1]), _git("rev-parse", "--short", "HEAD")


def write(result: dict, to: tuple[Path, str] | None) -> None:
    print(
        json.dumps(
            {k: v for k, v in result.items() if k not in ("places", "each sentence")},
            indent=1,
            ensure_ascii=False,
        )
    )
    if to:
        path, commit = to
        about = {
            "measured_at": datetime.now(UTC).isoformat(timespec="minutes"),
            "commit": commit,
        }
        path.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps({**about, **result}, indent=1, ensure_ascii=False)
        path.write_text(text + "\n", "utf-8", newline="\n")
