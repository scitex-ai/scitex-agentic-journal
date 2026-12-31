"""Accept a valid bundle: snapshot it into the journal home and record intake.

The submission id is ``aj-`` plus the first 16 hex digits of the SHA-256 of
the canonical manifest. Since the manifest lists every file's hash, the id
names the exact content: resubmitting identical bytes is idempotent, and any
changed byte is a new submission (a revision links back via ``supersedes``).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from scitex_agentic_journal._bundle._validate import (
    MANIFEST,
    BundleValidation,
    validate_bundle,
)
from scitex_agentic_journal._records import (
    RecordError,
    file_sha256,
    read_submission_record,
    record_lock,
    record_temporaries,
    resume_copy,
    submission_dir,
    utcnow_iso,
    write_text_atomic,
)

INTAKE_RECORD = "intake.json"
BUNDLE_COPY = "bundle"


class BundleInvalidError(ValueError):
    """The bundle failed validation; ``validation.findings`` says why."""

    def __init__(self, validation: BundleValidation) -> None:
        self.validation = validation
        lines = [f"- [{f.code}] {f.message}" for f in validation.findings]
        super().__init__(
            f"bundle {validation.bundle_dir} is invalid "
            f"({len(lines)} finding(s)):\n" + "\n".join(lines)
        )


@dataclass(frozen=True)
class IntakeReceipt:
    submission_id: str
    record_dir: Path
    created: bool
    resumed: bool = False


def submit_bundle(
    bundle_dir: Path | str,
    *,
    home: Path | None = None,
    now: datetime | None = None,
) -> IntakeReceipt:
    """Validate ``bundle_dir`` and record it; raise :class:`BundleInvalidError` if invalid."""
    validation = validate_bundle(bundle_dir)
    if not validation.ok:
        raise BundleInvalidError(validation)
    assert validation.manifest is not None and validation.submission_id is not None
    sid = validation.submission_id
    record_dir = submission_dir(sid, home)
    with record_lock(record_dir):
        current = validate_bundle(validation.bundle_dir)
        if not current.ok or current.manifest_sha256 != validation.manifest_sha256:
            raise RecordError(
                "The bundle changed. Validate the current files and retry."
            )
        return _record_intake(current, record_dir, now)


def _record_intake(
    validation: BundleValidation, record_dir: Path, now: datetime | None
) -> IntakeReceipt:
    """Copy and record a validated bundle (caller holds the submission lock)."""
    sid = validation.submission_id
    assert sid is not None and validation.manifest is not None
    intake_path = record_dir / INTAKE_RECORD
    partials = record_temporaries(intake_path)
    recorded = intake_path.exists()
    if recorded:
        existing = read_submission_record(intake_path, sid)
        if existing.get("manifest_sha256") != validation.manifest_sha256:
            raise RecordError(
                f"The manifest_sha256 in {intake_path} is missing or does not "
                "match this submission. Keep the original files and ask the "
                "journal administrator to check the receipt before retrying."
            )
        if not partials:
            return IntakeReceipt(sid, record_dir, created=False)

    # A killed writer can leave its temporary file on either side of os.link.
    remaining = set(record_dir.iterdir()) - {record_dir / ".lock", *partials}
    resumed = bool(remaining or partials)
    staging = record_dir / f".{BUNDLE_COPY}.staging"
    copying = remaining == {staging} and not partials
    if resumed and not copying:
        saved = record_dir / BUNDLE_COPY
        reason = (
            f"Cannot verify {INTAKE_RECORD} and saved files for {sid}. "
            "Keep all files unchanged and ask the journal administrator "
            "to check this submission ID before retrying."
        )
        if (
            (not recorded and remaining != {saved})
            or saved.is_symlink()
            or not saved.is_dir()
        ):
            raise RecordError(reason)
        try:
            archived = validate_bundle(saved)
            if (
                not archived.ok
                or archived.manifest_sha256 != validation.manifest_sha256
                or file_sha256(saved / MANIFEST)
                != file_sha256(validation.bundle_dir / MANIFEST)
            ):
                raise RecordError(reason)
        except (OSError, ValueError, RecursionError) as exc:
            raise RecordError(reason) from exc
        if recorded:
            for partial in partials:
                partial.unlink()
            return IntakeReceipt(sid, record_dir, created=False)
    else:
        try:
            resume_copy(validation.bundle_dir, staging)
        except RecordError as exc:
            raise RecordError(
                f"Cannot create {INTAKE_RECORD} for {sid}. Keep the files unchanged "
                "and ask the journal administrator to compare .bundle.staging "
                "with the original submission before retrying."
            ) from exc
        copied = validate_bundle(staging)
        if not copied.ok or copied.manifest_sha256 != validation.manifest_sha256:
            raise RecordError(
                "the bundle changed while it was being copied; resubmit it"
            )
        staging.rename(record_dir / BUNDLE_COPY)

    manifest = validation.manifest
    payload = {
        "schema": "scitex-agentic-journal.intake-record",
        "schema_version": "1.0",
        "submission_id": sid,
        "manifest_sha256": validation.manifest_sha256,
        "received_at": utcnow_iso(now),
        "source_path": str(validation.bundle_dir),
        "title": manifest["title"],
        "submitter_orcid": manifest["submitter_orcid"],
        "repository": manifest["repository"],
        "main_claims": manifest["main_claims"],
        "supersedes": manifest.get("supersedes"),
        "evidence_report": {
            "schema_version": validation.evidence_report["schema_version"],
            "provider": validation.evidence_report["provider"],
            "claims": len(validation.evidence_report["claims"]),
        },
    }
    try:
        write_text_atomic(
            intake_path,
            json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
            replace=False,
        )
    except (OSError, UnicodeError) as exc:
        raise RecordError(
            f"Could not save {INTAKE_RECORD} for {sid}. Keep the saved copy and "
            "submit the same bundle again after correcting the storage or path error."
        ) from exc
    return IntakeReceipt(sid, record_dir, created=True, resumed=resumed)


def load_intake(submission_id: str, *, home: Path | None = None) -> dict:
    """Read the intake record of a submission."""
    path = submission_dir(submission_id, home) / INTAKE_RECORD
    return read_submission_record(path, submission_id)


def bundle_path(submission_id: str, *, home: Path | None = None) -> Path:
    """Path of the journal's immutable copy of the submitted bundle."""
    return submission_dir(submission_id, home) / BUNDLE_COPY
