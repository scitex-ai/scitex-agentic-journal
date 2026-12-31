"""Review ingestion from any source, validated against the submission's evidence."""

from __future__ import annotations

import copy
import json

import pytest
from click.testing import CliRunner

from scitex_agentic_journal._admission import run_admission
from scitex_agentic_journal._bundle import submit_bundle
from scitex_agentic_journal._cli import main
from scitex_agentic_journal._ingest import (
    ReviewRejectedError,
    _lineage,
    _record_review,
    file_review,
    list_reviews,
    load_findings,
)
from scitex_agentic_journal._preprint import create_preprint
from scitex_agentic_journal._records import RecordError, write_record
from tests.scitex_agentic_journal._contract_helpers import (
    REFERENCE_BUNDLE,
    TEST_ORCID,
    OrcidServer,
    copy_reference_bundle,
    make_research_repo,
    point_bundle_at,
)

HUMAN = {
    "kind": "human",
    "identity": {"orcid": "0000-0001-2345-6789", "name": "A. Reviewer"},
    "declared_independence": {"not_an_author": True, "saw_author_materials": False},
    "disclosure": "blind",
}
SERVICE = {
    "kind": "external-service",
    "identity": {
        "service": "example-review-service",
        "service_version": "2.1",
        "model": {"provider": "example", "name": "reviewer-large"},
    },
    "declared_independence": {"not_an_author": True, "saw_author_materials": False},
    "disclosure": "model-family",
}


def _report(sid, **extra):
    report = {
        "schema": "scitex-agentic-journal.review-report",
        "schema_version": "1.0",
        "submission_id": sid,
        "claim_findings": [
            {
                "claim_id": "n_rows",
                "verdict": "not-supported",
                "graph_nodes": ["o"],
                "severity": "major",
                "dimension": "scientific-validity",
                "comment": "The stated n differs from the results file.",
            },
            {
                "claim_id": "auc",
                "verdict": "supported",
                "severity": "none",
                "comment": "Matches the recorded run.",
            },
        ],
        "general_findings": [
            {
                "location": "Results, line 7",
                "severity": "minor",
                "dimension": "clarity",
                "comment": "The room temperature sentence is not tied to any data.",
            },
        ],
        "recommendation": "major-revision",
        "confidence": "medium",
        "summary": "One main number is inconsistent with its source.",
    }
    report.update(extra)
    return report


def _preprint_at(tmp):
    url, commit = make_research_repo(tmp / "repo")
    bundle = copy_reference_bundle(tmp / "bundle")
    point_bundle_at(bundle, url, commit)
    home = tmp / "home"
    sid = submit_bundle(bundle, home=home).submission_id
    with OrcidServer() as orcid:
        run_admission(sid, home=home, orcid_base_url=orcid, allow_local_repositories=True)
    create_preprint(sid, "v1.1.0", home=home)
    return sid, home


@pytest.fixture(scope="module")
def preprint(tmp_path_factory):
    return _preprint_at(tmp_path_factory.mktemp("ingest"))


@pytest.fixture(scope="module")
def filed(preprint):
    sid, home = preprint
    return file_review(sid, _report(sid), HUMAN, channel="operator-cli", home=home)


def _finding(record, claim_id):
    return next(f for f in record["claim_findings"] if f["claim_id"] == claim_id)


@pytest.mark.parametrize("parent", ["", "v1.0.0", "aj-0123456789abcdef\n", [], 0])
def test_invalid_stored_supersedes_is_a_record_error(tmp_path, parent):
    # Arrange
    intake = {"submission_id": "aj-aaaaaaaaaaaaaaaa", "supersedes": parent}
    # Act
    expected_error = pytest.raises(RecordError, match="supersedes")
    # Assert
    with expected_error:
        _lineage(intake, tmp_path)


