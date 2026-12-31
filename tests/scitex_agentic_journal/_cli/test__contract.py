"""The bundle / admission / preprint / reviews CLI groups, through the real entry point."""

from __future__ import annotations

import json
import os
import shlex
import sys

import pytest
from click.testing import CliRunner

from scitex_agentic_journal._cli import main
from scitex_agentic_journal._contracts import journal_schema
from scitex_agentic_journal._records import read_record, record_lock
from tests.scitex_agentic_journal._contract_helpers import (
    REFERENCE_BUNDLE,
    copy_reference_bundle,
    read_manifest,
    write_manifest,
)


@pytest.fixture
def run(tmp_path):
    env = {"SCITEX_AGENTIC_JOURNAL_HOME": str(tmp_path / "home")}

    def _run(*args):
        return CliRunner().invoke(main, list(args), env=env)

    return _run


@pytest.mark.parametrize("command", ["seal", "validate", "submit"])
def test_bundle_json_missing_directory_argument_is_a_usage_error(run, command):
    # Arrange
    args = ("bundle", command, "--json")
    # Act
    result = run(*args)
    # Assert
    report = json.loads(result.output)
    assert (
        result.exit_code,
        report["exit_code"],
        report["ok"],
        "BUNDLE_DIR" in report["error"],
    ) == (2, 2, False, True)


@pytest.mark.parametrize("name", ["missing", "draft.txt"])
def test_seal_json_refuses_invalid_directory_without_writing(run, tmp_path, name):
    # Arrange
    draft = tmp_path / "draft.txt"
    draft.write_text("unchanged", encoding="utf-8")
    # Act
    result = run("bundle", "seal", str(tmp_path / name), "--json")
    # Assert
    report = json.loads(result.output)
    assert (
        result.exit_code,
        report["exit_code"],
        report["ok"],
        name in report["error"],
        list(tmp_path.iterdir()),
        draft.read_text(encoding="utf-8"),
    ) == (2, 2, False, True, [draft], "unchanged")


@pytest.mark.parametrize("command,code", [("seal", 2), ("validate", 1), ("submit", 1)])
def test_guide_explains_nonexistent_bundle_directory(run, tmp_path, command, code):
    # Arrange
    missing = tmp_path / "absent-draft"
    guide = run("skills", "get", "04_cli-reference")
    section = guide.stdout.partition("## Exit codes")[2]
    # Act
    result = run("bundle", command, str(missing), "--json")
    # Assert
    report = json.loads(result.stdout)
    assert (
        guide.exit_code == 0
        and f"| `bundle {command}` | {code} |" in section
        and result.exit_code == code
        and report["ok"] is False
        and missing.name in result.stdout
        and not missing.exists()
        and not (tmp_path / "home" / "submissions").exists()
    ), result.output


def test_validate_recovers_from_selecting_the_parent_directory(run, tmp_path):
    # Arrange
    bundle = copy_reference_bundle(tmp_path / "draft")
    guide = run("skills", "get", "04_cli-reference")
    # Act
    parent = run("bundle", "validate", str(tmp_path), "--json")
    corrected = run("bundle", "validate", str(bundle), "--json")
    # Assert
    findings = json.loads(parent.stdout)["findings"]
    assert (
        guide.exit_code == 0
        and "`missing-file`" in guide.stdout
        and "`bundle validate ./draft --json`" in guide.stdout
        and parent.exit_code == 1
        and ("missing-file", "submission.json")
        in {(item["code"], item["path"]) for item in findings}
        and not (tmp_path / "submission.json").exists()
        and corrected.exit_code == 0
        and json.loads(corrected.stdout)["ok"] is True
    ), parent.output


def test_seal_excludes_only_the_root_manifest(run, tmp_path):
    # Arrange
    bundle = copy_reference_bundle(tmp_path / "bundle")
    (bundle / "nested").mkdir()
    (bundle / "nested" / "submission.json").write_text("{}", encoding="utf-8")
    manifest = bundle / "submission.json"
    expected = {
        path.relative_to(bundle).as_posix()
        for path in bundle.rglob("*")
        if path.is_file() and path != manifest
    }
    # Act
    help_text = run("bundle", "seal", "--help").output
    result = run("bundle", "seal", str(bundle), "--json")
    # Assert
    saved = json.loads(manifest.read_text(encoding="utf-8"))["files"]
    assert (
        result.exit_code,
        "except the root submission.json" in " ".join(help_text.split()),
        set(saved),
        json.loads(result.stdout)["files"],
    ) == (0, True, expected, saved)


def test_seal_without_json_keeps_usage_text(run):
    # Arrange
    args = ("bundle", "seal")
    # Act
    result = run(*args)
    # Assert
    assert (result.exit_code, "Usage:" in result.output) == (2, True)


def test_cli_guide_explains_missing_argument_streams(run, split_runner):
    # Arrange
    guide = run("skills", "get", "04_cli-reference").stdout.split("## Exit codes")[1]
    command = ("bundle", "validate")
    # Act
    plain = split_runner.invoke(main, command)
    structured = split_runner.invoke(main, [*command, "--json"])
    # Assert
    error = json.loads(structured.stdout)
    assert (
        "bundle validate --json" in guide
        and "BUNDLE_DIR" in guide
        and "Exit 2: read `error`" in guide
        and plain.exit_code == structured.exit_code == error["exit_code"] == 2
        and not plain.stdout
        and "BUNDLE_DIR" in plain.stderr
        and not structured.stderr
        and error["ok"] is False
        and "BUNDLE_DIR" in error["error"]
        and "findings" not in error
    )


def test_cli_guide_distinguishes_findings_from_missing_records(run, tmp_path):
    # Arrange
    guide = run("skills", "get", "04_cli-reference").stdout.split("## Exit codes")[1]
    examples = [
        line.split()[1:]
        for line in guide.splitlines()
        if line.startswith("scitex-agentic-journal ")
    ]
    validate = next(args for args in examples if args[:2] == ["bundle", "validate"])
    show = next(args for args in examples if args[:2] == ["admission", "show"])
    validate[2] = str(tmp_path / "missing")
    # Act
    checked = run(*validate)
    missing = run(*show)
    # Assert
    report = json.loads(checked.stdout)
    error = json.loads(missing.stdout)
    assert (
        "Exit 1: read `findings`" in guide
        and checked.exit_code == missing.exit_code == 1
        and report["ok"] is False
        and report["findings"][0]["code"] == "not-a-directory"
        and error["exit_code"] == 1
        and "record not found" in error["error"]
    )


