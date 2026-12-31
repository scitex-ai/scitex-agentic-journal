"""Tests for the live `decide` command on the top-level CLI.

Drives `scitex-agentic-journal decide` via Click's `CliRunner`
against a real on-disk `review.json` materialised under a `tmp_path`
SCITEX_AGENTIC_JOURNAL_HOME. No mocks. The full pipeline runs:
load review.json → DecisionEngine → persist decision.json.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

import pytest
from click.testing import CliRunner

from scitex_agentic_journal._cli import main as cli_main
from scitex_agentic_journal._review import (
    ARA_RUBRIC_VERSION,
    ClaimVerifyReport,
    Criticism,
    MethodologyReport,
    NoveltyReport,
    ReproducibilityReport,
    ReviewRecord,
    Severity,
    persist_review,
)

from .._pipeline_helpers import write_gate1

_FIXED_TIME = datetime(2026, 6, 13, 12, 0, 0, tzinfo=timezone.utc)  # stx-allow: STX-NL001


def _make_review(
    *,
    methodology: MethodologyReport | None = None,
    reproducibility: ReproducibilityReport | None = None,
) -> ReviewRecord:
    return ReviewRecord(
        submission_id="sub_2026_06_13_abc123",
        adapter="fixture-live-reviewer",
        adapter_mode="live",
        adapter_version="0.1.0",
        prompts_version="v1",
        rubric_version=ARA_RUBRIC_VERSION,
        reproducibility=reproducibility
        or ReproducibilityReport(passed=True, sandbox_image="local"),
        claim_verify=ClaimVerifyReport(green_claim_ids=("c1",)),
        novelty=NoveltyReport(overlap_score=0.0),
        methodology=methodology or MethodologyReport(criticisms=()),
        started_at=_FIXED_TIME,
        finished_at=_FIXED_TIME,
    )


@pytest.fixture
def home_with_review(tmp_path: Path):
    """Materialise a real review.json and point the env at it."""
    home = tmp_path / "home"
    write_gate1(home)
    persist_review(_make_review(), home=home, now=_FIXED_TIME)
    original = os.environ.get("SCITEX_AGENTIC_JOURNAL_HOME")
    os.environ["SCITEX_AGENTIC_JOURNAL_HOME"] = str(home)
    try:
        yield home
    finally:
        if original is None:
            os.environ.pop("SCITEX_AGENTIC_JOURNAL_HOME", None)
        else:
            os.environ["SCITEX_AGENTIC_JOURNAL_HOME"] = original


@pytest.mark.parametrize(
    ("field", "value", "reason"),
    [
        ("submission_id", "sub_2026_06_13_def456", "expected submission_id {sid}"),
        ("submission_id", None, "expected submission_id {sid}"),
        ("gate", "gate2", "not a passing Gate-1 record"),
        ("verdict", "fail", "not a passing Gate-1 record"),
        ("verdict", None, "not a passing Gate-1 record"),
    ],
)
def test_decide_requires_matching_gate_id_and_pass(
    home_with_review, split_runner, field, value, reason
):
    # Arrange
    folder = home_with_review / "submissions" / "sub_2026_06_13_abc123"
    path = folder / "gate1.json"
    gate = json.loads(path.read_text(encoding="utf-8"))
    gate[field] = value
    path.write_text(json.dumps(gate), encoding="utf-8")
    # Act
    result = split_runner.invoke(cli_main, ["decide", folder.name])
    # Assert
    assert (
        result.exit_code == 1
        and not result.stdout
        and "gate1.json" in result.stderr
        and reason.format(sid=folder.name) in result.stderr
        and not (folder / "decision.json").exists()
    ), result.output


@pytest.mark.parametrize(
    ("data", "reason"),
    [(b"\xff", "UTF-8"), (b"[" * 10000, "nested"), (b"[]", "JSON object")],
)
def test_decide_reports_unreadable_review(home_with_review, split_runner, data, reason):
    # Arrange
    sid = "sub_2026_06_13_abc123"
    folder = home_with_review / "submissions" / sid
    (folder / "review.json").write_bytes(data)
    # Act
    result = split_runner.invoke(cli_main, ["decide", sid])
    # Assert
    assert (
        result.exit_code == 1
        and not result.stdout
        and "review.json" in result.stderr
        and reason in result.stderr
        and not (folder / "decision.json").exists()
    ), result.output


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("submission_id", "other"),
        ("record.submission_id", "other"),
        ("record.reproducibility.passed", "false"),
        ("record.claim_verify", []),
        ("record.claim_verify.green_claim_ids", "claim"),
        ("record.claim_verify.red_claim_ids", [None]),
        ("record.novelty.overlap_score", True),
        ("record.novelty.overlap_score", "NaN"),
        ("record.novelty.overlap_score", 1.1),
        ("record.methodology.criticisms", {}),
    ],
)
def test_decide_refuses_invalid_review_fields(
    home_with_review, split_runner, field, value
):
    # Arrange
    sid = "sub_2026_06_13_abc123"
    folder = home_with_review / "submissions" / sid
    path = folder / "review.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    block = payload
    *keys, name = field.split(".")
    for key in keys:
        block = block[key]
    block[name] = value
    path.write_text(json.dumps(payload), encoding="utf-8")
    # Act
    result = split_runner.invoke(cli_main, ["decide", sid])
    # Assert
    assert (
        result.exit_code == 1
        and not result.stdout
        and "review.json" in result.stderr
        and name in result.stderr
        and not (folder / "decision.json").exists()
    ), result.output


@pytest.mark.parametrize(
    ("section", "field"),
    [
        ("claim_verify", "green_claim_ids"),
        ("claim_verify", "red_claim_ids"),
        ("methodology", "criticisms"),
    ],
)
def test_decide_refuses_missing_rule_inputs(
    home_with_review, split_runner, section, field
):
    # Arrange
    sid = "sub_2026_06_13_abc123"
    folder = home_with_review / "submissions" / sid
    path = folder / "review.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["record"][section].pop(field)
    path.write_text(json.dumps(payload), encoding="utf-8")
    # Act
    result = split_runner.invoke(cli_main, ["decide", sid])
    # Assert
    assert (
        result.exit_code == 1
        and field in result.stderr
        and not (folder / "decision.json").exists()
    ), result.output


def test_decide_reports_blocked_save_without_receipt(home_with_review, split_runner):
    # Arrange
    sid = "sub_2026_06_13_abc123"
    destination = home_with_review / "submissions" / sid / "decision.json"
    destination.mkdir()
    # Act
    result = split_runner.invoke(cli_main, ["decide", sid])
    # Assert
    assert (
        result.exit_code == 1
        and not result.stdout
        and "decision.json" in result.stderr
        and "write access" in result.stderr
        and "Traceback" not in result.stderr
        and destination.is_dir()
    ), result.output


def test_decide_exits_zero_against_review_record(home_with_review: Path) -> None:
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(cli_main, ["decide", "sub_2026_06_13_abc123"])
    # Assert
    assert result.exit_code == 0, result.output


def test_decide_emits_decision_marker_on_success(home_with_review: Path) -> None:
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(cli_main, ["decide", "sub_2026_06_13_abc123"])
    # Assert
    assert "DECISION" in result.output


def test_decide_emits_verdict_in_output(home_with_review: Path) -> None:
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(cli_main, ["decide", "sub_2026_06_13_abc123"])
    # Assert
    assert "verdict=accept" in result.output


def test_decide_emits_rules_version_in_output(home_with_review: Path) -> None:
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(cli_main, ["decide", "sub_2026_06_13_abc123"])
    # Assert
    assert "rules_version=v1" in result.output


def test_decide_emits_canonical_content_hash_in_output(
    home_with_review: Path,
) -> None:
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(cli_main, ["decide", "sub_2026_06_13_abc123"])
    # Assert
    assert "content_hash=sha256:" in result.output


def test_decide_writes_decision_json_next_to_review_json(
    home_with_review: Path,
) -> None:
    # Arrange
    runner = CliRunner()
    decision_path = (
        home_with_review
        / "submissions"
        / "sub_2026_06_13_abc123"
        / "decision.json"
    )
    # Act
    runner.invoke(cli_main, ["decide", "sub_2026_06_13_abc123"])
    # Assert
    assert decision_path.is_file()


def test_decide_exits_nonzero_when_submission_id_has_no_persisted_review(
    tmp_path: Path,
) -> None:
    # Arrange
    runner = CliRunner()
    original = os.environ.get("SCITEX_AGENTIC_JOURNAL_HOME")
    os.environ["SCITEX_AGENTIC_JOURNAL_HOME"] = str(tmp_path / "empty-home")
    try:
        # Act
        result = runner.invoke(
            cli_main, ["decide", "sub_2026_06_13_unknown"]
        )
    finally:
        if original is None:
            os.environ.pop("SCITEX_AGENTIC_JOURNAL_HOME", None)
        else:
            os.environ["SCITEX_AGENTIC_JOURNAL_HOME"] = original
    # Assert
    assert result.exit_code != 0


def test_decide_does_not_dump_python_traceback_on_load_error(
    tmp_path: Path,
) -> None:
    """ClickException → single structured line, no traceback."""
    # Arrange
    runner = CliRunner()
    original = os.environ.get("SCITEX_AGENTIC_JOURNAL_HOME")
    os.environ["SCITEX_AGENTIC_JOURNAL_HOME"] = str(tmp_path / "empty-home")
    try:
        # Act
        result = runner.invoke(
            cli_main, ["decide", "sub_2026_06_13_unknown"]
        )
    finally:
        if original is None:
            os.environ.pop("SCITEX_AGENTIC_JOURNAL_HOME", None)
        else:
            os.environ["SCITEX_AGENTIC_JOURNAL_HOME"] = original
    # Assert
    assert "Traceback" not in result.output


def test_decide_reject_verdict_on_fatal_methodology(tmp_path: Path) -> None:
    # Arrange
    home = tmp_path / "home"
    write_gate1(home)
    persist_review(
        _make_review(
            methodology=MethodologyReport(
                criticisms=(
                    Criticism(
                        severity=Severity.FATAL, section="§3", note="bad"
                    ),
                ),
            ),
        ),
        home=home,
        now=_FIXED_TIME,
    )
    original = os.environ.get("SCITEX_AGENTIC_JOURNAL_HOME")
    os.environ["SCITEX_AGENTIC_JOURNAL_HOME"] = str(home)
    runner = CliRunner()
    try:
        # Act
        result = runner.invoke(cli_main, ["decide", "sub_2026_06_13_abc123"])
    finally:
        if original is None:
            os.environ.pop("SCITEX_AGENTIC_JOURNAL_HOME", None)
        else:
            os.environ["SCITEX_AGENTIC_JOURNAL_HOME"] = original
    # Assert
    assert "verdict=reject" in result.output


@pytest.mark.parametrize(
    "args", [["decide", "--help"], ["skills", "get", "13_review-and-decision"]]
)
def test_decide_guidance_explains_unconfirmed_save(home_with_review, args):
    # Arrange
    runner = CliRunner()
    sid = "sub_2026_06_13_abc123"
    path = home_with_review / "submissions" / sid / "decision.json"
    # Act
    result = runner.invoke(cli_main, ["decide", sid])
    saved = json.loads(path.read_text(encoding="utf-8"))
    guide = runner.invoke(cli_main, args)
    text = " ".join(guide.stdout.split())
    # Assert
    assert (
        result.exit_code == guide.exit_code == 0
        and result.stdout.startswith(f"DECISION submission_id={sid}")
        and "decision.json" in text
        and "before retrying" in text
        and "written_at_utc" in saved
        and "written_at_utc" in text
        and "human approval" in text
    ), guide.output


def test_decide_help_renders_cleanly() -> None:
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(cli_main, ["decide", "--help"])
    # Assert
    text = " ".join(result.stdout.split())
    assert result.exit_code == 0 and "requires a live review" in text
