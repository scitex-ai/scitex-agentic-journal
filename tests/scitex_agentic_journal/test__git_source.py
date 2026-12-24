"""Cloning a submitted repository: limits, cleanup, nothing checked out.

Real git on throwaway local repositories; no network.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from scitex_agentic_journal._admission._checks import checkout_repository
from scitex_agentic_journal._admission._proc import child_env
from scitex_agentic_journal._git_source import GitSourceError, clone_source, run_git

ROOMY = 64 << 20


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A repository holding one incompressible 3 MB file."""
    path = tmp_path / "source"
    git = ["git", "-c", "user.name=f", "-c", "user.email=f@example.invalid"]
    subprocess.run([*git, "init", "-q", str(path)], check=True)
    (path / "blob.bin").write_bytes(os.urandom(3 << 20))
    subprocess.run([*git, "-C", str(path), "add", "."], check=True)
    subprocess.run([*git, "-C", str(path), "commit", "-q", "-m", "one"], check=True)
    return path


@pytest.fixture
def stuck_url(tmp_path: Path) -> str:
    """A repository whose HEAD is a pipe: git's helper process waits for ever."""
    path = tmp_path / "stuck.git"
    (path / "objects").mkdir(parents=True)
    (path / "refs").mkdir()
    os.mkfifo(path / "HEAD")
    return f"file://{path}"


def _clone(url: str, dest: Path, home: Path, **limits) -> dict[str, str]:
    given = {"timeout_s": 60.0, "max_bytes": ROOMY, **limits}
    return clone_source(url, dest, env=child_env(home), allow_local=True, **given)


def _running_with(text: str) -> list[str]:
    """Command lines of running processes that mention ``text``."""
    found = []
    for entry in Path("/proc").glob("[0-9]*/cmdline"):
        try:
            line = entry.read_bytes().replace(b"\0", b" ").decode("utf-8", "replace")
        except OSError:
            continue
        if text in line:
            found.append(line)
    return found


def _raised(error: type[Exception], call) -> Exception:
    """The exception ``call`` ends with; the test fails if it ends without one."""
    with pytest.raises(error) as caught:
        call()
    return caught.value


def test_clone_has_no_checked_out_files(tmp_path, repo):
    # Arrange
    dest = tmp_path / "clone"
    # Act
    _clone(f"file://{repo}", dest, tmp_path / "home")
    # Assert
    assert [p.name for p in dest.iterdir()] == [".git"]


def test_clone_installs_no_hooks_from_a_template(tmp_path, repo):
    # Arrange
    dest = tmp_path / "clone"
    # Act
    _clone(f"file://{repo}", dest, tmp_path / "home")
    # Assert
    assert not (dest / ".git" / "hooks").exists()


def test_clone_over_the_size_limit_is_refused(tmp_path, repo):
    # Arrange
    dest = tmp_path / "clone"
    # Act
    call = lambda: _clone(f"file://{repo}", dest, tmp_path / "home", max_bytes=1 << 20)
    # Assert
    with pytest.raises(GitSourceError, match="repository is too large"):
        call()


def test_clone_over_the_size_limit_leaves_nothing(tmp_path, repo):
    # Arrange
    dest = tmp_path / "clone"
    # Act
    _raised(
        GitSourceError,
        lambda: _clone(f"file://{repo}", dest, tmp_path / "home", max_bytes=1 << 20),
    )
    # Assert
    assert not dest.exists()


def test_size_limit_stops_git_while_it_is_still_running(tmp_path):
    # Arrange
    dest = tmp_path / "growing"
    dest.mkdir()
    writer = f"!head -c 3000000 /dev/zero > {dest}/f; sleep 60"
    # Act
    call = lambda: run_git(
        ["-c", f"alias.grow={writer}", "grow"],
        dest,
        env=child_env(tmp_path / "home"),
        timeout_s=50.0,
        max_bytes=1 << 20,
    )
    # Assert
    with pytest.raises(GitSourceError, match="repository is too large"):
        call()


def test_clone_that_hangs_is_stopped_at_the_time_limit(tmp_path, stuck_url):
    # Arrange
    dest = tmp_path / "clone"
    # Act
    call = lambda: _clone(stuck_url, dest, tmp_path / "home", timeout_s=2.0)
    # Assert
    with pytest.raises(GitSourceError, match="git timed out"):
        call()


def test_time_limit_ends_the_helpers_of_git_too(tmp_path, stuck_url):
    # Arrange
    dest = tmp_path / "clone"
    # Act
    _raised(
        GitSourceError,
        lambda: _clone(stuck_url, dest, tmp_path / "home", timeout_s=2.0),
    )
    # Assert
    assert _running_with(stuck_url.removeprefix("file://")) == []


def test_time_limit_leaves_no_clone(tmp_path, stuck_url):
    # Arrange
    dest = tmp_path / "clone"
    # Act
    _raised(
        GitSourceError,
        lambda: _clone(stuck_url, dest, tmp_path / "home", timeout_s=2.0),
    )
    # Assert
    assert not dest.exists()


def test_failure_does_not_name_the_clone_directory(tmp_path):
    # Arrange
    blocked = tmp_path / "a-file"
    blocked.write_text("")
    # Act
    error = _raised(
        GitSourceError,
        lambda: _clone(f"file://{tmp_path}/none", blocked / "clone", tmp_path / "home"),
    )
    # Assert
    assert str(blocked / "clone") not in str(error)


def _admission_checkout(tmp_path: Path, repo: Path, **limits):
    commit = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    manifest = {"repository": {"url": str(repo), "commit": commit}}
    env = child_env(tmp_path / "home")
    dest = tmp_path / "checkout"
    return checkout_repository(manifest, dest, env=env, allow_local=True, **limits)


def test_admission_checks_out_the_files_of_the_commit(tmp_path, repo):
    # Arrange
    source = repo
    # Act
    _, project = _admission_checkout(tmp_path, source)
    # Assert
    assert (project / "blob.bin").stat().st_size == 3 << 20


def test_admission_counts_history_and_files_against_the_size_limit(tmp_path, repo):
    # Arrange
    four_mb = 4 << 20
    # Act
    outcome, _ = _admission_checkout(tmp_path, repo, max_bytes=four_mb)
    # Assert
    assert "repository is too large" in outcome["reason"]


def test_admission_over_the_size_limit_leaves_nothing(tmp_path, repo):
    # Arrange
    four_mb = 4 << 20
    # Act
    _admission_checkout(tmp_path, repo, max_bytes=four_mb)
    # Assert
    assert not (tmp_path / "checkout").exists()