def test_readme_prepares_inputs_before_sealing_and_offers_a_read_only_example(run):
    # Arrange
    root = REFERENCE_BUNDLE.parents[3]
    readme = (root / "README.md").read_text(encoding="utf-8")
    quick = readme.split("## Quick Start", 1)[1]
    before, seal, _ = quick.partition("scitex-agentic-journal bundle seal")
    prefix = "scitex-agentic-journal bundle validate tests/"
    example = next(line for line in before.splitlines() if line.startswith(prefix))
    required = (
        "submission.json",
        "manuscript/",
        "evidence-report.json",
        "review-packet/review.json",
        "review-packet/review.txt",
        "references.bib",
    )
    # Act
    _, group, action, relative_path = example.split()
    folder = root / relative_path
    result = run(group, action, str(folder))
    # Assert
    assert (
        seal
        and all(f"`{name}`" in before for name in required)
        and folder == REFERENCE_BUNDLE
        and result.exit_code == 0
        and "BUNDLE VALID" in result.stdout
    ), result.output


def test_invalid_previous_id_produces_no_receipt(run, tmp_path):
    # Arrange
    bundle = copy_reference_bundle(tmp_path / "revision")
    manifest = read_manifest(bundle)
    write_manifest(bundle, {**manifest, "supersedes": "v1.0.0"})
    guide = run("skills", "get", "17_contract-submission")
    # Act
    checked = run("bundle", "validate", str(bundle), "--json")
    rejected = run("bundle", "submit", str(bundle), "--json")
    # Assert
    report = json.loads(checked.stdout)
    failure = json.loads(rejected.stdout)
    assert (
        checked.exit_code == rejected.exit_code == 1
        and report["ok"] is False
        and report["submission_id"].startswith("aj-")
        and "invalid-supersedes" in {f["code"] for f in report["findings"]}
        and failure["ok"] is False
        and "invalid-supersedes" in rejected.stdout
        and "record_dir" not in failure
        and "created" not in failure
        and not (tmp_path / "home" / "submissions").exists()
        and "Validation does not create a receipt" in guide.stdout
    )


def test_corrected_revision_uses_the_previous_receipt_id(run, tmp_path):
    # Arrange
    first = run("bundle", "submit", str(REFERENCE_BUNDLE), "--json")
    parent = json.loads(first.stdout)["submission_id"]
    original = tmp_path / "home" / "submissions" / parent
    intake = (original / "intake.json").read_bytes()
    archive = original / "bundle" / "references.bib"
    saved = archive.read_bytes()
    bundle = copy_reference_bundle(tmp_path / "revision")
    revised = saved + b"\n"
    (bundle / "references.bib").write_bytes(revised)
    write_manifest(bundle, {**read_manifest(bundle), "supersedes": parent})
    # Act
    seal = run("bundle", "seal", str(bundle))
    validation = run("bundle", "validate", str(bundle))
    result = run("bundle", "submit", str(bundle), "--json")
    # Assert
    receipt = json.loads(result.stdout)
    folder = tmp_path / "home" / "submissions" / receipt["submission_id"]
    assert (
        seal.exit_code == validation.exit_code == result.exit_code == 0
        and (original / "intake.json").read_bytes() == intake
        and archive.read_bytes() == saved
        and (folder / "bundle" / "references.bib").read_bytes() == revised
        and receipt["created"] is True
        and receipt["submission_id"] != parent
        and receipt["record_dir"] == str(folder)
        and read_record(folder / "intake.json")["supersedes"] == parent
    )


def test_quick_starts_show_where_a_repeat_submission_was_saved(run, tmp_path):
    # Arrange
    readme = REFERENCE_BUNDLE.parents[3] / "README.md"
    guide = run("skills", "get", "02_quick-start")
    prefix = "scitex-agentic-journal bundle submit ./submission"
    commands = [
        next(line for line in text.splitlines() if line.startswith(prefix))
        for text in (readme.read_text(encoding="utf-8"), guide.stdout)
    ]
    bundle = copy_reference_bundle(tmp_path / "submission")
    # Act
    results = []
    for line in commands:
        args = line.split()[1:]
        args[2] = str(bundle)
        results.append(run(*args))
    first, repeat = [json.loads(result.stdout) for result in results]
    folder = tmp_path / "home" / "submissions" / first["submission_id"]
    # Assert
    assert (
        all(result.exit_code == 0 for result in results)
        and first["created"] is True
        and first["record_dir"] == str(folder)
        and repeat == {**first, "created": False}
        and (folder / "intake.json").is_file()
        and (folder / "bundle" / "submission.json").is_file()
    )


def test_submit_help_leads_to_the_saved_copy_check(run, tmp_path):
    # Arrange
    help_text = run("bundle", "submit", "--help")
    examples = [
        shlex.split(line.strip())[2:]
        for line in help_text.stdout.splitlines()
        if line.strip().startswith("$ scitex-agentic-journal ")
    ]
    submit, guide = examples
    bundle = copy_reference_bundle(tmp_path / "submission")
    submit[2] = str(bundle)
    # Act
    first = run(*submit)
    repeat = run(*submit)
    instructions = run(*guide)
    # Assert
    receipt = json.loads(first.stdout)
    assert (
        help_text.exit_code == first.exit_code == repeat.exit_code == 0
        and receipt["created"] is True
        and json.loads(repeat.stdout) == {**receipt, "created": False}
        and "record_dir" in help_text.stdout
        and instructions.exit_code == 0
        and 'bundle validate "RECORD_DIR/bundle" --json' in instructions.stdout
    )


@pytest.mark.parametrize("leading", [False, True])
def test_submit_reports_storage_failure_as_json(run, tmp_path, leading):
    # Arrange
    blocked = tmp_path / "home" / "submissions"
    blocked.parent.mkdir(parents=True, exist_ok=True)
    blocked.write_bytes(b"original")
    args = ("bundle", "submit", str(REFERENCE_BUNDLE))
    command = ("--json", *args) if leading else (*args, "--json")
    # Act
    result = run(*command)
    # Assert
    error = json.loads(result.stdout)
    assert (
        result.exit_code == error["exit_code"] == 1
        and error["ok"] is False
        and "submissions" in error["error"]
        and "created" not in error
        and blocked.read_bytes() == b"original"
    ), result.output


