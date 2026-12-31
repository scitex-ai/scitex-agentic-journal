"""Tests for `_submit/_persist.py` — id minting + on-disk record shape.

No mocks. Each test writes a real JSON record to `tmp_path` via the
real `persist_verdict` and inspects the file. Time is injected via
the public `now=` kwarg so the id-format assertion is deterministic
without monkey-patching `datetime`.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

import pytest

from scitex_agentic_journal._gate1 import (
    ClewVerification,
    OrcidRecord,
)
from scitex_agentic_journal._records import tree_sha256
from scitex_agentic_journal._submit import (
    Gate1Verdict,
    PersistedSubmission,
    Submission,
    SubmissionLoadError,
    persist_verdict,
)
from scitex_agentic_journal._submit._persist import GATE1_RECORD_FILENAME

_FIXED_TIME = datetime(2026, 6, 13, 12, 0, 0, tzinfo=timezone.utc)


def _make_verdict(bundle_dir: Path) -> Gate1Verdict:
    bundle_dir.mkdir(exist_ok=True)
    submission = Submission(
        bundle_dir=bundle_dir,
        orcid_id="0000-0002-1825-0097",
        code_repo_url="https://github.com/octocat/Hello-World.git",
        clew_project_dir=bundle_dir,
    )
    orcid_record = OrcidRecord(
        orcid_id="0000-0002-1825-0097",
        given_name="Stephen",
        family_name="Hawking",
        credit_name="Stephen W. Hawking",
    )
    clew = ClewVerification(
        project_dir=bundle_dir,
        green_claims=("claim-A",),
        red_claims=(),
        total_claims=1,
        raw_stdout='[{"id":"claim-A","status":"green"}]',
    )
    return Gate1Verdict(
        submission=submission,
        orcid_record=orcid_record,
        code_repo_head_commit="abc123",
        code_repo_head_subject="Initial commit",
        clew_verification=clew,
    )


def test_literal_journal_folder_keeps_review_inputs(tmp_path: Path, monkeypatch):
    # Arrange
    from scitex_agentic_journal._review._local_adapter import _gate1_claim_triage

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path / "user"))
    monkeypatch.setenv("SCITEX_AGENTIC_JOURNAL_HOME", "./~/journal")
    verdict = _make_verdict(tmp_path / "bundle")
    expected = Path.cwd() / "~" / "journal" / "submissions"
    # Act
    saved = persist_verdict(verdict, now=_FIXED_TIME)
    triage = _gate1_claim_triage(saved.submission_id)
    # Assert
    assert saved.record_dir.parent == expected and triage == (("claim-A",), ())


def test_submit_relative_home_returns_absolute_receipt(tmp_path: Path, monkeypatch):
    # Arrange
    monkeypatch.chdir(tmp_path)
    verdict = _make_verdict(tmp_path / "bundle")
    # Act
    saved = persist_verdict(verdict, home=Path("home"), now=_FIXED_TIME)
    monkeypatch.chdir(tmp_path / "home")
    # Assert
    assert (
        saved.record_dir == saved.record_path.parent
        and saved.record_path.is_absolute()
        and saved.record_path.is_file()
    )


def test_persist_verdict_relative_folders_survive_directory_change(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Arrange
    monkeypatch.chdir(tmp_path)
    verdict = _make_verdict(Path("bundle"))
    paper = Path.cwd() / "bundle" / "paper.tex"
    paper.write_text("Example paper.", encoding="utf-8")
    # Act
    saved = persist_verdict(verdict, home=tmp_path / "home", now=_FIXED_TIME)
    monkeypatch.chdir(saved.record_dir)
    record = json.loads(saved.record_path.read_text(encoding="utf-8"))
    folders = (
        record["submission"]["bundle_dir"],
        record["submission"]["clew_project_dir"],
        record["clew_verification"]["project_dir"],
    )
    # Assert
    assert all((Path(folder) / "paper.tex").absolute() == paper for folder in folders)


def test_persist_verdict_returns_persisted_submission_instance(tmp_path: Path) -> None:
    # Arrange
    verdict = _make_verdict(tmp_path / "bundle")
    # Act
    persisted = persist_verdict(verdict, home=tmp_path / "home", now=_FIXED_TIME)
    # Assert
    assert isinstance(persisted, PersistedSubmission)


def test_persist_verdict_mints_id_matching_canonical_format(tmp_path: Path) -> None:
    # Arrange
    verdict = _make_verdict(tmp_path / "bundle")
    pattern = re.compile(r"^sub_2026_06_13_[0-9a-f]{6}$")
    # Act
    persisted = persist_verdict(verdict, home=tmp_path / "home", now=_FIXED_TIME)
    # Assert
    assert pattern.match(persisted.submission_id)


def test_persist_verdict_writes_record_file_to_expected_path(tmp_path: Path) -> None:
    # Arrange
    verdict = _make_verdict(tmp_path / "bundle")
    # Act
    persisted = persist_verdict(verdict, home=tmp_path / "home", now=_FIXED_TIME)
    # Assert
    assert persisted.record_path.is_file()


def test_persist_verdict_record_dir_contains_canonical_filename(tmp_path: Path) -> None:
    # Arrange
    verdict = _make_verdict(tmp_path / "bundle")
    # Act
    persisted = persist_verdict(verdict, home=tmp_path / "home", now=_FIXED_TIME)
    # Assert
    assert persisted.record_path.name == GATE1_RECORD_FILENAME


def test_persist_verdict_record_path_is_under_record_dir(tmp_path: Path) -> None:
    # Arrange
    verdict = _make_verdict(tmp_path / "bundle")
    # Act
    persisted = persist_verdict(verdict, home=tmp_path / "home", now=_FIXED_TIME)
    # Assert
    assert persisted.record_path.parent == persisted.record_dir


def test_persist_verdict_persisted_json_has_pass_verdict(tmp_path: Path) -> None:
    # Arrange
    verdict = _make_verdict(tmp_path / "bundle")
    # Act
    persisted = persist_verdict(verdict, home=tmp_path / "home", now=_FIXED_TIME)
    payload = json.loads(persisted.record_path.read_text(encoding="utf-8"))
    # Assert
    assert payload["verdict"] == "pass"


def test_persist_verdict_persisted_json_carries_submission_id(tmp_path: Path) -> None:
    # Arrange
    verdict = _make_verdict(tmp_path / "bundle")
    # Act
    persisted = persist_verdict(verdict, home=tmp_path / "home", now=_FIXED_TIME)
    payload = json.loads(persisted.record_path.read_text(encoding="utf-8"))
    # Assert
    assert payload["submission_id"] == persisted.submission_id


def test_persist_verdict_persisted_json_carries_orcid_id(tmp_path: Path) -> None:
    # Arrange
    verdict = _make_verdict(tmp_path / "bundle")
    # Act
    persisted = persist_verdict(verdict, home=tmp_path / "home", now=_FIXED_TIME)
    payload = json.loads(persisted.record_path.read_text(encoding="utf-8"))
    # Assert
    assert payload["submission"]["orcid_id"] == "0000-0002-1825-0097"


def test_persist_verdict_persisted_json_carries_green_claims(tmp_path: Path) -> None:
    # Arrange
    verdict = _make_verdict(tmp_path / "bundle")
    # Act
    persisted = persist_verdict(verdict, home=tmp_path / "home", now=_FIXED_TIME)
    payload = json.loads(persisted.record_path.read_text(encoding="utf-8"))
    # Assert
    assert payload["clew_verification"]["green_claims"] == ["claim-A"]


def test_persist_verdict_persisted_json_carries_minted_at_utc(tmp_path: Path) -> None:
    # Arrange
    verdict = _make_verdict(tmp_path / "bundle")
    # Act
    persisted = persist_verdict(verdict, home=tmp_path / "home", now=_FIXED_TIME)
    payload = json.loads(persisted.record_path.read_text(encoding="utf-8"))
    # Assert
    assert payload["minted_at_utc"] == _FIXED_TIME.isoformat()


def test_persist_verdict_records_the_hash_of_the_submitted_files(
    tmp_path: Path,
) -> None:
    # Arrange
    verdict = _make_verdict(tmp_path / "bundle")
    (tmp_path / "bundle" / "paper.tex").write_text("The paper.")
    # Act
    persisted = persist_verdict(verdict, home=tmp_path / "home", now=_FIXED_TIME)
    # Assert
    assert json.loads(persisted.record_path.read_text())["assets_sha256"] == (
        tree_sha256(tmp_path / "bundle")
    )


def test_persist_verdict_refuses_a_link_out_of_the_paper_folder(
    tmp_path: Path,
) -> None:
    # Arrange
    verdict = _make_verdict(tmp_path / "bundle")
    (tmp_path / "bundle" / "data").symlink_to(tmp_path)
    # Act
    ctx = pytest.raises(SubmissionLoadError, match="link to something outside")
    # Assert
    with ctx:
        persist_verdict(verdict, home=tmp_path / "home", now=_FIXED_TIME)
