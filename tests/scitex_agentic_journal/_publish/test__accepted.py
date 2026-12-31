"""One rule says what is accepted; the cases of a stale decision are in ``_decide/test__binding.py``."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scitex_agentic_journal._decide._persist import decision_content_hash
from scitex_agentic_journal._publish._accepted import NotAcceptedError, accepted_decision

from .._pipeline_helpers import SUBMISSION_ID, decided, edit_record, write_gate1


_OTHER_ID = "sub_2026_06_13_def456"


def test_an_accepted_submission_gives_its_decision(tmp_path: Path) -> None:
    # Arrange
    folder = decided(tmp_path)
    # Act
    decision = accepted_decision(SUBMISSION_ID, folder)
    # Assert
    assert decision.record["verdict"] == "accept"


def test_the_record_id_is_the_hash_of_the_decision(tmp_path: Path) -> None:
    # Arrange
    folder = decided(tmp_path)
    # Act
    decision = accepted_decision(SUBMISSION_ID, folder)
    # Assert
    assert decision.record_id == decision_content_hash(decision.record)


@pytest.mark.parametrize(
    ("outer_id", "inner_id"),
    [(_OTHER_ID, SUBMISSION_ID), (SUBMISSION_ID, _OTHER_ID), (_OTHER_ID, _OTHER_ID)],
)
def test_accepted_decision_checks_submission_ids(tmp_path, outer_id, inner_id):
    # Arrange
    folder = decided(tmp_path)
    path = folder / "decision.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["submission_id"] = outer_id
    payload["record"]["submission_id"] = inner_id
    payload["content_hash"] = decision_content_hash(payload["record"])
    path.write_text(json.dumps(payload), encoding="utf-8")
    # Act
    expected = f"expected submission_id {SUBMISSION_ID}"
    refusal = pytest.raises(NotAcceptedError, match=expected)
    # Assert
    with refusal:
        accepted_decision(SUBMISSION_ID, folder)


def test_decision_directory_is_not_a_missing_record(tmp_path: Path) -> None:
    # Arrange
    folder = write_gate1(tmp_path)
    (folder / "decision.json").mkdir()
    # Act
    expected = "decision.json is not a regular file"
    refusal = pytest.raises(NotAcceptedError, match=expected)
    # Assert
    with refusal:
        accepted_decision(SUBMISSION_ID, folder)


def test_without_a_decision_it_says_to_decide(tmp_path: Path) -> None:
    # Arrange
    folder = write_gate1(tmp_path)
    # Act
    ctx = pytest.raises(NotAcceptedError, match=f"decide {SUBMISSION_ID}` first")
    # Assert
    with ctx:
        accepted_decision(SUBMISSION_ID, folder)


@pytest.mark.parametrize("content", ["{not json", "[]", "{}"])
def test_a_damaged_decision_says_to_decide_again(tmp_path: Path, content: str) -> None:
    # Arrange
    folder = decided(tmp_path)
    (folder / "decision.json").write_text(content, encoding="utf-8")
    # Act
    ctx = pytest.raises(NotAcceptedError, match=f"decide {SUBMISSION_ID}` again")
    # Assert
    with ctx:
        accepted_decision(SUBMISSION_ID, folder)


@pytest.mark.parametrize("verdict", ["revise", "reject"])
def test_another_verdict_is_refused(tmp_path: Path, verdict: str) -> None:
    # Arrange
    folder = decided(tmp_path, verdict=verdict)
    # Act
    ctx = pytest.raises(NotAcceptedError, match=f"'{verdict}', not 'accept'")
    # Assert
    with ctx:
        accepted_decision(SUBMISSION_ID, folder)


def test_an_old_decision_with_the_verdict_on_top_is_refused(tmp_path: Path) -> None:
    # Arrange
    folder = decided(tmp_path)
    old = {"content_hash": "sha256:" + "0" * 64, "verdict": "accept"}
    (folder / "decision.json").write_text(json.dumps(old), encoding="utf-8")
    # Act
    ctx = pytest.raises(NotAcceptedError, match="does not say what it was made on")
    # Assert
    with ctx:
        accepted_decision(SUBMISSION_ID, folder)


def test_a_missing_review_says_to_decide_again(tmp_path: Path) -> None:
    # Arrange
    folder = decided(tmp_path)
    (folder / "review.json").unlink()
    # Act
    ctx = pytest.raises(NotAcceptedError, match=f"decide {SUBMISSION_ID}` again")
    # Assert
    with ctx:
        accepted_decision(SUBMISSION_ID, folder)


def test_a_verdict_edited_by_hand_is_refused(tmp_path: Path) -> None:
    # Arrange
    folder = decided(tmp_path, verdict="reject")
    edit_record(folder / "decision.json", lambda p: p["record"].update(verdict="accept"))
    # Act
    ctx = pytest.raises(NotAcceptedError, match="changed after it was written")
    # Assert
    with ctx:
        accepted_decision(SUBMISSION_ID, folder)
