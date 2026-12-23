"""Stet is a general product. Everything about the demonstration company must stay in the data folder."""

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
FILES = [
    p
    for folder in ("src", "migrations", "web/src")
    for p in (ROOT / folder).rglob("*")
    if p.is_file() and p.suffix != ".pyc"
]
WORLD = yaml.safe_load((ROOT / "data/halvenstow/workspaces.yaml").read_text("utf-8"))
SUBJECTS = r"halvenstow|\bPPN\b|procurement|tender|doncaster|harbour offices|cyber essentials|\bgov\.?uk\b"
NAMES = "|".join(re.escape(p["name"]) for p in WORLD["people"].values())
KEYS = "|".join(re.escape(k) for w in WORLD["workspaces"].values() for k in w["sources"])


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.relative_to(ROOT).as_posix())
def test_the_engine_names_no_company_person_or_subject(path):
    found = re.findall(f"{SUBJECTS}|{NAMES}|{KEYS}", path.read_text("utf-8", errors="ignore"), re.IGNORECASE)
    assert not found
