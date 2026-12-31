"""What a decision was made on, by hash.

``decide`` writes three hashes into the decision record (``made_on``):

* ``submission``: every file of the paper folder, and of the Clew project when
  that lies outside it;
* ``review``: all of ``review.json``;
* ``gate1``: all of ``gate1.json``.

Minting a persistent id and ``publish`` compute them again and refuse when one
differs or is missing.
There is no way to skip this: the only way on is a new decision.
"""

from __future__ import annotations

from pathlib import Path

from scitex_agentic_journal._records import (
    RecordError,
    canonical_json,
    read_record,
    read_submission_record,
    sha256_hex,
    submission_sha256,
)

_CHANGED = {
    "gate1": "the gate record changed",
    "submission": "the files of the submission changed",
    "review": "the review changed",
}


class BindingError(Exception):
    """A decision does not hold for the records and files there are now."""


def _folder(block: object, key: str) -> Path | None:
    value = block.get(key) if isinstance(block, dict) else None
    return Path(value) if isinstance(value, str) and value else None


def made_on(submission_dir: Path) -> dict[str, str]:
    """The three hashes of the submission as it is on disk now."""
    try:
        gate1 = read_submission_record(
            submission_dir / "gate1.json", submission_dir.name
        )
        if gate1.get("gate") != "gate1" or gate1.get("verdict") != "pass":
            raise RecordError(
                f"{submission_dir / 'gate1.json'} is not a passing Gate-1 record."
            )
        review = read_record(submission_dir / "review.json")
        block = gate1.get("submission")
        bundle_dir = _folder(block, "bundle_dir")
        if bundle_dir is None:
            raise RecordError(
                f"{submission_dir / 'gate1.json'} does not name the paper folder"
            )
        files = submission_sha256(bundle_dir, _folder(block, "clew_project_dir"))
    except (RecordError, OSError) as e:
        raise BindingError(str(e)) from e
    return {
        "submission": "sha256:" + files,
        "review": "sha256:" + sha256_hex(canonical_json(review)),
        "gate1": "sha256:" + sha256_hex(canonical_json(gate1)),
    }


def check_submitted(submission_dir: Path, bound: dict[str, str]) -> None:
    """Raise unless the files are those ``submit`` recorded (when it did)."""
    try:
        gate1 = read_submission_record(
            submission_dir / "gate1.json", submission_dir.name
        )
    except RecordError as e:
        raise BindingError(str(e)) from e
    if bound["gate1"] != "sha256:" + sha256_hex(canonical_json(gate1)):
        raise BindingError(
            "the gate record changed while deciding; check it before retrying."
        )
    submitted = gate1.get("assets_sha256")
    if submitted is not None and bound["submission"] != f"sha256:{submitted}":
        raise BindingError(
            "the files of the submission changed since they were submitted; "
            "run `scitex-agentic-journal submit` again."
        )


def check_made_on(submission_id: str, submission_dir: Path, record: object) -> None:
    """Raise :class:`BindingError` unless ``record`` was made on what is there now."""
    again = f"run `scitex-agentic-journal decide {submission_id}` again."
    bound = record.get("made_on") if isinstance(record, dict) else None
    if not isinstance(bound, dict) or not all(bound.get(key) for key in _CHANGED):
        raise BindingError(
            f"the decision on {submission_id} does not say what it was made on; {again}"
        )
    try:
        now = made_on(submission_dir)
    except BindingError as e:
        raise BindingError(f"{e}; {again}") from e
    for key, changed in _CHANGED.items():
        if bound[key] != now[key]:
            advice = again
            if key == "submission":
                advice = (
                    "restore the original files or submit the revision "
                    "and obtain a new review before deciding again."
                )
            raise BindingError(
                f"{changed} after the decision on {submission_id}; {advice}"
            )


__all__ = [
    "BindingError",
    "check_made_on",
    "check_submitted",
    "made_on",
]
