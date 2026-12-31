"""Tests for the live `review` command on the top-level CLI.

Drives `scitex-agentic-journal review` via Click's `CliRunner`
against a real on-disk `gate1.json` materialised under a `tmp_path`
SCITEX_AGENTIC_JOURNAL_HOME. No mocks. The full pipeline runs:
load gate1.json → select_adapter → ReviewRunner → persist review.json.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from click.testing import CliRunner

from scitex_agentic_journal._cli import main as cli_main


@pytest.fixture
def home_with_gate1(tmp_path: Path):
    """Materialise a real gate1.json and point the env at it.

    Yield-teardown fixture (NM002-compliant) — no `monkeypatch`.
    """
    home = tmp_path / "home"
    sub = home / "submissions" / "sub_2026_06_13_abc123"
    sub.mkdir(parents=True)
    payload = {
        "submission_id": "sub_2026_06_13_abc123",
        "gate": "gate1",
        "verdict": "pass",
        "submission": {
            "bundle_dir": str(home / "bundle"),
            "orcid_id": "0000-0002-1825-0097",
            "code_repo_url": "https://github.com/octocat/Hello-World.git",
            "clew_project_dir": str(home / "bundle"),
        },
        "clew_verification": {
            "project_dir": str(home / "bundle"),
            "green_claims": ["c1"],
            "red_claims": [],
            "total_claims": 1,
        },
        "orcid_record": {
            "orcid_id": "0000-0002-1825-0097",
            "given_name": "Test",
            "family_name": "Author",
            "credit_name": None,
        },
        "code_repo": {"head_commit": "abc123", "head_subject": "init"},
    }
    (sub / "gate1.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    original = os.environ.get("SCITEX_AGENTIC_JOURNAL_HOME")
    os.environ["SCITEX_AGENTIC_JOURNAL_HOME"] = str(home)
    try:
        yield home
    finally:
        if original is None:
            os.environ.pop("SCITEX_AGENTIC_JOURNAL_HOME", None)
        else:
            os.environ["SCITEX_AGENTIC_JOURNAL_HOME"] = original


def test_review_exits_zero_against_gate1_record_with_local_adapter(
    home_with_gate1: Path,
) -> None:
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(
        cli_main, ["review", "sub_2026_06_13_abc123", "--adapter", "local"]
    )
    # Assert
    assert result.exit_code == 0, result.output


def test_legacy_review_guide_labels_the_saved_placeholder(home_with_gate1: Path):
    # Arrange
    runner = CliRunner()
    guide = runner.invoke(cli_main, ["skills", "get", "13_review-and-decision"])
    warning, _, example = guide.stdout.partition("```bash")
    sid = "sub_2026_06_13_abc123"
    folder = home_with_gate1 / "submissions" / sid
    # Act
    result = runner.invoke(cli_main, ["review", sid, "--adapter", "local"])
    saved = json.loads((folder / "review.json").read_text(encoding="utf-8"))
    # Assert
    assert (
        "GATE-1 PASS submission_id=" in warning
        and "never replaces" in warning
        and "review.json" in warning
        and example.split("```")[0].strip()
        == "scitex-agentic-journal review SUBMISSION_ID --adapter local"
        and result.exit_code == 0
        and "REVIEW DONE" in result.stdout
        and "REVIEW DONE" in guide.stdout
        and saved["record"]["adapter_mode"] == "stub"
        and "No AI model ran" in guide.stdout
        and "Skip it" in example.partition("journal decide")[0]
    ), guide.output


def test_placeholder_preserves_live_review(home_with_gate1: Path, split_runner):
    # Arrange
    from scitex_agentic_journal._review import persist_review

    from .._pipeline_helpers import live_review

    saved = persist_review(live_review(), home=home_with_gate1)
    original = saved.record_path.read_bytes()
    # Act
    result = split_runner.invoke(cli_main, ["review", saved.submission_id])
    # Assert
    assert (
        result.exit_code == 1
        and not result.stdout
        and "review.json already exists" in result.stderr
        and saved.record_path.read_bytes() == original
    ), result.output


def test_placeholder_preserves_previous_test_record(home_with_gate1: Path):
    # Arrange
    runner = CliRunner()
    sid = "sub_2026_06_13_abc123"
    path = home_with_gate1 / "submissions" / sid / "review.json"
    first = runner.invoke(cli_main, ["review", sid])
    original = path.read_bytes()
    # Act
    second = runner.invoke(cli_main, ["review", sid, "--adapter", "local"])
    # Assert
    assert (
        first.exit_code == 0
        and second.exit_code == 1
        and "REVIEW DONE" not in second.output
        and path.read_bytes() == original
    ), second.output


@pytest.mark.parametrize(
    ("data", "reason"),
    [
        (b"\xff", "UTF-8"),
        (b"[" * 10000, "nested"),
        (b"[]", "JSON object"),
        (b'{"submission_id":"other"}', "submission_id"),
    ],
)
def test_review_reports_invalid_gate1(home_with_gate1, split_runner, data, reason):
    # Arrange
    sid = "sub_2026_06_13_abc123"
    folder = home_with_gate1 / "submissions" / sid
    (folder / "gate1.json").write_bytes(data)
    # Act
    result = split_runner.invoke(cli_main, ["review", sid])
    # Assert
    assert (
        result.exit_code == 1
        and not result.stdout
        and "gate1.json" in result.stderr
        and reason in result.stderr
        and not (folder / "review.json").exists()
    ), result.output


def test_review_reports_blocked_destination(
    home_with_gate1: Path, split_runner: CliRunner
) -> None:
    # Arrange
    sid = "sub_2026_06_13_abc123"
    destination = home_with_gate1 / "submissions" / sid / "review.json"
    destination.mkdir()
    # Act
    result = split_runner.invoke(cli_main, ["review", sid])
    # Assert
    assert (
        result.exit_code == 1
        and not result.stdout
        and "review.json" in result.stderr
        and "write access" in result.stderr
        and "placeholder saved" not in result.stderr
        and "Traceback" not in result.stderr
        and destination.is_dir()
    ), result.output


def test_review_help_warns_before_writing_a_placeholder():
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(cli_main, ["review", "--help"])
    # Assert
    text = " ".join(result.stdout.split())
    assert (
        result.exit_code == 0
        and "No model runs" in text
        and "never replaces review.json" in text
        and "decide command rejects" in text
    )


def test_reference_keeps_placeholder_and_decision_in_separate_examples():
    # Arrange
    runner = CliRunner()
    # Act
    guide = runner.invoke(cli_main, ["skills", "get", "04_cli-reference"])
    # Assert
    blocks = [part.split("```")[0] for part in guide.stdout.split("```bash")[1:]]
    review = next(block for block in blocks if "journal review " in block)
    assert (
        "journal decide " not in review
        and "journal publish " not in review
        and "placeholder" in guide.stdout
        and "never replaces" in guide.stdout
    )


def test_python_guide_keeps_the_placeholder_in_memory(home_with_gate1: Path):
    # Arrange
    from scitex_agentic_journal._decide import DecisionEngine, NoRealReviewError
    from scitex_agentic_journal._review import (
        ReviewRunner,
        load_submission_inputs,
        select_adapter,
    )

    sid = "sub_2026_06_13_abc123"
    folder = home_with_gate1 / "submissions" / sid
    (home_with_gate1 / "bundle").mkdir()
    guide = CliRunner().invoke(cli_main, ["skills", "get", "15_python-api-detailed"])
    # Act
    record = ReviewRunner(select_adapter("local")).run(load_submission_inputs(sid))
    refused = False
    try:
        DecisionEngine().decide(record)
    except NoRealReviewError:
        refused = True
    # Assert
    assert (
        guide.exit_code == 0
        and "except NoRealReviewError:" in guide.stdout
        and "DecisionEngine().decide(record)" in guide.stdout
        and "persist_review" not in guide.stdout
        and "persist_decision" not in guide.stdout
        and refused
        and not (folder / "review.json").exists()
        and not (folder / "decision.json").exists()
    ), guide.output


def test_default_review_example_stops_before_decision(home_with_gate1: Path) -> None:
    # Arrange
    runner = CliRunner()
    sid = "sub_2026_06_13_abc123"
    folder = home_with_gate1 / "submissions" / sid
    (home_with_gate1 / "bundle").mkdir()
    # Act
    review = runner.invoke(cli_main, ["review", sid])
    decision = runner.invoke(cli_main, ["decide", sid])
    # Assert
    assert (
        review.exit_code == 0
        and "adapter=local-deterministic" in review.stdout
        and decision.exit_code == 1
        and "needs a real review" in decision.output
        and not (folder / "decision.json").exists()
    )


def test_default_review_labels_placeholder_outside_receipt(home_with_gate1: Path):
    # Arrange
    sid = "sub_2026_06_13_abc123"
    command = [sys.executable, "-m", "scitex_agentic_journal", "review", sid]
    # Act
    result = subprocess.run(command, capture_output=True, text=True, timeout=30)
    # Assert
    assert (
        result.returncode == 0
        and "Test placeholder saved. No AI model ran." in result.stderr
        and result.stdout.startswith(
            f"REVIEW DONE submission_id={sid} adapter=local-deterministic "
            "content_hash=sha256:"
        )
        and len(result.stdout.splitlines()) == 1
    ), result


def test_review_emits_review_done_marker_on_success(home_with_gate1: Path) -> None:
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(
        cli_main, ["review", "sub_2026_06_13_abc123", "--adapter", "local"]
    )
    # Assert
    assert "REVIEW DONE" in result.output


def test_review_emits_canonical_content_hash_in_output(home_with_gate1: Path) -> None:
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(
        cli_main, ["review", "sub_2026_06_13_abc123", "--adapter", "local"]
    )
    # Assert
    assert "content_hash=sha256:" in result.output


def test_review_writes_review_json_next_to_gate1_json(
    home_with_gate1: Path,
) -> None:
    # Arrange
    runner = CliRunner()
    review_path = (
        home_with_gate1 / "submissions" / "sub_2026_06_13_abc123" / "review.json"
    )
    # Act
    runner.invoke(
        cli_main, ["review", "sub_2026_06_13_abc123", "--adapter", "local"]
    )
    # Assert
    assert review_path.is_file()


def test_review_exits_nonzero_for_unknown_adapter_name(
    home_with_gate1: Path,
) -> None:
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(
        cli_main,
        ["review", "sub_2026_06_13_abc123", "--adapter", "no-such-provider"],
    )
    # Assert
    assert result.exit_code != 0


def test_review_exits_nonzero_when_submission_id_has_no_persisted_gate1(
    tmp_path: Path,
) -> None:
    # Arrange
    runner = CliRunner()
    original = os.environ.get("SCITEX_AGENTIC_JOURNAL_HOME")
    os.environ["SCITEX_AGENTIC_JOURNAL_HOME"] = str(tmp_path / "empty-home")
    try:
        # Act
        result = runner.invoke(
            cli_main,
            ["review", "sub_2026_06_13_unknown", "--adapter", "local"],
        )
    finally:
        if original is None:
            os.environ.pop("SCITEX_AGENTIC_JOURNAL_HOME", None)
        else:
            os.environ["SCITEX_AGENTIC_JOURNAL_HOME"] = original
    # Assert
    assert result.exit_code != 0


def test_review_exits_nonzero_for_qwen_stub_until_endpoint_is_wired(
    home_with_gate1: Path,
) -> None:
    """`QwenAdapterStub.run_sub_report` raises NotImplementedError;
    the CLI must surface that as a clean ClickException instead of a
    Python traceback.
    """
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(
        cli_main, ["review", "sub_2026_06_13_abc123", "--adapter", "qwen"]
    )
    # Assert
    assert result.exit_code != 0
