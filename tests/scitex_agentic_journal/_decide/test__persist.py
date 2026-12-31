"""Tests for `_decide/_persist.py` — decision.json writer + content_hash."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

from scitex_agentic_journal._decide import (
    DecisionEngine,
    DecisionRecord,
    PersistedDecision,
    load_review_record,
    persist_decision,
)
from scitex_agentic_journal._decide._persist import DECISION_RECORD_FILENAME
from scitex_agentic_journal._review import persist_review

from .._pipeline_helpers import SUBMISSION_ID, live_review, write_gate1

_FIXED_TIME = datetime(2026, 6, 13, 12, 0, 0, tzinfo=timezone.utc)  # stx-allow: STX-NL001


def _decision(home: Path) -> DecisionRecord:
    """A decision whose submission and review lie under ``home``."""
    write_gate1(home)
    persist_review(live_review(), home=home, now=_FIXED_TIME)
    return DecisionEngine().decide(live_review(), now=_FIXED_TIME)


def test_decision_survives_process_death(tmp_path, interrupt_save):
    # Arrange
    record = _decision(tmp_path)
    folder = tmp_path / "submissions" / record.submission_id
    path = folder / DECISION_RECORD_FILENAME

    def save():
        return persist_decision(record, home=tmp_path, now=_FIXED_TIME)

    interrupt_save(path, save)
    # Act
    receipt = save()
    # Assert
    assert (
        receipt.record_path == path
        and json.loads(path.read_text())["content_hash"] == receipt.content_hash
        and not list(folder.glob(".decision-*"))
    )


def test_decide_relative_home_returns_absolute_receipt(tmp_path: Path, process):
    # Arrange
    process.chdir(tmp_path)
    record = _decision(tmp_path / "home")
    # Act
    saved = persist_decision(record, home=Path("home"), now=_FIXED_TIME)
    process.chdir(tmp_path / "home")
    # Assert
    assert saved.record_path.is_absolute() and saved.record_path.is_file()


def test_decision_replacement_keeps_open_readers_on_previous_record(tmp_path: Path):
    # Arrange
    record = _decision(tmp_path)
    path = persist_decision(record, home=tmp_path, now=_FIXED_TIME).record_path
    later = _FIXED_TIME.replace(minute=1)
    # Act
    with path.open(encoding="utf-8") as reader:
        current = load_review_record(record.submission_id, home=tmp_path)
        replacement = DecisionEngine().decide(current, now=later)
        persist_decision(replacement, home=tmp_path, now=later)
        previous = json.load(reader)
    current = json.loads(path.read_text(encoding="utf-8"))
    # Assert
    assert (previous["written_at_utc"], current["written_at_utc"]) == (
        _FIXED_TIME.isoformat(),
        later.isoformat(),
    )


def test_persist_decision_returns_persisted_decision_instance(tmp_path: Path) -> None:
    # Arrange
    record = _decision(tmp_path / "home")
    # Act
    persisted = persist_decision(record, home=tmp_path / "home", now=_FIXED_TIME)
    # Assert
    assert isinstance(persisted, PersistedDecision)


def test_persist_decision_writes_record_file_under_submission_dir(
    tmp_path: Path,
) -> None:
    # Arrange
    record = _decision(tmp_path / "home")
    # Act
    persisted = persist_decision(record, home=tmp_path / "home", now=_FIXED_TIME)
    # Assert
    assert persisted.record_path.is_file()


def test_persist_decision_record_path_uses_canonical_filename(
    tmp_path: Path,
) -> None:
    # Arrange
    record = _decision(tmp_path / "home")
    # Act
    persisted = persist_decision(record, home=tmp_path / "home", now=_FIXED_TIME)
    # Assert
    assert persisted.record_path.name == DECISION_RECORD_FILENAME


def test_persist_decision_content_hash_uses_sha256_prefix(tmp_path: Path) -> None:
    # Arrange
    record = _decision(tmp_path / "home")
    pattern = re.compile(r"^sha256:[0-9a-f]{64}$")
    # Act
    persisted = persist_decision(record, home=tmp_path / "home", now=_FIXED_TIME)
    # Assert
    assert pattern.match(persisted.content_hash)


def test_persist_decision_content_hash_is_deterministic_for_identical_inputs(
    tmp_path: Path,
) -> None:
    """Two persistences of the same record must produce the same content_hash."""
    # Arrange
    record = _decision(tmp_path / "home")
    # Act
    a = persist_decision(record, home=tmp_path / "home", now=_FIXED_TIME)
    b = persist_decision(record, home=tmp_path / "home", now=_FIXED_TIME)
    # Assert
    assert a.content_hash == b.content_hash


def test_persist_decision_payload_carries_record_block(tmp_path: Path) -> None:
    # Arrange
    record = _decision(tmp_path / "home")
    # Act
    persisted = persist_decision(record, home=tmp_path / "home", now=_FIXED_TIME)
    payload = json.loads(persisted.record_path.read_text(encoding="utf-8"))
    # Assert
    assert "record" in payload


def test_persist_decision_payload_carries_content_hash_field(tmp_path: Path) -> None:
    # Arrange
    record = _decision(tmp_path / "home")
    # Act
    persisted = persist_decision(record, home=tmp_path / "home", now=_FIXED_TIME)
    payload = json.loads(persisted.record_path.read_text(encoding="utf-8"))
    # Assert
    assert payload["content_hash"] == persisted.content_hash


def test_persist_decision_payload_carries_submission_id(tmp_path: Path) -> None:
    # Arrange
    record = _decision(tmp_path / "home")
    # Act
    persisted = persist_decision(record, home=tmp_path / "home", now=_FIXED_TIME)
    payload = json.loads(persisted.record_path.read_text(encoding="utf-8"))
    # Assert
    assert payload["submission_id"] == SUBMISSION_ID


def test_persist_decision_payload_record_carries_verdict(tmp_path: Path) -> None:
    # Arrange
    record = _decision(tmp_path / "home")
    # Act
    persisted = persist_decision(record, home=tmp_path / "home", now=_FIXED_TIME)
    payload = json.loads(persisted.record_path.read_text(encoding="utf-8"))
    # Assert
    assert payload["record"]["verdict"] == "accept"


def test_persist_decision_payload_record_carries_rule_hits(tmp_path: Path) -> None:
    # Arrange
    record = _decision(tmp_path / "home")
    # Act
    persisted = persist_decision(record, home=tmp_path / "home", now=_FIXED_TIME)
    payload = json.loads(persisted.record_path.read_text(encoding="utf-8"))
    # Assert
    assert len(payload["record"]["rule_hits"]) == len(record.rule_hits)
