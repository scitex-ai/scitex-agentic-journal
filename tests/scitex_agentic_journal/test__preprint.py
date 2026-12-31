"""create_preprint only snapshots admitted submissions; internal ID now, DOI later."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from threading import Barrier

import pytest

from scitex_agentic_journal._admission import run_admission
from scitex_agentic_journal._bundle import submit_bundle
from scitex_agentic_journal._preprint import (
    PreprintRefusedError,
    _save_preprint,
    create_preprint,
    load_preprint,
)
from scitex_agentic_journal._records import RecordError, write_record
from tests.scitex_agentic_journal._contract_helpers import (
    REFERENCE_BUNDLE,
    OrcidServer,
    copy_reference_bundle,
    make_research_repo,
    point_bundle_at,
)


def _submitted(tmp_path, *, research=True):
    url, commit = make_research_repo(tmp_path / "repo", research=research)
    bundle = copy_reference_bundle(tmp_path / "bundle")
    point_bundle_at(bundle, url, commit)
    home = tmp_path / "home"
    sid = submit_bundle(bundle, home=home).submission_id
    with OrcidServer() as orcid:
        run_admission(sid, home=home, orcid_base_url=orcid, allow_local_repositories=True)
    return sid, home


@pytest.fixture(scope="module")
def preprint(tmp_path_factory):
    sid, home = _submitted(tmp_path_factory.mktemp("preprint"))
    return create_preprint(sid, "v1.1.0", home=home), sid, home


@pytest.mark.parametrize("second_version", ["v1.0.0", "v2.0.0"])
def test_concurrent_preprint_saves_keep_one_record(tmp_path, second_version):
    # Arrange
    receipt = submit_bundle(REFERENCE_BUNDLE, home=tmp_path)
    sid = receipt.submission_id
    write_record(
        receipt.record_dir / "admission.json", {"submission_id": sid, "admitted": True}
    )
    start = Barrier(2, timeout=5)

    def save(day, version):
        now = datetime(2026, 1, day, tzinfo=timezone.utc)
        start.wait()
        try:
            return create_preprint(sid, version, home=tmp_path, now=now)
        except PreprintRefusedError as exc:
            if "already preprint" not in str(exc):
                raise
            return None

    # Act
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(save, 1, "v1.0.0")
        second = pool.submit(save, 2, second_version)
        results = [first.result(), second.result()]
    # Assert
    saved = load_preprint(sid, home=tmp_path)
    expected = [
        saved if version == saved["preprint_version"] else None
        for version in ("v1.0.0", second_version)
    ]
    assert saved in results and results == expected


@pytest.mark.parametrize("admitted", [False, True])
def test_preprint_save_rechecks_changed_admission(tmp_path, admitted):
    # Arrange
    receipt = submit_bundle(REFERENCE_BUNDLE, home=tmp_path)
    sid = receipt.submission_id
    path = receipt.record_dir / "admission.json"
    first = {"submission_id": sid, "admitted": True, "checks": []}
    write_record(path, first)
    prepared = create_preprint(sid, "v1.0.0", home=tmp_path, dry_run=True)
    # Act
    write_record(path, {**first, "admitted": admitted, "executor": "none"})
    reason = ""
    try:
        _save_preprint(prepared, home=tmp_path)
    except PreprintRefusedError as exc:
        reason = str(exc)
    # Assert
    assert (
        "admission changed" in reason
        and not (receipt.record_dir / "preprint.json").exists()
    )


def test_preprint_survives_process_death(tmp_path, interrupt_save):
    # Arrange
    receipt = submit_bundle(REFERENCE_BUNDLE, home=tmp_path)
    sid = receipt.submission_id
    folder = receipt.record_dir
    write_record(folder / "admission.json", {"submission_id": sid, "admitted": True})

    def save():
        return create_preprint(sid, "v1.0.0", home=tmp_path)

    interrupt_save(folder / "preprint.json", save)
    # Act
    result = save()
    # Assert
    assert (
        result == load_preprint(sid, home=tmp_path)
        and not list(folder.glob(".preprint.json.tmp-*"))
    )


def test_preprint_gets_an_internal_id(preprint):
    # Arrange
    record, _, _ = preprint
    # Act
    internal_id = record["internal_id"]
    # Assert
    assert internal_id.startswith("scitex-aj-")


def test_preprint_doi_is_unregistered_until_a_minter_runs(preprint):
    # Arrange
    record, _, _ = preprint
    # Act
    state = (record["doi"], record["doi_status"])
    # Assert
    assert state == (None, "unregistered")


def test_preprint_states_it_is_not_peer_reviewed(preprint):
    # Arrange
    record, _, _ = preprint
    # Act
    flag = record["peer_reviewed"]
    # Assert
    assert flag is False


def test_preprint_creation_is_idempotent_for_the_same_version(preprint):
    # Arrange
    record, sid, home = preprint
    # Act
    again = create_preprint(sid, "v1.1.0", home=home)
    # Assert
    assert again == load_preprint(sid, home=home) == record


def test_a_second_version_of_the_same_submission_is_refused(preprint):
    # Arrange
    _, sid, home = preprint
    # Act
    call = lambda: create_preprint(sid, "v1.2.0", home=home)
    # Assert
    with pytest.raises(PreprintRefusedError, match="new submission"):
        call()


def test_unadmitted_submission_cannot_become_a_preprint(tmp_path):
    # Arrange
    sid, home = _submitted(tmp_path, research=False)
    # Act
    call = lambda: create_preprint(sid, "v1.0.0", home=home)
    # Assert
    with pytest.raises(PreprintRefusedError, match="not admitted"):
        call()


def test_malformed_version_is_refused(preprint):
    # Arrange
    _, sid, home = preprint
    # Act
    call = lambda: create_preprint(sid, "latest", home=home)
    # Assert
    with pytest.raises(PreprintRefusedError, match="MAJOR.MINOR.PATCH"):
        call()


def test_dry_run_builds_the_record_without_writing_it(tmp_path):
    # Arrange
    sid, home = _submitted(tmp_path)
    create_preprint(sid, "v2.0.0", home=home, dry_run=True)
    # Act
    call = lambda: load_preprint(sid, home=home)  # noqa: E731
    # Assert
    with pytest.raises(RecordError, match="record not found"):
        call()