@pytest.mark.parametrize(
    "relative", ["bundle/references.bib", ".bundle.staging/draft.txt", "admission.json"]
)
def test_submit_preserves_existing_files_without_intake(run, tmp_path, relative):
    # Arrange
    source = str(REFERENCE_BUNDLE)
    checked = run("bundle", "validate", source, "--json")
    sid = json.loads(checked.stdout)["submission_id"]
    folder = tmp_path / "home" / "submissions" / sid
    saved = folder / relative
    saved.parent.mkdir(parents=True)
    saved.write_bytes(b"original")
    # Act
    result = run("bundle", "submit", source, "--json")
    # Assert
    error = json.loads(result.stdout)
    assert (
        result.exit_code == error["exit_code"] == 1
        and error["ok"] is False
        and "intake.json" in error["error"]
        and sid in error["error"]
        and saved.read_bytes() == b"original"
        and not (folder / "intake.json").exists()
    ), result.output


@pytest.mark.parametrize("content", [bytes([255]), b"[" * 5000, b"{"])
def test_retry_reports_unreadable_intake_without_writing(run, tmp_path, content):
    # Arrange
    args = ("bundle", "submit", str(REFERENCE_BUNDLE), "--json")
    sid = json.loads(run(*args).stdout)["submission_id"]
    path = tmp_path / "home" / "submissions" / sid / "intake.json"
    path.write_bytes(content)
    # Act
    result = run(*args)
    # Assert
    error = json.loads(result.stdout)
    assert (
        result.exit_code == error["exit_code"] == 1
        and error["ok"] is False
        and "intake.json" in error["error"]
        and path.read_bytes() == content
    ), result.output


@pytest.mark.parametrize("leading", [False, True])
@pytest.mark.parametrize("missing", [False, True])
def test_retry_checks_the_full_manifest_digest(run, tmp_path, leading, missing):
    # Arrange
    args = ("bundle", "submit", str(REFERENCE_BUNDLE))
    sid = json.loads(run(*args, "--json").stdout)["submission_id"]
    folder = tmp_path / "home" / "submissions" / sid
    intake = folder / "intake.json"
    manifest = folder / "bundle" / "submission.json"
    saved = manifest.read_bytes()
    record = read_record(intake)
    # Simulate a transcription error outside the part used for the ID.
    digest = record.pop("manifest_sha256")
    changed = digest[:-1] + ("0" if digest[-1] != "0" else "1")
    record.update({} if missing else {"manifest_sha256": changed})
    original = json.dumps(record).encode()
    intake.write_bytes(original)
    command = ("--json", *args) if leading else (*args, "--json")
    # Act
    result = run(*command)
    # Assert
    error = json.loads(result.stdout)
    assert (
        result.exit_code == error["exit_code"] == 1
        and error["ok"] is False
        and "manifest_sha256" in error["error"]
        and sid in error["error"]
        and "Keep the original files" in error["error"]
        and "journal administrator" in error["error"]
        and "created" not in error
        and intake.read_bytes() == original
        and manifest.read_bytes() == saved
    ), result.output


@pytest.mark.parametrize(
    "fields",
    [{}, {"submission_id": "aj-0123456789abcdef"}],
    ids=["missing", "different"],
)
@pytest.mark.parametrize("action", ["retry", "list"])
def test_intake_id_must_match_the_requested_submission(run, tmp_path, fields, action):
    # Arrange
    submit = ("bundle", "submit", str(REFERENCE_BUNDLE), "--json")
    sid = json.loads(run(*submit).stdout)["submission_id"]
    path = tmp_path / "home" / "submissions" / sid / "intake.json"
    record = read_record(path)
    record.pop("submission_id")
    original = json.dumps({**record, **fields}).encode()
    path.write_bytes(original)
    commands = {"retry": submit, "list": ("reviews", "list", sid, "--json")}
    # Act
    result = run(*commands[action])
    # Assert
    error = json.loads(result.stdout)
    assert (
        result.exit_code == error["exit_code"] == 1
        and error["ok"] is False
        and "intake.json" in error["error"]
        and "submission_id" in error["error"]
        and sid in error["error"]
        and path.read_bytes() == original
    ), result.output


@pytest.mark.parametrize("fields", [{}, {"submission_id": "aj-0123456789abcdef"}])
@pytest.mark.parametrize("kind", ["admission", "preprint"])
@pytest.mark.parametrize("action", ["show", "preview"])
def test_record_id_matches_submission(run, tmp_path, fields, kind, action):
    # Arrange
    receipt = run("bundle", "submit", str(REFERENCE_BUNDLE), "--json")
    sid = json.loads(receipt.stdout)["submission_id"]
    path = tmp_path / "home" / "submissions" / sid / f"{kind}.json"
    records = {
        "admission": {"admitted": True, "checks": []},
        "preprint": {
            "preprint_version": "v1.0.0",
            "internal_id": "local-example",
            "doi_status": "unregistered",
        },
    }
    original = json.dumps({**records[kind], **fields}).encode()
    path.write_bytes(original)
    commands = {
        "show": (kind, "show", sid),
        "preview": ("preprint", "create", sid, "v1.0.0", "--dry-run"),
    }
    # Act
    result = run(*commands[action], "--json")
    # Assert
    error = json.loads(result.stdout)
    assert (
        result.exit_code == error["exit_code"] == 1
        and error["ok"] is False
        and path.name in error["error"]
        and "submission_id" in error["error"]
        and sid in error["error"]
        and path.read_bytes() == original
    ), result.output


@pytest.mark.parametrize("action", ["show", "preview", "save"])
@pytest.mark.parametrize("second", ["01", "02"])
def test_admission_history_conflict_blocks_stale_pass(run, tmp_path, action, second):
    # Arrange
    submitted = run("bundle", "submit", str(REFERENCE_BUNDLE), "--json")
    sid = json.loads(submitted.stdout)["submission_id"]
    folder = tmp_path / "home" / "submissions" / sid
    history = folder / "admission"
    history.mkdir()
    previous = {
        "submission_id": sid,
        "admitted": True,
        "checks": [],
        "finished_at": "2026-01-01T00:00:01+00:00",
    }
    failed = {
        **previous,
        "admitted": False,
        "finished_at": f"2026-01-01T00:00:{second}+00:00",
    }
    current = folder / "admission.json"
    current.write_text(json.dumps(previous), encoding="utf-8")
    (history / "first.json").write_text(json.dumps(previous), encoding="utf-8")
    (history / "second.json").write_text(json.dumps(failed), encoding="utf-8")
    commands = {
        "show": ("admission", "show", sid),
        "preview": ("preprint", "create", sid, "v1.0.0", "--dry-run"),
        "save": ("preprint", "create", sid, "v1.0.0", "--yes"),
    }
    # Act
    result = run(*commands[action], "--json")
    # Assert
    error = json.loads(result.stdout)
    assert (
        result.exit_code == error["exit_code"] == 1
        and "admission.json" in error["error"]
        and "second.json" in error["error"]
        and read_record(current) == previous
        and not (folder / "preprint.json").exists()
    )


