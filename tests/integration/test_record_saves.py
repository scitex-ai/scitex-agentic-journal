"""The public table and its stop/retry and competing-writer cases must agree."""

from functools import partial
from pathlib import Path

import pytest
from click import ClickException

from scitex_agentic_journal._bundle import submit_bundle
from scitex_agentic_journal._cli import main
from scitex_agentic_journal._cli._skills import (
    _skills_bundle_files,
    _skills_bundle_leaves,
)
from scitex_agentic_journal._decide import (
    DecisionEngine,
    DecisionLoadError,
    load_review_record,
    persist_decision,
)
from scitex_agentic_journal._exchange import ExchangeError
from scitex_agentic_journal._ingest import file_review
from scitex_agentic_journal._publish import (
    LocalFilesystemLivePaperPort,
    PersistentId,
    PublishLoadError,
    persist_persistent_id,
    publish_submission,
)
from scitex_agentic_journal._records import RecordError, write_record
from scitex_agentic_journal._review import persist_review
from scitex_agentic_journal._reviewer import ReviewerError
from tests.scitex_agentic_journal._contract_helpers import REFERENCE_BUNDLE
from tests.scitex_agentic_journal._pipeline_helpers import (
    SUBMISSION_ID,
    decide,
    live_review,
    ready_to_publish,
    write_gate1,
)
from tests.scitex_agentic_journal.test__ingest import SERVICE, _report

from ._saving import interrupt, overtake
from .test_submission_saves import FIRST, LAST, STAGES
from .test_submission_saves import ROWS as SUBMISSION_ROWS

ROWS = {
    "reviewers": "reviewers.json",
    "report": "reviews/*.json",
    "findings": "findings.json",
    "review": "review.json",
    "decision": "decision.json",
    "identifier": "persistent_id.json",
    "handoff": "bundle.json",
    "stub": "review.json",
    "audit": "events.jsonl",
    "tickets": "tickets.json",
    "task": "task.md",
    "round": "round.json",
    "skills": "SKILL.md",
    "skills-between": _skills_bundle_leaves()[0],
    "inputs-task": "copy",
    "inputs": "copy",
    "reviewer-export": "copy",
}
TABLE = Path(__file__).resolve().parents[2] / "docs/dev/saving.md"
DOCUMENTED = [
    line.split("|")[1].strip()
    for line in TABLE.read_text().splitlines()
    if line.startswith("|")
][2:]


def test_all_rows_have_both_checks():
    # Arrange
    targets = [*SUBMISSION_ROWS, *ROWS]
    # Act
    actual = sorted(DOCUMENTED)
    # Assert
    assert actual == sorted(targets)