def test_missing_previous_intake_keeps_the_parent_id(tmp_path):
    # Arrange
    parent = "aj-0123456789abcdef"
    intake = {"submission_id": "aj-aaaaaaaaaaaaaaaa", "supersedes": parent}
    # Act
    lineage = _lineage(intake, tmp_path)
    # Assert
    assert lineage == parent


def test_review_lineage_follows_previous_versions_to_root(tmp_path):
    # Arrange
    sid = "aj-aaaaaaaaaaaaaaaa"
    parent = "aj-bbbbbbbbbbbbbbbb"
    root = "aj-cccccccccccccccc"
    records = tmp_path / "submissions"
    write_record(records / root / "intake.json", {"submission_id": root})
    write_record(
        records / parent / "intake.json",
        {"submission_id": parent, "supersedes": root},
    )
    # Act
    lineage = _lineage({"submission_id": sid, "supersedes": parent}, tmp_path)
    # Assert
    assert lineage == root


@pytest.mark.parametrize("parent", ["aj-aaaaaaaaaaaaaaaa", "aj-bbbbbbbbbbbbbbbb"])
def test_review_lineage_cycle_prevents_first_filing(tmp_path, parent):
    # Arrange
    sid = "aj-aaaaaaaaaaaaaaaa"
    folder = tmp_path / "submissions" / sid
    intake = {"submission_id": sid, "supersedes": parent}
    write_record(
        folder.parent / parent / "intake.json",
        {"submission_id": parent, "supersedes": sid},
    )
    args = (folder, intake, _report(sid), SERVICE, "self-declared", [], {})
    # Act
    failure = None
    try:
        _record_review(*args, home=tmp_path, now=None)
    except RecordError as exc:
        failure = str(exc)
    # Assert
    assert (
        failure is not None
        and "cycle" in failure
        and sid in failure
        and not (folder / "reviews").exists()
        and not (folder / "reviewers.json").exists()
        and not (folder / "findings.json").exists()
    )


def test_review_lineage_cycle_blocks_retry_after_parent_restored(tmp_path):
    # Arrange
    sid = "aj-aaaaaaaaaaaaaaaa"
    parent = "aj-bbbbbbbbbbbbbbbb"
    folder = tmp_path / "submissions" / sid
    intake = {"submission_id": sid, "supersedes": parent}
    args = (folder, intake, _report(sid), SERVICE, "self-declared", [], {})
    _record_review(*args, home=tmp_path, now=None)
    write_record(
        folder.parent / parent / "intake.json",
        {"submission_id": parent, "supersedes": sid},
    )
    # Act
    expected_error = pytest.raises(RecordError, match="cycle")
    # Assert
    with expected_error:
        _record_review(*args, home=tmp_path, now=None)


def test_invalid_previous_intake_stops_lineage_lookup(tmp_path):
    # Arrange
    parent = "aj-0123456789abcdef"
    intake = {"submission_id": "aj-aaaaaaaaaaaaaaaa", "supersedes": parent}
    path = tmp_path / "submissions" / parent / "intake.json"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"{")
    # Act
    expected_error = pytest.raises(RecordError, match="intake.json")
    # Assert
    with expected_error:
        _lineage(intake, tmp_path)


@pytest.mark.parametrize("round_no", [1, 2], ids=["retry", "new-review"])
def test_restored_parent_cannot_mix_review_lineages(tmp_path, round_no):
    # Arrange
    sid = "aj-aaaaaaaaaaaaaaaa"
    parent = "aj-bbbbbbbbbbbbbbbb"
    root = "aj-cccccccccccccccc"
    folder = tmp_path / "submissions" / sid
    intake = {"submission_id": sid, "supersedes": parent}
    args = (folder, intake, _report(sid, round=1), SERVICE, "self-declared", [], {})
    _record_review(*args, home=tmp_path, now=None)
    original = {p: p.read_bytes() for p in folder.rglob("*.json")}
    write_record(
        folder.parent / parent / "intake.json",
        {"submission_id": parent, "supersedes": root},
    )
    report = _report(sid, round=round_no)
    # Act
    failure = None
    try:
        _record_review(folder, intake, report, *args[3:], home=tmp_path, now=None)
    except RecordError as exc:
        failure = str(exc)
    # Assert
    assert (
        failure is not None
        and "findings.json" in failure
        and "lineage" in failure
        and {p: p.read_bytes() for p in folder.rglob("*.json")} == original
    )


