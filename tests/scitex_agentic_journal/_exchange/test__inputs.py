"""The folder of a reading is complete, consistent, and made of real files."""

from __future__ import annotations

import hashlib
import json

import pytest
from click.testing import CliRunner
from scitex_agentic_journal._cli import main
from scitex_agentic_journal._exchange import ExchangeError, prepare_inputs

PDF = b"%PDF-1.4 a paper"
SHA = hashlib.sha256(PDF).hexdigest()


def review(*names):
    row = {"title": "t", "severity": "minor", "problem": "p", "suggestion": "s"}
    return {
        "format": "paper-review/0.2",
        "findings": [{"id": name, **row} for name in names],
    }


def answers(*names, sha=SHA):
    return {
        "format": "paper-review-answers/0.1",
        "paper": {"sha256": sha},
        "round": 1,
        "answers": [{"id": name, "answer": "changed"} for name in names],
    }


@pytest.fixture
def desk(tmp_path):
    (tmp_path / "ours.pdf").write_bytes(PDF)
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    for name in ("claims.json", "evidence-report.json", "private.txt"):
        (bundle / name).write_text("{}")
    return tmp_path


def put(desk, name, data):
    path = desk / name
    path.write_text(json.dumps(data))
    return path


def names(folder):
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file())


def test_only_the_named_files_are_taken(desk):
    # Arrange
    out = desk / "inputs"
    # Act
    prepare_inputs(out, desk / "ours.pdf", live_paper=desk / "bundle")
    # Assert
    assert names(out) == ["live-paper/claims.json", "live-paper/evidence-report.json", "paper.pdf"]


def test_a_link_becomes_a_real_file(desk):
    # Arrange
    link = desk / "link.pdf"
    link.symlink_to(desk / "ours.pdf")
    # Act
    prepare_inputs(desk / "inputs", link)
    # Assert
    assert not (desk / "inputs/paper.pdf").is_symlink()


def test_only_the_owner_can_read_the_folder(desk):
    # Arrange
    out = desk / "inputs"
    # Act
    prepare_inputs(out, desk / "ours.pdf")
    # Assert
    assert [p.stat().st_mode & 0o777 for p in (out, out / "paper.pdf")] == [0o700, 0o600]


def test_answers_make_it_a_check_of_answers(desk):
    # Arrange
    given = {
        "previous": put(desk, "before.json", review("F1")),
        "answers": put(desk, "ours.json", answers("F1")),
    }
    # Act
    reading = prepare_inputs(desk / "inputs", desk / "ours.pdf", **given)
    # Assert
    assert (reading.kind, reading.expected) == ("check-answers", ("verdicts.md", "verdicts.json"))


@pytest.mark.parametrize(
    "previous,answered,reason",
    [
        (review("F1"), answers("F1", sha="0" * 64), "another version"),
        (review("F1", "F2"), answers("F1"), "no answer to F2"),
        (review("F1"), answers("F1", "F9"), "not in the previous review: F9"),
    ],
)
def test_answers_that_do_not_fit_are_refused(desk, previous, answered, reason):
    # Arrange
    given = {
        "previous": put(desk, "before.json", previous),
        "answers": put(desk, "ours.json", answered),
    }
    # Act
    prepare = lambda: prepare_inputs(desk / "inputs", desk / "ours.pdf", **given)
    # Assert
    with pytest.raises(ExchangeError, match=reason):
        prepare()


def test_answers_without_the_previous_review_are_refused(desk):
    # Arrange
    given = put(desk, "ours.json", answers("F1"))
    # Act
    prepare = lambda: prepare_inputs(desk / "inputs", desk / "ours.pdf", answers=given)
    # Assert
    with pytest.raises(ExchangeError, match="need the previous review"):
        prepare()


def test_a_refused_reading_leaves_no_folder(desk):
    # Arrange
    paper = desk / "no.pdf"
    paper.write_text("text")
    # Act
    result = CliRunner().invoke(
        main, ["tickets", "prepare-inputs", str(desk / "inputs"), str(paper)]
    )
    # Assert
    assert (result.exit_code, (desk / "inputs").exists()) == (1, False)


def test_an_existing_folder_is_never_overwritten(desk):
    # Arrange
    (desk / "inputs").mkdir()
    # Act
    prepare = lambda: prepare_inputs(desk / "inputs", desk / "ours.pdf")
    # Assert
    with pytest.raises(ExchangeError, match="exists already"):
        prepare()


def test_the_task_names_the_files_to_write(desk):
    # Arrange
    task = desk / "task.md"
    args = [str(desk / "inputs"), str(desk / "ours.pdf"), "--task-file", str(task)]
    # Act
    CliRunner().invoke(main, ["tickets", "prepare-inputs", *args])
    # Assert
    assert "outputs/report.md and outputs/report.json" in task.read_text()


# EOF
