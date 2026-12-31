"""Tests for the live `publish` command on the top-level CLI.

Drives `scitex-agentic-journal publish` via Click's `CliRunner` against
a real on-disk submission shape materialised under a tmp_path
`SCITEX_AGENTIC_JOURNAL_HOME`. No mocks. The full pipeline runs:
load_submission_records → LivePaperProxy → LocalFilesystemLivePaperPort.
"""

from __future__ import annotations

import cProfile
import json
import os
from pathlib import Path

import pytest
from click.testing import CliRunner

from scitex_agentic_journal._cli import main as cli_main
from scitex_agentic_journal._records import submission_sha256
from scitex_agentic_journal._review import persist_review

from .._pipeline_helpers import SUBMISSION_ID, live_review, ready_to_publish


@pytest.fixture
def home_ready_to_publish(tmp_path: Path):
    """Materialise a fully accepted submission and point env at it.

    Yield-teardown fixture (NM002-compliant) — no `monkeypatch`.
    """
    home = tmp_path / "home"
    ready_to_publish(home)
    original = os.environ.get("SCITEX_AGENTIC_JOURNAL_HOME")
    os.environ["SCITEX_AGENTIC_JOURNAL_HOME"] = str(home)
    try:
        yield home
    finally:
        if original is None:
            os.environ.pop("SCITEX_AGENTIC_JOURNAL_HOME", None)
        else:
            os.environ["SCITEX_AGENTIC_JOURNAL_HOME"] = original


# ----- --help -------------------------------------------------------------


def test_publish_help_exits_zero() -> None:
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(cli_main, ["publish", "--help"])
    # Assert
    assert result.exit_code == 0, result.output


def test_publish_help_mentions_dry_run_flag() -> None:
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(cli_main, ["publish", "--help"])
    # Assert
    assert "--dry-run" in result.output


def test_publish_help_mentions_yes_flag() -> None:
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(cli_main, ["publish", "--help"])
    # Assert
    assert "--yes" in result.output


@pytest.mark.parametrize(
    "args",
    [
        ["publish", "--help"],
        ["skills", "get", "14_publish-handoff"],
        ["skills", "get", "04_cli-reference"],
    ],
)
def test_publish_guides_explain_default_write(args):
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(cli_main, args)
    # Assert
    text = " ".join(result.stdout.split())
    assert (
        result.exit_code == 0
        and "--dry-run" in text
        and "without prompting" in text
        and "bundle.json" in text
    )


def test_changed_manuscript_guidance() -> None:
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(cli_main, ["skills", "get", "14_publish-handoff"])
    # Assert
    text = " ".join(result.stdout.split()).lower()
    assert (
        result.exit_code == 0
        and "assets_sha256" in text
        and "restore the original files" in text
        and "submit the revision" in text
        and "new review" in text
    )


def test_publish_help_mentions_port_flag() -> None:
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(cli_main, ["publish", "--help"])
    # Assert
    assert "--port" in result.output


# ----- --dry-run ----------------------------------------------------------


def test_publish_dry_run_exits_zero(home_ready_to_publish: Path) -> None:
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(
        cli_main, ["publish", SUBMISSION_ID, "--dry-run"]
    )
    # Assert
    assert result.exit_code == 0, result.output


def test_publish_dry_run_emits_dry_run_marker(
    home_ready_to_publish: Path,
) -> None:
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(
        cli_main, ["publish", SUBMISSION_ID, "--dry-run"]
    )
    # Assert
    assert "DRY-RUN publish" in result.output


def test_publish_dry_run_does_not_write_bundle_json(
    home_ready_to_publish: Path,
) -> None:
    # Arrange
    runner = CliRunner()
    bundle_path = (
        home_ready_to_publish / "published" / SUBMISSION_ID / "bundle.json"
    )
    # Act
    runner.invoke(cli_main, ["publish", SUBMISSION_ID, "--dry-run"])
    # Assert
    assert not bundle_path.exists()