@pytest.mark.parametrize(
    ("content", "reason"),
    [
        (b"{", "valid JSON"),
        (b"{}", "finished_at"),
        (b'{"finished_at":"bad"}', "finished_at"),
        (b'{"finished_at":"2026-01-01T00:00:00"}', "time zone"),
    ],
)
def test_damaged_history_needs_recovery_before_retry(run, tmp_path, content, reason):
    # Arrange
    sid = "aj-0123456789abcdef"
    folder = tmp_path / "home" / "submissions" / sid
    history = folder / "admission"
    history.mkdir(parents=True)
    current = {
        "submission_id": sid,
        "admitted": True,
        "checks": [],
        "finished_at": "2026-01-01T00:00:01+00:00",
    }
    newer = {**current, "admitted": False, "finished_at": "2026-01-01T00:00:02+00:00"}
    (folder / "admission.json").write_text(json.dumps(current), encoding="utf-8")
    (history / "first.json").write_text(json.dumps(newer), encoding="utf-8")
    damaged = history / "second.json"
    original = _with_submission_id(content, sid)
    damaged.write_bytes(original)
    # Act
    result = run("admission", "show", sid, "--json")
    # Assert
    error = json.loads(result.stdout)
    assert (
        result.exit_code == error["exit_code"] == 1
        and damaged.name in error["error"]
        and reason in error["error"]
        and "journal administrator" in error["error"]
        and damaged.read_bytes() == original
    )


def test_admission_history_allows_an_older_failure_and_matching_pass(run, tmp_path):
    # Arrange
    sid = "aj-0123456789abcdef"
    folder = tmp_path / "home" / "submissions" / sid
    history = folder / "admission"
    history.mkdir(parents=True)
    latest = {
        "submission_id": sid,
        "admitted": True,
        "checks": [],
        "finished_at": "2026-01-01T00:00:02+00:00",
    }
    older = {**latest, "admitted": False, "finished_at": "2026-01-01T09:00:01+09:00"}
    (history / "older.json").write_text(json.dumps(older), encoding="utf-8")
    (history / "latest.json").write_text(json.dumps(latest), encoding="utf-8")
    (folder / "admission.json").write_text(json.dumps(latest), encoding="utf-8")
    # Act
    result = run("admission", "show", sid, "--json")
    # Assert
    assert result.exit_code == 0 and json.loads(result.stdout) == latest


def test_preprint_reports_damaged_admission_as_unreadable(run, tmp_path):
    # Arrange
    receipt = run("bundle", "submit", str(REFERENCE_BUNDLE), "--json")
    sid = json.loads(receipt.stdout)["submission_id"]
    path = tmp_path / "home" / "submissions" / sid / "admission.json"
    path.write_bytes(bytes([255]))
    # Act
    result = run("preprint", "create", sid, "v1.0.0", "--dry-run", "--json")
    # Assert
    error = json.loads(result.stdout)
    assert result.exit_code == 1 and "admission.json" in error["error"]


def test_quick_start_checks_the_saved_copy_without_resealing(run, tmp_path):
    # Arrange
    guide = run("skills", "get", "02_quick-start")
    prefix = "scitex-agentic-journal bundle validate "
    line = next(
        row
        for row in guide.stdout.splitlines()
        if row.startswith(prefix) and "RECORD_DIR" in row
    )
    receipt = run("bundle", "submit", str(REFERENCE_BUNDLE), "--json")
    record = json.loads(receipt.stdout)
    args = shlex.split(line)[1:]
    args[2] = args[2].replace("RECORD_DIR", record["record_dir"])
    saved = tmp_path / "home" / "submissions" / record["submission_id"] / "bundle"
    manifest = (saved / "submission.json").read_bytes()
    # Act
    valid = run(*args)
    (saved / "references.bib").write_text("changed", encoding="utf-8")
    changed = run(*args)
    # Assert
    findings = json.loads(changed.stdout)["findings"]
    assert (
        valid.exit_code == 0
        and json.loads(valid.stdout)["submission_id"] == record["submission_id"]
        and changed.exit_code == 1
        and "hash-mismatch" in {finding["code"] for finding in findings}
        and (saved / "submission.json").read_bytes() == manifest
    )


def test_valid_saved_copy_does_not_confirm_an_intake_record(run, tmp_path):
    # Arrange
    source = str(REFERENCE_BUNDLE)
    validated = run("bundle", "validate", source, "--json")
    sid = json.loads(validated.stdout)["submission_id"]
    folder = tmp_path / "home" / "submissions" / sid
    saved = copy_reference_bundle(folder / "bundle")
    # An interrupted intake can leave a temporary receipt beside a valid copy.
    temporary = folder / ".intake.json.tmp-123"
    temporary.write_bytes(b'{"submission_id":')
    manifest = (saved / "submission.json").read_bytes()
    # Act
    checked = run("bundle", "validate", str(saved), "--json")
    retry = run("bundle", "submit", source, "--json")
    help_text = run("bundle", "validate", "--help")
    guide = run("skills", "get", "02_quick-start")
    # Assert
    warning = "does not check the intake record"
    assert (
        checked.exit_code == help_text.exit_code == guide.exit_code == 0
        and json.loads(checked.stdout)["ok"] is True
        and json.loads(checked.stdout)["submission_id"] == sid
        and retry.exit_code == 1
        and "intake.json" in json.loads(retry.stdout)["error"]
        and "journal administrator" in json.loads(retry.stdout)["error"]
        and temporary.read_bytes() == b'{"submission_id":'
        and (saved / "submission.json").read_bytes() == manifest
        and not (folder / "intake.json").exists()
        and warning in " ".join(help_text.stdout.split())
        and warning in " ".join(guide.stdout.split())
    )


def test_quick_start_validates_checkout_example_without_submitting(run, tmp_path):
    # Arrange
    guide = run("skills", "get", "02_quick-start")
    prefix = "scitex-agentic-journal bundle validate "
    example = next(
        line for line in guide.stdout.splitlines() if line.startswith(prefix + "tests/")
    )
    path = REFERENCE_BUNDLE.parents[3] / example.removeprefix(prefix)
    # Act
    result = run("bundle", "validate", str(path))
    # Assert
    assert (
        path == REFERENCE_BUNDLE
        and result.exit_code == 0
        and "BUNDLE VALID" in result.stdout
        and not (tmp_path / "home" / "submissions").exists()
    ), result.output


