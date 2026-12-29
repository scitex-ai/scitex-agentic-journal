"""Packets exactly as the released scitex-live-paper 0.5.80 writes them (invented example).

``fixtures/live-paper-0.5.80/<case>/review.*`` are the unedited output of
``scitex-live-paper export-review --evidence-report evidence-report.json``. In
``zero`` no step is declared by hand; in ``declared`` one claim rests on such a step.
"""

from __future__ import annotations

import json
import shutil

import pytest

from scitex_agentic_journal._bundle import seal_bundle, validate_bundle
from tests.scitex_agentic_journal._contract_helpers import (
    REFERENCE_BUNDLE,
    copy_reference_bundle,
)

EXPORTS = REFERENCE_BUNDLE.parent / "live-paper-0.5.80"


def _bundle(tmp_path, case, change=None):
    bundle = copy_reference_bundle(tmp_path / "bundle")
    shutil.copyfile(
        EXPORTS / case / "evidence-report.json", bundle / "evidence-report.json"
    )
    for name in ("review.json", "review.txt"):
        shutil.copyfile(EXPORTS / case / name, bundle / "review-packet" / name)
    if change:
        path = bundle / "review-packet/review.json"
        packet = json.loads(path.read_text(encoding="utf-8"))
        change(packet)
        path.write_text(json.dumps(packet), encoding="utf-8")
    seal_bundle(bundle)
    return bundle


@pytest.mark.parametrize(("case", "count"), [("zero", 0), ("declared", 1)])
def test_the_unedited_packet_of_the_released_tool_is_accepted(tmp_path, case, count):
    # Arrange
    bundle = _bundle(tmp_path, case)
    packet = json.loads(
        (bundle / "review-packet/review.json").read_text(encoding="utf-8")
    )
    # Act
    findings = validate_bundle(bundle).findings
    # Assert
    assert (
        packet["schema_version"],
        packet["counts"]["declared_exception"],
        findings,
    ) == (
        "1.6.0",
        count,
        [],
    )


def _call_it_supported(packet):
    entry = packet["declared"].pop()
    packet["supported"].append({**entry, "state": "supported"})
    packet["counts"] |= {"declared_exception": 0, "supported": 1}


def _drop_the_declaration(packet):
    del packet["declared"][0]["declared_exception"]


def _keep_the_old_reason(packet):
    packet["declared"][0]["reason"] = (
        "value and sources check out against the recorded run"
    )


def _count_none(packet):
    packet["counts"]["declared_exception"] = 0


@pytest.mark.parametrize(
    ("change", "code"),
    [
        (_call_it_supported, "packet-report-state"),
        (_drop_the_declaration, "review-packet-schema"),
        (_keep_the_old_reason, "packet-report-field"),
        (_count_none, "packet-counts"),
    ],
)
def test_a_packet_that_hides_the_declaration_is_refused(tmp_path, change, code):
    # Arrange
    bundle = _bundle(tmp_path, "declared", change)
    # Act
    codes = {f.code for f in validate_bundle(bundle).findings}
    # Assert
    assert code in codes


def test_a_count_that_is_not_the_number_of_claims_is_refused(tmp_path):
    # Arrange
    bundle = _bundle(tmp_path, "zero", lambda p: p["counts"].update(supported=7))
    # Act
    messages = [f.message for f in validate_bundle(bundle).findings]
    # Assert
    assert messages == ["packet counts 7 claim(s) as 'supported' but lists 1"]
