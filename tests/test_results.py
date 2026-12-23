import json
import subprocess

import pytest

from stet.evaluate import results


@pytest.fixture
def repository(tmp_path, monkeypatch):
    def git(*args):
        subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True)  # noqa: S603, S607

    (tmp_path / "docs/results").mkdir(parents=True)
    (tmp_path / "code.py").write_text("one")
    git("init", "-q")
    git("add", "-A")
    git("-c", "user.name=T", "-c", "user.email=t@example.com", "commit", "-qm", "one")
    monkeypatch.setattr(results, "ROOT", tmp_path)
    return tmp_path


def test_a_saved_result_names_the_code_that_made_it(repository):
    path = repository / "docs/results/x.json"
    results.write({"a": 1}, results.destination(("--save", str(path))))
    # A second script can save its own result without a commit in between
    results.write({"a": 2}, results.destination(("--save", str(path))))
    saved = json.loads(path.read_text("utf-8"))
    assert saved["a"] == 2
    assert len(saved["commit"]) >= 7


def test_a_result_from_changed_code_is_not_saved(repository):
    (repository / "code.py").write_text("two")
    assert results.destination(()) is None
    with pytest.raises(SystemExit):
        results.destination(("--save", "x.json"))