def test_bundle_validate_accepts_the_reference_bundle(run):
    # Arrange
    path = str(REFERENCE_BUNDLE)
    # Act
    result = run("bundle", "validate", path)
    # Assert
    assert result.exit_code == 0, result.output


def test_bundle_validate_exits_1_and_names_the_finding(split_runner, tmp_path):
    # Arrange
    bundle = copy_reference_bundle(tmp_path / "bundle")
    (bundle / "stray.txt").write_text("x\n")
    args = ("bundle", "validate", str(bundle))
    # Act
    plain = split_runner.invoke(main, args)
    structured = split_runner.invoke(main, [*args, "--json"])
    # Assert
    report = json.loads(structured.stdout)
    assert (
        plain.exit_code == structured.exit_code == 1
        and "[unlisted-file]" in plain.stdout
        and report["ok"] is False
        and any(item["code"] == "unlisted-file" for item in report["findings"])
        and not plain.stderr
        and not structured.stderr
    )


def test_bundle_submit_json_reports_the_submission_id(run):
    # Arrange
    path = str(REFERENCE_BUNDLE)
    # Act
    result = run("bundle", "submit", path, "--json")
    # Assert
    assert json.loads(result.output)["submission_id"].startswith("aj-")


@pytest.mark.parametrize(
    ("args", "missing"),
    [
        (("admission", "show"), "SUBMISSION_ID"),
        (("preprint", "show"), "SUBMISSION_ID"),
        (("preprint", "create"), "SUBMISSION_ID"),
        (("preprint", "create", "aj-0123456789abcdef"), "VERSION"),
    ],
)
def test_record_commands_name_missing_arguments(run, tmp_path, args, missing):
    # Arrange
    home = tmp_path / "home"
    # Act
    plain = run(*args)
    result = run(*args, "--json")
    # Assert
    report = json.loads(result.output)
    assert (
        plain.exit_code,
        missing in plain.output,
        result.exit_code,
        report["exit_code"],
        report["ok"],
        missing in report["error"],
        list(home.rglob("*.json")),
    ) == (2, True, 2, 2, False, True, [])


def test_admission_show_without_a_run_is_a_clean_error(run):
    # Arrange
    sid = json.loads(run("bundle", "submit", str(REFERENCE_BUNDLE), "--json").output)[
        "submission_id"
    ]
    # Act
    result = run("admission", "show", sid)
    # Assert
    assert (result.exit_code, "record not found" in result.output) == (1, True)


def _with_submission_id(content, sid):
    # Keep invalid bytes intact and exercise field validation on readable records.
    try:
        fields = json.loads(content)
    except (UnicodeDecodeError, json.JSONDecodeError):
        return content
    return json.dumps({"submission_id": sid, **fields}).encode()


@pytest.mark.parametrize(
    "content",
    [
        bytes([255]),
        b"{}",
        b'{"admitted":"false","checks":[]}',
        b'{"admitted":false,"checks":null}',
        b'{"admitted":false,"checks":[null]}',
        b'{"admitted":false,"checks":[{"check":"orcid","status":"failed"}]}',
        b'{"admitted":true,"checks":[{"check":"orcid","status":null,"reason":"x"}]}',
    ],
)
def test_admission_show_reports_bad_records(run, tmp_path, content):
    # Arrange
    sid = "aj-0123456789abcdef"
    path = tmp_path / "home" / "submissions" / sid / "admission.json"
    path.parent.mkdir(parents=True)
    content = _with_submission_id(content, sid)
    path.write_bytes(content)
    # Act
    result = run("admission", "show", sid, "--json")
    plain = run("admission", "show", sid)
    # Assert
    error = json.loads(result.stdout)
    assert (
        result.exit_code == plain.exit_code == error["exit_code"] == 1
        and error["ok"] is False
        and "admission.json" in error["error"]
        and "admission.json" in plain.output
        and path.read_bytes() == content
    )


def test_admission_lookup_help_distinguishes_reading_from_passing(run):
    # Arrange
    guide = run("skills", "get", "04_cli-reference")
    section = guide.stdout.partition("## Exit codes")[2]
    # Act
    shown = run("admission", "show", "--help")
    evaluated = run("admission", "evaluate", "--help")
    # Assert
    assert (
        guide.exit_code == shown.exit_code == evaluated.exit_code == 0
        and "exit 1 if not admitted" in " ".join(evaluated.stdout.split())
        and "Exit 0" in shown.stdout
        and "admitted" in shown.stdout
        and "`admission show` exits with code 0" in section
        and "`admission evaluate` exits with code 1" in section
        and "`admitted` is `false`" in section
    )


def test_evaluate_refuses_busy_work_directory_before_network_checks(run, tmp_path):
    # Arrange
    submitted = run("bundle", "submit", str(REFERENCE_BUNDLE), "--json")
    sid = json.loads(submitted.stdout)["submission_id"]
    folder = tmp_path / "home" / "submissions" / sid
    work = folder / "work"
    work.mkdir()
    # A second guard prevents network access even without the work lock.
    blocked = work / "home"
    blocked.write_bytes(b"original")
    args = ("admission", "evaluate", sid, "--json")
    # Act
    with record_lock(work):
        busy = run(*args)
    retry = run(*args)
    # Assert
    error = json.loads(busy.stdout)
    assert (
        busy.exit_code == error["exit_code"] == 1
        and "admission check or a preprint save" in error["error"]
        and "already running" in error["error"]
        and "did not start" in error["error"]
        and sid in error["error"]
        and retry.exit_code == 1
        and str(blocked) in json.loads(retry.stdout)["error"]
        and blocked.read_bytes() == b"original"
        and not (folder / "admission.json").exists()
    )


def test_busy_evaluation_distinguishes_an_earlier_pass(run, tmp_path):
    # Arrange
    submitted = run("bundle", "submit", str(REFERENCE_BUNDLE), "--json")
    sid = json.loads(submitted.stdout)["submission_id"]
    folder = tmp_path / "home" / "submissions" / sid
    previous = {"submission_id": sid, "admitted": True, "checks": []}
    (folder / "admission.json").write_text(json.dumps(previous), encoding="utf-8")
    work = folder / "work"
    work.mkdir()
    (work / "home").write_bytes(b"stop before network checks")
    # Act
    with record_lock(work):
        busy = run("admission", "evaluate", sid, "--json")
        shown = run("admission", "show", sid, "--json")
    help_text = run("admission", "show", "--help")
    # Assert
    error = json.loads(busy.stdout)
    assert (
        busy.exit_code == error["exit_code"] == 1
        and "already running" in error["error"]
        and "earlier run" in error["error"]
        and "admitted" not in error
        and shown.exit_code == help_text.exit_code == 0
        and json.loads(shown.stdout) == previous
        and "earlier run" in " ".join(help_text.stdout.split())
    )


