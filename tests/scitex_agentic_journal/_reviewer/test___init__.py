"""The packaged reviewer is complete and written only when asked."""

from __future__ import annotations

import pytest
from click.testing import CliRunner
from scitex_agentic_journal._cli import main
from scitex_agentic_journal._reviewer import (
    ReviewerError,
    export_reviewer,
    list_criteria,
)


@pytest.fixture
def reviewer(tmp_path):
    export_reviewer(tmp_path / "reviewer")
    return tmp_path / "reviewer"


def test_every_skill_the_role_names_is_there(reviewer):
    # Arrange
    needed = {"review-procedure", "check-answers", "write-report", "criteria-default"}
    # Act
    present = {p.parent.name for p in reviewer.glob("skills/*/SKILL.md")}
    # Assert
    assert needed <= present


def test_there_are_two_sets_of_criteria():
    # Arrange
    expected = ["default", "nature"]
    # Act
    names = list_criteria()
    # Assert
    assert names == expected


def test_criteria_and_language_reach_the_settings(tmp_path):
    # Arrange
    out = tmp_path / "reviewer"
    # Act
    export_reviewer(out, criteria="nature", language="ja")
    # Assert
    lines = (out / "settings.yaml").read_text().splitlines()
    assert [ln.split("#")[0].strip() for ln in lines if "REVIEW_" in ln][:2] == [
        "REVIEW_CRITERIA: nature",
        "REVIEW_LANGUAGE: ja",
    ]


def test_the_authors_code_is_not_run_unless_somebody_edits_the_file(reviewer):
    # Arrange
    settings = reviewer / "settings.yaml"
    # Act
    text = settings.read_text()
    # Assert
    assert 'REVIEW_RERUN: "no"' in text


@pytest.mark.parametrize(
    "changes,reason",
    [
        ({"criteria": "../x"}, "no criteria"),
        ({"language": "en # x"}, "not a language code"),
    ],
)
def test_a_choice_that_does_not_exist_is_refused(tmp_path, changes, reason):
    # Arrange
    out = tmp_path / "reviewer"
    # Act
    export = lambda: export_reviewer(out, **changes)
    # Assert
    with pytest.raises(ReviewerError, match=reason):
        export()


def test_an_existing_folder_is_never_overwritten(reviewer):
    # Arrange
    args = ["tickets", "export-reviewer", str(reviewer)]
    # Act
    result = CliRunner().invoke(main, args)
    # Assert
    assert (result.exit_code, "exists already" in result.output) == (1, True)


@pytest.mark.parametrize("options", [[], ["--dry-run"], ["--dry-run", "--yes"]])
def test_nothing_is_written_without_a_clear_yes(tmp_path, options):
    # Arrange
    out = tmp_path / "reviewer"
    # Act
    CliRunner().invoke(main, ["tickets", "export-reviewer", str(out), *options])
    # Assert
    assert not out.exists()


def test_with_yes_the_command_writes_what_it_lists(tmp_path):
    # Arrange
    out = tmp_path / "reviewer"
    # Act
    result = CliRunner().invoke(main, ["tickets", "export-reviewer", str(out), "--yes"])
    # Assert
    written = sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file())
    assert result.output.split() == written


# EOF
