"""``mint_for_submission`` on submissions that the package's own functions decided."""

from __future__ import annotations

from pathlib import Path

import pytest

from scitex_agentic_journal._decide._persist import decision_content_hash
from scitex_agentic_journal._publish import (
    MintLoadError,
    PersistentId,
    mint_for_submission,
)

from .._pipeline_helpers import SUBMISSION_ID, decided, edit_record, write_gate1


def _refusal(home: Path) -> str:
    """The sentence minting refuses with; empty when it would mint."""
    try:
        mint_for_submission(SUBMISSION_ID, home=home)
    except MintLoadError as refusal:
        return str(refusal)
    return ""


def _set_time(payload: dict, value: object) -> None:
    """Give a decision another time, and the hash that belongs to it."""
    payload["record"]["decided_at"] = value
    payload["content_hash"] = decision_content_hash(payload["record"])


# ----- an accepted submission ----------------------------------------------


def test_an_accepted_submission_gets_an_internal_id(tmp_path: Path) -> None:
    # Arrange
    decided(tmp_path)
    # Act
    pid = mint_for_submission(SUBMISSION_ID, home=tmp_path)
    # Assert
    assert isinstance(pid, PersistentId) and pid.backend == "internal"


def test_the_id_has_the_date_of_the_decision(tmp_path: Path) -> None:
    # Arrange
    decided(tmp_path)
    # Act
    pid = mint_for_submission(SUBMISSION_ID, home=tmp_path)
    # Assert
    assert pid.persistent_id.startswith("scitex-aj-20260613-")


def test_minting_twice_gives_the_same_id(tmp_path: Path) -> None:
    # Arrange
    decided(tmp_path)
    first = mint_for_submission(SUBMISSION_ID, home=tmp_path)
    # Act
    second = mint_for_submission(SUBMISSION_ID, home=tmp_path)
    # Assert
    assert second == first


def test_the_id_has_the_title_in_the_bundle(tmp_path: Path) -> None:
    # Arrange
    decided(tmp_path, title="Quantised Toad Holography")
    # Act
    pid = mint_for_submission(SUBMISSION_ID, home=tmp_path)
    # Assert
    assert "quantised-toad-holography" in pid.persistent_id


def test_without_a_title_the_id_has_the_submission_id(tmp_path: Path) -> None:
    # Arrange
    decided(tmp_path)
    # Act
    pid = mint_for_submission(SUBMISSION_ID, home=tmp_path)
    # Assert
    assert "submission-sub-2026-06-13-abc123" in pid.persistent_id


# ----- no acceptance, no id ------------------------------------------------


def test_a_submission_without_a_decision_gets_no_id(tmp_path: Path) -> None:
    # Arrange
    write_gate1(tmp_path)
    # Act
    refusal = _refusal(tmp_path)
    # Assert
    assert f"run `scitex-agentic-journal decide {SUBMISSION_ID}` first" in refusal


@pytest.mark.parametrize("verdict", ["revise", "reject"])
def test_a_submission_that_was_not_accepted_gets_no_id(
    tmp_path: Path, verdict: str
) -> None:
    # Arrange
    decided(tmp_path, verdict=verdict)
    # Act
    refusal = _refusal(tmp_path)
    # Assert
    assert f"'{verdict}', not 'accept'" in refusal


def test_a_paper_changed_after_the_decision_gets_no_id(tmp_path: Path) -> None:
    # Arrange
    decided(tmp_path)
    (tmp_path / "bundle" / "paper.tex").write_text("Another paper.\n")
    # Act
    refusal = _refusal(tmp_path)
    # Assert
    assert "the files of the submission changed after the decision" in refusal


def test_a_refusal_comes_before_any_backend_is_asked(tmp_path: Path) -> None:
    # Arrange
    decided(tmp_path, verdict="reject")
    # Act
    ctx = pytest.raises(MintLoadError)
    # Assert: this backend raises NotImplementedError as soon as it is asked
    with ctx:
        mint_for_submission(SUBMISSION_ID, backend="jalc", home=tmp_path)


@pytest.mark.parametrize("value", ["yesterday", "", None, 20260613])
def test_a_decision_without_a_valid_time_gets_no_id(
    tmp_path: Path, value: object
) -> None:
    # Arrange
    folder = decided(tmp_path)
    edit_record(folder / "decision.json", lambda p: _set_time(p, value))
    # Act
    refusal = _refusal(tmp_path)
    # Assert
    assert f"no valid time (decided_at is {value!r})" in refusal


# ----- a submission that is not there --------------------------------------


def test_an_unknown_submission_says_to_submit(tmp_path: Path) -> None:
    # Arrange
    home = tmp_path
    # Act
    refusal = _refusal(home)
    # Assert
    assert "run `scitex-agentic-journal submit` first" in refusal


def test_a_submission_without_a_gate_record_says_to_submit(tmp_path: Path) -> None:
    # Arrange
    (tmp_path / "submissions" / SUBMISSION_ID).mkdir(parents=True)
    # Act
    refusal = _refusal(tmp_path)
    # Assert
    assert "re-run `scitex-agentic-journal submit`" in refusal


def test_a_damaged_gate_record_is_refused(tmp_path: Path) -> None:
    # Arrange
    (write_gate1(tmp_path) / "gate1.json").write_text("not json", encoding="utf-8")
    # Act
    refusal = _refusal(tmp_path)
    # Assert
    assert "is not valid JSON" in refusal
