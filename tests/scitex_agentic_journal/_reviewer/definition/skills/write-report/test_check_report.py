"""The reviewer's own check and the package's check give the same answer."""

from __future__ import annotations

import pytest
from scitex_agentic_journal._exchange import report_problems
from scitex_agentic_journal._reviewer import export_reviewer

from tests.scitex_agentic_journal._exchange import test__check as cases
from tests.scitex_agentic_journal._reviewer._scripts import run_script


@pytest.fixture
def reviewer(tmp_path):
    export_reviewer(tmp_path / "reviewer")
    return tmp_path / "reviewer"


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


# EOF
