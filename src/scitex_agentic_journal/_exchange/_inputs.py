"""The input folder of one reading: real files, fixed names, one version.

A reviewer in a closed container sees nothing but this folder. What does not fit
together is refused here, before a reading is spent on it: answers about another
version of the paper, or answers that leave a finding out.
"""

from __future__ import annotations

import hashlib
import tempfile
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from scitex_agentic_journal._records import export_tree, record_lock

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
    resume: bool = False,
) -> Reading:
    """Write the folder ``out``, which must not exist, and say what is in it.

    ``live_paper`` is a Live Paper bundle; only its claims and evidence report
    are taken. With ``answers`` the reading judges those, so ``previous`` is
    needed too. Links are followed: ``out`` holds files only, readable by you.
    Of ``project``, a git repository, the last commit is taken, and only if a
    scan finds no secrets in it beyond those ``accepted``.
    """
    out = Path(out)
    with record_lock(out.parent, directory_only=True):
        if out.is_symlink() or (out.exists() and (not resume or not out.is_dir())):
            raise ExchangeError(
                f"{out} exists already. Keep it and choose a fresh input folder and task path."
            )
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
            _check_answers(
                load_document(answers, ANSWERS), review, sources["paper.pdf"]
            )
            sources["answers.json"] = Path(answers)
        commit = None
        with tempfile.TemporaryDirectory() as scratch:
            if project:
                checkout = Path(scratch) / "project"
                commit = copy_project(Path(project), checkout, accepted)
                sources.update(
                    {
                        path.relative_to(scratch).as_posix(): path
                        for path in checkout.rglob("*")
                        if path.is_file()
                    }
                )
            if out.exists():
                # A task retry may reuse the folder only if the full tree agrees.
                expected = {Path(name) for name in sources}
                expected.update(
                    parent
                    for name in sources
                    for parent in Path(name).parents
                    if parent != Path(".")
                )
                entries = {p.relative_to(out) for p in out.rglob("*")}
                if entries != expected or any(
                    (out / rel).is_symlink()
                    or (
                        not (out / rel).is_file()
                        or _sha256(out / rel) != _sha256(sources[rel.as_posix()])
                        if rel.as_posix() in sources
                        else not (out / rel).is_dir()
                    )
                    for rel in entries
                ):
                    raise ExchangeError(
                        f"Keep {out} unchanged. Its contents differ. Choose a new input folder and task path."
                    )
            else:
                export_tree(out, sources)
        files = {name: _sha256(out / name) for name in sources}
    return Reading("check-answers" if answers else "review", files, commit)


# EOF
