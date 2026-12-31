"""submit_bundle records valid bundles idempotently and refuses invalid ones."""

from __future__ import annotations

import json
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from click.testing import CliRunner

from scitex_agentic_journal._bundle import (
    BundleInvalidError,
    bundle_path,
    load_intake,
    submit_bundle,
    validate_bundle,
)
from scitex_agentic_journal._cli import main
from scitex_agentic_journal._records import RecordError
from tests.scitex_agentic_journal._contract_helpers import (
    REFERENCE_BUNDLE,
    copy_reference_bundle,
    read_manifest,
    write_manifest,
)


def test_submit_creates_an_intake_record(tmp_path):
    # Arrange
    home = tmp_path / "home"
    # Act
    receipt = submit_bundle(REFERENCE_BUNDLE, home=home)
    # Assert
    assert load_intake(receipt.submission_id, home=home)["manifest_sha256"] == (
        validate_bundle(REFERENCE_BUNDLE).manifest_sha256
    )


def test_submit_keeps_a_valid_copy_of_the_bundle(tmp_path):
    # Arrange
    home = tmp_path / "home"
    receipt = submit_bundle(REFERENCE_BUNDLE, home=home)
    # Act
    copy = validate_bundle(bundle_path(receipt.submission_id, home=home))
    # Assert
    assert copy.submission_id == receipt.submission_id


def test_resubmitting_identical_bytes_is_idempotent(tmp_path):
    # Arrange
    home = tmp_path / "home"
    submit_bundle(REFERENCE_BUNDLE, home=home)
    # Act
    again = submit_bundle(REFERENCE_BUNDLE, home=home)
    # Assert
    assert again.created is False


@pytest.fixture
def interrupted_intake(tmp_path):
    # A non-UTF-8 directory name is legal on POSIX. Only the receipt writes
    # the source path as UTF-8, so the snapshot succeeds before the write fails.
    home = tmp_path / "home"
    source = copy_reference_bundle(tmp_path / os.fsdecode(b"draft-\xff"))
    sid = validate_bundle(source).submission_id
    with pytest.raises(RecordError, match="intake.json"):
        submit_bundle(source, home=home)
    saved = bundle_path(sid, home=home)
    return home, source.rename(tmp_path / "draft"), saved


def test_resume_failed_receipt_without_copying_again(interrupted_intake):
    # Arrange
    home, source, saved = interrupted_intake
    inode = saved.stat().st_ino
    before = {p.name for p in saved.parent.iterdir()}
    # Act
    receipt = submit_bundle(source, home=home)
    # Assert
    assert (
        before == {".lock", "bundle"}
        and receipt.created
        and receipt.resumed
        and saved.stat().st_ino == inode
        and {p.name for p in saved.parent.iterdir()} == before | {"intake.json"}
        and load_intake(receipt.submission_id, home=home)["manifest_sha256"]
        == validate_bundle(source).manifest_sha256
    )


def test_concurrent_retries_resume_only_once(interrupted_intake):
    # Arrange
    home, source, saved = interrupted_intake
    barrier = Barrier(2, timeout=5)

    def retry():
        barrier.wait()
        receipt = submit_bundle(source, home=home)
        return receipt.created, receipt.resumed

    # Act
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = [pool.submit(retry) for _ in range(2)]
        outcomes = sorted(job.result() for job in jobs)
    # Assert
    assert (
        outcomes == [(False, False), (True, True)]
        and {p.name for p in saved.parent.iterdir()}
        == {".lock", "bundle", "intake.json"}
        and load_intake(saved.parent.name, home=home)["submission_id"]
        == saved.parent.name
    )


@pytest.mark.parametrize("flags", [[], ["--json"]])
def test_cli_confirms_recovered_intake(interrupted_intake, flags):
    # Arrange
    home, source, _ = interrupted_intake
    env = {"SCITEX_AGENTIC_JOURNAL_HOME": str(home)}
    # Act
    result = CliRunner().invoke(
        main, ["bundle", "submit", str(source), *flags], env=env
    )
    # Assert
    assert (
        result.exit_code == 0
        and "Completed the previous submission" in result.stdout
        and (not flags or json.loads(result.stdout)["resumed"] is True)
    )


