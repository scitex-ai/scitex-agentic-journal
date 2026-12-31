"""Load a persisted M2 review.json into a typed :class:`ReviewRecord`.

The M3 decision engine consumes the M2 hand-off shape (``review.json``
written by :mod:`scitex_agentic_journal._review._persist`). This
module is the single boundary that turns that on-disk JSON back into
the typed :class:`ReviewRecord` the engine expects.

Kept separate from ``_review._persist`` so the dependency direction
stays: ``_review`` knows nothing about decide. The wiring lives in
the consumer module, not the producer.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from pathlib import Path

from scitex_agentic_journal._records import (
    RecordError,
    RecordNotFoundError,
    file_sha256,
    journal_home,
    read_submission_record,
)
from scitex_agentic_journal._review._rubric import (
    ARA_RUBRIC_VERSION,
    Severity,
)
from scitex_agentic_journal._review._types import (
    ClaimVerifyReport,
    Criticism,
    MethodologyReport,
    NoveltyReport,
    ReproducibilityReport,
    ReviewRecord,
)

REVIEW_RECORD_FILENAME = "review.json"
"""On-disk filename for the persisted review record (mirrors M2)."""


class DecisionLoadError(Exception):
    """Persisted review record is missing, unparseable, or shape-broken."""


def load_review_record(
    submission_id: str,
    *,
    home: Path | None = None,
) -> ReviewRecord:
    """Read ``submissions/<id>/review.json`` into a :class:`ReviewRecord`.

    Parameters
    ----------
    submission_id :
        The ``sub_YYYY_MM_DD_<hex>`` token printed by ``submit``.
    home :
        Override the submission-home root.

    Raises
    ------
    DecisionLoadError
        - submission directory does not exist.
        - ``review.json`` is missing.
        - JSON is malformed or lacks the expected ``record`` block.
    """
    root = journal_home(home)
    submission_dir = root / "submissions" / submission_id
    # Capture the revision before reading the review, not when saving the result.
    # A concurrent change anywhere in between makes this snapshot stale.
    try:
        path = submission_dir / "decision.json"
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise DecisionLoadError(
                "Check the decision.json path and write access before retrying."
            )
        prior = file_sha256(path)
    except FileNotFoundError:
        prior = None
    except OSError as exc:
        raise DecisionLoadError(
            f"Cannot read decision.json. Check read and write access before retrying. {exc}"
        ) from exc
    review_path = submission_dir / REVIEW_RECORD_FILENAME
    try:
        payload = read_submission_record(review_path, submission_id)
    except RecordNotFoundError as e:
        if not submission_dir.is_dir():
            raise DecisionLoadError(
                f"no persisted submission at {submission_dir}. "
                "Check the submission ID and SCITEX_AGENTIC_JOURNAL_HOME."
            ) from e
        raise DecisionLoadError(
            f"submission {submission_id} is missing its review.json. "
            "A live review is required. The default review command only "
            "creates a placeholder."
        ) from e
    except RecordError as e:
        raise DecisionLoadError(str(e)) from e
    record_block = payload.get("record")
    if not isinstance(record_block, dict):
        raise DecisionLoadError(f"{review_path} needs a record object.")
    if record_block.get("submission_id") != submission_id:
        raise DecisionLoadError(f"{review_path} has a different record.submission_id.")
    try:
        return replace(
            _record_from_jsonable(record_block), previous_decision_sha256=prior
        )
    except (KeyError, TypeError, ValueError, OverflowError) as e:
        raise DecisionLoadError(f"Invalid review.json at {review_path}: {e}") from e


def _validate_rule_inputs(block: dict) -> None:
    """Check the values used to decide before any type conversion."""
    for key in ("reproducibility", "claim_verify", "novelty", "methodology"):
        if not isinstance(block.get(key), dict):
            raise ValueError(f"{key} must be an object")
    if not isinstance(block["reproducibility"].get("passed"), bool):
        raise ValueError("reproducibility.passed must be true or false")
    for key in ("green_claim_ids", "yellow_claim_ids", "red_claim_ids"):
        default = [] if key == "yellow_claim_ids" else None
        ids = block["claim_verify"].get(key, default)
        if not isinstance(ids, list) or not all(
            isinstance(item, str) and item.strip() for item in ids
        ):
            raise ValueError(f"claim_verify.{key} must be a list of nonempty IDs")
    score = block["novelty"].get("overlap_score")
    if (
        isinstance(score, bool)
        or not isinstance(score, (int, float))
        or not 0 <= score <= 1
    ):
        raise ValueError("novelty.overlap_score must be a number between 0 and 1")
    criticisms = block["methodology"].get("criticisms")
    if not isinstance(criticisms, list) or not all(
        isinstance(item, dict) for item in criticisms
    ):
        raise ValueError("methodology.criticisms must be a list of objects")


def _record_from_jsonable(block: dict) -> ReviewRecord:
    """Rebuild a typed :class:`ReviewRecord` from its JSON form."""
    _validate_rule_inputs(block)
    reproducibility_block = block["reproducibility"]
    claim_verify_block = block["claim_verify"]
    novelty_block = block["novelty"]
    methodology_block = block["methodology"]
    return ReviewRecord(
        submission_id=str(block["submission_id"]),
        adapter=str(block["adapter"]),
        adapter_version=str(block["adapter_version"]),
        # Records written before 0.2.0 carry no mode: they stay "unknown",
        # and the decision engine refuses them.
        adapter_mode=str(block.get("adapter_mode", "unknown")),
        prompts_version=str(block["prompts_version"]),
        rubric_version=str(block.get("rubric_version", ARA_RUBRIC_VERSION)),
        reproducibility=ReproducibilityReport(
            passed=reproducibility_block["passed"],
            sandbox_image=str(reproducibility_block["sandbox_image"]),
            notes=str(reproducibility_block.get("notes", "")),
        ),
        claim_verify=ClaimVerifyReport(
            green_claim_ids=tuple(claim_verify_block.get("green_claim_ids", ())),
            yellow_claim_ids=tuple(claim_verify_block.get("yellow_claim_ids", ())),
            red_claim_ids=tuple(claim_verify_block.get("red_claim_ids", ())),
        ),
        novelty=NoveltyReport(
            overlap_score=float(novelty_block["overlap_score"]),
            nearest_neighbour_dois=tuple(
                novelty_block.get("nearest_neighbour_dois", ())
            ),
        ),
        methodology=MethodologyReport(
            criticisms=tuple(
                Criticism(
                    severity=Severity(c["severity"]),
                    section=str(c["section"]),
                    note=str(c["note"]),
                )
                for c in methodology_block.get("criticisms", ())
            ),
        ),
        started_at=datetime.fromisoformat(block["started_at"]),
        finished_at=datetime.fromisoformat(block["finished_at"]),
    )
