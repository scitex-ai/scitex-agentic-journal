"""Tests for `_publish/_load_records.py` — strict on-disk record reader."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scitex_agentic_journal._publish import (
    PublishLoadError,
    PublishRecords,
    load_submission_records,
)

from .._pipeline_helpers import SUBMISSION_ID, ready_to_publish

# ---------- happy path ------------------------------------------------------


def test_load_submission_records_returns_publish_records_instance(
    tmp_path: Path,
) -> None:
    # Arrange
    home = tmp_path / "home"
    ready_to_publish(home)
    # Act
    records = load_submission_records(SUBMISSION_ID, home=home)
    # Assert
    assert isinstance(records, PublishRecords)


def test_load_submission_records_threads_submission_id_through(
    tmp_path: Path,
) -> None:
    # Arrange
    home = tmp_path / "home"
    ready_to_publish(home)
    # Act
    records = load_submission_records(SUBMISSION_ID, home=home)
    # Assert
    assert records.submission_id == SUBMISSION_ID


def test_load_submission_records_threads_manuscript_dir_from_gate1(
    tmp_path: Path,
) -> None:
    # Arrange
    home = tmp_path / "home"
    ready_to_publish(home)
    # Act
    records = load_submission_records(SUBMISSION_ID, home=home)
    # Assert
    assert records.manuscript_dir == home / "bundle"


def test_load_submission_records_threads_review_record_id_from_review(
    tmp_path: Path,
) -> None:
    # Arrange
    home = tmp_path / "home"
    folder = ready_to_publish(home)
    written = json.loads((folder / "review.json").read_text())["content_hash"]
    # Act
    records = load_submission_records(SUBMISSION_ID, home=home)
    # Assert
    assert records.review_record_id == written


def test_load_submission_records_threads_decision_record_id_from_decision(
    tmp_path: Path,
) -> None:
    # Arrange
    home = tmp_path / "home"
    folder = ready_to_publish(home)
    written = json.loads((folder / "decision.json").read_text())["content_hash"]
    # Act
    records = load_submission_records(SUBMISSION_ID, home=home)
    # Assert
    assert records.decision_record_id == written


def test_load_submission_records_threads_persistent_id_through(
    tmp_path: Path,
) -> None:
    # Arrange
    home = tmp_path / "home"
    ready_to_publish(home, persistent_id="scitex-aj-20260613-xyz-fedcba")
    # Act
    records = load_submission_records(SUBMISSION_ID, home=home)
    # Assert
    assert records.persistent_id == "scitex-aj-20260613-xyz-fedcba"


# ---------- error branches --------------------------------------------------


def test_load_submission_records_raises_when_submission_dir_missing(
    tmp_path: Path,
) -> None:
    # Arrange
    home = tmp_path / "home"
    # Act
    ctx = pytest.raises(PublishLoadError, match="no persisted submission")
    # Assert
    with ctx:
        load_submission_records("sub_2026_06_13_unknown", home=home)


def test_load_submission_records_raises_when_gate1_missing(
    tmp_path: Path,
) -> None:
    # Arrange
    home = tmp_path / "home"
    submission_dir = home / "submissions" / SUBMISSION_ID
    submission_dir.mkdir(parents=True)
    # Act
    ctx = pytest.raises(PublishLoadError, match="missing its gate1.json")
    # Assert
    with ctx:
        load_submission_records(SUBMISSION_ID, home=home)


def test_load_submission_records_raises_when_review_missing(
    tmp_path: Path,
) -> None:
    # Arrange
    home = tmp_path / "home"
    (ready_to_publish(home) / "review.json").unlink()
    # Act
    ctx = pytest.raises(PublishLoadError, match="missing its review.json")
    # Assert
    with ctx:
        load_submission_records(SUBMISSION_ID, home=home)


def test_load_submission_records_raises_when_decision_missing(
    tmp_path: Path,
) -> None:
    # Arrange
    home = tmp_path / "home"
    (ready_to_publish(home) / "decision.json").unlink()
    # Act
    ctx = pytest.raises(PublishLoadError, match="missing its decision.json")
    # Assert
    with ctx:
        load_submission_records(SUBMISSION_ID, home=home)


def test_load_submission_records_raises_when_persistent_id_missing(
    tmp_path: Path,
) -> None:
    # Arrange
    home = tmp_path / "home"
    (ready_to_publish(home) / "persistent_id.json").unlink()
    # Act
    ctx = pytest.raises(PublishLoadError, match="persistent_id.json")
    # Assert
    with ctx:
        load_submission_records(SUBMISSION_ID, home=home)


def test_load_submission_records_raises_when_decision_verdict_is_not_accept(
    tmp_path: Path,
) -> None:
    # Arrange
    home = tmp_path / "home"
    ready_to_publish(home, verdict="reject")
    # Act
    ctx = pytest.raises(PublishLoadError, match="cannot be published")
    # Assert
    with ctx:
        load_submission_records(SUBMISSION_ID, home=home)


def test_load_submission_records_raises_when_decision_verdict_is_revise(
    tmp_path: Path,
) -> None:
    # Arrange
    home = tmp_path / "home"
    ready_to_publish(home, verdict="revise")
    # Act
    ctx = pytest.raises(PublishLoadError, match="not 'accept'")
    # Assert
    with ctx:
        load_submission_records(SUBMISSION_ID, home=home)


def test_load_submission_records_raises_when_gate1_is_invalid_json(
    tmp_path: Path,
) -> None:
    # Arrange
    home = tmp_path / "home"
    submission_dir = home / "submissions" / SUBMISSION_ID
    submission_dir.mkdir(parents=True)
    (submission_dir / "gate1.json").write_text("{not-json", encoding="utf-8")
    # Act
    ctx = pytest.raises(PublishLoadError, match="not valid JSON")
    # Assert
    with ctx:
        load_submission_records(SUBMISSION_ID, home=home)


def test_load_submission_records_raises_when_review_content_hash_missing(
    tmp_path: Path,
) -> None:
    # Arrange
    home = tmp_path / "home"
    submission_dir = ready_to_publish(home)
    (submission_dir / "review.json").write_text(
        json.dumps({"submission_id": SUBMISSION_ID}), encoding="utf-8"
    )
    # Act
    ctx = pytest.raises(PublishLoadError, match="content_hash")
    # Assert
    with ctx:
        load_submission_records(SUBMISSION_ID, home=home)