def test_evaluate_json_storage_error_preserves_previous_result(run, tmp_path):
    # Arrange
    submitted = run("bundle", "submit", str(REFERENCE_BUNDLE), "--json")
    sid = json.loads(submitted.stdout)["submission_id"]
    folder = tmp_path / "home" / "submissions" / sid
    previous = {"submission_id": sid, "admitted": True, "checks": []}
    path = folder / "admission.json"
    path.write_text(json.dumps(previous), encoding="utf-8")
    # child_env must create work/home before ORCID or repository checks.
    blocked = folder / "work"
    blocked.write_bytes(b"original")
    # Act
    failed = run("admission", "evaluate", sid, "--json")
    shown = run("admission", "show", sid, "--json")
    # Assert
    error = json.loads(failed.stdout)
    assert (
        failed.exit_code == error["exit_code"] == 1
        and error["ok"] is False
        and "work" in error["error"]
        and "earlier run" in error["error"]
        and "admitted" not in error
        and blocked.read_bytes() == b"original"
        and shown.exit_code == 0
        and json.loads(shown.stdout) == previous
    )


def test_admission_show_reads_a_negative_result_successfully(run, tmp_path):
    # Arrange
    sid = "aj-0123456789abcdef"
    path = tmp_path / "home" / "submissions" / sid / "admission.json"
    path.parent.mkdir(parents=True)
    record = {
        "submission_id": sid,
        "admitted": False,
        "blocking": ["orcid"],
        "checks": [{"check": "orcid", "status": "failed", "reason": "no match"}],
    }
    path.write_text(json.dumps(record), encoding="utf-8")
    # Act
    result = run("--json", "admission", "show", sid)
    plain = run("admission", "show", sid)
    # Assert
    assert (
        result.exit_code == plain.exit_code == 0
        and json.loads(result.stdout) == record
        and "orcid: no match" in plain.output
    )


def test_preprint_help_separates_preview_and_explicit_confirmation(run):
    # Arrange
    command = ("preprint", "create")
    example = "$ scitex-agentic-journal preprint create ID v1.1.0"
    # Act
    help_result = run(*command, "--help")
    refused = run(*command, "aj-0123456789abcdef", "v1.1.0")
    # Assert
    lines = [line.strip() for line in help_result.output.splitlines()]
    assert (
        help_result.exit_code,
        "Required to write" in help_result.output,
        "preview can use an earlier result" in " ".join(help_result.output.split()),
        f"{example} --dry-run --json" in lines,
        f"{example} --yes" in lines,
        refused.exit_code,
        "without --yes" in refused.output,
    ) == (0, True, True, True, True, 1, True)


def test_guide_reads_saved_preprint_without_changing_version(run, tmp_path):
    # Arrange
    sid = "aj-0123456789abcdef"
    path = tmp_path / "home" / "submissions" / sid / "preprint.json"
    path.parent.mkdir(parents=True)
    record = {
        "submission_id": sid,
        "preprint_version": "v1.1.0",
        "internal_id": "local-example",
        "doi_status": "unregistered",
        "peer_reviewed": False,
    }
    original = json.dumps(record)
    path.write_text(original, encoding="utf-8")
    guide = run("skills", "get", "17_contract-submission")
    prefix = "scitex-agentic-journal preprint show "
    line = next(row for row in guide.stdout.splitlines() if row.startswith(prefix))
    # Act
    shown = run(*line.replace("ID", sid).split()[1:])
    changed = run("preprint", "create", sid, "1.1.0", "--dry-run", "--json")
    # Assert
    assert (
        shown.exit_code == 0
        and json.loads(shown.stdout) == record
        and changed.exit_code == 1
        and "already preprint v1.1.0" in json.loads(changed.stdout)["error"]
        and path.read_text(encoding="utf-8") == original
    )


@pytest.mark.parametrize("command", ["show", "create"])
@pytest.mark.parametrize(
    "content",
    [
        bytes([255]),
        b"{}",
        b'{"preprint_version":"v1.1.0"}',
        b'{"preprint_version":"v1.1.0","internal_id":"local","doi_status":null}',
    ],
)
def test_preprint_json_reports_bad_records(run, tmp_path, command, content):
    # Arrange
    sid = "aj-0123456789abcdef"
    path = tmp_path / "home" / "submissions" / sid / "preprint.json"
    path.parent.mkdir(parents=True)
    content = _with_submission_id(content, sid)
    path.write_bytes(content)
    options = {"show": [], "create": ["v1.1.0", "--dry-run"]}
    # Act
    result = run("preprint", command, sid, *options[command], "--json")
    # Assert
    error = json.loads(result.stdout)
    assert (
        result.exit_code == error["exit_code"] == 1
        and error["ok"] is False
        and "preprint.json" in error["error"]
        and path.read_bytes() == content
    )


def test_first_preprint_waits_for_admission_to_finish(run, tmp_path):
    # Arrange
    submitted = run("bundle", "submit", str(REFERENCE_BUNDLE), "--json")
    sid = json.loads(submitted.stdout)["submission_id"]
    folder = tmp_path / "home" / "submissions" / sid
    previous = {"submission_id": sid, "admitted": True}
    path = folder / "admission.json"
    path.write_text(json.dumps(previous), encoding="utf-8")
    args = ("preprint", "create", sid, "v1.1.0", "--yes", "--json")
    # Act
    with record_lock(folder / "work"):
        preview = run("preprint", "create", sid, "v1.1.0", "--dry-run", "--json")
        busy = run(*args)
        absent = not (folder / "preprint.json").exists()
        path.write_text(json.dumps({**previous, "checks": []}), encoding="utf-8")
    retry = run(*args)
    with record_lock(folder / "work"):
        existing = run(*args)
    # Assert
    error = json.loads(busy.stdout)
    assert (
        busy.exit_code == error["exit_code"] == 1
        and "Admission is running" in error["error"]
        and sid in error["error"]
        and absent
        and preview.exit_code == retry.exit_code == existing.exit_code == 0
        and json.loads(preview.stdout)["hashes"]["admission_record_sha256"]
        != json.loads(retry.stdout)["hashes"]["admission_record_sha256"]
        and json.loads(retry.stdout) == json.loads(existing.stdout)
    )