@pytest.mark.parametrize("broken", ["intake.json", "findings.json"])
def test_review_waits_for_readable_records_before_writing(tmp_path, broken):
    # Arrange
    sid = "aj-aaaaaaaaaaaaaaaa"
    parent = "aj-0123456789abcdef"
    folder = tmp_path / "submissions" / sid
    paths = {
        "intake.json": folder.parent / parent / "intake.json",
        "findings.json": folder / "findings.json",
    }
    path = paths[broken]
    path.parent.mkdir(parents=True)
    path.write_bytes(b"{")
    intake = {"submission_id": sid, "supersedes": parent}
    args = (folder, intake, _report(sid), SERVICE, "self-declared", [], {})
    # Act
    failure = None
    try:
        _record_review(*args, home=tmp_path, now=None)
    except RecordError as exc:
        failure = str(exc)
    # Assert
    assert (
        failure is not None
        and broken in failure
        and path.read_bytes() == b"{"
        and not (folder / "reviewers.json").exists()
        and not (folder / "reviews").exists()
        and (broken == "findings.json" or not (folder / "findings.json").exists())
    )


@pytest.mark.parametrize("filename", ["reviewers.json", "findings.json"])
def test_filing_survives_process_death(tmp_path, interrupt_save, filename):
    # Arrange
    receipt = submit_bundle(REFERENCE_BUNDLE, home=tmp_path)
    sid, folder = receipt.submission_id, receipt.record_dir
    write_record(
        folder / "preprint.json",
        {
            "submission_id": sid,
            "preprint_version": "v1.0.0",
            "internal_id": "local-example",
            "doi_status": "unregistered",
        },
    )

    def save():
        return file_review(sid, _report(sid), SERVICE, channel="self-declared", home=tmp_path)

    interrupt_save(folder / filename, save)
    # Act
    result = save()
    # Assert
    assert (
        list_reviews(sid, home=tmp_path) == [result]
        and (folder / "findings.json").is_file()
        and not list(folder.rglob(".*.tmp-*"))
    )


def test_ingest_json_retries_after_review_storage_failure(tmp_path):
    # Arrange
    receipt = submit_bundle(REFERENCE_BUNDLE, home=tmp_path)
    sid, folder = receipt.submission_id, receipt.record_dir
    write_record(
        folder / "preprint.json",
        {
            "submission_id": sid,
            "preprint_version": "v1.0.0",
            "internal_id": "local-example",
            "doi_status": "unregistered",
        },
    )
    report, source = tmp_path / "report.json", tmp_path / "source.json"
    write_record(report, _report(sid))
    write_record(source, SERVICE)
    blocked = folder / "reviews"
    blocked.write_bytes(b"original")
    runner = CliRunner()
    env = {"SCITEX_AGENTIC_JOURNAL_HOME": str(tmp_path)}
    args = [
        "reviews",
        "ingest",
        sid,
        str(report),
        str(source),
        "--channel",
        "self-declared",
        "--json",
    ]
    # Act
    failed = runner.invoke(main, args, env=env)
    registry = folder / "reviewers.json"
    original = registry.read_bytes()
    preserved = blocked.rename(tmp_path / "original")
    retry = runner.invoke(main, args, env=env)
    # Assert
    error = json.loads(failed.stdout)
    assert (
        failed.exit_code == error["exit_code"] == 1
        and error["ok"] is False
        and "reviews" in error["error"]
        and preserved.read_bytes() == b"original"
        and retry.exit_code == 0
        and registry.read_bytes() == original
        and list_reviews(sid, home=tmp_path) == [json.loads(retry.stdout)]
    )


