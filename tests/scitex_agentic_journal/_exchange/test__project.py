"""The authors' code reaches the reviewer only as committed, and without secrets."""

from __future__ import annotations

import random
import shutil
import string
import subprocess

import pytest
from scitex_agentic_journal._exchange import ExchangeError, prepare_inputs

pytestmark = pytest.mark.skipif(
    shutil.which("gitleaks") is None, reason="gitleaks is not installed"
)

LETTERS = string.ascii_letters + string.digits
#: Looks like a token and is none: made here, never issued.
FAKE = "ghp_" + "".join(random.Random(4).choices(LETTERS, k=36))
SECRET_LINE = f'token = "{FAKE}"\n'


@pytest.fixture
def desk(tmp_path):
    (tmp_path / "paper.pdf").write_bytes(b"%PDF-1.4 a paper")
    return tmp_path


def repository(desk, **files):
    """A repository with one commit of ``files`` (``__`` stands for a dot)."""
    repo = desk / "repo"
    repo.mkdir()
    for name, text in files.items():
        (repo / name.replace("__", ".")).write_text(text)
    git(repo, "init", "-q")
    commit(repo)
    return repo


def git(repo, *args):
    who = ["-c", "user.name=t", "-c", "user.email=t@example.org"]
    subprocess.run(["git", "-C", str(repo), *who, *args], check=True, capture_output=True)


def commit(repo):
    git(repo, "add", "-A", "-f")
    git(repo, "commit", "-q", "--no-verify", "-m", "one")


def prepare(desk, repo, **kw):
    return prepare_inputs(desk / "inputs", desk / "paper.pdf", project=repo, **kw)


def refusal(desk, repo):
    """What the refusal says; empty if the project was accepted."""
    try:
        prepare(desk, repo)
    except ExchangeError as exc:
        return str(exc)
    return ""


def test_only_committed_files_are_copied(desk):
    # Arrange
    repo = repository(desk, analyse__py="x = 1\n")
    (repo / "local.env").write_text(SECRET_LINE)
    # Act
    prepare(desk, repo)
    # Assert
    assert [p.name for p in (desk / "inputs/project").iterdir()] == ["analyse.py"]


def test_bytes_are_those_of_the_commit(desk):
    # Arrange
    repo = repository(desk, analyse__py="x = 1\n", empty__txt="", b__py="y = 2")
    # Act
    prepare(desk, repo)
    # Assert
    copied = {p.name: p.read_text() for p in (desk / "inputs/project").iterdir()}
    assert copied == {"analyse.py": "x = 1\n", "empty.txt": "", "b.py": "y = 2"}


@pytest.mark.parametrize(
    "extra",
    [
        {},
        {"__gitleaksignore": "a.py:github-pat:1\n"},
        {"__gitleaks__toml": "[allowlist]\npaths = ['.*']\n"},
    ],
    ids=["plain", "ignore file", "config file"],
)
def test_a_project_cannot_hide_its_secret(desk, extra):
    # Arrange
    repo = repository(desk, a__py=SECRET_LINE, **extra)
    # Act
    attempt = lambda: prepare(desk, repo)
    # Assert
    with pytest.raises(ExchangeError, match="a.py:github-pat:1"):
        attempt()


def test_a_comment_does_not_excuse_a_secret(desk):
    # Arrange
    repo = repository(desk, a__py=SECRET_LINE.strip() + "  # gitleaks:allow\n")
    # Act
    attempt = lambda: prepare(desk, repo)
    # Assert
    with pytest.raises(ExchangeError, match="a.py:github-pat:1"):
        attempt()


def test_the_message_does_not_show_the_secret(desk):
    # Arrange
    repo = repository(desk, a__py=SECRET_LINE)
    # Act
    said = refusal(desk, repo)
    # Assert
    assert (said != "", FAKE in said) == (True, False)


def test_a_refused_project_leaves_no_folder(desk):
    # Arrange
    repo = repository(desk, a__py=SECRET_LINE)
    # Act
    said = refusal(desk, repo)
    # Assert
    assert (said != "", (desk / "inputs").exists()) == (True, False)


def test_a_finding_somebody_looked_at_may_pass(desk):
    # Arrange
    repo = repository(desk, a__py=SECRET_LINE)
    # Act
    reading = prepare(desk, repo, accepted=["a.py:github-pat:1"])
    # Assert
    assert "project/a.py" in reading.files


def test_a_link_out_of_the_project_is_not_followed(desk):
    # Arrange
    repo = repository(desk, analyse__py="x = 1\n")
    (repo / "outside").symlink_to(desk / "paper.pdf")
    commit(repo)
    # Act
    reading = prepare(desk, repo)
    # Assert
    assert sorted(reading.files) == ["paper.pdf", "project/analyse.py"]


def test_no_program_of_the_project_runs(desk):
    # Arrange
    repo = repository(desk, analyse__py="x = 1\n", __gitattributes="*.py filter=own\n")
    git(repo, "config", "filter.own.smudge", f"touch {desk / 'ran'}; cat")
    # Act
    prepare(desk, repo)
    # Assert
    assert not (desk / "ran").exists()


def test_a_folder_without_git_is_refused(desk):
    # Arrange
    (desk / "plain").mkdir()
    # Act
    attempt = lambda: prepare(desk, desk / "plain")
    # Assert
    with pytest.raises(ExchangeError, match="no committed files"):
        attempt()


# EOF
