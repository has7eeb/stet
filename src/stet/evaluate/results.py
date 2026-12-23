"""Shows a result and saves it with the name of the code that made it, so anyone can run the same code again."""

import json
import subprocess
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, cwd=ROOT, check=True).stdout.strip()


def destination(args: Sequence[str]) -> Path | None:
    """The file named after `--save`. Asked for before the work starts, because the work can take minutes."""
    if args[:1] != ("--save",) or len(args) != 2:
        return None
    if _git("status", "--porcelain", "--", ".", ":!docs/results"):
        raise SystemExit("Commit your changes first. A saved result must name the code that made it.")
    return Path(args[1])


def write(result: dict, path: Path | None) -> None:
    print(json.dumps({k: v for k, v in result.items() if k != "places"}, indent=1, ensure_ascii=False))
    if path:
        about = {
            "measured_at": datetime.now(UTC).isoformat(timespec="minutes"),
            "commit": _git("rev-parse", "--short", "HEAD"),
        }
        path.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps({**about, **result}, indent=1, ensure_ascii=False)
        path.write_text(text + "\n", "utf-8", newline="\n")
