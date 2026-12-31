"""The one rule for what may get a persistent id and be published.

A submission counts as accepted when its decision record says ``accept``, was
made on the files, review and gate record there are now, and was not edited
after it was written. Minting and publishing both ask here.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from scitex_agentic_journal._decide._binding import BindingError, check_made_on
from scitex_agentic_journal._decide._persist import (
    DECISION_RECORD_FILENAME,
    decision_content_hash,
)
from scitex_agentic_journal._records import (
    RecordError,
    RecordNotFoundError,
    read_record,
)


class NotAcceptedError(Exception):
    """There is no acceptance that holds; the message says what to run."""


@dataclass(frozen=True, slots=True)
class AcceptedDecision:
    """A decision that accepts the submission as it is now.

    ``record_id`` is the ``sha256:<hex>`` of ``record``, the decision itself.
    """

    record_id: str
    record: dict


def accepted_decision(submission_id: str, submission_dir: Path) -> AcceptedDecision:
    """The decision that accepts ``submission_id``; else :class:`NotAcceptedError`."""
    path = submission_dir / DECISION_RECORD_FILENAME
    command = f"`scitex-agentic-journal decide {submission_id}`"
    try:
        payload = read_record(path)
    except RecordNotFoundError as e:
        raise NotAcceptedError(
            f"submission {submission_id} is missing its {DECISION_RECORD_FILENAME} "
            f"({path}); run {command} first."
        ) from e
    except RecordError as e:
        raise NotAcceptedError(f"{e}; run {command} again.") from e
    record_id = payload.get("content_hash")
    if not isinstance(record_id, str) or not record_id:
        raise NotAcceptedError(
            f"{path} is missing its top-level 'content_hash'; run {command} again."
        )
    # Old records have the verdict at the top level. They do not say what they
    # were made on, so an "accept" among them is refused below.
    record = payload.get("record")
    verdict = (record if isinstance(record, dict) else payload).get("verdict")
    if verdict != "accept":
        raise NotAcceptedError(
            f"the decision on {submission_id} is {verdict!r}, not 'accept'. Run "
            "`scitex-agentic-journal submit` with the revised paper, then `review` "
            "and `decide`."
        )
    try:
        check_made_on(submission_id, submission_dir, record)
    except BindingError as e:
        raise NotAcceptedError(str(e)) from e
    if decision_content_hash(record) != record_id:
        raise NotAcceptedError(
            f"the decision record changed after it was written; run {command} again."
        )
    if any(block.get("submission_id") != submission_id for block in (payload, record)):
        raise NotAcceptedError(
            f"invalid {path}: expected submission_id {submission_id} in both "
            "the decision file and its record. Check the original decision."
        )
    return AcceptedDecision(record_id=record_id, record=record)


__all__ = ["AcceptedDecision", "NotAcceptedError", "accepted_decision"]
