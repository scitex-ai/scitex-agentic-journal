"""The input folder of one reading: real files, fixed names, one version.

A reviewer in a closed container sees nothing but this folder. What does not fit
together is refused here, before a reading is spent on it: answers about another
version of the paper, or answers that leave a finding out.
"""

from __future__ import annotations

import hashlib
import shutil
import tempfile
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from ._documents import ANSWERS, REPORT, ExchangeError, load_document
from ._project import copy_project

LIVE_PAPER_FILES = ("claims.json", "evidence-report.json")
#: What the reviewer must have written, by the kind of reading.
EXPECTED = {
    "review": ("report.md", "report.json"),
    "check-answers": ("verdicts.md", "verdicts.json"),
}
_TASKS = {
    "review": "Review the paper in inputs/ as your instructions say.",
    "check-answers": "Judge the authors' answers in inputs/ as your instructions say.",
}


@dataclass(frozen=True)
class Reading:
    """What was prepared: its ``kind``, the sha256 of each file, the code's commit."""

    kind: str
    files: dict[str, str]
    commit: str | None = None

    @property
    def expected(self) -> tuple[str, ...]:
        return EXPECTED[self.kind]

    @property
    def task(self) -> str:
        names = " and ".join(f"outputs/{name}" for name in self.expected)
        return (
            f"{_TASKS[self.kind]} Work alone to the end; nobody will answer "
            f"questions. Write {names}, and run the check of your instructions "
            "until it passes.\n"
        )


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _pdf(path: Path) -> Path:
    with path.open("rb") as handle:
        if not handle.read(5) == b"%PDF-":
            raise ExchangeError(f"{path} is not a PDF")
    return path


def _check_answers(answers: dict, previous: dict, paper: Path) -> None:
    if (answers.get("paper") or {}).get("sha256") != _sha256(paper):
        raise ExchangeError("the answers are about another version of the paper")
    asked = {f["id"] for f in previous["findings"]}
    given = {a["id"] for a in answers["answers"]}
    if asked - given:
        raise ExchangeError(f"no answer to {', '.join(sorted(asked - given))}")
    if given - asked:
        raise ExchangeError(
            f"answered, but not in the previous review: {', '.join(sorted(given - asked))}"
        )


def prepare_inputs(
    out: Path | str,
    paper: Path | str,
    *,
    supplement: Path | str | None = None,
    live_paper: Path | str | None = None,
    previous: Path | str | None = None,
    answers: Path | str | None = None,
    project: Path | str | None = None,
    accepted: Iterable[str] = (),
) -> Reading:
    """Write the folder ``out``, which must not exist, and say what is in it.

    ``live_paper`` is a Live Paper bundle; only its claims and evidence report
    are taken. With ``answers`` the reading judges those, so ``previous`` is
    needed too. Links are followed: ``out`` holds files only, readable by you.
    Of ``project``, a git repository, the last commit is taken, and only if a
    scan finds no secrets in it beyond those ``accepted``.
    """
    out = Path(out)
    if out.exists() or out.is_symlink():
        raise ExchangeError(f"{out} exists already")
    sources = {"paper.pdf": _pdf(Path(paper))}
    if supplement:
        sources["supplement.pdf"] = _pdf(Path(supplement))
    if live_paper:
        for name in LIVE_PAPER_FILES:
            source = Path(live_paper) / name
            if not source.is_file():
                raise ExchangeError(f"{live_paper} has no {name}")
            sources[f"live-paper/{name}"] = source
    if previous:
        review = load_document(previous, REPORT)
        sources["previous-review.json"] = Path(previous)
    if answers:
        if not previous:
            raise ExchangeError("answers need the previous review")
        _check_answers(load_document(answers, ANSWERS), review, sources["paper.pdf"])
        sources["answers.json"] = Path(answers)
    out.parent.mkdir(parents=True, exist_ok=True)
    # Built beside its place and moved in one step, so no half folder is read.
    with tempfile.TemporaryDirectory(dir=out.parent, prefix=".inputs-") as scratch:
        folder = Path(scratch) / "inputs"
        folder.mkdir(mode=0o700)
        for name, source in sources.items():
            target = folder / name
            target.parent.mkdir(mode=0o700, exist_ok=True)
            shutil.copyfile(source, target)
            target.chmod(0o600)
        commit = None
        if project:
            commit = copy_project(Path(project), folder / "project", accepted)
        files = {
            path.relative_to(folder).as_posix(): _sha256(path)
            for path in sorted(folder.rglob("*"))
            if path.is_file()
        }
        folder.rename(out)
    return Reading("check-answers" if answers else "review", files, commit)


# EOF
