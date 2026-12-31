"""Persist a :class:`DecisionRecord` next to the M2 ``review.json``.

The decision engine is gate-3 in the MVP loop; its on-disk artefact
sits next to the M1 ``gate1.json`` and the M2 ``review.json`` so a
single submission directory carries the full audit trail from
submission → review → decision. The next gate (#8 / persistent-ID
minting) can load all three from one place.

* drops ``decision.json`` into ``submissions/<id>/``.
* names what the decision was made on (``made_on``, see ``_binding``), so
  ``publish`` can refuse when any of it changed.
* derives ``content_hash`` from the canonicalised record JSON so any
  downstream mutation is detectable.
* records ``written_at_utc`` for chronology.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, is_dataclass
from datetime import datetime, timezone
from pathlib import Path

from scitex_agentic_journal._decide._binding import (
    BindingError,
    check_submitted,
    made_on,
)
from scitex_agentic_journal._decide._engine import _review_content_hash
from scitex_agentic_journal._decide._load_review import (
    DecisionLoadError,
    load_review_record,
)
from scitex_agentic_journal._decide._types import DecisionRecord
from scitex_agentic_journal._records import (
    RecordError,
    RecordNotFoundError,
    journal_home,
    read_submission_record,
    record_lock,
    tidy_record,
    write_text_atomic,
)

DECISION_RECORD_FILENAME = "decision.json"
"""On-disk filename for the persisted decision record."""


@dataclass(frozen=True)
class PersistedDecision:
    """Receipt returned by :func:`persist_decision`.

    Attributes
    ----------
    submission_id :
        The submission whose decision just persisted.
    record_path :
        Absolute path to the written ``decision.json``.
    content_hash :
        ``sha256:<hex>`` of the canonicalised record JSON. Stable
        across reruns of the engine on the same review record.
    """

    submission_id: str
    record_path: Path
    content_hash: str


def _record_to_jsonable(record: DecisionRecord) -> dict:
    """Recursively convert the frozen dataclass tree to JSON primitives."""

    def _conv(value: object) -> object:
        if is_dataclass(value):
            return {k: _conv(v) for k, v in asdict(value).items()}
        if isinstance(value, tuple):
            return [_conv(item) for item in value]
        if isinstance(value, datetime):
            return value.isoformat()
        return value

    return {
        "submission_id": record.submission_id,
        "verdict": record.verdict,
        "rules_version": record.rules_version,
        "rule_hits": [_conv(h) for h in record.rule_hits],
        "decided_at": record.decided_at.isoformat(),
        "review_content_hash": record.review_content_hash,
    }


def decision_content_hash(block: dict) -> str:
    """``sha256:<hex>`` of a decision's ``record`` block (sorted keys, no spaces)."""
    canonical = json.dumps(block, sort_keys=True, separators=(",", ":"), default=str)
    return "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def persist_decision(
    record: DecisionRecord,
    *,
    home: Path | None = None,
    now: datetime | None = None,
) -> PersistedDecision:
    """Write ``decision.json`` next to ``review.json`` for this submission.

    Parameters
    ----------
    record :
        The decision record produced by :class:`DecisionEngine.decide`.
    home :
        Override the submission-home root. ``None`` honours
        ``$SCITEX_AGENTIC_JOURNAL_HOME`` then falls back to
        ``~/.scitex/agentic-journal/``. Tests inject ``tmp_path``.
    now :
        Override the timestamp written to ``written_at_utc``. Tests
        inject a deterministic value; production passes ``None``.

    Returns
    -------
    PersistedDecision
        Receipt with the submission id, on-disk record path, and
        the canonical content hash.

    Raises
    ------
    DecisionLoadError
        The submission, its gate record or its review is missing, the files
        are not those that were submitted, or the review on disk is not the
        one the decision was made on. Nothing is written then.
    """
    root = journal_home(home).absolute()
    submission_dir = root / "submissions" / record.submission_id
    record_path = submission_dir / DECISION_RECORD_FILENAME

    with record_lock(submission_dir):
        try:
            bound = made_on(submission_dir)
            check_submitted(submission_dir, bound)
        except BindingError as e:
            raise DecisionLoadError(
                f"no decision on {record.submission_id}: {e}"
            ) from e
        review = load_review_record(record.submission_id, home=root)
        if _review_content_hash(review) != record.review_content_hash:
            raise DecisionLoadError(
                f"no decision on {record.submission_id}: the review changed while it "
                f"was being decided; run `scitex-agentic-journal decide "
                f"{record.submission_id}` again."
            )
        block = {**_record_to_jsonable(record), "made_on": bound}
        content_hash = decision_content_hash(block)
        if review.previous_decision_sha256 != record.previous_decision_sha256:
            # A retry after publication may see its own result. Never rewrite it.
            try:
                saved = read_submission_record(record_path, record.submission_id)
            except RecordNotFoundError:
                saved = {}
            except RecordError as exc:
                raise DecisionLoadError(str(exc)) from exc
            if (
                saved.get("record") == block
                and saved.get("content_hash") == content_hash
            ):
                tidy_record(record_path)
                return PersistedDecision(
                    record.submission_id, record_path, content_hash
                )
            raise DecisionLoadError(
                f"The decision changed for {record.submission_id}. "
                "Reload the review and decide again."
            )
        written_at = (now or datetime.now(timezone.utc)).isoformat()

        payload = {
            "submission_id": record.submission_id,
            "content_hash": content_hash,
            "written_at_utc": written_at,
            "record": block,
        }
        write_text_atomic(record_path, json.dumps(payload, indent=2, sort_keys=True))
    return PersistedDecision(
        submission_id=record.submission_id,
        record_path=record_path,
        content_hash=content_hash,
    )
