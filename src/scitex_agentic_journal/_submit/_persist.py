"""Persist a passing :class:`Gate1Verdict` so M2/M3 can retrieve it.

Generates a sortable, opaque submission id and writes the verdict as
JSON under ``$SCITEX_AGENTIC_JOURNAL_HOME/submissions/<id>/`` (default
``~/.scitex/agentic-journal/submissions/<id>/``). The persisted
record is the only handoff contract between Gate-1 (this PR) and the
M2 reviewer agent (#6) — keep it stable.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import tempfile
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

from scitex_agentic_journal._records import RecordError, submission_sha256
from scitex_agentic_journal._submit._ids import validate_submission_id
from scitex_agentic_journal._submit._loader import SubmissionLoadError
from scitex_agentic_journal._submit._orchestrate import Gate1Verdict

GATE1_RECORD_FILENAME = "gate1.json"
"""On-disk filename for the persisted Gate-1 record."""


@dataclass(frozen=True)
class PersistedSubmission:
    """The on-disk artefact written by :func:`persist_verdict`.

    Attributes
    ----------
    submission_id :
        ``sub_YYYY_MM_DD_<6-hex>``. Sortable by mint time without
        leaking the exact second across submissions (the 6 hex
        characters give 16 million collision-free slots per day).
    record_path :
        Absolute path of the JSON file the verdict was written to.
    record_dir :
        Containing directory — also the conventional drop site for
        attachments the reviewer agent may produce.
    """

    submission_id: str
    record_path: Path
    record_dir: Path


def _submission_home() -> Path:
    explicit = os.environ.get("SCITEX_AGENTIC_JOURNAL_HOME")
    if explicit:
        return Path(explicit).expanduser().resolve()
    return Path.home() / ".scitex" / "agentic-journal"


def _mint_submission_id(now: datetime | None = None, key: str | None = None) -> str:
    moment = now if now is not None else datetime.now(timezone.utc)
    date_part = moment.strftime("%Y_%m_%d")
    if key is not None:
        # Deterministic slot for a content fingerprint: retrying the
        # same bundle rewrites the same record dir instead of minting
        # a duplicate (hub double-submit rule). The 6-hex shape keeps
        # the canonical `sub_YYYY_MM_DD_<hex>` format either way.
        rand_part = hashlib.sha256(key.encode("utf-8")).hexdigest()[:6]
    else:
        rand_part = secrets.token_hex(3)  # 6 hex chars
    return f"sub_{date_part}_{rand_part}"


def _verdict_to_jsonable(verdict: Gate1Verdict) -> dict:
    submission = verdict.submission
    return {
        "submission": {
            "bundle_dir": str(submission.bundle_dir),
            "orcid_id": submission.orcid_id,
            "code_repo_url": submission.code_repo_url,
            "clew_project_dir": str(submission.clew_project_dir),
        },
        "orcid_record": asdict(verdict.orcid_record),
        "code_repo": {
            "head_commit": verdict.code_repo_head_commit,
            "head_subject": verdict.code_repo_head_subject,
        },
        "clew_verification": {
            "project_dir": str(verdict.clew_verification.project_dir),
            "green_claims": list(verdict.clew_verification.green_claims),
            "red_claims": list(verdict.clew_verification.red_claims),
            "total_claims": verdict.clew_verification.total_claims,
        },
    }


def _write_json_atomic(path, payload):
    """Commit a record only after its complete serialized bytes are flushed."""
    descriptor, name = tempfile.mkstemp(prefix=".gate1-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, indent=2, sort_keys=True, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
        if hasattr(os, "O_DIRECTORY"):
            directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
    finally:
        Path(name).unlink(missing_ok=True)


def persist_verdict(
    verdict: Gate1Verdict,
    *,
    home: Path | None = None,
    now: datetime | None = None,
    key: str | None = None,
    submission_id: str | None = None,
    assets_sha256: str | None = None,
) -> PersistedSubmission:
    """Mint a submission id, write the verdict as JSON, return the receipt.

    Parameters
    ----------
    verdict :
        The :class:`Gate1Verdict` produced by ``run_gate1``.
    home :
        Override the submission-home root. When ``None`` we honour
        ``$SCITEX_AGENTIC_JOURNAL_HOME`` then fall back to
        ``~/.scitex/agentic-journal/``. Tests inject ``tmp_path``.
    now :
        Override the mint timestamp. Tests inject a deterministic
        value; production code passes ``None``.
    key :
        Optional content fingerprint (e.g. sha256 of the staged
        bundle). When given, the id suffix derives deterministically
        from it, so retrying the same submission rewrites the same
        record dir instead of minting a duplicate. When ``None``
        (the CLI default) the suffix stays random.

    submission_id :
        Optional validated ID supplied by the locked web upload wrapper. CLI
        callers normally omit it and retain date-based minting behavior.
    assets_sha256 :
        Checksum of the submitted files; computed here when the caller has
        none. Web retries verify it before returning an existing record
        unchanged; ``decide`` refuses when the files no longer match it.

    Returns
    -------
    PersistedSubmission
        Submission id + paths to the written record.

    Raises
    ------
    SubmissionLoadError
        The files cannot be hashed: the folder is missing or holds a link to
        something outside it. Nothing is written then.
    """
    if assets_sha256 is None:
        submission = verdict.submission
        try:
            assets_sha256 = submission_sha256(
                submission.bundle_dir, submission.clew_project_dir
            )
        except (RecordError, OSError) as e:
            raise SubmissionLoadError(str(e)) from e
    root = home if home is not None else _submission_home()
    submission_id = validate_submission_id(
        submission_id or _mint_submission_id(now=now, key=key)
    )
    record_dir = root / "submissions" / submission_id
    record_dir.mkdir(parents=True, exist_ok=True)
    record_path = record_dir / GATE1_RECORD_FILENAME
    payload = {
        "submission_id": submission_id,
        "gate": "gate1",
        "verdict": "pass",
        "minted_at_utc": (now or datetime.now(timezone.utc)).isoformat(),
        **_verdict_to_jsonable(verdict),
        "assets_sha256": assets_sha256,
    }
    if key is not None:
        payload["bundle_sha256"] = key
    _write_json_atomic(record_path, payload)
    return PersistedSubmission(
        submission_id=submission_id,
        record_path=record_path,
        record_dir=record_dir,
    )