@pytest.mark.parametrize("relative", ["manuscript/paper.tex", "submission.json"])
def test_changed_byte_without_receipt_requires_recovery(tmp_path, relative):
    # Arrange
    home = tmp_path / "home"
    sid = validate_bundle(REFERENCE_BUNDLE).submission_id
    saved = copy_reference_bundle(bundle_path(sid, home=home))
    paper = saved / relative
    paper.write_bytes(paper.read_bytes() + b" ")
    # Act
    expected_error = pytest.raises(RecordError, match="administrator")
    # Assert
    with expected_error:
        submit_bundle(REFERENCE_BUNDLE, home=home)


def test_valid_copy_of_another_manifest_requires_recovery(tmp_path):
    # Arrange
    sid = validate_bundle(REFERENCE_BUNDLE).submission_id
    saved = copy_reference_bundle(bundle_path(sid, home=tmp_path))
    write_manifest(saved, {**read_manifest(saved), "title": "A different paper"})
    # Act
    valid = validate_bundle(saved)
    try:
        submit_bundle(REFERENCE_BUNDLE, home=tmp_path)
    except RecordError as exc:
        reason = str(exc)
    else:
        reason = ""
    # Assert
    assert (
        valid.ok
        and "administrator" in reason
        and not (saved.parent / "intake.json").exists()
    )


def test_intake_survives_process_death(tmp_path, interrupt_save):
    # Arrange
    sid = validate_bundle(REFERENCE_BUNDLE).submission_id
    saved = bundle_path(sid, home=tmp_path)
    receipt = saved.parent / "intake.json"

    def submit():
        return submit_bundle(REFERENCE_BUNDLE, home=tmp_path)

    stage = interrupt_save(receipt, submit)
    inode = saved.stat().st_ino
    (leftover,) = saved.parent.glob(".intake-*")
    size = leftover.stat().st_size
    # Act
    result = submit()
    # Assert
    assert (
        (size == 0) == (stage == "created")
        and result.resumed == (stage != "after")
        and saved.stat().st_ino == inode
        and {p.name for p in saved.parent.iterdir()}
        == {".lock", "bundle", "intake.json"}
        and receipt.stat().st_nlink == 1
        and load_intake(sid, home=tmp_path)["manifest_sha256"]
        == validate_bundle(REFERENCE_BUNDLE).manifest_sha256
    )


@pytest.mark.parametrize(
    "name", [".intake-notes", ".intake-123456789", ".intake-ABCD1234"]
)
def test_unrelated_file_still_blocks_recovery(tmp_path, name):
    # Arrange
    sid = validate_bundle(REFERENCE_BUNDLE).submission_id
    saved = copy_reference_bundle(bundle_path(sid, home=tmp_path))
    extra = saved.parent / name
    extra.write_bytes(b"keep")
    # Act
    expected_error = pytest.raises(RecordError, match="administrator")
    # Assert
    with expected_error:
        submit_bundle(REFERENCE_BUNDLE, home=tmp_path)


def test_matching_name_on_directory_still_blocks_recovery(tmp_path):
    # Arrange
    sid = validate_bundle(REFERENCE_BUNDLE).submission_id
    saved = copy_reference_bundle(bundle_path(sid, home=tmp_path))
    (saved.parent / ".intake-abc_0123").mkdir()
    # Act
    expected_error = pytest.raises(RecordError, match="administrator")
    # Assert
    with expected_error:
        submit_bundle(REFERENCE_BUNDLE, home=tmp_path)


def test_interruption_preserves_mismatched_archive(tmp_path):
    # Arrange
    sid = validate_bundle(REFERENCE_BUNDLE).submission_id
    saved = copy_reference_bundle(bundle_path(sid, home=tmp_path))
    leftover = saved.parent / ".intake-abc_0123"
    leftover.write_bytes(b"partial")
    (saved / "references.bib").write_bytes(b"changed")
    # Act
    try:
        submit_bundle(REFERENCE_BUNDLE, home=tmp_path)
    except RecordError as exc:
        failure = str(exc)
    else:
        failure = ""
    # Assert
    assert (
        "administrator" in failure
        and not (saved.parent / "intake.json").exists()
        and leftover.read_bytes() == b"partial"
    )


def test_invalid_bundle_is_refused_with_its_findings(tmp_path):
    # Arrange
    bundle = copy_reference_bundle(tmp_path / "bundle")
    (bundle / "extra.txt").write_text("x\n")
    # Act
    call = lambda: submit_bundle(bundle, home=tmp_path / "home")
    # Assert
    with pytest.raises(BundleInvalidError, match="unlisted-file"):
        call()