def test_preprint_json_retries_after_storage_failure(run, tmp_path):
    # Arrange
    submitted = run("bundle", "submit", str(REFERENCE_BUNDLE), "--json")
    sid = json.loads(submitted.stdout)["submission_id"]
    folder = tmp_path / "home" / "submissions" / sid
    admission = {"submission_id": sid, "admitted": True}
    (folder / "admission.json").write_text(json.dumps(admission), encoding="utf-8")
    # Block the atomic writer's temporary path even when running as root.
    blocked = folder / f".preprint.json.tmp-{os.getpid()}"
    blocked.mkdir()
    args = ("preprint", "create", sid, "v1.1.0", "--yes", "--json")
    # Act
    failed = run(*args)
    absent = not (folder / "preprint.json").exists()
    blocked.rename(tmp_path / "preserved")
    retry = run(*args)
    shown = run("preprint", "show", sid, "--json")
    # Assert
    error = json.loads(failed.stdout)
    assert (
        failed.exit_code == error["exit_code"] == 1
        and error["ok"] is False
        and "preprint.json" in error["error"]
        and absent
        and retry.exit_code == shown.exit_code == 0
        and json.loads(retry.stdout)["preprint_version"] == "v1.1.0"
        and json.loads(retry.stdout) == json.loads(shown.stdout)
    )


def test_preprint_create_refuses_an_unadmitted_submission(run):
    # Arrange
    sid = json.loads(run("bundle", "submit", str(REFERENCE_BUNDLE), "--json").output)[
        "submission_id"
    ]
    # Act
    result = run("preprint", "create", sid, "v1.0.0", "--yes")
    # Assert
    assert "no admission record" in result.output


@pytest.mark.parametrize(
    ("bad_file", "content", "code", "reason"),
    [
        ("report.json", None, 2, "report.json"),
        ("source.json", None, 2, "source.json"),
        ("report.json", b"{", 1, "report.json"),
        ("source.json", b"{", 1, "source.json"),
        ("source.json", bytes([255]), 1, "source.json"),
        pytest.param(
            "report.json",
            b"9" * 5000,
            1,
            "report.json",
            id="integer-limit",
            marks=pytest.mark.skipif(
                not 0 < getattr(sys, "get_int_max_str_digits", lambda: 0)() < 5000,
                reason="the interpreter accepts 5000-digit integers",
            ),
        ),
        ("report.json", b"{}", 1, "review rejected"),
    ],
)
def test_ingest_json_names_invalid_input(
    run, tmp_path, bad_file, content, code, reason
):
    # Arrange
    report, source = tmp_path / "report.json", tmp_path / "source.json"
    for path in (report, source):
        if path.name != bad_file:
            path.write_bytes(b"{}")
        elif content is not None:
            path.write_bytes(content)
    # Act
    result = run(
        "reviews", "ingest", "aj-0123456789abcdef", str(report), str(source), "--json"
    )
    # Assert
    data = json.loads(result.output)
    assert (
        result.exit_code,
        data["exit_code"],
        data["ok"],
        reason in data["error"],
    ) == (code, code, False, True)


@pytest.mark.parametrize(
    "name,heading",
    [
        ("submission", "## Bundle"),
        ("review-report", "### Review report"),
        ("review-source", "### Review source"),
    ],
)
def test_guide_lists_required_fields_for_each_document(run, name, heading):
    # Arrange
    schema = journal_schema(name)
    required = set(schema["required"])
    for key in schema["required"]:
        field = schema["properties"][key]
        required.update(field.get("items", field).get("required", []))
    # Act
    guide = run("skills", "get", "17_contract-submission")
    section = guide.stdout.partition(heading)[2].split("\n##")[0]
    # Assert
    missing = sorted(key for key in required if f"`{key}`" not in section)
    assert guide.exit_code == 0 and not missing, (name, missing, section)


def test_contract_flow_previews_before_saving_and_names_identity_channel(run):
    # Arrange
    guide = run("skills", "get", "17_contract-submission")
    # Act
    flow = guide.stdout.partition("## Flow")[2].partition("## Bundle")[0]
    preview = flow.find("preprint create ID v1.1.0 --dry-run --json")
    save = flow.find("preprint create ID v1.1.0 --yes")
    ingest = flow.find(
        "reviews ingest ID report.json source.json --channel self-declared"
    )
    # Assert
    assert (
        guide.exit_code == 0
        and "submission_id" in flow
        and "contacts ORCID" in flow
        and 0 <= preview < save < ingest
    ), guide.output


def test_ingest_guide_shows_one_channel_per_shell_command(run):
    # Arrange
    prefix = "scitex-agentic-journal reviews ingest ID report.json source.json"
    # Act
    guide = run("skills", "get", "17_contract-submission")
    # Assert
    examples = [line for line in guide.stdout.splitlines() if line.startswith(prefix)]
    assert examples == [f"{prefix} --channel self-declared"]


def test_guide_distinguishes_unverified_citations_and_journal_entries(run):
    # Arrange
    command = ("skills", "get", "17_contract-submission")
    # Act
    guide = run(*command)
    section = guide.stdout.partition("### Recorded findings")[2]
    # Assert
    assert (
        guide.exit_code == 0
        and "no graph" in section
        and "`unverified_graph_nodes`" in section
        and "`journal_filled`" in section
        and "`source.identity`" in section
    ), guide.output


def test_ingest_help_explains_identity_and_preprint_requirements(run):
    # Arrange
    command = ("reviews", "ingest", "--help")
    # Act
    result = run(*command)
    # Assert
    help_text = " ".join(result.output.split())
    assert (
        result.exit_code,
        "saved preprint" in help_text,
        "Neither channel verifies identity" in help_text,
        "report.json source.json --channel self-declared" in help_text,
        "default: operator-cli" in help_text,
    ) == (0, True, True, True, True)


@pytest.mark.parametrize("args", [("--", "--json"), ("--channel", "--json")])
def test_ingest_literal_json_is_not_a_flag(run, args):
    # Arrange
    sid = "aj-0123456789abcdef"
    # Act
    result = run("reviews", "ingest", sid, *args)
    # Assert
    assert (result.exit_code, "Usage:" in result.output) == (2, True)


