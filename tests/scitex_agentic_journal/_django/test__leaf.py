"""Unit tests for the leaf helpers — Django-free (tmp_path only)."""

from __future__ import annotations

import cProfile
import json
from pathlib import Path

import pytest

from scitex_agentic_journal._django import _leaf


def _write(sub_root: Path, sid: str, name: str, payload: dict) -> None:
    d = sub_root / sid
    d.mkdir(parents=True, exist_ok=True)
    (d / name).write_text(json.dumps(payload), encoding="utf-8")


@pytest.fixture
def _seeded(tmp_path: Path) -> Path:
    # Arrange
    # one submission with gate1 + accept decision.
    sub = tmp_path / "submissions"
    _write(sub, "sub_2026_10_16_aaaaaa", "gate1.json", {"submission_id": "x", "gate": "gate1"})
    _write(
        sub,
        "sub_2026_10_16_aaaaaa",
        "decision.json",
        {"record": {"verdict": "accept", "decided_at": "2026-10-16T00:00:00+00:00"}},
    )
    return tmp_path


@pytest.fixture
def _dashboard_seed(tmp_path: Path) -> Path:
    # Arrange
    # accept + revise + undecided submissions.
    sub = tmp_path / "submissions"
    _write(sub, "sub_accept", "gate1.json", {"gate": "gate1"})
    _write(sub, "sub_accept", "decision.json", {"record": {"verdict": "accept"}})
    _write(sub, "sub_revise", "gate1.json", {"gate": "gate1"})
    _write(sub, "sub_revise", "decision.json", {"record": {"verdict": "revise"}})
    _write(sub, "sub_undecided", "gate1.json", {"gate": "gate1"})
    return tmp_path


@pytest.mark.parametrize(
    "name,content",
    [
        (".intake.json.tmp-123", '{"submission_id":'),
        ("intake.json", "[" * 5000),
        ("intake.json", "{}"),
        ("intake.json", '{"submission_id": "aj-1111111111111111"}'),
    ],
    ids=["interrupted", "unreadable", "missing-id", "different-id"],
)
def test_archive_requires_matching_contract_intake(_seeded, name, content):
    # Arrange
    root = _seeded / "submissions"
    sid = "aj-0123456789abcdef"
    folder = root / sid
    (folder / "bundle").mkdir(parents=True)
    (folder / name).write_text(content, encoding="utf-8")
    complete = "aj-1111111111111111"
    _write(root, complete, "intake.json", {"submission_id": complete})
    # Act
    archive = _leaf.list_archive(home=_seeded)
    dashboard = _leaf.decision_dashboard(home=_seeded)
    detail = _leaf.get_submission_summary(sid, home=_seeded)
    # Assert
    expected = [complete, "sub_2026_10_16_aaaaaa"]
    assert (
        [item["submission_id"] for item in archive["submissions"]] == expected
        and [row["submission_id"] for row in dashboard["rows"]] == expected
        and dashboard["total"] == sum(dashboard["counts"].values()) == len(expected)
        and dashboard["counts"]["verified"] == dashboard["counts"]["stale"] == 1
        and detail is None
        and (folder / name).read_text(encoding="utf-8") == content
    )


@pytest.mark.parametrize(
    "reader,args",
    [
        (_leaf.list_archive, ()),
        (_leaf.decision_dashboard, ()),
        (_leaf.html_payload, ("missing",)),
    ],
)
def test_archive_scan_resolves_each_submission_once(tmp_path, reader, args):
    # Arrange
    sid = "aj-0123456789abcdef"
    _write(tmp_path / "submissions", sid, "intake.json", {"submission_id": sid})
    profile = cProfile.Profile()
    # Act
    profile.runcall(reader, *args, home=tmp_path)
    # Assert
    assert sum(
        entry.callcount
        for entry in profile.getstats()
        if entry.code is _leaf.submission_dir.__code__
    ) == 1


@pytest.mark.parametrize(
    ("setting", "base"),
    [
        ("~/journal records", "user"),
        ("journal records", "work"),
        ("./~/journal records", "work/~"),
    ],
)
def test_contract_home_matches_archive(tmp_path: Path, process, setting, base):
    # Arrange
    from scitex_agentic_journal._records import submission_dir, write_record

    (tmp_path / "work").mkdir()
    (tmp_path / "user").mkdir()
    process.chdir(tmp_path / "work")
    process.environ["HOME"] = str(tmp_path / "user")
    process.environ["SCITEX_AGENTIC_JOURNAL_HOME"] = setting
    sid = "aj-0123456789abcdef"
    expected = tmp_path.resolve() / base / "journal records" / "submissions" / sid
    # Act
    directory = submission_dir(sid)
    write_record(directory / "intake.json", {"submission_id": sid})
    # Assert
    assert directory == _leaf.submission_dir(sid) == expected