def arrange(row, home):
    sid = SUBMISSION_ID
    root = home / "submissions" / sid
    if row == "audit":
        from scitex_agentic_journal._mcp._audit import AuditLog, TokenScope

        log = AuditLog(home / "events.jsonl")
        save = partial(log.append, "old", TokenScope.EDITOR)
        newer = partial(log.append, "new", TokenScope.EDITOR)
        return save, newer, lambda: log.read_all()[0].tool_name
    if row in ("inputs", "reviewer-export"):
        from scitex_agentic_journal._exchange import prepare_inputs
        from scitex_agentic_journal._reviewer import export_reviewer

        out = home / "output"
        paper = home / "original.pdf"
        paper.write_bytes(b"%PDF-1.4 example")
        save = (
            partial(prepare_inputs, out, paper)
            if row == "inputs"
            else partial(export_reviewer, out)
        )

        def snapshot():
            return [
                (p.name, p.read_bytes()) for p in sorted(out.rglob("*")) if p.is_file()
            ]

        return save, save, snapshot
    if row in ("skills", "skills-between"):
        folder = home / "installed"

        def install():
            try:
                main.main(
                    ["skills", "install", "--dest", str(folder)], standalone_mode=False
                )
            except ClickException as exc:
                # The CLI wraps the stale writer's refusal. Other failures must surface.
                if exc.exit_code == 1 and isinstance(exc.__cause__, RecordError):
                    raise exc.__cause__
                raise

        def installed():
            return {p.name: p.read_bytes() for p in folder.iterdir()}

        def install_newer():
            install()
            source = _skills_bundle_files()
            expected = {name: (source / name).read_bytes() for name in _skills_bundle_leaves()}
            if installed() != expected:
                raise AssertionError("The winning install must contain every complete guide")

        return install, install_newer, installed
    if row in ("inputs-task", "task"):
        paper = home / "source.pdf"
        paper.write_bytes(b"%PDF-1.4 example")
        folder, task = home / "inputs", home / "task.md"

        def prepare():
            main.main(
                [
                    "tickets",
                    "prepare-inputs",
                    str(folder),
                    str(paper),
                    "--task-file",
                    str(task),
                ],
                standalone_mode=False,
            )

        def saved():
            return (folder / "paper.pdf").read_bytes(), task.read_bytes()

        return prepare, prepare, saved
    if row == "round":
        previous, verdicts, path = (
            home / "previous.json",
            home / "verdicts.json",
            home / "round.json",
        )
        write_record(previous, {"format": "paper-review/0.2", "findings": []})
        write_record(
            verdicts,
            {"format": "paper-review-verdicts/0.1", "round": 1, "verdicts": []},
        )

        def save():
            try:
                main.main(
                    [
                        "tickets",
                        "prepare-round",
                        str(previous),
                        str(verdicts),
                        str(path),
                    ],
                    standalone_mode=False,
                )
            except ClickException as exc:
                raise RecordError(str(exc)) from exc

        return save, save, path.read_bytes
    if row == "tickets":
        from scitex_agentic_journal._records import save_output

        path = home / ROWS[row]
        return (
            partial(save_output, path, lambda: "first"),
            partial(save_output, path, lambda: "second"),
            path.read_bytes,
        )
    if row == "stub":
        save = partial(persist_review, live_review(adapter_mode="stub"), home=home)
        return (
            save,
            partial(persist_review, live_review(), home=home),
            (root / "review.json").read_bytes,
        )
    if row in ("reviewers", "report", "findings"):
        receipt = submit_bundle(REFERENCE_BUNDLE, home=home)
        root, sid = receipt.record_dir, receipt.submission_id
        write_record(
            root / "preprint.json",
            {
                "submission_id": sid,
                "preprint_version": "v1.0.0",
                "internal_id": "local",
                "doi_status": "unregistered",
            },
        )
        save = partial(
            file_review, sid, _report(sid), SERVICE, channel="self-declared", home=home
        )

        def snapshot():
            return [
                (f.name, f.read_bytes())
                for f in sorted(root.rglob("*.json"))
                if "bundle" not in f.parts
            ]

        return partial(save, now=FIRST), partial(save, now=LAST), snapshot
    if row == "handoff":
        ready_to_publish(home)
        save = partial(
            publish_submission, sid, port=LocalFilesystemLivePaperPort(home), home=home
        )

        def publish_new():
            persist_persistent_id(sid, PersistentId("local-two", "internal"), home=home)
            save()

        return save, publish_new, (home / "published" / sid / "bundle.json").read_bytes
    path = root / ROWS[row]
    if row == "identifier":

        def identify(name):
            persist_persistent_id(sid, PersistentId(name, "internal"), home=home)

        return partial(identify, "one"), partial(identify, "two"), path.read_bytes
    write_gate1(home)
    save = partial(persist_review, live_review(), home=home)
    if row == "decision":
        save()
        record = DecisionEngine().decide(live_review(), now=FIRST)
        save = partial(persist_decision, record, home=home)

    def newer():
        persist_review(live_review("reject"), home=home)
        if row == "decision":
            decide(home)

    return save, newer, path.read_bytes


RECORD_ROWS = [r for r in DOCUMENTED if r not in SUBMISSION_ROWS]


def _no_debris(folder):
    return all(p.name == ".lock" for p in folder.rglob(".*"))


