"""The reviewer's own check and the package's check give the same answer."""

from __future__ import annotations

import pytest
from scitex_agentic_journal._exchange import verdict_problems
from scitex_agentic_journal._reviewer import export_reviewer

from tests.scitex_agentic_journal._exchange import test__check as cases
from tests.scitex_agentic_journal._reviewer._scripts import run_script


@pytest.fixture
def reviewer(tmp_path):
    export_reviewer(tmp_path / "reviewer")
    return tmp_path / "reviewer"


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
