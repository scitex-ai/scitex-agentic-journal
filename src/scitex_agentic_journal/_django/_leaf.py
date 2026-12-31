"""Per-user persisted journal record reads — Django-free.

Archive / browse / share / HTML payloads read the real on-disk
submission home (``$SCITEX_AGENTIC_JOURNAL_HOME/submissions/*/``)
without importing Django, so unit tests exercise them with ``tmp_path``.

An empty archive retains ``placeholder: True`` for compatibility; review
and decision reads never fabricate records. Rendering stays behind ports — this module never imports
``scitex_live_paper``; the HTML payload carries the badge + IDs the
live-paper renderer consumes via its ports contract.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from scitex_agentic_journal._records import (
    RecordError,
    is_submission_id,
    journal_home,
    persistent_id_for,
)
from scitex_agentic_journal._submit._ids import validate_submission_id


def _submission_home(home: Path | None = None) -> Path:
    return journal_home(home)


def _safe_read_json(path: Path) -> dict | None:
    if path.is_symlink():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return None
    return payload if isinstance(payload, dict) else None


def _record_block(payload: dict) -> dict:
    record = payload.get("record")
    if isinstance(record, dict):
        return record
    return payload


def submission_dir(submission_id: str, home: Path | None = None):
    """Resolve only a single safe identifier; never follow archive aliases."""
    try:
        validate_submission_id(submission_id)
    except ValueError:
        return None
    root = _submission_home(home).resolve()
    collection = root / "submissions"
    candidate = collection / submission_id
    if collection.is_symlink() or candidate.is_symlink():
        return None
    if candidate.resolve().parent != collection.resolve():
        return None
    if not candidate.is_dir():
        return None
    # A contract submission creates its directory before committing intake.
    if is_submission_id(submission_id):
        intake = _safe_read_json(candidate / "intake.json")
        if intake is None or intake.get("submission_id") != submission_id:
            return None
    return candidate


def read_record(submission_id, kind, home=None):
    """Read an existing persisted record; unsupported names never become paths."""
    if kind not in {"gate1", "review", "decision", "persistent_id"}:
        raise ValueError("Unknown journal record kind")
    directory = submission_dir(submission_id, home)
    return (
        _safe_read_json(directory / f"{kind}.json") if directory is not None else None
    )


def _candidate_names(home: Path) -> list[str]:
    """List names only. Each reader resolves them through submission_dir."""
    root = home / "submissions"
    if root.is_symlink() or not root.is_dir():
        return []
    return sorted(child.name for child in root.iterdir())


def submission_ids(home: Path | None = None) -> list[str]:
    """Sorted submission ids present on disk (empty when home missing)."""
    root = _submission_home(home)
    return [
        sid for sid in _candidate_names(root) if submission_dir(sid, root) is not None
    ]


def has_submissions(home: Path | None = None) -> bool:
    """Stop at the first visible submission without loading review records."""
    root = _submission_home(home)
    return any(submission_dir(sid, root) is not None for sid in _candidate_names(root))


def list_archive(home: Path | None = None) -> dict[str, Any]:
    """Archive payload from persisted records.

    Returns ``placeholder: True`` when no submissions exist so the UI
    renders the wired-but-empty state instead of a misleading table.
    """
    root = _submission_home(home)
    items: list[dict[str, Any]] = []
    for sid in _candidate_names(root):
        summary = get_submission_summary(sid, home=root)
        if summary is not None:
            items.append(summary)
    if not items:
        return {
            "submissions": [],
            "placeholder": True,
            "next_milestone": "M1 submission gate",
        }
    return {"submissions": items, "placeholder": False}


def get_submission_summary(
    submission_id: str, home: Path | None = None
) -> dict[str, Any] | None:
    """Browse payload for one submission; ``None`` when unknown."""
    details = submission_details(submission_id, home)
    return details["selected_submission"] if details else None


def _read_persistent_id(directory: Path) -> str | None:
    """Prefer the wrapped identifier, then the legacy value as in publication."""
    path = directory / "persistent_id.json"
    if not path.is_file():
        return None
    payload = _safe_read_json(path)
    if payload is None:
        return None
    try:
        return persistent_id_for(payload, directory.name)
    except RecordError:
        return None


def _verdict(decision: dict | None) -> str | None:
    value = _record_block(decision or {}).get("verdict")
    return value if isinstance(value, str) else None


def submission_details(
    submission_id: str, home: Path | None = None
) -> dict[str, Any] | None:
    """Use the same decision for the summary verdict and its reasons."""
    root = _submission_home(home)
    subdir = submission_dir(submission_id, root)
    if subdir is None:
        return None
    gate1 = _safe_read_json(subdir / "gate1.json")
    review = _safe_read_json(subdir / "review.json")
    decision = _safe_read_json(subdir / "decision.json")
    summary = {
        "submission_id": submission_id,
        "example": bool(
            (gate1 or {}).get("example") or _record_block(decision or {}).get("example")
        ),
        "has_gate1": gate1 is not None,
        "has_review": review is not None,
        "has_decision": decision is not None,
        "verdict": _verdict(decision),
        "persistent_id": _read_persistent_id(subdir),
    }
    return {
        "selected_submission": summary,
        "review": _record_block(review) if review else None,
        "decision": _record_block(decision) if decision else None,
    }


def validator_report(submission_id, home=None, *, require_submission=False):
    """Keep the empty legacy report unless the caller needs a missing result."""
    directory = submission_dir(submission_id, home)
    if directory is None and require_submission:
        return None
    gate = _safe_read_json(directory / "gate1.json") if directory else None
    review = _safe_read_json(directory / "review.json") if directory else None
    return {
        "submission_id": submission_id,
        "mock": False,
        "checks": [],
        "gate1_record": gate,
        "review_record": review,
        "recorded": review is not None,
        "repro": {"status": "recorded" if review is not None else "not-run"},
    }


def validator_mock_report(submission_id, home=None):
    """Compatibility name; synthetic checks have been retired."""
    return validator_report(submission_id, home)


def share_record(submission_id: str, home: Path | None = None) -> dict[str, Any] | None:
    """Share payload: persistent id + badge inputs, ``None`` when unknown."""
    directory = submission_dir(submission_id, home)
    if directory is None:
        return None
    pid = _read_persistent_id(directory)
    return {
        "submission_id": submission_id,
        "persistent_id": pid,
        "verdict": _verdict(_safe_read_json(directory / "decision.json")),
        "share": {"persistent_id": pid} if pid else {"submission_id": submission_id},
    }


def decision_dashboard(home: Path | None = None) -> dict[str, Any]:
    """Count visible submissions by verdict status, including stale verdicts."""
    from scitex_agentic_journal._re_review_badge._types import verdict_to_status

    root = _submission_home(home)
    rows: list[dict[str, Any]] = []
    counts: dict[str, int] = {
        "verified": 0,
        "concerns": 0,
        "contradicted": 0,
        "stale": 0,
    }
    for sid in _candidate_names(root):
        directory = submission_dir(sid, root)
        if directory is None:
            continue
        decision = _safe_read_json(directory / "decision.json")
        verdict = _verdict(decision)
        status = verdict_to_status(verdict)
        counts[status] = counts.get(status, 0) + 1
        rows.append(
            {
                "submission_id": sid,
                "verdict": verdict,
                "status": status,
                "has_review": _safe_read_json(directory / "review.json") is not None,
                "has_decision": decision is not None,
                "persistent_id": _read_persistent_id(directory),
            }
        )
    if not rows:
        return {"rows": [], "counts": counts, "placeholder": True, "total": 0}
    return {"rows": rows, "counts": counts, "placeholder": False, "total": len(rows)}


def html_payload(persistent_id: str, home: Path | None = None) -> dict[str, Any]:
    """HTML-view payload consumed via the live-paper ports contract.

    This repo never renders: it returns the ids + badge the renderer
    needs (``renderer: "live-paper-ports"``). ``found: False`` when no
    local submission mints that id — the SPA then hides the badge per
    the ReReviewBadge contract.
    """
    from scitex_agentic_journal._re_review_badge._resolver import (
        _badge_from_submission,
        _find_submission_for_paper,
    )

    matched = _find_submission_for_paper(persistent_id, _submission_home(home))
    badge: dict[str, Any] | None = None
    if matched is None:
        return {
            "persistent_id": persistent_id,
            "found": False,
            "renderer": "live-paper-ports",
            "badge": None,
        }
    resolved = _badge_from_submission(matched)
    if resolved is not None:
        badge = {
            "status": resolved.status,
            "last_reviewed_at": resolved.last_reviewed_at,
            "reviewer": resolved.reviewer,
            "log_url": resolved.log_url,
            "notes": resolved.notes,
        }
    return {
        "persistent_id": persistent_id,
        "found": True,
        "submission_id": matched.name,
        "renderer": "live-paper-ports",
        "badge": badge,
    }
