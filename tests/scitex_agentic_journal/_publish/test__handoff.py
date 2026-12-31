"""Tests for `_publish/_handoff.py` — M5 publish_submission + ports.

These tests use the on-disk file shape directly so the suite stays
independent of M3 (decision engine, #7) and M4 (persistent-ID minting,
#8) landing first.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scitex_agentic_journal._ports import LivePaperBundle, PublishReceipt
from scitex_agentic_journal._publish import (
    BUNDLE_FILENAME,
    PUBLISHED_DIRNAME,
    LocalFilesystemLivePaperPort,
    PublishLoadError,
    RemoteLivePaperPortStub,
    build_bundle,
    load_submission_records,
    publish_submission,
)

from .._pipeline_helpers import SUBMISSION_ID, ready_to_publish

# ----- build_bundle ---------------------------------------------------------


def test_build_bundle_returns_live_paper_bundle_with_expected_fields(
    tmp_path: Path,
) -> None:
    # Arrange
    home = tmp_path / "home"
    ready_to_publish(home)
    records = load_submission_records(SUBMISSION_ID, home=home)
    # Act
    bundle = build_bundle(records)
    # Assert
    assert isinstance(bundle, LivePaperBundle)


def test_build_bundle_threads_persistent_id_through(tmp_path: Path) -> None:
    # Arrange
    home = tmp_path / "home"
    ready_to_publish(home, persistent_id="scitex-aj-20260613-xyz-fedcba")
    records = load_submission_records(SUBMISSION_ID, home=home)
    # Act
    bundle = build_bundle(records)
    # Assert
    assert bundle.persistent_id == "scitex-aj-20260613-xyz-fedcba"


# ----- LocalFilesystemLivePaperPort.publish --------------------------------


def test_local_handoff_relative_home_returns_saved_file_uri(
    tmp_path: Path, process
) -> None:
    # Arrange
    process.chdir(tmp_path)
    home = Path("local copies")
    port = LocalFilesystemLivePaperPort(home=home)
    path = Path.cwd() / home / PUBLISHED_DIRNAME / SUBMISSION_ID / BUNDLE_FILENAME
    bundle = LivePaperBundle(
        submission_id=SUBMISSION_ID,
        persistent_id="local-example",
        manuscript_dir=tmp_path / "bundle",
        review_record_id="sha256:" + "a" * 64,
        decision_record_id="sha256:" + "b" * 64,
    )
    # Act
    receipt = port.publish(bundle)
    # Assert
    assert path.is_file() and receipt.viewer_url == path.as_uri()


def test_local_handoff_replacement_preserves_open_reader(tmp_path: Path) -> None:
    # Arrange
    port = LocalFilesystemLivePaperPort(home=tmp_path)
    path = tmp_path / PUBLISHED_DIRNAME / SUBMISSION_ID / BUNDLE_FILENAME
    path.parent.mkdir(parents=True)
    path.write_text('{"persistent_id": "previous"}', encoding="utf-8")
    bundle = LivePaperBundle(
        submission_id=SUBMISSION_ID,
        persistent_id="local-example",
        manuscript_dir=tmp_path / "bundle",
        review_record_id="sha256:" + "a" * 64,
        decision_record_id="sha256:" + "b" * 64,
    )
    # Act
    with path.open(encoding="utf-8") as reader:
        receipt = port.publish(bundle)
        previous = json.load(reader)
    current = json.loads(path.read_text(encoding="utf-8"))
    # Assert
    assert (
        previous["persistent_id"] == "previous"
        and current["persistent_id"] == bundle.persistent_id
        and receipt.viewer_url == path.as_uri()
        and path.stat().st_mode & 0o077 == 0
    )


def test_local_port_publish_writes_bundle_json_under_published(
    tmp_path: Path,
) -> None:
    # Arrange
    home = tmp_path / "home"
    ready_to_publish(home)
    port = LocalFilesystemLivePaperPort(home=home)
    bundle = LivePaperBundle(
        submission_id=SUBMISSION_ID,
        persistent_id="scitex-aj-20260613-test-abcdef",
        manuscript_dir=home / "bundle",
        review_record_id="sha256:" + "a" * 64,
        decision_record_id="sha256:" + "b" * 64,
    )
    expected_path = (
        home / PUBLISHED_DIRNAME / SUBMISSION_ID / BUNDLE_FILENAME
    )
    # Act
    port.publish(bundle)
    # Assert
    assert expected_path.is_file()


def test_local_port_publish_returns_file_uri_viewer_url(
    tmp_path: Path,
) -> None:
    # Arrange
    home = tmp_path / "home"
    port = LocalFilesystemLivePaperPort(home=home)
    bundle = LivePaperBundle(
        submission_id=SUBMISSION_ID,
        persistent_id="scitex-aj-20260613-test-abcdef",
        manuscript_dir=home / "bundle",
        review_record_id="sha256:" + "a" * 64,
        decision_record_id="sha256:" + "b" * 64,
    )
    # Act
    receipt = port.publish(bundle)
    # Assert
    assert receipt.viewer_url.startswith("file://")


def test_local_port_publish_receipt_carries_persistent_id(
    tmp_path: Path,
) -> None:
    # Arrange
    home = tmp_path / "home"
    port = LocalFilesystemLivePaperPort(home=home)
    bundle = LivePaperBundle(
        submission_id=SUBMISSION_ID,
        persistent_id="scitex-aj-20260613-test-abcdef",
        manuscript_dir=home / "bundle",
        review_record_id="sha256:" + "a" * 64,
        decision_record_id="sha256:" + "b" * 64,
    )
    # Act
    receipt = port.publish(bundle)
    # Assert
    assert receipt.persistent_id == "scitex-aj-20260613-test-abcdef"


def test_local_port_bundle_json_carries_all_envelope_fields(
    tmp_path: Path,
) -> None:
    # Arrange
    home = tmp_path / "home"
    port = LocalFilesystemLivePaperPort(home=home)
    bundle = LivePaperBundle(
        submission_id=SUBMISSION_ID,
        persistent_id="scitex-aj-20260613-test-abcdef",
        manuscript_dir=home / "bundle",
        review_record_id="sha256:" + "a" * 64,
        decision_record_id="sha256:" + "b" * 64,
    )
    # Act
    port.publish(bundle)
    payload = json.loads(
        (home / PUBLISHED_DIRNAME / SUBMISSION_ID / BUNDLE_FILENAME).read_text(
            encoding="utf-8"
        )
    )
    # Assert
    assert set(payload) == {
        "submission_id",
        "persistent_id",
        "manuscript_dir",
        "review_record_id",
        "decision_record_id",
    }


# ----- RemoteLivePaperPortStub ---------------------------------------------


def test_remote_stub_publish_raises_not_implemented_with_clear_message() -> None:
    # Arrange
    stub = RemoteLivePaperPortStub()
    bundle = LivePaperBundle(
        submission_id=SUBMISSION_ID,
        persistent_id="scitex-aj-20260613-test-abcdef",
        manuscript_dir=Path("/tmp/m"),
        review_record_id="sha256:" + "a" * 64,
        decision_record_id="sha256:" + "b" * 64,
    )
    # Act
    # Assert
    with pytest.raises(NotImplementedError, match="Remote live-paper port"):
        stub.publish(bundle)


# ----- publish_submission (happy path against local port) -------------------


def test_publish_submission_happy_path_returns_publish_receipt(
    tmp_path: Path,
) -> None:
    # Arrange
    home = tmp_path / "home"
    ready_to_publish(home)
    port = LocalFilesystemLivePaperPort(home=home)
    # Act
    receipt = publish_submission(SUBMISSION_ID, port=port, home=home)
    # Assert
    assert isinstance(receipt, PublishReceipt)


def test_publish_submission_happy_path_writes_bundle_json_to_disk(
    tmp_path: Path,
) -> None:
    # Arrange
    home = tmp_path / "home"
    ready_to_publish(home)
    port = LocalFilesystemLivePaperPort(home=home)
    expected_path = (
        home / PUBLISHED_DIRNAME / SUBMISSION_ID / BUNDLE_FILENAME
    )
    # Act
    publish_submission(SUBMISSION_ID, port=port, home=home)
    # Assert
    assert expected_path.is_file()


def test_publish_submission_threads_persistent_id_into_receipt(
    tmp_path: Path,
) -> None:
    # Arrange
    home = tmp_path / "home"
    ready_to_publish(home, persistent_id="scitex-aj-20260613-xyz-fedcba")
    port = LocalFilesystemLivePaperPort(home=home)
    # Act
    receipt = publish_submission(SUBMISSION_ID, port=port, home=home)
    # Assert
    assert receipt.persistent_id == "scitex-aj-20260613-xyz-fedcba"


# ----- publish_submission refusal branches ----------------------------------


def test_publish_submission_refuses_when_decision_verdict_is_reject(
    tmp_path: Path,
) -> None:
    # Arrange
    home = tmp_path / "home"
    ready_to_publish(home, verdict="reject")
    port = LocalFilesystemLivePaperPort(home=home)
    # Act
    # Assert
    with pytest.raises(PublishLoadError, match="cannot be published"):
        publish_submission(SUBMISSION_ID, port=port, home=home)


def test_publish_submission_refuses_when_review_missing(
    tmp_path: Path,
) -> None:
    # Arrange
    home = tmp_path / "home"
    (ready_to_publish(home) / "review.json").unlink()
    port = LocalFilesystemLivePaperPort(home=home)
    # Act
    # Assert
    with pytest.raises(PublishLoadError, match="review.json"):
        publish_submission(SUBMISSION_ID, port=port, home=home)


def test_publish_submission_refuses_when_gate1_missing(
    tmp_path: Path,
) -> None:
    # Arrange
    home = tmp_path / "home"
    (ready_to_publish(home) / "gate1.json").unlink()
    port = LocalFilesystemLivePaperPort(home=home)
    # Act
    # Assert
    with pytest.raises(PublishLoadError, match="gate1.json"):
        publish_submission(SUBMISSION_ID, port=port, home=home)


def test_publish_submission_refuses_when_persistent_id_missing(
    tmp_path: Path,
) -> None:
    # Arrange
    home = tmp_path / "home"
    (ready_to_publish(home) / "persistent_id.json").unlink()
    port = LocalFilesystemLivePaperPort(home=home)
    # Act
    # Assert
    with pytest.raises(PublishLoadError, match="persistent_id.json"):
        publish_submission(SUBMISSION_ID, port=port, home=home)


# ----- publish_submission propagates port errors (no silent fallback) ------


class _BrokenLivePaperPort:
    def publish(self, bundle):  # noqa: ARG002
        raise RuntimeError("upstream down")


def test_publish_submission_propagates_port_runtime_errors(
    tmp_path: Path,
) -> None:
    # Arrange
    home = tmp_path / "home"
    ready_to_publish(home)
    port = _BrokenLivePaperPort()
    # Act
    # Assert
    with pytest.raises(RuntimeError, match="upstream down"):
        publish_submission(SUBMISSION_ID, port=port, home=home)
