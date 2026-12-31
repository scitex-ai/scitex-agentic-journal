"""Record helpers: id validation and atomic, hashable records."""

from __future__ import annotations

import pytest

from scitex_agentic_journal._records import (
    RecordError,
    canonical_json,
    read_record,
    sha256_hex,
    submission_dir,
    submission_sha256,
    tree_sha256,
    write_record,
    write_text_atomic,
)


@pytest.mark.parametrize("bad", ["aj-0123456789abcdef\n", "../aj-0123456789abcdef", "aj-XYZ"])
def test_malformed_submission_ids_are_refused(tmp_path, bad):
    # Arrange
    home = tmp_path
    # Act
    call = lambda: submission_dir(bad, home)  # noqa: E731
    # Assert
    with pytest.raises(RecordError):
        call()


def test_directory_at_record_path_is_not_a_missing_record(tmp_path):
    # Arrange
    path = tmp_path / "intake.json"
    path.mkdir()
    # Act
    expected_error = pytest.raises(RecordError, match="not a regular file")
    # Assert
    with expected_error:
        read_record(path)


def test_atomic_write_preserves_previous_record_on_encoding_failure(tmp_path):
    # Arrange
    path = tmp_path / "review.json"
    path.write_text("{}", encoding="utf-8")
    # Act
    try:
        write_text_atomic(path, "\ud800")
    except UnicodeEncodeError:
        failed = True
    else:
        failed = False
    # Assert
    assert failed and path.read_bytes() == b"{}" and list(tmp_path.iterdir()) == [path]


def test_written_record_round_trips(tmp_path):
    # Arrange
    path = tmp_path / "r.json"
    write_record(path, {"b": 1, "a": [1, 2]})
    # Act
    loaded = read_record(path)
    # Assert
    assert canonical_json(loaded) == canonical_json({"a": [1, 2], "b": 1})


def test_a_link_out_of_the_folder_is_refused(tmp_path):
    # Arrange
    (tmp_path / "outside").mkdir()
    (tmp_path / "paper").mkdir()
    (tmp_path / "paper" / "data").symlink_to(tmp_path / "outside")
    # Act
    call = lambda: tree_sha256(tmp_path / "paper")
    # Assert
    with pytest.raises(RecordError, match="link to something outside"):
        call()


def test_a_link_inside_the_folder_counts_by_where_it_points(tmp_path):
    # Arrange
    for name in ("a", "b"):
        (tmp_path / name).write_text("same")
    (tmp_path / "link").symlink_to("a")
    before = tree_sha256(tmp_path)
    (tmp_path / "link").unlink()
    (tmp_path / "link").symlink_to("b")
    # Act
    after = tree_sha256(tmp_path)
    # Assert
    assert after != before


def test_a_renamed_file_changes_the_hash_of_the_folder(tmp_path):
    # Arrange
    (tmp_path / "a").write_text("same")
    before = tree_sha256(tmp_path)
    (tmp_path / "a").rename(tmp_path / "b")
    # Act
    after = tree_sha256(tmp_path)
    # Assert
    assert after != before


def test_the_hash_of_a_folder_is_that_of_earlier_uploads(tmp_path):
    # Arrange
    (tmp_path / "a").write_bytes(b"xyz")
    # Act
    digest = tree_sha256(tmp_path)
    # Assert
    assert digest == sha256_hex(
        (1).to_bytes(8, "big") + b"a" + (3).to_bytes(8, "big") + b"xyz"
    )


def test_a_clew_project_outside_the_paper_folder_counts_too(tmp_path):
    # Arrange
    for name in ("paper", "project"):
        (tmp_path / name).mkdir()
    before = submission_sha256(tmp_path / "paper", tmp_path / "project")
    (tmp_path / "project" / "claims.json").write_text("{}")
    # Act
    after = submission_sha256(tmp_path / "paper", tmp_path / "project")
    # Assert
    assert after != before
