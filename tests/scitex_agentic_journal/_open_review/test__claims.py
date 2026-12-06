"""Claim ids read from a real Live Paper bundle on disk."""

from __future__ import annotations

import json

from scitex_agentic_journal import open_review as rv


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def test_claims_are_read_from_the_bundle(tmp_path):
    # Arrange
    write(
        tmp_path / "data/live_paper/bundle/claims.json",
        {"claims": {"throughput": {"context": "Requests  per\nsecond"}}},
    )
    # Act
    claims = rv.read_claims(tmp_path)
    # Assert
    assert claims == {"throughput": "Requests per second"}


def test_the_most_specific_bundle_location_wins(tmp_path):
    # Arrange
    write(tmp_path / "claims.json", {"root": {"text": "r"}})
    write(tmp_path / "data/live_paper/built/claims.json", {"built": {"text": "b"}})
    # Act
    claims = rv.read_claims(tmp_path)
    # Assert
    assert claims == {"built": "b"}


def test_list_shapes_and_missing_files_are_handled(tmp_path):
    # Arrange
    data = {"claims": [{"id": "C1", "statement": "s"}, {"claim_id": "C2"}, "junk"]}
    # Act
    parsed = rv.parse_claims(data)
    absent = rv.read_claims(tmp_path / "nowhere")
    # Assert
    assert (parsed, absent) == ({"C1": "s", "C2": ""}, {})


def test_unreadable_json_gives_no_claims(tmp_path):
    # Arrange
    (tmp_path / "claims.json").write_text("{not json", encoding="utf-8")
    # Act
    claims = rv.read_claims(tmp_path)
    # Assert
    assert claims == {}


def test_a_claims_file_linked_from_outside_the_project_is_ignored(tmp_path):
    # Arrange
    outside = tmp_path / "outside"
    write(outside / "claims.json", {"secret": {"text": "x"}})
    project = tmp_path / "project"
    project.mkdir()
    (project / "claims.json").symlink_to(outside / "claims.json")
    # Act
    claims = rv.read_claims(project)
    # Assert
    assert (claims, rv.find_claims_file(project)) == ({}, None)


# EOF
