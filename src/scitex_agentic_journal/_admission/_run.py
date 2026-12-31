"""Run every admission check for a submission and record the outcome.

A submission is **admitted** when every *required* check passed. Checks
that are not required (Clew re-verification, executability, reproduction)
are still recorded, including ``not-run`` with its reason. They inform the
later acceptance gate (design §13.1); they never count as passes.

Each run writes ``admission/<timestamp>.json`` (adding -2, -3, etc. for
repeated start times) and replaces ``admission.json``. Readers check for
a newer or conflicting saved run.
"""

from __future__ import annotations

from datetime import datetime
from importlib import metadata
from pathlib import Path
from typing import Any

from scitex_agentic_journal._admission._checks import (
    FAILED,
    NOT_RUN,
    PASSED,
    Executor,
    NoExecutor,
    check_clew_reverify,
    check_main_claims,
    check_orcid,
    check_scitex_form,
    checkout_repository,
    record,
)
from scitex_agentic_journal._admission._evidence_check import check_evidence_bundle
from scitex_agentic_journal._admission._proc import child_env
from scitex_agentic_journal._bundle import bundle_path, load_intake, validate_bundle
from scitex_agentic_journal._gate1._orcid import ORCID_PUB_API_BASE
from scitex_agentic_journal._records import (
    RecordError,
    read_submission_record,
    record_lock,
    submission_dir,
    utcnow_iso,
    write_record,
)

ADMISSION_RECORD = "admission.json"


def _journal_version() -> str:
    try:
        return metadata.version("scitex-agentic-journal")
    except metadata.PackageNotFoundError:
        return "0.0.0+local"


