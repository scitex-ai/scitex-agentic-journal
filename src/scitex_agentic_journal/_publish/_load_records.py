"""Load the on-disk records the publish hand-off needs.

The legacy handoff reads four files under
``$SCITEX_AGENTIC_JOURNAL_HOME/submissions/<id>/``.

* ``gate1.json`` names the manuscript folder.
* ``review.json`` supplies the review hash. A test placeholder cannot
  support a decision.
* ``decision.json`` supplies the decision hash. The acceptance must still
  match the manuscript, review and gate record.
* ``persistent_id.json`` supplies the previously issued identifier.

Missing or unreadable records raise :class:`PublishLoadError`. A missing
file and a file that cannot be read require different recovery steps.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from scitex_agentic_journal._publish._accepted import (
    NotAcceptedError,
    accepted_decision,
)
from scitex_agentic_journal._records import (
    RecordError,
    RecordNotFoundError,
    journal_home,
    persistent_id_for,
    read_record,
)


class PublishLoadError(Exception):
    """A record required by ``publish`` is missing, unreadable, or has
    the wrong shape.

    Read errors name the affected file and the reason the read failed.
    """


@dataclass(frozen=True, slots=True)
class PublishRecords:
    """The four loaded record handles M5 needs to build a bundle.

    Attributes
    ----------
    submission_id :
        The submission id (echoed for convenience — same string the
        caller passed in).
    manuscript_dir :
        Absolute path to the manuscript bundle directory, read from
        ``gate1.json``. The :class:`LivePaperBundle` carries this so
        the downstream renderer can read the LaTeX + assets directly.
    review_record_id :
        ``sha256:<hex>`` — the content hash of the review record. The
        renderer can dereference this to fetch the full review
        on its own schedule.
    decision_record_id :
        ``sha256:<hex>`` — the content hash of the decision record.
    persistent_id :
        The minted id string written by M4 (e.g.
        ``scitex-aj-20260613-foo-abcdef``).
    """

    submission_id: str
    manuscript_dir: Path
    review_record_id: str
    decision_record_id: str
    persistent_id: str


def _read_json(path: Path, *, missing_msg: str) -> dict:
    """Keep the recovery hint only for a missing record."""
    try:
        return read_record(path)
    except RecordNotFoundError as e:
        raise PublishLoadError(missing_msg) from e
    except RecordError as e:
        raise PublishLoadError(str(e)) from e


def _submission_dir(submission_id: str, home: Path | None) -> Path:
    root = journal_home(home)
    submission_dir = root / "submissions" / submission_id
    if not submission_dir.is_dir():
        raise PublishLoadError(
            f"no persisted submission at {submission_dir}. "
            "Check the submission ID and SCITEX_AGENTIC_JOURNAL_HOME."
        )
    return submission_dir


def load_submission_records(
    submission_id: str,
    *,
    home: Path | None = None,
) -> PublishRecords:
    """Load all four records needed to publish ``submission_id``.

    Parameters
    ----------
    submission_id :
        The ``sub_YYYY_MM_DD_<hex>`` token printed by
        ``scitex-agentic-journal submit``.
    home :
        Override the submission-home root. ``None`` falls back to
        ``$SCITEX_AGENTIC_JOURNAL_HOME`` / ``~/.scitex/agentic-journal``.

    Raises
    ------
    PublishLoadError
        Whenever a required record is absent, malformed, the decision
        verdict is not ``"accept"``, or the decision was made on other
        files or records than there are now.
    """
    submission_dir = _submission_dir(submission_id, home)

    # ----- gate1.json (manuscript / bundle dir) -----------------------------
    gate1_path = submission_dir / "gate1.json"
    gate1 = _read_json(
        gate1_path,
        missing_msg=(
            f"submission {submission_id} is missing its gate1.json "
            f"({gate1_path}). Check the original submission record."
        ),
    )
    submission_block = gate1.get("submission")
    if not isinstance(submission_block, dict):
        raise PublishLoadError(
            f"gate1.json at {gate1_path} is missing its 'submission' "
            "block. Check the original submission record."
        )
    bundle_dir_raw = submission_block.get("bundle_dir")
    if not isinstance(bundle_dir_raw, str):
        raise PublishLoadError(
            f"gate1.json at {gate1_path} submission block has no "
            "'bundle_dir' string."
        )
    manuscript_dir = Path(bundle_dir_raw)

    # ----- review.json (review_record_id = content_hash) --------------------
    review_path = submission_dir / "review.json"
    review_hint = (
        "Restore the original live review or obtain a live review for this version. "
        "The default review command writes a test placeholder."
    )
    review = _read_json(
        review_path,
        missing_msg=(
            f"submission {submission_id} is missing its review.json "
            f"({review_path}). {review_hint}"
        ),
    )
    review_record_id = review.get("content_hash")
    if not isinstance(review_record_id, str) or not review_record_id:
        raise PublishLoadError(
            f"review.json at {review_path} is missing its top-level "
            f"'content_hash'. {review_hint}"
        )

    # ----- decision.json (it must accept what is there now) -----------------
    try:
        decision = accepted_decision(submission_id, submission_dir)
    except NotAcceptedError as e:
        raise PublishLoadError(f"cannot be published: {e}") from e

    # ----- persistent_id.json (stored identifier) ---------------------------
    persistent_id_path = submission_dir / "persistent_id.json"
    minted = _read_json(
        persistent_id_path,
        missing_msg=(
            f"submission {submission_id} is missing its "
            f"persistent_id.json ({persistent_id_path}). Check whether an "
            "identifier was already issued. If so, restore the original file "
            "or call persist_persistent_id with the original PersistentId object."
        ),
    )
    try:
        persistent_id = persistent_id_for(minted, submission_id)
    except RecordError as e:
        raise PublishLoadError(f"invalid {persistent_id_path}: {e}") from e
    if persistent_id is None:
        raise PublishLoadError(
            f"persistent_id.json at {persistent_id_path} is missing "
            "its 'persistent_id' string."
        )

    return PublishRecords(
        submission_id=submission_id,
        manuscript_dir=manuscript_dir,
        review_record_id=review_record_id,
        decision_record_id=decision.record_id,
        persistent_id=persistent_id,
    )


__all__ = [
    "PublishLoadError",
    "PublishRecords",
    "load_submission_records",
]