def test_publish_dry_run_with_yes_preserves_existing_bundle(
    home_ready_to_publish: Path,
) -> None:
    # Arrange
    runner = CliRunner()
    target = home_ready_to_publish / "published" / SUBMISSION_ID / "bundle.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("{}", encoding="utf-8")
    # Act
    result = runner.invoke(cli_main, ["publish", SUBMISSION_ID, "--dry-run", "--yes"])
    # Assert
    assert (
        result.exit_code == 0
        and "DRY-RUN publish" in result.stdout
        and target.read_text(encoding="utf-8") == "{}"
    )


# ----- real publish against local-filesystem port -------------------------


def test_local_handoff_preview_matches_saved_json(home_ready_to_publish, split_runner):
    # Arrange
    target = home_ready_to_publish / "published" / SUBMISSION_ID / "bundle.json"
    args = ["publish", SUBMISSION_ID, "--port", "local-filesystem"]
    # Act
    preview = split_runner.invoke(cli_main, [*args, "--dry-run"])
    saved = split_runner.invoke(cli_main, args)
    # Assert
    assert (
        preview.exit_code == saved.exit_code == 0
        and preview.stdout.partition("\n")[2] == target.read_text(encoding="utf-8") + "\n"
    ), (preview.output, saved.output)


def test_local_handoff_checks_files_once_and_reports_saved_bundle(
    home_ready_to_publish, split_runner
):
    # Arrange
    target = home_ready_to_publish / "published" / SUBMISSION_ID / "bundle.json"
    args = ["publish", SUBMISSION_ID, "--port", "local-filesystem"]
    profile = cProfile.Profile()
    # Act
    result = profile.runcall(split_runner.invoke, cli_main, args)
    saved = json.loads(target.read_text(encoding="utf-8"))
    checks = sum(
        entry.callcount
        for entry in profile.getstats()
        if entry.code is submission_sha256.__code__
    )
    expected = (
        f"PUBLISHED submission_id={SUBMISSION_ID} "
        f"viewer_url={target.resolve().as_uri()} persistent_id={saved['persistent_id']}"
    )
    # Assert
    assert (
        result.exit_code == 0
        and checks == 1
        and saved["submission_id"] == SUBMISSION_ID
        and result.stdout.strip() == expected
    ), result.output


def test_local_handoff_write_failure_reports_no_receipt(
    home_ready_to_publish, split_runner
):
    # Arrange
    target = home_ready_to_publish / "published" / SUBMISSION_ID / "bundle.json"
    target.mkdir(parents=True)
    args = ["publish", SUBMISSION_ID, "--port", "local-filesystem"]
    # Act
    preview = split_runner.invoke(cli_main, [*args, "--dry-run"])
    result = split_runner.invoke(cli_main, args)
    # Assert
    assert (
        preview.exit_code == 0
        and "DRY-RUN publish" in preview.stdout
        and result.exit_code == 1
        and not result.stdout
        and "Could not confirm saving bundle.json" in result.stderr
        and "before retrying" in result.stderr
        and target.is_dir()
        and list(target.parent.iterdir()) == [target]
    ), result.output


def test_publish_real_exits_zero_against_accepted_submission(
    home_ready_to_publish: Path,
) -> None:
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(cli_main, ["publish", SUBMISSION_ID, "--yes"])
    # Assert
    assert result.exit_code == 0, result.output


def test_publish_real_emits_published_marker(
    home_ready_to_publish: Path,
) -> None:
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(cli_main, ["publish", SUBMISSION_ID, "--yes"])
    # Assert
    assert "PUBLISHED" in result.output


def test_publish_real_emits_persistent_id_in_output(
    home_ready_to_publish: Path,
) -> None:
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(cli_main, ["publish", SUBMISSION_ID, "--yes"])
    # Assert
    assert "persistent_id=scitex-aj-20260613-test-abcdef" in result.output


def test_publish_real_writes_bundle_json_under_published(
    home_ready_to_publish: Path,
) -> None:
    # Arrange
    runner = CliRunner()
    bundle_path = (
        home_ready_to_publish / "published" / SUBMISSION_ID / "bundle.json"
    )
    # Act
    runner.invoke(cli_main, ["publish", SUBMISSION_ID, "--yes"])
    # Assert
    assert bundle_path.is_file()