def test_list_archive_empty_submissions(tmp_path: Path) -> None:
    # Arrange
    home = tmp_path
    # Act
    body = _leaf.list_archive(home=home)
    # Assert
    assert body["submissions"] == []


def test_list_archive_empty_placeholder(tmp_path: Path) -> None:
    # Arrange
    home = tmp_path
    # Act
    body = _leaf.list_archive(home=home)
    # Assert
    assert body["placeholder"] is True


def test_list_archive_seeded_not_placeholder(_seeded: Path) -> None:
    # Arrange
    home = _seeded
    # Act
    body = _leaf.list_archive(home=home)
    # Assert
    assert body["placeholder"] is False


def test_list_archive_seeded_count(_seeded: Path) -> None:
    # Arrange
    home = _seeded
    # Act
    body = _leaf.list_archive(home=home)
    # Assert
    assert len(body["submissions"]) == 1


def test_list_archive_seeded_submission_id(_seeded: Path) -> None:
    # Arrange
    home = _seeded
    # Act
    body = _leaf.list_archive(home=home)
    # Assert
    assert body["submissions"][0]["submission_id"] == "sub_2026_10_16_aaaaaa"


def test_list_archive_seeded_has_gate1(_seeded: Path) -> None:
    # Arrange
    home = _seeded
    # Act
    body = _leaf.list_archive(home=home)
    # Assert
    assert body["submissions"][0]["has_gate1"] is True


def test_list_archive_seeded_verdict(_seeded: Path) -> None:
    # Arrange
    home = _seeded
    # Act
    body = _leaf.list_archive(home=home)
    # Assert
    assert body["submissions"][0]["verdict"] == "accept"


def test_get_summary_unknown_is_none(tmp_path: Path) -> None:
    # Arrange
    home = tmp_path
    # Act
    found = _leaf.get_submission_summary("nope", home=home)
    # Assert
    assert found is None


def test_validator_mock_flag(tmp_path: Path) -> None:
    # Arrange
    sid = "sub_x"
    # Act
    body = _leaf.validator_mock_report(sid, home=tmp_path)
    # Assert
    assert body["mock"] is False


def test_validator_mock_submission_id(tmp_path: Path) -> None:
    # Arrange
    sid = "sub_x"
    # Act
    body = _leaf.validator_mock_report(sid, home=tmp_path)
    # Assert
    assert body["submission_id"] == "sub_x"


def test_validator_mock_check_count(tmp_path: Path) -> None:
    # Arrange
    sid = "sub_x"
    # Act
    body = _leaf.validator_mock_report(sid, home=tmp_path)
    # Assert
    assert body["checks"] == []


def test_share_unknown_is_none(tmp_path: Path) -> None:
    # Arrange
    home = tmp_path
    # Act
    found = _leaf.share_record("nope", home=home)
    # Assert
    assert found is None


def test_identifier_owner_mismatch_hides_share_and_badge(tmp_path: Path) -> None:
    # Arrange
    from scitex_agentic_journal import resolve_badge_for_paper

    root = tmp_path / "submissions"
    payload = {
        "persistent_id": "legacy",
        "record": {"submission_id": "sub_2", "persistent_id": "nested"},
    }
    _write(root, "sub_1", "persistent_id.json", payload)
    _write(root, "sub_1", "decision.json", {"verdict": "revise"})
    # Act
    summary = _leaf.get_submission_summary("sub_1", home=tmp_path)
    shared = _leaf.share_record("sub_1", home=tmp_path)
    badge = resolve_badge_for_paper("nested", home=tmp_path)
    # Assert
    assert (
        summary["persistent_id"] is None
        and shared["share"] == {"submission_id": "sub_1"}
        and badge is None
    )


def test_share_prefers_persistent_id(tmp_path: Path) -> None:
    # Arrange
    sub = tmp_path / "submissions"
    _write(sub, "sub_1", "gate1.json", {"gate": "gate1"})
    _write(sub, "sub_1", "persistent_id.json", {"record": {"persistent_id": "pid-1"}})
    # Act
    body = _leaf.share_record("sub_1", home=tmp_path)
    # Assert
    assert body is not None and body["persistent_id"] == "pid-1"


