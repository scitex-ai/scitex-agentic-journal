"""A decision holds only for the submission, review and gate record it was made on."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from scitex_agentic_journal._decide import DecisionLoadError, persist_decision
from scitex_agentic_journal._decide._binding import (
    BindingError,
    check_made_on,
    check_submitted,
    made_on,
)
from scitex_agentic_journal._decide._engine import DecisionEngine
from scitex_agentic_journal._publish import PublishLoadError, load_submission_records
from scitex_agentic_journal._review import persist_review

from .._pipeline_helpers import (
    FIXED_TIME,
    SUBMISSION_ID,
    decide,
    edit_record,
    live_review,
    ready_to_publish,
    write_gate1,
)


def _refusal(home: Path) -> str:
    """The sentence ``publish`` refuses with; empty when it would publish."""
    try:
        load_submission_records(SUBMISSION_ID, home=home)
    except PublishLoadError as refusal:
        return str(refusal)
    return ""


def test_an_unchanged_submission_is_published(tmp_path: Path) -> None:
    # Arrange
    ready_to_publish(tmp_path)
    # Act
    refusal = _refusal(tmp_path)
    # Assert
    assert refusal == ""


def test_a_review_replaced_after_the_decision_is_refused(tmp_path: Path) -> None:
    # Arrange
    ready_to_publish(tmp_path)
    persist_review(live_review("reject"), home=tmp_path, now=FIXED_TIME)
    # Act
    refusal = _refusal(tmp_path)
    # Assert
    assert "the review changed after the decision" in refusal


def test_a_review_edited_with_its_old_hash_is_refused(tmp_path: Path) -> None:
    # Arrange
    folder = ready_to_publish(tmp_path)
    edit_record(
        folder / "review.json",
        lambda p: p["record"]["reproducibility"].update(passed=False),
    )
    # Act
    refusal = _refusal(tmp_path)
    # Assert
    assert "the review changed after the decision" in refusal


def test_a_paper_changed_after_the_decision_is_refused(tmp_path: Path) -> None:
    # Arrange
    ready_to_publish(tmp_path)
    (tmp_path / "bundle" / "paper.tex").write_text("Another paper.\n")
    # Act
    refusal = _refusal(tmp_path)
    # Assert
    assert "the files of the submission changed after the decision" in refusal


def test_changed_manuscript_guidance(tmp_path: Path) -> None:
    # Arrange
    folder = write_gate1(tmp_path)
    persist_review(live_review("accept"), home=tmp_path, now=FIXED_TIME)
    record = {"made_on": made_on(folder)}
    (tmp_path / "bundle" / "paper.tex").write_text("Revised.", encoding="utf-8")
    expected = r"restore the original files.*submit the revision.*new review"
    # Act
    refusal = pytest.raises(BindingError, match=expected)
    # Assert
    with refusal:
        check_made_on(SUBMISSION_ID, folder, record)


def test_a_file_added_after_the_decision_is_refused(tmp_path: Path) -> None:
    # Arrange
    ready_to_publish(tmp_path)
    (tmp_path / "bundle" / "new.tex").write_text("More.\n")
    # Act
    refusal = _refusal(tmp_path)
    # Assert
    assert "the files of the submission changed after the decision" in refusal


def test_a_paper_folder_removed_after_the_decision_is_refused(tmp_path: Path) -> None:
    # Arrange
    ready_to_publish(tmp_path)
    shutil.rmtree(tmp_path / "bundle")
    # Act
    refusal = _refusal(tmp_path)
    # Assert
    assert "is missing" in refusal


def test_a_gate_record_changed_after_the_decision_is_refused(tmp_path: Path) -> None:
    # Arrange
    folder = ready_to_publish(tmp_path)
    edit_record(
        folder / "gate1.json",
        lambda p: p["code_repo"].update(head_commit="def456"),
    )
    # Act
    refusal = _refusal(tmp_path)
    # Assert
    assert "the gate record changed after the decision" in refusal


def test_a_decision_without_the_binding_is_refused(tmp_path: Path) -> None:
    # Arrange
    folder = ready_to_publish(tmp_path)
    edit_record(folder / "decision.json", lambda p: p["record"].pop("made_on"))
    # Act
    refusal = _refusal(tmp_path)
    # Assert
    assert f"`scitex-agentic-journal decide {SUBMISSION_ID}`" in refusal


@pytest.mark.parametrize("key", ["submission", "review", "gate1"])
def test_a_decision_missing_one_hash_is_refused(tmp_path: Path, key: str) -> None:
    # Arrange
    folder = ready_to_publish(tmp_path)
    edit_record(folder / "decision.json", lambda p: p["record"]["made_on"].pop(key))
    # Act
    refusal = _refusal(tmp_path)
    # Assert
    assert "does not say what it was made on" in refusal


def test_a_verdict_edited_by_hand_is_refused(tmp_path: Path) -> None:
    # Arrange
    folder = ready_to_publish(tmp_path, verdict="reject")
    edit_record(
        folder / "decision.json", lambda p: p["record"].update(verdict="accept")
    )
    # Act
    refusal = _refusal(tmp_path)
    # Assert
    assert "the decision record changed after it was written" in refusal


def test_a_decision_of_another_submission_is_refused(tmp_path: Path) -> None:
    # Arrange
    folder = ready_to_publish(tmp_path)
    edit_record(
        folder / "decision.json", lambda p: p["record"].update(submission_id="sub_x")
    )
    # Act
    refusal = _refusal(tmp_path)
    # Assert
    assert "the decision record changed after it was written" in refusal


def test_deciding_again_makes_a_changed_submission_publishable(tmp_path: Path) -> None:
    # Arrange
    ready_to_publish(tmp_path)
    persist_review(
        live_review(adapter_version="0.2.0"), home=tmp_path, now=FIXED_TIME
    )
    decide(tmp_path)
    # Act
    refusal = _refusal(tmp_path)
    # Assert
    assert refusal == ""


def test_a_refusal_is_one_line(tmp_path: Path) -> None:
    # Arrange
    ready_to_publish(tmp_path)
    persist_review(live_review("reject"), home=tmp_path, now=FIXED_TIME)
    # Act
    lines = _refusal(tmp_path).splitlines()
    # Assert
    assert len(lines) == 1


def test_gate_recheck_reports_wrong_submission(tmp_path: Path) -> None:
    # Arrange
    folder = write_gate1(tmp_path)
    persist_review(live_review(), home=tmp_path, now=FIXED_TIME)
    bound = made_on(folder)
    edit_record(folder / "gate1.json", lambda gate: gate.update(submission_id="other"))
    # Act
    expected = f"expected submission_id {SUBMISSION_ID}"
    refusal = pytest.raises(BindingError, match=expected)
    # Assert
    with refusal:
        check_submitted(folder, bound)


def test_gate_recheck_reports_unreadable_record(tmp_path: Path) -> None:
    # Arrange
    folder = write_gate1(tmp_path)
    persist_review(live_review(), home=tmp_path, now=FIXED_TIME)
    bound = made_on(folder)
    (folder / "gate1.json").write_text("{", encoding="utf-8")
    # Act
    refusal = pytest.raises(BindingError, match=r"gate1\.json is not valid JSON")
    # Assert
    with refusal:
        check_submitted(folder, bound)


def test_gate_recheck_refuses_replaced_record(tmp_path: Path) -> None:
    # Arrange
    folder = write_gate1(tmp_path)
    persist_review(live_review(), home=tmp_path, now=FIXED_TIME)
    bound = made_on(folder)
    edit_record(folder / "gate1.json", lambda gate: gate.update(verdict="fail"))
    # Act
    refusal = pytest.raises(BindingError, match="gate record changed")
    # Assert
    with refusal:
        check_submitted(folder, bound)


def test_no_decision_is_written_without_a_gate_record(tmp_path: Path) -> None:
    # Arrange
    persist_review(live_review(), home=tmp_path, now=FIXED_TIME)
    # Act
    ctx = pytest.raises(DecisionLoadError, match="gate1.json")
    # Assert
    with ctx:
        decide(tmp_path)


def test_no_decision_is_written_for_a_review_replaced_meanwhile(tmp_path: Path) -> None:
    # Arrange
    write_gate1(tmp_path)
    persist_review(live_review("reject"), home=tmp_path, now=FIXED_TIME)
    decision = DecisionEngine().decide(live_review("accept"), now=FIXED_TIME)
    # Act
    ctx = pytest.raises(DecisionLoadError, match="the review changed")
    # Assert
    with ctx:
        persist_decision(decision, home=tmp_path)


def test_no_decision_is_written_when_the_submitted_files_changed(tmp_path: Path) -> None:
    # Arrange
    write_gate1(tmp_path, assets_sha256="0" * 64)
    persist_review(live_review(), home=tmp_path, now=FIXED_TIME)
    # Act
    ctx = pytest.raises(DecisionLoadError, match="changed since they were submitted")
    # Assert
    with ctx:
        decide(tmp_path)