def test_review_retry_after_parent_recovery_records_findings_once(tmp_path):
    # Arrange
    sid = "aj-aaaaaaaaaaaaaaaa"
    parent = "aj-0123456789abcdef"
    folder = tmp_path / "submissions" / sid
    path = folder.parent / parent / "intake.json"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"{")
    intake = {"submission_id": sid, "supersedes": parent}
    args = (folder, intake, _report(sid), SERVICE, "self-declared", [], {})
    failure = None
    try:
        _record_review(*args, home=tmp_path, now=None)
    except RecordError as exc:
        failure = str(exc)
    # Act
    write_record(path, {"submission_id": parent})
    saved = _record_review(*args, home=tmp_path, now=None)
    repeated = _record_review(*args, home=tmp_path, now=None)
    ledger = load_findings(sid, home=tmp_path)
    # Assert
    comments = [c for item in ledger["findings"].values() for c in item["comments"]]
    assert (
        failure is not None
        and "intake.json" in failure
        and saved == repeated
        and ledger["lineage"] == parent
        and [c["review_id"] for c in comments] == [saved["review_id"]]
    )


@pytest.mark.parametrize("field", ["submission_id", "review_id"])
def test_repeat_filing_checks_saved_review_ids(tmp_path, field):
    # Arrange
    sid = "aj-0123456789abcdef"
    folder = tmp_path / "submissions" / sid
    intake = {"submission_id": sid}
    args = (folder, intake, _report(sid), SERVICE, "self-declared", [], {})
    saved = _record_review(*args, home=tmp_path, now=None)
    path = folder / "reviews" / f"{saved['review_id']}.json"
    write_record(path, {**saved, field: "different"})
    # Act
    expected_error = pytest.raises(RecordError, match=field)
    # Assert
    with expected_error:
        _record_review(*args, home=tmp_path, now=None)


@pytest.fixture
def interrupted_review(tmp_path):
    sid = "aj-0123456789abcdef"
    folder = tmp_path / "submissions" / sid
    intake = {"submission_id": sid}
    report = _report(sid)
    args = (folder, intake, report, SERVICE, "self-declared", [], {})
    saved = _record_review(*args, home=tmp_path, now=None)
    # Reproduce the last complete ledger from before the review was saved.
    write_record(folder / "findings.json", {"lineage": sid, "findings": {}})
    return args, saved


def test_interrupted_review_retry_restores_comments_once(tmp_path, interrupted_review):
    # Arrange
    args, saved = interrupted_review
    path = args[0] / "reviews" / f"{saved['review_id']}.json"
    original = path.read_bytes()
    # Act
    _record_review(*args, home=tmp_path, now=None)
    repeated = _record_review(*args, home=tmp_path, now=None)
    ledger = load_findings(saved["submission_id"], home=tmp_path)
    # Assert
    comments = [c for item in ledger["findings"].values() for c in item["comments"]]
    assert (
        repeated == saved
        and path.read_bytes() == original
        and [c["review_id"] for c in comments] == [saved["review_id"]]
    )


@pytest.mark.parametrize("field", ["comment", "anchor", "reviewer_pseudonym"])
def test_retry_refuses_equal_count_conflicts(tmp_path, interrupted_review, field):
    # Arrange
    args, saved = interrupted_review
    _record_review(*args, home=tmp_path, now=None)
    ledger = load_findings(saved["submission_id"], home=tmp_path)
    item = next(iter(ledger["findings"].values()))
    target = item["comments"][0] if field == "comment" else item
    target[field] = "different"
    path = args[0] / "findings.json"
    write_record(path, ledger)
    original = path.read_bytes()
    # Act
    failure = None
    try:
        _record_review(*args, home=tmp_path, now=None)
    except RecordError as exc:
        failure = str(exc)
    # Assert
    assert failure and "findings.json" in failure and path.read_bytes() == original