def test_share_payload_shape(tmp_path: Path) -> None:
    # Arrange
    sub = tmp_path / "submissions"
    _write(sub, "sub_1", "gate1.json", {"gate": "gate1"})
    _write(sub, "sub_1", "persistent_id.json", {"record": {"persistent_id": "pid-1"}})
    # Act
    body = _leaf.share_record("sub_1", home=tmp_path)
    # Assert
    assert body is not None and body["share"] == {"persistent_id": "pid-1"}


@pytest.mark.parametrize(
    ("nested", "expected"),
    [("current", "current"), ("", "legacy"), (None, "legacy"), ([], "legacy")],
)
def test_share_and_badge_choose_same_identifier(tmp_path: Path, nested, expected) -> None:
    # Arrange
    from scitex_agentic_journal import resolve_badge_for_paper

    root = tmp_path / "submissions"
    payload = {"persistent_id": "legacy", "record": {"persistent_id": nested}}
    _write(root, "sub_1", "persistent_id.json", payload)
    _write(root, "sub_1", "decision.json", {"verdict": "revise"})
    # Act
    summary = _leaf.get_submission_summary("sub_1", home=tmp_path)
    shared = _leaf.share_record("sub_1", home=tmp_path)
    badge = resolve_badge_for_paper(expected, home=tmp_path)
    # Assert
    assert (
        summary["persistent_id"] == shared["persistent_id"] == expected
        and shared["share"] == {"persistent_id": expected}
        and badge is not None
        and badge.status == "concerns"
    )


def test_paper_and_badge_skip_the_same_incomplete_submission(tmp_path: Path) -> None:
    # Arrange
    from scitex_agentic_journal import resolve_badge_for_paper

    root = tmp_path / "submissions"
    incomplete = "aj-0123456789abcdef"
    complete = "sub_1"
    for sid in (incomplete, complete):
        _write(root, sid, "persistent_id.json", {"persistent_id": "pid-1"})
    _write(root, incomplete, "decision.json", {"verdict": "accept"})
    _write(root, complete, "decision.json", {"verdict": "revise"})
    # Act
    page = _leaf.html_payload("pid-1", home=tmp_path)
    badge = resolve_badge_for_paper("pid-1", home=tmp_path)
    # Assert
    assert (
        page["submission_id"] == complete
        and badge is not None
        and page["badge"]["status"] == badge.status == "concerns"
    )


def test_html_unknown_found_false(tmp_path: Path) -> None:
    # Arrange
    home = tmp_path
    # Act
    body = _leaf.html_payload("pid-missing", home=home)
    # Assert
    assert body["found"] is False


def test_html_unknown_renderer(tmp_path: Path) -> None:
    # Arrange
    home = tmp_path
    # Act
    body = _leaf.html_payload("pid-missing", home=home)
    # Assert
    assert body["renderer"] == "live-paper-ports"


def test_html_unknown_badge_none(tmp_path: Path) -> None:
    # Arrange
    home = tmp_path
    # Act
    body = _leaf.html_payload("pid-missing", home=home)
    # Assert
    assert body["badge"] is None


def test_html_found_flag(tmp_path: Path) -> None:
    # Arrange
    sub = tmp_path / "submissions"
    _write(sub, "sub_1", "persistent_id.json", {"record": {"persistent_id": "pid-1"}})
    # Act
    body = _leaf.html_payload("pid-1", home=tmp_path)
    # Assert
    assert body["found"] is True


def test_html_found_submission_id(tmp_path: Path) -> None:
    # Arrange
    sub = tmp_path / "submissions"
    _write(sub, "sub_1", "persistent_id.json", {"record": {"persistent_id": "pid-1"}})
    # Act
    body = _leaf.html_payload("pid-1", home=tmp_path)
    # Assert
    assert body["submission_id"] == "sub_1"


def test_html_found_renderer(tmp_path: Path) -> None:
    # Arrange
    sub = tmp_path / "submissions"
    _write(sub, "sub_1", "persistent_id.json", {"record": {"persistent_id": "pid-1"}})
    # Act
    body = _leaf.html_payload("pid-1", home=tmp_path)
    # Assert
    assert body["renderer"] == "live-paper-ports"


