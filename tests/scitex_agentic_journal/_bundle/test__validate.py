"""validate_bundle on the real reference bundle and on targeted breakages."""

from __future__ import annotations

import json

import pytest
from scitex_agentic_journal._bundle import seal_bundle, validate_bundle
from scitex_agentic_journal._contracts import journal_schema, validate

from tests.scitex_agentic_journal._contract_helpers import (
    REFERENCE_BUNDLE,
    copy_reference_bundle,
    read_manifest,
    write_manifest,
)


@pytest.fixture
def bundle(tmp_path):
    return copy_reference_bundle(tmp_path / "bundle")


def _codes(path):
    return {f.code for f in validate_bundle(path).findings}


@pytest.mark.parametrize("value", [None, [], "text", 1, False])
def test_manifest_must_be_a_json_object(bundle, value):
    # Arrange
    (bundle / "submission.json").write_text(json.dumps(value), encoding="utf-8")
    # Act
    result = validate_bundle(bundle)
    # Assert
    assert (result.ok, [(f.path, f.code) for f in result.findings]) == (
        False,
        [("submission.json", "manifest-schema")],
    )


@pytest.mark.parametrize(
    "path, code",
    [
        ("evidence-report.json", "evidence-report-schema"),
        ("review-packet/review.json", "review-packet-schema"),
    ],
)
@pytest.mark.parametrize("value", [None, [], "text", 1, False])
def test_sealed_document_must_be_a_json_object(bundle, path, code, value):
    # Arrange
    (bundle / path).write_text(json.dumps(value), encoding="utf-8")
    seal_bundle(bundle)
    # Act
    result = validate_bundle(bundle)
    # Assert
    assert (result.ok, [(f.path, f.code) for f in result.findings]) == (
        False,
        [(path, code)],
    )


def test_reference_bundle_is_valid():
    # Arrange
    path = REFERENCE_BUNDLE
    # Act
    result = validate_bundle(path)
    # Assert
    assert result.findings == []


def test_submission_id_is_derived_from_the_manifest_hash():
    # Arrange
    result = validate_bundle(REFERENCE_BUNDLE)
    # Act
    sid = result.submission_id
    # Assert
    assert sid == f"aj-{result.manifest_sha256[:16]}"


@pytest.mark.parametrize(
    "parent", ["", "v1.0.0", "aj-0123456789ABCDEF", "aj-0123456789abcdef\n"]
)
def test_invalid_supersedes_names_the_manifest_field(bundle, parent):
    # Arrange
    manifest = read_manifest(bundle)
    manifest["supersedes"] = parent
    write_manifest(bundle, manifest)
    original = (bundle / "submission.json").read_bytes()
    # Act
    schema_errors = validate(manifest, journal_schema("submission"))
    result = validate_bundle(bundle)
    # Assert
    assert (
        not schema_errors
        and any(
            f.code == "invalid-supersedes" and "aj-" in f.message
            for f in result.findings
        )
        and (bundle / "submission.json").read_bytes() == original
    )


@pytest.mark.parametrize(
    "fields", [{}, {"supersedes": None}, {"supersedes": "aj-0123456789abcdef"}]
)
def test_supersedes_is_optional_and_needs_no_local_parent(bundle, fields):
    # Arrange
    manifest = read_manifest(bundle)
    manifest.pop("supersedes", None)
    write_manifest(bundle, {**manifest, **fields})
    # Act
    result = validate_bundle(bundle)
    # Assert
    assert result.ok, result.findings


def test_unlisted_file_is_refused(bundle):
    # Arrange
    (bundle / "manuscript" / "notes.txt").write_text("smuggled input\n")
    # Act
    codes = _codes(bundle)
    # Assert
    assert "unlisted-file" in codes


def test_edited_file_fails_its_hash(bundle):
    # Arrange
    (bundle / "references.bib").write_text("@misc{x, title={changed}}\n")
    # Act
    codes = _codes(bundle)
    # Assert
    assert "hash-mismatch" in codes


def test_symlink_is_refused(bundle):
    # Arrange
    (bundle / "manuscript" / "link.tex").symlink_to(bundle / "manuscript" / "paper.tex")
    # Act
    codes = _codes(bundle)
    # Assert
    assert "symlink" in codes


def test_missing_manifest_field_is_a_schema_finding(bundle):
    # Arrange
    manifest = read_manifest(bundle)
    del manifest["main_claims"]
    write_manifest(bundle, manifest)
    # Act
    codes = _codes(bundle)
    # Assert
    assert "manifest-schema" in codes


