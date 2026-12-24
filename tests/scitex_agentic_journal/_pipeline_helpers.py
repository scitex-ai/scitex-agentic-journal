"""Records of one submission, written by the package's own writers.

``submit`` needs the network, so ``gate1.json`` is written here in its layout;
review, decision and persistent id come from the same functions the commands use.
"""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

from scitex_agentic_journal._decide import (
    DecisionEngine,
    load_review_record,
    persist_decision,
)
from scitex_agentic_journal._publish import persist_persistent_id
from scitex_agentic_journal._publish._types import PersistentId
from scitex_agentic_journal._review import (
    ARA_RUBRIC_VERSION,
    ClaimVerifyReport,
    Criticism,
    MethodologyReport,
    NoveltyReport,
    ReproducibilityReport,
    ReviewRecord,
    Severity,
    persist_review,
)

SUBMISSION_ID = "sub_2026_06_13_abc123"
PERSISTENT_ID = "scitex-aj-20260613-test-abcdef"
FIXED_TIME = datetime(2026, 6, 13, 12, 0, 0, tzinfo=timezone.utc)

_SEVERITY = {
    "accept": Severity.NONE,
    "revise": Severity.MAJOR,
    "reject": Severity.FATAL,
}


def live_review(verdict: str = "accept", **changes) -> ReviewRecord:
    """A review by a real reviewer that the rules turn into ``verdict``."""
    record = ReviewRecord(
        submission_id=SUBMISSION_ID,
        adapter="fixture-live-reviewer",
        adapter_mode="live",
        adapter_version="0.1.0",
        prompts_version="v1",
        rubric_version=ARA_RUBRIC_VERSION,
        reproducibility=ReproducibilityReport(passed=True, sandbox_image="local"),
        claim_verify=ClaimVerifyReport(green_claim_ids=("c1",)),
        novelty=NoveltyReport(overlap_score=0.0),
        methodology=MethodologyReport(
            criticisms=(
                Criticism(severity=_SEVERITY[verdict], section="s", note="n"),
            )
        ),
        started_at=FIXED_TIME,
        finished_at=FIXED_TIME,
    )
    return replace(record, **changes)


def write_gate1(home: Path, **extra) -> Path:
    """Write the paper folder and ``gate1.json``; return the submission folder."""
    submission_dir = home / "submissions" / SUBMISSION_ID
    submission_dir.mkdir(parents=True, exist_ok=True)
    bundle_dir = home / "bundle"
    bundle_dir.mkdir(parents=True, exist_ok=True)
    (bundle_dir / "paper.tex").write_text("The paper.\n", encoding="utf-8")
    payload = {
        "submission_id": SUBMISSION_ID,
        "gate": "gate1",
        "verdict": "pass",
        "submission": {
            "bundle_dir": str(bundle_dir),
            "orcid_id": "0000-0002-1825-0097",
            "code_repo_url": "https://example.com/r.git",
            "clew_project_dir": str(bundle_dir),
        },
        "clew_verification": {
            "project_dir": str(bundle_dir),
            "green_claims": ["c1"],
            "red_claims": [],
            "total_claims": 1,
        },
        "orcid_record": {
            "orcid_id": "0000-0002-1825-0097",
            "given_name": "Test",
            "family_name": "Author",
            "credit_name": None,
        },
        "code_repo": {"head_commit": "abc123", "head_subject": "init"},
        **extra,
    }
    (submission_dir / "gate1.json").write_text(
        json.dumps(payload, indent=2), encoding="utf-8"
    )
    return submission_dir


def decide(home: Path):
    """What the ``decide`` command does."""
    record = load_review_record(SUBMISSION_ID, home=home)
    decision = DecisionEngine().decide(record, now=FIXED_TIME)
    return persist_decision(decision, home=home, now=FIXED_TIME)


def decided(home: Path, *, verdict: str = "accept", title: str = "") -> Path:
    """Submission, review and decision: what minting starts from."""
    submission_dir = write_gate1(home)
    (home / "bundle" / "bundle.yaml").write_text(
        json.dumps({"title": title}), encoding="utf-8"
    )
    persist_review(live_review(verdict), home=home, now=FIXED_TIME)
    decide(home)
    return submission_dir


def ready_to_publish(
    home: Path,
    *,
    verdict: str = "accept",
    persistent_id: str = PERSISTENT_ID,
) -> Path:
    """Submission, review, decision and persistent id, in this order."""
    submission_dir = decided(home, verdict=verdict)
    persist_persistent_id(
        SUBMISSION_ID,
        PersistentId(persistent_id=persistent_id, backend="internal"),
        home=home,
        now=FIXED_TIME,
    )
    return submission_dir


def edit_record(path: Path, change) -> None:
    """Apply ``change`` to the JSON object in ``path``."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    change(payload)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