@pytest.mark.parametrize("review, recorded", [("{}", True), ("bad json", False)])
def test_dashboard_reads_only_row_inputs(tmp_path: Path, review, recorded) -> None:
    # Arrange
    root = tmp_path / "submissions"
    sid = "aj-0123456789abcdef"
    _write(root, sid, "intake.json", {"submission_id": sid})
    _write(root, sid, "gate1.json", {"gate": "gate1"})
    _write(root, sid, "decision.json", {"record": {"verdict": "revise"}})
    _write(root, sid, "persistent_id.json", {"persistent_id": "pid-1"})
    (root / sid / "review.json").write_text(review, encoding="utf-8")
    expected = {
        "submission_id": sid,
        "verdict": "revise",
        "status": "concerns",
        "has_review": recorded,
        "has_decision": True,
        "persistent_id": "pid-1",
    }
    profile = cProfile.Profile()
    # Act
    dashboard = profile.runcall(_leaf.decision_dashboard, home=tmp_path)
    reads = sum(
        entry.callcount
        for entry in profile.getstats()
        if entry.code is _leaf._safe_read_json.__code__
    )
    # Assert
    assert dashboard["rows"] == [expected] and reads == 4


def test_decision_dashboard_empty_rows(tmp_path: Path) -> None:
    # Arrange
    home = tmp_path
    # Act
    body = _leaf.decision_dashboard(home=home)
    # Assert
    assert body["rows"] == []


def test_decision_dashboard_empty_placeholder(tmp_path: Path) -> None:
    # Arrange
    home = tmp_path
    # Act
    body = _leaf.decision_dashboard(home=home)
    # Assert
    assert body["placeholder"] is True


def test_decision_dashboard_empty_total(tmp_path: Path) -> None:
    # Arrange
    home = tmp_path
    # Act
    body = _leaf.decision_dashboard(home=home)
    # Assert
    assert body["total"] == 0


def test_decision_dashboard_empty_stale(tmp_path: Path) -> None:
    # Arrange
    home = tmp_path
    # Act
    body = _leaf.decision_dashboard(home=home)
    # Assert
    assert body["counts"]["stale"] == 0


def test_decision_dashboard_seeded_not_placeholder(_dashboard_seed: Path) -> None:
    # Arrange
    home = _dashboard_seed
    # Act
    body = _leaf.decision_dashboard(home=home)
    # Assert
    assert body["placeholder"] is False


def test_decision_dashboard_seeded_total(_dashboard_seed: Path) -> None:
    # Arrange
    home = _dashboard_seed
    # Act
    body = _leaf.decision_dashboard(home=home)
    # Assert
    assert body["total"] == 3


def test_decision_dashboard_accept_status(_dashboard_seed: Path) -> None:
    # Arrange
    home = _dashboard_seed
    # Act
    body = _leaf.decision_dashboard(home=home)
    # Assert
    assert {r["submission_id"]: r for r in body["rows"]}["sub_accept"]["status"] == "verified"


def test_decision_dashboard_revise_status(_dashboard_seed: Path) -> None:
    # Arrange
    home = _dashboard_seed
    # Act
    body = _leaf.decision_dashboard(home=home)
    # Assert
    assert {r["submission_id"]: r for r in body["rows"]}["sub_revise"]["status"] == "concerns"


def test_decision_dashboard_undecided_status(_dashboard_seed: Path) -> None:
    # Arrange
    home = _dashboard_seed
    # Act
    body = _leaf.decision_dashboard(home=home)
    # Assert
    assert {r["submission_id"]: r for r in body["rows"]}["sub_undecided"]["status"] == "stale"


def test_decision_dashboard_verified_count(_dashboard_seed: Path) -> None:
    # Arrange
    home = _dashboard_seed
    # Act
    body = _leaf.decision_dashboard(home=home)
    # Assert
    assert body["counts"]["verified"] == 1


def test_decision_dashboard_concerns_count(_dashboard_seed: Path) -> None:
    # Arrange
    home = _dashboard_seed
    # Act
    body = _leaf.decision_dashboard(home=home)
    # Assert
    assert body["counts"]["concerns"] == 1


def test_decision_dashboard_stale_count(_dashboard_seed: Path) -> None:
    # Arrange
    home = _dashboard_seed
    # Act
    body = _leaf.decision_dashboard(home=home)
    # Assert
    assert body["counts"]["stale"] == 1