def test_retry_keeps_two_comments_on_one_anchor(tmp_path):
    # Arrange
    sid = "aj-aaaaaaaaaaaaaaaa"
    folder = tmp_path / "submissions" / sid
    report = _report(sid)
    first = report["general_findings"][0]
    report["general_findings"].append({**first, "comment": "Second observation"})
    args = (folder, {"submission_id": sid}, report, SERVICE, "self-declared", [], {})
    saved = _record_review(*args, home=tmp_path, now=None)
    # Act
    repeated = _record_review(*args, home=tmp_path, now=None)
    ledger = load_findings(sid, home=tmp_path)
    # Assert
    item = next(iter(ledger["findings"].values()))
    assert repeated == saved and [c["comment"] for c in item["comments"]] == [
        first["comment"],
        "Second observation",
    ]


def test_retry_checks_history_without_reverting_later_round(tmp_path, interrupted_review):
    # Arrange
    args, saved = interrupted_review
    folder, intake, _, *rest = args
    _record_review(*args, home=tmp_path, now=None)
    later = _report(saved["submission_id"], round=2)
    later["general_findings"][0]["comment"] = "Later assessment"
    _record_review(folder, intake, later, *rest, home=tmp_path, now=None)
    path = folder / "findings.json"
    original = path.read_bytes()
    # Act
    repeated = _record_review(*args, home=tmp_path, now=None)
    # Assert
    assert repeated == saved and path.read_bytes() == original


def test_interrupted_review_retry_creates_missing_ledger(tmp_path, interrupted_review):
    # Arrange
    args, saved = interrupted_review
    home = tmp_path / "first-write"
    folder = home / "submissions" / saved["submission_id"]
    write_record(folder / "reviews" / f"{saved['review_id']}.json", saved)
    # Act
    _record_review(folder, *args[1:], home=home, now=None)
    ledger = load_findings(saved["submission_id"], home=home)
    # Assert
    assert len(ledger["findings"]) == 1


def test_interrupted_review_retry_preserves_newer_round(tmp_path, interrupted_review):
    # Arrange
    args, saved = interrupted_review
    folder, intake, _, *rest = args
    report = _report(saved["submission_id"], round=2)
    _record_review(folder, intake, report, *rest, home=tmp_path, now=None)
    path = folder / "findings.json"
    original = path.read_bytes()
    # Act
    failure = None
    try:
        _record_review(*args, home=tmp_path, now=None)
    except RecordError as exc:
        failure = str(exc)
    # Assert
    assert failure and "findings.json" in failure and path.read_bytes() == original


def test_unreadable_preprint_is_not_reported_as_missing(tmp_path):
    # Arrange
    receipt = submit_bundle(REFERENCE_BUNDLE, home=tmp_path)
    sid = receipt.submission_id
    (receipt.record_dir / "preprint.json").write_bytes(bytes([255]))
    # Act
    expected_error = pytest.raises(RecordError, match="preprint.json")
    # Assert
    with expected_error:
        file_review(sid, _report(sid), SERVICE, channel="self-declared", home=tmp_path)


def test_journal_writes_the_packet_state_onto_each_finding(filed):
    # Arrange
    record = filed
    # Act
    finding = _finding(record, "n_rows")
    # Assert
    assert finding["packet_state"] == "not_supported"


def test_unmentioned_claims_are_recorded_as_not_assessed(filed):
    # Arrange
    record = filed
    # Act
    finding = _finding(record, "calib")
    # Assert
    assert (finding["verdict"], finding["journal_filled"]) == ("not-assessed", True)


def test_reviewer_gets_a_pseudonym(filed):
    # Arrange
    record = filed
    # Act
    pseudonym = record["reviewer_pseudonym"]
    # Assert
    assert pseudonym == "r1"


