"""The build script must never write one document over another or delete a folder that is not its own."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_halvenstow as module

HEAD = "---\nkey: {key}\ntitle: T\nsource: files\naccess_group: {group}\nowner: O\nformat: csv\nversion: v1\n---\na,b\n"


@pytest.fixture
def places(tmp_path, monkeypatch):
    monkeypatch.setattr(module, "SOURCE", tmp_path / "source")
    monkeypatch.setattr(module, "OUT", tmp_path / "out")
    for folder, group in (("general", "everyone"), ("private", "board")):
        path = tmp_path / "source/bids" / folder / "report.md"
        path.parent.mkdir(parents=True)
        path.write_text(HEAD.format(key=f"{folder}-report", group=group), "utf-8")
    return tmp_path


def test_two_files_with_the_same_name_stop_the_build(places):
    with pytest.raises(SystemExit, match=r"report\.csv"):
        module.build("bids")


@pytest.mark.parametrize("name", ["../keep", "", ".", "unknown"])
def test_only_a_known_workspace_is_built(places, name):
    kept = places / "keep"
    kept.mkdir()
    with pytest.raises(SystemExit, match="workspace"):
        module.build(name)
    assert kept.is_dir() and places.is_dir()