@pytest.mark.parametrize("row", RECORD_ROWS)
def test_competing_writer_keeps_newer_records(tmp_path, row):
    # Arrange
    save, newer, snapshot = arrange(row, tmp_path)
    # Act
    expected = overtake(
        save,
        newer,
        snapshot,
        (
            RecordError,
            DecisionLoadError,
            PublishLoadError,
            FileExistsError,
            ExchangeError,
            ReviewerError,
        ),
    )
    # Assert
    assert expected and snapshot() == expected and _no_debris(tmp_path)


@pytest.mark.parametrize("row", RECORD_ROWS)
@pytest.mark.parametrize("stage", STAGES[:-1])
def test_interrupted_record_can_be_retried(tmp_path, row, stage):
    # Arrange
    save, _, snapshot = arrange(row, tmp_path)
    errors = {
        "stub": FileExistsError,
        "inputs": ExchangeError,
        "reviewer-export": ReviewerError,
    }
    expected = errors.get(row) if stage == "after" else None
    interrupt(save, ROWS[row], stage)
    # Act
    refused = None
    try:
        save()
    except (FileExistsError, ExchangeError, ReviewerError) as exc:
        refused = type(exc)
    # Assert
    assert refused is expected and snapshot() and _no_debris(tmp_path)


def test_changed_review_alone_stops_a_waiting_decision(tmp_path):
    # Arrange
    save, _, _ = arrange("decision", tmp_path)
    path = tmp_path / "submissions" / SUBMISSION_ID / "decision.json"
    # Act
    overtake(
        save,
        partial(persist_review, live_review("reject"), home=tmp_path),
        path.exists,
        (DecisionLoadError,),
    )
    # Assert
    assert not path.exists()


@pytest.mark.parametrize("existing", [False, True])
def test_prior_decision_cannot_replace_a_newer_one_on_the_same_review(
    tmp_path, existing
):
    # Arrange
    write_gate1(tmp_path)
    persist_review(live_review(), home=tmp_path)
    setup = {False: lambda _: None, True: decide}
    setup[existing](tmp_path)
    view = load_review_record(SUBMISSION_ID, home=tmp_path)
    earlier = DecisionEngine().decide(view, now=FIRST)
    newer = DecisionEngine().decide(view, now=LAST)
    path = persist_decision(newer, home=tmp_path).record_path
    before = path.read_bytes()
    # Act
    reason = ""
    try:
        persist_decision(earlier, home=tmp_path)
    except DecisionLoadError as exc:
        reason = str(exc)
    # Assert
    assert "decision changed" in reason and path.read_bytes() == before


@pytest.mark.parametrize("leaf", _skills_bundle_leaves()[:-1])
def test_every_gap_between_skills(tmp_path, leaf):
    # Arrange
    save, _, snapshot = arrange("skills-between", tmp_path)
    source = _skills_bundle_files()
    leaves = _skills_bundle_leaves()
    interrupt(save, leaf, "after")
    partial_files = sorted(snapshot())
    # Act
    save()
    # Assert
    assert partial_files == leaves[: leaves.index(leaf) + 1] and snapshot() == {
        name: (source / name).read_bytes() for name in leaves
    }


@pytest.mark.parametrize("changed", ["paper.pdf", "extra.txt"])
def test_task_retry_preserves_conflicting_inputs(tmp_path, changed):
    # Arrange
    save, _, _ = arrange("inputs-task", tmp_path)
    interrupt(save, "copy", "after")
    path = tmp_path / "inputs" / changed
    path.write_bytes(b"keep")
    # Act
    refused = False
    try:
        save()
    except ClickException:
        refused = True
    # Assert
    assert (
        refused and path.read_bytes() == b"keep" and not (tmp_path / "task.md").exists()
    )


def test_skill_retry_preserves_local_changes(tmp_path):
    # Arrange
    save, _, snapshot = arrange("skills-between", tmp_path)
    first = _skills_bundle_leaves()[0]
    interrupt(save, first, "after")
    (tmp_path / "installed" / first).write_bytes(b"local")
    # Act
    refused = False
    try:
        save()
    except ClickException:
        refused = True
    # Assert
    assert refused and snapshot() == {first: b"local"}