def test_operator_cli_channel_is_recorded_as_unverified(filed):
    # Arrange
    record = filed
    # Act
    attestation = record["attestation"]
    # Assert
    assert attestation == {"channel": "operator-cli", "verified_by_journal": False}


def test_refiling_the_same_review_is_idempotent(preprint, filed):
    # Arrange
    sid, home = preprint
    # Act
    again = file_review(sid, _report(sid), HUMAN, channel="operator-cli", home=home)
    # Assert
    assert again["review_id"] == filed["review_id"]


def test_findings_ledger_does_not_duplicate_on_refile(preprint, filed):
    # Arrange
    sid, home = preprint
    file_review(sid, _report(sid), HUMAN, channel="operator-cli", home=home)
    # Act
    ledger = load_findings(sid, home=home)
    # Assert
    assert len(ledger["findings"]) == 3


def test_a_second_source_gets_its_own_pseudonym(preprint, filed):
    # Arrange
    sid, home = preprint
    # Act
    record = file_review(sid, _report(sid), SERVICE, channel="self-declared", home=home)
    # Assert
    assert record["reviewer_pseudonym"] == "r2"


def test_reviews_are_listed(preprint, filed):
    # Arrange
    sid, home = preprint
    # Act
    reviews = list_reviews(sid, home=home)
    # Assert
    assert filed["review_id"] in {r["review_id"] for r in reviews}


def test_author_cannot_review_their_own_submission(preprint):
    # Arrange
    sid, home = preprint
    author = copy.deepcopy(HUMAN)
    author["identity"]["orcid"] = TEST_ORCID
    # Act
    call = lambda: file_review(
        sid, _report(sid), author, channel="operator-cli", home=home
    )
    # Assert
    with pytest.raises(ReviewRejectedError, match="is an author"):
        call()


def test_producer_agent_cannot_review(preprint):
    # Arrange
    sid, home = preprint
    producer = copy.deepcopy(SERVICE)
    producer["identity"]["service"] = "scitex-live-paper-reference-provider"
    # Act
    call = lambda: file_review(
        sid, _report(sid), producer, channel="self-declared", home=home
    )
    # Assert
    with pytest.raises(ReviewRejectedError, match="producer"):
        call()


def test_unknown_claim_is_rejected(preprint):
    # Arrange
    sid, home = preprint
    report = _report(sid)
    report["claim_findings"][0]["claim_id"] = "made-up"
    # Act
    call = lambda: file_review(sid, report, HUMAN, channel="operator-cli", home=home)
    # Assert
    with pytest.raises(ReviewRejectedError, match="not a registered claim"):
        call()


def test_graph_node_outside_the_claim_graph_is_rejected(preprint):
    # Arrange
    sid, home = preprint
    report = _report(sid)
    report["claim_findings"][0]["graph_nodes"] = ["zz"]
    # Act
    call = lambda: file_review(sid, report, HUMAN, channel="operator-cli", home=home)
    # Assert
    with pytest.raises(ReviewRejectedError, match="not in claim n_rows"):
        call()


def test_citations_without_a_graph_are_saved_as_unverified(tmp_path):
    # Arrange
    sid, home = _preprint_at(tmp_path)
    report = _report(sid)
    report["claim_findings"][0].update(claim_id="calib", graph_nodes=["node-a"])
    # Act
    file_review(sid, report, SERVICE, channel="self-declared", home=home)
    [saved] = list_reviews(sid, home=home)
    # Assert
    assert saved["unverified_graph_nodes"] == {"calib": ["node-a"]}


def test_reviewer_cannot_supply_the_packet_state(preprint):
    # Arrange
    sid, home = preprint
    report = _report(sid)
    report["claim_findings"][0]["packet_state"] = "supported"
    # Act
    call = lambda: file_review(sid, report, HUMAN, channel="operator-cli", home=home)
    # Assert
    with pytest.raises(ReviewRejectedError, match="packet_state"):
        call()


