"""One stop at every stage and a competing save for each journal output."""

from datetime import datetime, timezone
from functools import partial

import pytest

from scitex_agentic_journal._admission._run import _save_admission, load_admission
from scitex_agentic_journal._bundle import seal_bundle, submit_bundle, validate_bundle
from scitex_agentic_journal._django._examples import load_example_project
from scitex_agentic_journal._django._uploads import persist_uploaded_verdict
from scitex_agentic_journal._preprint import create_preprint
from scitex_agentic_journal._records import read_record, write_record
from scitex_agentic_journal._submit import persist_verdict
from tests.scitex_agentic_journal._contract_helpers import copy_reference_bundle
from tests.scitex_agentic_journal._django.test__examples import _bundle
from tests.scitex_agentic_journal._submit.test__persist import _make_verdict

from ._saving import interrupt, overtake

ROWS = {
    "seal": "submission.json",
    "snapshot": "copy",
    "intake": "intake.json",
    "history": "admission/*.json",
    "admission": "admission.json",
    "preprint": "preprint.json",
    "gate": "gate1.json",
    "upload-copy": "copy",
    "upload-gate": "gate1.json",
    "demo-gate": "gate1.json",
    "demo-decision": "decision.json",
    "demo-id": "persistent_id.json",
}
STAGES = ["created", "written", "before", "after", "competing"]
FIRST = datetime(2026, 1, 1, tzinfo=timezone.utc)
LAST = FIRST.replace(day=2)


def arrange(row, tmp):
    home = tmp / "home"
    if row.startswith("demo"):
        bundle = _bundle(tmp)
        save = partial(load_example_project, bundle, home=home)
        path = home / "submissions" / bundle.name / "gate1.json"
    elif row.startswith("upload") or row == "gate":
        verdict = _make_verdict(tmp / "stage")
        (tmp / "stage" / "paper.txt").write_text("Draft")
        if row == "gate":
            sid = "sub_2026_01_01_abc123"
            save = partial(persist_verdict, verdict, submission_id=sid, home=home)
        else:
            sid = "sub_" + "a" * 32
            save = partial(
                persist_uploaded_verdict, verdict, home=home, fingerprint="a" * 64
            )
            path = home / "submissions" / sid / "gate1.json"
            return save, save, path.read_bytes
        path = home / "submissions" / sid / "gate1.json"
    else:
        bundle = copy_reference_bundle(tmp / "source")
        if row == "seal":
            path = bundle / "submission.json"
            save = partial(seal_bundle, bundle)

            def newer():
                data = read_record(path)
                data["title"] = "New title"
                write_record(path, data)
                save()

            return save, newer, path.read_bytes
        save = partial(submit_bundle, bundle, home=home)
        sid = validate_bundle(bundle).submission_id
        root = home / "submissions" / sid
        path = root / "intake.json"
        if row in ("history", "admission"):
            save()

            def evaluate(now):
                return _save_admission(
                    root,
                    {
                        "submission_id": sid,
                        "admitted": True,
                        "started_at": now.isoformat(),
                    },
                )

            return (
                partial(evaluate, FIRST),
                partial(evaluate, LAST),
                lambda: load_admission(sid, home=home),
            )
        if row == "preprint":
            save()
            write_record(
                root / "admission.json", {"submission_id": sid, "admitted": True}
            )
            save = partial(create_preprint, sid, "v1.0.0", home=home)
            path = root / "preprint.json"
    return partial(save, now=FIRST), partial(save, now=LAST), path.read_bytes


@pytest.mark.parametrize("row", ROWS)
@pytest.mark.parametrize("stage", STAGES[:-1])
def test_retry_completes_interrupted_submission(tmp_path, row, stage):
    # Arrange
    save, _, snapshot = arrange(row, tmp_path)
    interrupt(save, ROWS[row], stage)
    # Act
    save()
    # Assert
    assert _complete(tmp_path, row, snapshot(), snapshot)


@pytest.mark.parametrize("row", ROWS)
def test_competing_submission_preserves_newer_save(tmp_path, row):
    # Arrange
    save, newer, snapshot = arrange(row, tmp_path)
    # Act
    expected = overtake(save, newer, snapshot)
    # Assert
    assert _complete(tmp_path, row, expected, snapshot)


def _complete(tmp_path, row, expected, snapshot):
    debris = [p for p in tmp_path.rglob(".*") if p.name != ".lock"]
    return (
        expected
        and snapshot() == expected
        and not debris
        and (
            not row.startswith("upload")
            or len(list((tmp_path / "home/bundles").iterdir())) == 1
        )
    )


@pytest.mark.parametrize("foreign", [False, True])
def test_partial_copy_preserves_unrelated_content(tmp_path, foreign):
    # Arrange
    source = copy_reference_bundle(tmp_path / "source")
    sid = validate_bundle(source).submission_id
    staging = tmp_path / "submissions" / sid / ".bundle.staging"
    staging.mkdir(parents=True)
    target = staging / ("foreign" if foreign else "submission.json")
    target.write_bytes(b"unrelated")
    # Act
    from scitex_agentic_journal._records import RecordError

    reason = ""
    try:
        submit_bundle(source, home=tmp_path)
    except RecordError as exc:
        reason = str(exc)
    # Assert
    assert "administrator" in reason and target.read_bytes() == b"unrelated"


def test_author_file_is_not_a_seal_temporary(tmp_path):
    # Arrange
    bundle = copy_reference_bundle(tmp_path / "source")
    paper = bundle / ".submission-abcdefgh"
    paper.write_bytes(b"author data")
    # Act
    files = seal_bundle(bundle)
    # Assert
    assert paper.name in files and paper.read_bytes() == b"author data"


def test_later_admission_cleans_interrupted_history(tmp_path):
    # Arrange
    first, later, snapshot = arrange("history", tmp_path)
    interrupt(first, ROWS["history"], "written")
    # Act
    later()
    # Assert
    assert snapshot()["started_at"] == LAST.isoformat() and not list(
        tmp_path.glob("**/admission/.*")
    )