def run_admission(
    submission_id: str,
    *,
    home: Path | None = None,
    orcid_base_url: str = ORCID_PUB_API_BASE,
    lint_argv: list[str] | None = None,
    executor: Executor | None = None,
    allow_local_repositories: bool = False,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Run the admission checks for an accepted intake; return the admission record.

    ``allow_local_repositories`` admits non-https repository URLs (local
    paths, ``file://``). It is for tests and operator-run local journals only.
    """
    load_intake(submission_id, home=home)  # raises RecordError if never submitted
    record_dir = submission_dir(submission_id, home)
    validation = validate_bundle(bundle_path(submission_id, home=home))
    if not validation.ok:
        raise RecordError(
            f"the journal's copy of {submission_id} no longer validates: "
            + "; ".join(f.message for f in validation.findings)
        )
    manifest = validation.manifest
    report = validation.evidence_report
    assert manifest is not None and report is not None
    # Protect the shared checkout until the result is saved. The submission
    # lock is held only during the final writes, never during network checks.
    with record_lock(
        record_dir / "work",
        busy_message=(
            "An admission check or a preprint save is already running for "
            f"{submission_id}. "
            "This evaluation did not start. Wait for the other command to finish. "
            "The saved result may be from an earlier run."
        ),
    ):
        checked = validate_bundle(record_dir / "bundle")
        intake = load_intake(submission_id, home=home)
        if (
            not checked.ok
            or checked.manifest_sha256 != intake["manifest_sha256"]
            or checked.manifest_sha256 != validation.manifest_sha256
        ):
            raise RecordError(
                "Submission changed. Check the saved bundle and retry admission."
            )
        return _evaluate_locked(
            record_dir,
            manifest,
            report,
            orcid_base_url=orcid_base_url,
            lint_argv=lint_argv,
            executor=executor,
            allow_local_repositories=allow_local_repositories,
            now=now,
        )


def _evaluate_locked(
    record_dir: Path,
    manifest: dict[str, Any],
    report: dict[str, Any],
    *,
    orcid_base_url: str,
    lint_argv: list[str] | None,
    executor: Executor | None,
    allow_local_repositories: bool,
    now: datetime | None,
) -> dict[str, Any]:
    submission_id = record_dir.name
    env = child_env(record_dir / "work" / "home")
    started = utcnow_iso(now)

    checks: list[dict[str, Any]] = [check_orcid(manifest, base_url=orcid_base_url)]
    repo_check, project = checkout_repository(
        manifest,
        record_dir / "work" / "checkout",
        env=env,
        allow_local=allow_local_repositories,
    )
    checks.append(repo_check)
    checks.append(check_scitex_form(project, env=env, lint_argv=lint_argv))
    checks.append(check_main_claims(manifest, report))
    checks.append(check_evidence_bundle(project, manifest, report))
    checks.append(check_clew_reverify())
    runner = executor or NoExecutor()
    if project is not None:
        try:
            checks.extend(runner.run(project, manifest, report=report))
        except Exception as e:  # noqa: BLE001 - an executor never prevents the record
            reason = f"executor {runner.name!r} failed: {type(e).__name__}: {e}"
            checks.append(record("executability", FAILED, reason, required=False))
            checks.append(
                record(
                    "reproduction",
                    NOT_RUN,
                    reason,
                    required=False,
                    details={"targets": manifest["main_claims"]},
                )
            )
    else:
        checks.extend(NoExecutor().run(Path("."), manifest))

    required_failed = [
        c["check"] for c in checks if c["required"] and c["status"] != PASSED
    ]
    payload = {
        "schema": "scitex-agentic-journal.admission-record",
        "schema_version": "1.0",
        "submission_id": submission_id,
        "admitted": not required_failed,
        "blocking": required_failed,
        "checks": checks,
        "executor": runner.name,
        "started_at": started,
        "journal_version": _journal_version(),
    }
    return _save_admission(record_dir, payload, manifest=manifest)


def _save_admission(
    record_dir: Path, payload: dict[str, Any], *, manifest=None
) -> dict[str, Any]:
    """Choose an unused history name under the same lock as the two writes."""
    stamp = payload["started_at"].replace(":", "").replace("+", "Z")
    history = record_dir / "admission"
    with record_lock(record_dir, unchanged=(record_dir / ADMISSION_RECORD,)):
        if manifest is not None:
            current = validate_bundle(record_dir / "bundle")
            intake = read_submission_record(record_dir / "intake.json", record_dir.name)
            if (
                not current.ok
                or current.manifest != manifest
                or current.manifest_sha256 != intake.get("manifest_sha256")
            ):
                raise RecordError(
                    "Submission changed. Inspect the saved copy and rerun admission."
                )
        path = history / f"{stamp}.json"
        sequence = 1
        while path.exists() or path.is_symlink():
            sequence += 1
            path = history / f"{stamp}-{sequence}.json"
        saved = {**payload, "finished_at": utcnow_iso()}
        # A retry normally has a different timestamp. Use one scratch namespace
        # for the history directory, protected by this submission lock.
        write_record(path, saved, scratch=history / "run.json")
        try:
            write_record(record_dir / ADMISSION_RECORD, saved)
        except OSError as exc:
            raise RecordError(
                f"Admission history saved to {path}, but {ADMISSION_RECORD} "
                f"was not updated: {exc}. Preserve the files and repeat "
                "the evaluation after fixing storage. Do not use an earlier result."
            ) from exc
    return saved


def _finished_at(record: dict[str, Any], path: Path) -> datetime:
    try:
        finished = datetime.fromisoformat(record["finished_at"])
    except (KeyError, TypeError, ValueError) as exc:
        raise RecordError(f"invalid finished_at in {path}") from exc
    if finished.tzinfo is None:
        raise RecordError(f"missing time zone in finished_at in {path}")
    return finished


def load_admission(submission_id: str, *, home: Path | None = None) -> dict[str, Any]:
    """Refuse a stale result if the two admission writes were interrupted."""
    folder = submission_dir(submission_id, home)
    path = folder / ADMISSION_RECORD
    current = read_submission_record(path, submission_id)
    history = folder / "admission"
    try:
        entries = [p for p in history.iterdir() if p.suffix == ".json"]
    except FileNotFoundError:
        return current
    except OSError as exc:
        raise RecordError(f"cannot read admission history {history}: {exc}") from exc
    if not entries:
        return current
    # A new evaluation can resolve a stale result, but cannot repair history.
    conflict = None
    try:
        finished = _finished_at(current, path)
        for entry in sorted(entries):
            saved = read_submission_record(entry, submission_id)
            if _finished_at(saved, entry) >= finished and saved != current:
                conflict = entry
    except RecordError as exc:
        raise RecordError(
            f"{exc}. Preserve the files and ask the journal administrator "
            "to check the admission records before retrying."
        ) from exc
    if conflict is not None:
        raise RecordError(
            f"{path} conflicts with {conflict}. Preserve both records "
            "and rerun admission after resolving any storage problem."
        )
    return current
