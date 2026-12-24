"""A reviewer's file passes only if it is complete and quotes the paper."""

from __future__ import annotations

import shutil

import pytest
from click.testing import CliRunner
from scitex_agentic_journal._cli import main
from scitex_agentic_journal._exchange import (
    ExchangeError,
    read_paper,
    report_problems,
    verdict_problems,
)

SHA = "a" * 64
TEXT = "Recall was high in all pro-\njects. The e\ufb03ciency did not change."
QUOTE = "Recall was high in all projects"


def finding(name="F1", **changes):
    row = {
        "id": name,
        "title": "Recall is not defined",
        "severity": "major",
        "basis": "judgement",
        "place": "Results",
        "quote": QUOTE,
        "problem": "The reader cannot repeat it.",
        "evidence": [],
        "suggestion": "Define it.",
    }
    return {**row, **changes}


def report(*findings, **changes):
    data = {
        "format": "paper-review/0.2",
        "paper": {"sha256": SHA},
        "criteria": "default",
        "depth": "paper only",
        "model": "a model",
        "result": "major revision",
        "summary": "One point.",
        "findings": list(findings),
        "not_checked": [],
    }
    return {**data, **changes}


def verdict(name="F1", **changes):
    row = {
        "id": name,
        "verdict": "resolved",
        "reason": "It is defined now.",
        "quote": QUOTE,
        "evidence": ["Results"],
    }
    return {**row, **changes}


def verdicts(*rows, new=(), **changes):
    data = {
        "format": "paper-review-verdicts/0.1",
        "paper": {"sha256": SHA},
        "round": 1,
        "model": "a model",
        "verdicts": list(rows),
        "new_findings": list(new),
    }
    return {**data, **changes}


ANSWERS = {"paper": {"sha256": SHA}, "round": 1, "answers": [{"id": "F1"}]}
PREVIOUS = {"findings": [{"id": "F1"}]}


def judge(data, answers=ANSWERS, previous=PREVIOUS):
    return verdict_problems(data, answers, previous, SHA, TEXT)


def test_a_complete_report_has_no_problems():
    # Arrange
    data = report(finding(), finding("F2", quote="The efficiency did not"))
    # Act
    problems = report_problems(data, SHA, TEXT)
    # Assert
    assert problems == []


@pytest.mark.parametrize(
    "data,expected",
    [
        (report(finding(quote="Recall was low")), "F1: the quote is not in the paper"),
        (report(finding(quote="...")), "F1: the quote is not in the paper"),
        (report(finding(quote="")), "F1: missing quote"),
        (report(finding(), finding()), "F1: the id is used twice"),
        (report(finding(severity="huge")), "F1: severity is 'huge'"),
        (report(finding(title="word " * 13)), "F1: the title has more than 12 words"),
        (
            report(finding(basis="checked by rule")),
            "F1: checked by rule, but without evidence",
        ),
        (
            report(finding(severity="fatal"), result="ready"),
            "a fatal finding, but the result is 'ready'",
        ),
        (
            report(paper={"sha256": "b" * 64}),
            "paper.sha256 is not that of the paper given",
        ),
        (report(paper="a paper"), "paper is not an object"),
        (report("text"), "findings is not a list of objects"),
        (report(format="paper-review/9"), "format is 'paper-review/9', not 'paper-review/0.2'"),
        ([], "the file is not a JSON object"),
    ],
)
def test_a_faulty_report_is_told_what_is_wrong(data, expected):
    # Arrange
    paper = (SHA, TEXT)
    # Act
    problems = report_problems(data, *paper)
    # Assert
    assert problems == [expected]


def test_a_report_with_too_many_findings_does_not_pass():
    # Arrange
    data = report(*(finding(f"F{n}") for n in range(26)))
    # Act
    problems = report_problems(data, SHA, TEXT)
    # Assert
    assert problems == ["26 findings, at most 25"]


def test_complete_verdicts_have_no_problems():
    # Arrange
    data = verdicts(verdict(), new=[finding("N1", caused_by="F1")])
    # Act
    problems = judge(data)
    # Assert
    assert problems == []


@pytest.mark.parametrize(
    "data,expected",
    [
        (verdicts(), "F1: no verdict"),
        (verdicts(verdict(), verdict()), "F1: more than one verdict"),
        (
            verdicts(verdict(), verdict("F9")),
            "F9: a verdict, but not in the previous review",
        ),
        (verdicts(verdict(verdict="fine")), "F1: verdict is 'fine'"),
        (
            verdicts(verdict(verdict="not resolved")),
            "F1: still_missing belongs to 'not resolved' only",
        ),
        (
            verdicts(verdict(still_missing="A number.")),
            "F1: still_missing belongs to 'not resolved' only",
        ),
        (verdicts(verdict(quote="Not there")), "F1: the quote is not in the paper"),
        (verdicts(verdict(), round=2), "round is not that of the answers"),
        (
            verdicts(verdict(), new=[finding("F1", caused_by="F1")]),
            "F1: the id is already used",
        ),
        (
            verdicts(verdict(), new=[finding("N1")]),
            "N1: caused_by is None, not a finding of the previous review",
        ),
    ],
)
def test_faulty_verdicts_are_told_what_is_wrong(data, expected):
    # Arrange
    given = data
    # Act
    problems = judge(given)
    # Assert
    assert problems == [expected]


def test_answers_about_another_version_do_not_pass():
    # Arrange
    older = {**ANSWERS, "paper": {"sha256": "b" * 64}}
    # Act
    problems = judge(verdicts(verdict()), answers=older)
    # Assert
    assert problems == ["the answers are about another version of the paper"]


needs_poppler = pytest.mark.skipif(
    shutil.which("pdftotext") is None, reason="pdftotext (poppler) is not installed"
)


@needs_poppler
def test_a_file_that_is_no_pdf_is_refused(tmp_path):
    # Arrange
    paper = tmp_path / "paper.pdf"
    paper.write_text("no pdf")
    # Act
    read = lambda: read_paper(paper)
    # Assert
    with pytest.raises(ExchangeError, match="no text could be read"):
        read()


@needs_poppler
def test_the_command_says_why_it_could_not_check(tmp_path):
    # Arrange
    paper, review = tmp_path / "paper.pdf", tmp_path / "report.json"
    paper.write_text("no pdf")
    review.write_text('{"format": "paper-review/0.2", "findings": []}')
    # Act
    result = CliRunner().invoke(
        main, ["tickets", "validate-report", str(review), str(paper)]
    )
    # Assert
    assert (result.exit_code, "no text could be read" in result.output) == (1, True)


# EOF
