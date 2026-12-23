"""The two sides of a case become two documents, or two versions of one."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from measure_cases import documents


def side(key, version, text):
    return {
        "key": key, "title": "Berth prices", "source": "policies", "access_group": "everyone", "version": version,
        "sections": [{"heading": "Visitors", "text": text}], "words": text,
    }  # fmt: skip


def test_two_sides_with_one_key_are_two_versions_of_one_document():
    one, other = side("prices", "1", "A berth costs £31."), side("prices", "2", "A berth costs £34.")
    [document] = documents({"a": one, "b": other})
    assert [v.label for v in document.versions] == ["1", "2"]
    assert [d.key for d in documents({"a": one, "b": other | {"key": "notice"}})] == ["prices", "notice"]