def test_non_public_data_is_refused_in_v1(bundle):
    # Arrange
    manifest = read_manifest(bundle)
    manifest["data"] = [
        dict(
            name="ward-eeg",
            url="https://example.org/eeg",
            licence="proprietary",
            access="restricted",
        )
    ]
    write_manifest(bundle, manifest)
    # Act
    codes = _codes(bundle)
    # Assert
    assert "data-not-public" in codes


def test_unconfirmed_agent_conversion_is_refused(bundle):
    # Arrange
    manifest = read_manifest(bundle)
    manifest["conversion"] = {
        "agent": "converter",
        "model": None,
        "source_commit": "a" * 40,
        "result_commit": "b" * 40,
        "diff_sha256": "c" * 64,
        "author_confirmed": False,
    }
    write_manifest(bundle, manifest)
    # Act
    codes = _codes(bundle)
    # Assert
    assert "conversion-unconfirmed" in codes


def test_unknown_main_claim_is_refused(bundle):
    # Arrange
    manifest = read_manifest(bundle)
    manifest["main_claims"] = ["auc", "does-not-exist"]
    write_manifest(bundle, manifest)
    # Act
    codes = _codes(bundle)
    # Assert
    assert "main-claim-unknown" in codes


def _rewrite_listed(bundle, rel, mutate):
    path = bundle / rel
    doc = json.loads(path.read_text())
    mutate(doc)
    path.write_text(json.dumps(doc, indent=1) + "\n")
    import hashlib

    manifest = read_manifest(bundle)
    manifest["files"][rel] = "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()
    write_manifest(bundle, manifest)


def test_packet_state_disagreeing_with_the_report_is_refused(bundle):
    # Arrange
    def flip(packet):
        packet["needs_inspection"][0]["state"] = "not_checkable"

    _rewrite_listed(bundle, "review-packet/review.json", flip)
    # Act
    codes = _codes(bundle)
    # Assert
    assert "packet-report-state" in codes


def test_packet_missing_a_claim_is_refused(bundle):
    # Arrange
    def drop(packet):
        packet["needs_inspection"].pop()

    _rewrite_listed(bundle, "review-packet/review.json", drop)
    # Act
    codes = _codes(bundle)
    # Assert
    assert "packet-report-claims" in codes


def test_report_with_unknown_major_version_is_refused(bundle):
    # Arrange
    def bump(report):
        report["schema_version"] = "2.0.0"

    _rewrite_listed(bundle, "evidence-report.json", bump)
    # Act
    codes = _codes(bundle)
    # Assert
    assert "evidence-report-schema" in codes


def test_missing_directory_is_reported(tmp_path):
    # Arrange
    path = tmp_path / "absent"
    # Act
    codes = _codes(path)
    # Assert
    assert codes == {"not-a-directory"}


def test_seal_makes_an_edited_bundle_valid_again(bundle):
    # Arrange
    (bundle / "references.bib").write_text("@misc{y, title={revised}}\n")
    (bundle / "manuscript" / "supplement.pdf").write_bytes(b"%PDF-1.4\n")
    seal_bundle(bundle)
    # Act
    result = validate_bundle(bundle)
    # Assert
    assert result.findings == []


def test_seal_refuses_symlinks(bundle):
    # Arrange
    (bundle / "manuscript" / "link.tex").symlink_to(bundle / "manuscript" / "paper.tex")
    # Act
    call = lambda: seal_bundle(bundle)  # noqa: E731
    # Assert
    with pytest.raises(ValueError, match="symlink"):
        call()

def test_packet_entry_without_claim_id_is_a_finding_not_a_crash(bundle):
    # Arrange
    def strip(packet):
        del packet["needs_inspection"][0]["claim_id"]
    _rewrite_listed(bundle, "review-packet/review.json", strip)
    # Act
    codes = _codes(bundle)
    # Assert
    assert "review-packet-schema" in codes


def test_packet_showing_a_different_value_than_the_report_is_refused(bundle):
    # Arrange
    def alter(packet):
        packet["supported"][0]["stated_value"] = 0.99
    _rewrite_listed(bundle, "review-packet/review.json", alter)
    # Act
    codes = _codes(bundle)
    # Assert
    assert "packet-report-field" in codes


def test_fifo_in_a_bundle_is_refused(bundle):
    # Arrange
    import os

    os.mkfifo(bundle / "manuscript" / "pipe")
    # Act
    codes = _codes(bundle)
    # Assert
    assert "special-file" in codes