@pytest.mark.parametrize(
    ("sid", "reason"),
    [("invalid", "invalid submission id"), ("aj-0123456789abcdef", "record not found")],
)
def test_reviews_list_rejects_unknown_submissions(run, sid, reason):
    # Arrange
    args = ("reviews", "list", sid)
    # Act
    result = run(*args, "--json")
    plain = run(*args)
    # Assert
    data = json.loads(result.output)
    assert (
        result.exit_code,
        data["exit_code"],
        data["ok"],
        reason in data["error"],
        plain.exit_code,
        reason in plain.output,
    ) == (1, 1, False, True, 1, True)


@pytest.mark.parametrize("content", [b"{", b"{}", bytes([255])])
def test_reviews_list_reports_unreadable_records(run, tmp_path, content):
    # Arrange
    receipt = run("bundle", "submit", str(REFERENCE_BUNDLE), "--json")
    sid = json.loads(receipt.output)["submission_id"]
    folder = tmp_path / "home" / "submissions" / sid / "reviews"
    folder.mkdir(exist_ok=True)
    (folder / "rv-example.json").write_bytes(content)
    # Act
    result = run("reviews", "list", sid, "--json")
    # Assert
    data = json.loads(result.output)
    assert (result.exit_code, data["exit_code"], data["ok"], bool(data["error"])) == (
        1,
        1,
        False,
        True,
    )


@pytest.mark.parametrize("field", ["submission_id", "review_id"])
@pytest.mark.parametrize("value", [None, "different"])
def test_reviews_list_checks_saved_review_ids(run, tmp_path, field, value):
    # Arrange
    receipt = run("bundle", "submit", str(REFERENCE_BUNDLE), "--json")
    sid = json.loads(receipt.stdout)["submission_id"]
    folder = tmp_path / "home" / "submissions" / sid / "reviews"
    folder.mkdir()
    path = folder / "rv-0123456789ab.json"
    record = {
        "submission_id": sid,
        "review_id": path.stem,
        "reviewer_pseudonym": "r1",
        "round": 1,
        "source": {"kind": "external-service"},
        "recommendation": "major-revision",
        "summary": "Synthetic review text",
    }
    args = ("reviews", "list", sid, "--json")
    path.write_text(json.dumps(record), encoding="utf-8")
    valid = run(*args)
    original = json.dumps({**record, field: value}).encode()
    path.write_bytes(original)
    # Act
    result = run(*args)
    # Assert
    error = json.loads(result.stdout)
    assert (
        valid.exit_code == 0
        and json.loads(valid.stdout) == [record]
        and result.exit_code == error["exit_code"] == 1
        and error["ok"] is False
        and field in error["error"]
        and record["summary"] not in result.stdout
        and path.read_bytes() == original
    ), result.output


def test_reviews_list_is_empty_before_any_review(run):
    # Arrange
    sid = json.loads(run("bundle", "submit", str(REFERENCE_BUNDLE), "--json").output)[
        "submission_id"
    ]
    # Act
    result = run("reviews", "list", sid, "--json")
    # Assert
    assert json.loads(result.output) == []


def _evaluate(tmp_path, *args):
    env = {
        "SCITEX_AGENTIC_JOURNAL_HOME": str(tmp_path / "home"),
        "SCITEX_AGENTIC_JOURNAL_SANDBOX_IMAGE": None,
        "SCITEX_AGENTIC_JOURNAL_CLEW_REQUIREMENT": None,
    }
    return CliRunner().invoke(
        main, ["admission", "evaluate", "aj-0123456789abcdef", *args], env=env
    )


def test_admission_help_distinguishes_network_checks_from_code_execution(tmp_path):
    # Arrange
    args = ("--help",)
    # Act
    result = _evaluate(tmp_path, *args)
    # Assert
    help_text = " ".join(result.output.split())
    assert (
        result.exit_code,
        "[none|sac|apptainer]" in help_text,
        "contacts ORCID" in help_text,
        "does not run author code" in help_text,
        "--executor sac or --executor apptainer" in help_text,
    ) == (0, True, True, True, True)


def test_admission_evaluate_offers_an_image_pin(tmp_path):
    # Arrange
    args = ("--help",)
    # Act
    result = _evaluate(tmp_path, *args)
    # Assert
    assert "--sandbox-image-sha256" in result.output


def test_admission_evaluate_offers_the_image_interpreter(tmp_path):
    # Arrange
    args = ("--help",)
    # Act
    result = _evaluate(tmp_path, *args)
    # Assert
    assert "--sandbox-python" in result.output


@pytest.mark.parametrize(
    ("options", "code", "reason"),
    [
        (("--executor", "unknown"), 2, "--executor"),
        (("--executor", "apptainer"), 2, "needs --sandbox-image"),
        (("--executor", "sac"), 2, "needs --sandbox-image"),
        (("--executor", "none"), 1, "record not found"),
    ],
)
def test_evaluate_json_reports_configuration_or_intake_error(
    tmp_path, options, code, reason
):
    # Arrange
    home = tmp_path / "home"
    # Act
    result = _evaluate(tmp_path, *options, "--json")
    # Assert
    report = json.loads(result.output)
    assert (
        result.exit_code,
        report["exit_code"],
        report["ok"],
        reason in report["error"],
        list(home.rglob("admission.json")),
    ) == (code, code, False, True, [])


def test_admission_evaluate_rejects_an_unknown_executor(tmp_path):
    # Arrange
    args = ("--executor", "host")
    # Act
    result = _evaluate(tmp_path, *args)
    # Assert
    assert result.exit_code == 2


def test_apptainer_executor_without_an_image_is_a_usage_error(tmp_path):
    # Arrange
    args = ("--executor", "apptainer", "--clew-requirement", "scitex-clew==0.0.0")
    # Act
    result = _evaluate(tmp_path, *args)
    # Assert
    assert "needs --sandbox-image" in result.output


def test_apptainer_executor_without_a_clew_pin_is_a_usage_error(tmp_path):
    # Arrange
    args = ("--executor", "apptainer", "--sandbox-image", str(tmp_path / "x.sif"))
    # Act
    result = _evaluate(tmp_path, *args)
    # Assert
    assert "needs --clew-requirement" in result.output


def test_apptainer_executor_with_a_missing_image_fails_cleanly(tmp_path):
    # Arrange
    args = (
        "--executor",
        "apptainer",
        "--sandbox-image",
        str(tmp_path / "x.sif"),
        "--clew-requirement",
        "scitex-clew==0.0.0",
    )
    # Act
    result = _evaluate(tmp_path, *args)
    # Assert
    assert result.exit_code == 1
