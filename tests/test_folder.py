"""A folder of files plus an index. The index says who may read each file."""

import pytest
import yaml

from stet.ingest.folder import FolderError, read_folder

ENTRY = {
    "key": "pay",
    "title": "Pay",
    "source": "files",
    "access_group": "everyone",
    "versions": [{"file": "pay.md"}],
}


def folder(tmp_path, *entries, **extra):
    (tmp_path / "index.yaml").write_text(yaml.safe_dump({"documents": list(entries), **extra}), "utf-8")
    (tmp_path / "pay.md").write_text("# Terms\n\nPay in 60 days.\n\nDo not copy.\n", "utf-8")
    return tmp_path


def test_a_listed_file_is_read(tmp_path):
    [doc] = read_folder(folder(tmp_path, ENTRY))
    assert (doc.key, doc.access_group) == ("pay", "everyone")
    assert [b.text for b in doc.versions[0].blocks] == ["Pay in 60 days.", "Do not copy."]


def test_a_file_with_no_access_group_is_refused(tmp_path):
    with pytest.raises(FolderError, match=r"pay.*access_group"):
        read_folder(folder(tmp_path, {k: v for k, v in ENTRY.items() if k != "access_group"}))


@pytest.mark.parametrize("group", ["", "  ", None])
def test_an_empty_access_group_is_refused(tmp_path, group):
    with pytest.raises(FolderError, match="access_group"):
        read_folder(folder(tmp_path, ENTRY | {"access_group": group}))


def test_a_file_missing_from_the_index_is_refused(tmp_path):
    folder(tmp_path, ENTRY)
    (tmp_path / "secret.md").write_text("x", "utf-8")
    with pytest.raises(FolderError, match=r"secret\.md"):
        read_folder(tmp_path)


def test_a_path_outside_the_folder_is_refused(tmp_path):
    (tmp_path / "outside.md").write_text("x", "utf-8")
    inner = tmp_path / "inner"
    inner.mkdir()
    with pytest.raises(FolderError, match="outside"):
        read_folder(folder(inner, ENTRY | {"versions": [{"file": "pay.md"}, {"file": "../outside.md"}]}))


def test_a_company_notice_repeated_in_every_file_is_left_out(tmp_path):
    [doc] = read_folder(folder(tmp_path, ENTRY, ignore_lines=["Do not copy."]))
    assert [b.text for b in doc.versions[0].blocks] == ["Pay in 60 days."]


def test_older_wiki_edits_are_marked_out_of_date(tmp_path):
    folder(tmp_path, {**ENTRY, "versions": [{"file": "pay.wiki.json"}]})
    (tmp_path / "pay.md").unlink()
    (tmp_path / "pay.wiki.json").write_text(
        '{"revisions": [{"id": 1, "edited": "2024-01-01", "text": "Old."}, {"id": 2, "edited": "2025-01-01", "text": "New."}]}',
        "utf-8",
    )
    [doc] = read_folder(tmp_path)
    assert [(v.label, v.publisher_status) for v in doc.versions] == [
        ("Edit 1", "out of date"),
        ("Edit 2", None),
    ]


def test_one_file_cannot_be_listed_for_two_documents(tmp_path):
    """Otherwise a private file could also be listed for everyone."""
    with pytest.raises(FolderError, match="more than once"):
        read_folder(folder(tmp_path, ENTRY, ENTRY | {"key": "pay-2", "access_group": "board"}))