def _share_first_graph(ref):
    """Write the first graph once and name it by ``ref`` (report 1.5.0)."""

    def mutate(report):
        claim = next(c for c in report["claims"] if c.get("graph"))
        report["schema_version"] = "1.6.0"
        report["graphs"] = {"shared": claim["graph"]}
        claim["graph"] = {"ref": ref, "nodes": [], "edges": []}

    return mutate


def test_a_report_that_shares_a_graph_agrees_with_its_packet(bundle):
    # Arrange
    _rewrite_listed(bundle, "evidence-report.json", _share_first_graph("shared"))
    # Act
    findings = validate_bundle(bundle).findings
    # Assert
    assert findings == []


def test_a_graph_reference_to_nothing_is_refused(bundle):
    # Arrange
    _rewrite_listed(bundle, "evidence-report.json", _share_first_graph("elsewhere"))
    # Act
    codes = _codes(bundle)
    # Assert
    assert codes == {"evidence-report-graph"}


def test_a_finding_does_not_quote_a_whole_graph(bundle):
    # Arrange
    def relabel(packet):
        entries = packet["needs_inspection"] + packet["supported"]
        graph = next(e["graph"] for e in entries if e.get("graph"))
        graph["nodes"][0]["label"] = "y" * 5_000

    _rewrite_listed(bundle, "review-packet/review.json", relabel)
    # Act
    longest = max(len(f.message) for f in validate_bundle(bundle).findings)
    # Assert
    assert longest < 600


BY_HAND = {"reason": "The scan was read by eye.", "steps": ["read_scan"]}


def _declare_first_supported(bundle, *, in_packet):
    """One supported claim rests on a step declared by hand (report 1.7.0)."""
    packet = json.loads((bundle / "review-packet/review.json").read_text())
    cid = packet["supported"][0]["claim_id"]

    def declare(report):
        report["schema_version"] = "1.7.0"
        claim = next(c for c in report["claims"] if c["claim_id"] == cid)
        claim["declared_exception"] = BY_HAND

    def move(packet):
        packet["schema_version"] = "1.6.0"
        entry = packet["supported"].pop(0)
        packet["declared"] = [
            {
                **entry,
                "state": "declared_exception",
                "reason": BY_HAND["reason"],
                "declared_exception": BY_HAND,
            }
        ]
        packet["counts"]["supported"] -= 1
        packet["counts"]["declared_exception"] = 1

    def keep(packet):
        packet["schema_version"] = "1.6.0"
        packet["supported"][0]["declared_exception"] = BY_HAND

    _rewrite_listed(bundle, "evidence-report.json", declare)
    _rewrite_listed(bundle, "review-packet/review.json", move if in_packet else keep)


def test_a_claim_declared_by_hand_is_accepted_in_its_own_list(bundle):
    # Arrange
    _declare_first_supported(bundle, in_packet=True)
    # Act
    findings = validate_bundle(bundle).findings
    # Assert
    assert findings == []


def test_a_claim_declared_by_hand_may_not_be_listed_as_supported(bundle):
    # Arrange
    _declare_first_supported(bundle, in_packet=False)
    # Act
    codes = _codes(bundle)
    # Assert
    assert codes == {"packet-report-state", "packet-inspection-flag", "packet-report-field"}


def _add_report_field(bundle, field, *, packet_value=None):
    """The provider writes ``field`` into the first supported claim's report."""
    packet = json.loads((bundle / "review-packet/review.json").read_text())
    cid = packet["supported"][0]["claim_id"]

    def add(report):
        next(c for c in report["claims"] if c["claim_id"] == cid)[field] = {"a": 1}

    _rewrite_listed(bundle, "evidence-report.json", add)
    if packet_value is not None:
        _rewrite_listed(
            bundle,
            "review-packet/review.json",
            lambda p: p["supported"][0].update({field: packet_value}),
        )


def test_the_packet_may_leave_out_a_field_its_format_does_not_have(bundle):
    # Arrange
    _add_report_field(bundle, "environment")
    # Act
    findings = validate_bundle(bundle).findings
    # Assert
    assert findings == []


def test_the_packet_may_not_change_a_field_its_format_does_not_have(bundle):
    # Arrange
    _add_report_field(bundle, "environment", packet_value={"a": 2})
    # Act
    codes = _codes(bundle)
    # Assert
    assert codes == {"packet-report-field"}


def test_the_packet_may_not_leave_out_a_field_its_format_has(bundle):
    # Arrange
    _rewrite_listed(
        bundle, "review-packet/review.json", lambda p: p["supported"][0].pop("reason")
    )
    # Act
    codes = _codes(bundle)
    # Assert
    assert codes & {"packet-report-field", "review-packet-schema"}
