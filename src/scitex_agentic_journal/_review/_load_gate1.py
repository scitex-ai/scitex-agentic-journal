"""Load a persisted Gate-1 record into :class:`SubmissionInputs`.

The M2 reviewer agent consumes the M1 hand-off shape (``gate1.json``
written by :mod:`scitex_agentic_journal._submit._persist`). This
module is the single boundary that turns that on-disk JSON into the
typed inputs `ReviewRunner` expects.

Kept separate from `_submit._persist` so the dependency direction
stays: ``_submit`` knows nothing about review. The wiring lives in
the consumer module, not the producer.
"""

from __future__ import annotations

from pathlib import Path

from scitex_agentic_journal._records import (
    RecordError,
    RecordNotFoundError,
    journal_home,
    read_submission_record,
)
from scitex_agentic_journal._review._types import SubmissionInputs


class ReviewLoadError(Exception):
    """Persisted Gate-1 record is missing, unparseable, or shape-broken."""


def load_submission_inputs(
    submission_id: str,
    *,
    home: Path | None = None,
) -> SubmissionInputs:
    """Read ``submissions/<id>/gate1.json`` and build :class:`SubmissionInputs`.

    Parameters
    ----------
    submission_id :
        The ``sub_YYYY_MM_DD_<hex>`` token printed by
        ``scitex-agentic-journal submit``.
    home :
        Override the submission-home root.

    Raises
    ------
    ReviewLoadError
        - submission directory does not exist.
        - ``gate1.json`` is missing.
        - JSON is malformed or lacks the expected keys.
    """
    root = journal_home(home)
    submission_dir = root / "submissions" / submission_id
    gate1_path = submission_dir / "gate1.json"
    try:
        payload = read_submission_record(gate1_path, submission_id)
    except RecordNotFoundError as e:
        if not submission_dir.is_dir():
            raise ReviewLoadError(
                f"no persisted submission at {submission_dir}. "
                "Check the submission ID and SCITEX_AGENTIC_JOURNAL_HOME."
            ) from e
        raise ReviewLoadError(
            f"submission {submission_id} is missing its gate1.json "
            f"({gate1_path}). Check the original submission record."
        ) from e
    except RecordError as e:
        raise ReviewLoadError(str(e)) from e
    submission_block = payload.get("submission")
    clew = payload.get("clew_verification")
    if not isinstance(submission_block, dict) or not isinstance(clew, dict):
        raise ReviewLoadError(
            f"gate1.json at {gate1_path} is missing 'submission' or "
            "'clew_verification'. Check the original submission record."
        )
    if payload.get("gate") != "gate1" or payload.get("verdict") != "pass":
        raise ReviewLoadError(f"{gate1_path} is not a passing Gate-1 record.")
    for key in ("bundle_dir", "orcid_id", "code_repo_url", "clew_project_dir"):
        if key == "clew_project_dir" and key not in submission_block:
            continue
        value = submission_block.get(key)
        if not isinstance(value, str) or not value.strip():
            raise ReviewLoadError(f"{gate1_path} needs a non-empty submission.{key}.")
    bundle_dir = Path(submission_block["bundle_dir"])
    clew_project_dir = Path(submission_block.get("clew_project_dir", bundle_dir))
    return SubmissionInputs(
        submission_id=submission_id,
        manuscript_dir=bundle_dir,
        claims_path=clew_project_dir / "claims.json",
        dag_dir=clew_project_dir,
        code_repo_url=submission_block["code_repo_url"],
        corresponding_author_orcid=submission_block["orcid_id"],
    )
