"""The packaged reviewer is complete, and its checks agree with the package's."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys

import pytest
from click.testing import CliRunner
from scitex_agentic_journal._cli import main
from scitex_agentic_journal._exchange import report_problems, verdict_problems
from scitex_agentic_journal._reviewer import (
    ReviewerError,
    export_reviewer,
    list_criteria,
)

from tests.scitex_agentic_journal._exchange import test__check as cases

PAPER = b"%PDF-1.4 a paper"
SHA = hashlib.sha256(PAPER).hexdigest()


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


def run_script(script, folder, *documents):
    """Exit status of a check script of the reviewer, as the reviewer runs it."""
    paper = folder / "paper.pdf"
    paper.write_bytes(PAPER)
    names = []
    for n, document in enumerate(documents):
        path = folder / f"{n}.json"
        path.write_text(json.dumps(document).replace(cases.SHA, SHA))
        names.append(str(path))
    done = subprocess.run(
        [sys.executable, "-I", str(script), *names, str(paper)],
        input=cases.TEXT,
        capture_output=True,
        text=True,
    )
    return done.returncode


REPORTS = {
    "complete": cases.report(cases.finding()),
    "false quote": cases.report(cases.finding(quote="Recall was low")),
    "no quote": cases.report(cases.finding(quote="")),
    "same id twice": cases.report(cases.finding(), cases.finding()),
    "unknown severity": cases.report(cases.finding(severity="huge")),
    "long title": cases.report(cases.finding(title="word " * 13)),
    "rule without evidence": cases.report(cases.finding(basis="checked by rule")),
    "fatal but ready": cases.report(cases.finding(severity="fatal"), result="ready"),
    "other paper": cases.report(paper={"sha256": "b" * 64}),
}


@pytest.mark.parametrize("name", REPORTS)
def test_script_and_package_agree_on_a_report(reviewer, tmp_path, name):
    # Arrange
    script = reviewer / "skills/write-report/check_report.py"
    problems = report_problems(REPORTS[name], cases.SHA, cases.TEXT)
    # Act
    status = run_script(script, tmp_path, REPORTS[name])
    # Assert
    assert status == (1 if problems else 0)


VERDICTS = {
    "complete": cases.verdicts(cases.verdict()),
    "none": cases.verdicts(),
    "two": cases.verdicts(cases.verdict(), cases.verdict()),
    "unknown id": cases.verdicts(cases.verdict(), cases.verdict("F9")),
    "unknown verdict": cases.verdicts(cases.verdict(verdict="fine")),
    "nothing asked": cases.verdicts(cases.verdict(verdict="not resolved")),
    "false quote": cases.verdicts(cases.verdict(quote="Not there")),
    "other round": cases.verdicts(cases.verdict(), round=2),
    "new without cause": cases.verdicts(cases.verdict(), new=[cases.finding("N1")]),
}


@pytest.mark.parametrize("name", VERDICTS)
def test_script_and_package_agree_on_verdicts(reviewer, tmp_path, name):
    # Arrange
    script = reviewer / "skills/check-answers/check_verdicts.py"
    given = (cases.ANSWERS, cases.PREVIOUS)
    problems = verdict_problems(VERDICTS[name], *given, cases.SHA, cases.TEXT)
    # Act
    status = run_script(script, tmp_path, VERDICTS[name], *given)
    # Assert
    assert status == (1 if problems else 0)


# EOF