def test_publish_real_emits_viewer_url_file_uri(
    home_ready_to_publish: Path,
) -> None:
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(cli_main, ["publish", SUBMISSION_ID, "--yes"])
    # Assert
    assert "viewer_url=file://" in result.output


# ----- error paths --------------------------------------------------------


def test_publish_exits_nonzero_for_unknown_submission(
    tmp_path: Path,
) -> None:
    # Arrange
    runner = CliRunner()
    original = os.environ.get("SCITEX_AGENTIC_JOURNAL_HOME")
    os.environ["SCITEX_AGENTIC_JOURNAL_HOME"] = str(tmp_path / "empty-home")
    try:
        # Act
        result = runner.invoke(
            cli_main, ["publish", "sub_2026_06_13_unknown", "--yes"]
        )
    finally:
        if original is None:
            os.environ.pop("SCITEX_AGENTIC_JOURNAL_HOME", None)
        else:
            os.environ["SCITEX_AGENTIC_JOURNAL_HOME"] = original
    # Assert
    assert result.exit_code != 0


def test_publish_exits_nonzero_when_decision_verdict_is_not_accept(
    tmp_path: Path,
) -> None:
    # Arrange
    runner = CliRunner()
    home = tmp_path / "home"
    ready_to_publish(home, verdict="revise")
    original = os.environ.get("SCITEX_AGENTIC_JOURNAL_HOME")
    os.environ["SCITEX_AGENTIC_JOURNAL_HOME"] = str(home)
    try:
        # Act
        result = runner.invoke(cli_main, ["publish", SUBMISSION_ID, "--yes"])
    finally:
        if original is None:
            os.environ.pop("SCITEX_AGENTIC_JOURNAL_HOME", None)
        else:
            os.environ["SCITEX_AGENTIC_JOURNAL_HOME"] = original
    # Assert
    assert result.exit_code != 0


def test_publish_names_the_command_to_run_when_the_review_was_replaced(
    home_ready_to_publish: Path,
) -> None:
    # Arrange
    runner = CliRunner()
    persist_review(live_review("reject"), home=home_ready_to_publish)
    # Act
    result = runner.invoke(cli_main, ["publish", SUBMISSION_ID, "--yes"])
    # Assert
    assert result.output == (
        "Error: cannot be published: the review changed after the decision on "
        f"{SUBMISSION_ID}; run `scitex-agentic-journal decide {SUBMISSION_ID}` again.\n"
    )


def test_publish_writes_nothing_when_the_review_was_replaced(
    home_ready_to_publish: Path,
) -> None:
    # Arrange
    runner = CliRunner()
    persist_review(live_review("reject"), home=home_ready_to_publish)
    # Act
    runner.invoke(cli_main, ["publish", SUBMISSION_ID, "--yes"])
    # Assert
    assert not (home_ready_to_publish / "published").exists()


def test_publish_exits_nonzero_with_remote_stub_port(
    home_ready_to_publish: Path,
) -> None:
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(
        cli_main,
        ["publish", SUBMISSION_ID, "--yes", "--port", "remote-stub"],
    )
    # Assert
    assert result.exit_code != 0


def test_publish_exits_nonzero_when_persistent_id_missing(
    tmp_path: Path,
) -> None:
    # Arrange
    runner = CliRunner()
    home = tmp_path / "home"
    (ready_to_publish(home) / "persistent_id.json").unlink()
    original = os.environ.get("SCITEX_AGENTIC_JOURNAL_HOME")
    os.environ["SCITEX_AGENTIC_JOURNAL_HOME"] = str(home)
    try:
        # Act
        result = runner.invoke(cli_main, ["publish", SUBMISSION_ID, "--yes"])
    finally:
        if original is None:
            os.environ.pop("SCITEX_AGENTIC_JOURNAL_HOME", None)
        else:
            os.environ["SCITEX_AGENTIC_JOURNAL_HOME"] = original
    # Assert
    assert result.exit_code != 0