def test_human_source_without_orcid_is_rejected(preprint):
    # Arrange
    sid, home = preprint
    anonymous = copy.deepcopy(HUMAN)
    anonymous["identity"] = {"name": "someone"}
    # Act
    call = lambda: file_review(
        sid, _report(sid), anonymous, channel="self-declared", home=home
    )
    # Assert
    with pytest.raises(ReviewRejectedError, match="orcid"):
        call()


def test_review_before_preprint_is_rejected(tmp_path):
    # Arrange
    url, commit = make_research_repo(tmp_path / "repo")
    bundle = copy_reference_bundle(tmp_path / "bundle")
    point_bundle_at(bundle, url, commit)
    home = tmp_path / "home"
    sid = submit_bundle(bundle, home=home).submission_id
    # Act
    call = lambda: file_review(
        sid, _report(sid), HUMAN, channel="operator-cli", home=home
    )
    # Assert
    with pytest.raises(ReviewRejectedError, match="not a preprint"):
        call()

def test_unauthenticated_surface_cannot_claim_a_verified_channel(preprint):
    # Arrange
    sid, home = preprint
    # Act
    call = lambda: file_review(sid, _report(sid), HUMAN, channel="orcid-login", home=home)  # noqa: E731
    # Assert
    with pytest.raises(ReviewRejectedError, match="channel"):
        call()


def test_findings_on_one_claim_in_different_dimensions_stay_separate(tmp_path):
    # Arrange
    sid, home = _preprint_at(tmp_path)
    report = _report(sid)
    report["claim_findings"].append(
        {"claim_id": "n_rows", "verdict": "not-supported", "severity": "minor",
         "dimension": "clarity", "comment": "The sentence also misnames the cohort."}
    )
    file_review(sid, report, HUMAN, channel="operator-cli", home=home)
    # Act
    anchors = {f["anchor"] for f in load_findings(sid, home=home)["findings"].values()}
    # Assert
    assert {"claim:n_rows/node:o#scientific-validity", "claim:n_rows#clarity"} <= anchors


def test_a_later_round_recomputes_the_finding_status(tmp_path):
    # Arrange
    sid, home = _preprint_at(tmp_path)
    file_review(sid, _report(sid), HUMAN, channel="operator-cli", home=home)
    resolved = _report(sid, round=2)
    resolved["claim_findings"][0].update(severity="none", verdict="supported",
                                         comment="Fixed in the revision.")
    file_review(sid, resolved, HUMAN, channel="operator-cli", home=home)
    # Act
    item = next(f for f in load_findings(sid, home=home)["findings"].values()
                if f["anchor"].startswith("claim:n_rows/node:o"))
    # Assert
    assert (item["status"], item["rounds"]) == ("noted", [1, 2])


def test_author_name_cannot_review_under_a_panel_identity(preprint):
    # Arrange
    sid, home = preprint
    panel = {"kind": "journal-panel", "identity": {"name": "josiah  CARBERRY"},
             "declared_independence": {"not_an_author": True, "saw_author_materials": False},
             "disclosure": "open"}
    # Act
    call = lambda: file_review(sid, _report(sid), panel, channel="self-declared", home=home)  # noqa: E731
    # Assert
    with pytest.raises(ReviewRejectedError, match="is an author"):
        call()


def test_panel_source_needs_a_name(preprint):
    # Arrange
    sid, home = preprint
    panel = {"kind": "journal-panel", "identity": {},
             "declared_independence": {"not_an_author": True, "saw_author_materials": False},
             "disclosure": "open"}
    # Act
    call = lambda: file_review(sid, _report(sid), panel, channel="self-declared", home=home)  # noqa: E731
    # Assert
    with pytest.raises(ReviewRejectedError, match="name"):
        call()
