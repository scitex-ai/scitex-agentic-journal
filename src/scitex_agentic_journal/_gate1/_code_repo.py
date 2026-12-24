"""Code-repository cloneability — gate-1 structural check.

This module implements :func:`clone_code_repo` (explicit destination) and
its context-manager helper :func:`cloned_code_repo` (auto-tempdir). Both
run the real ``git`` binary (:mod:`scitex_agentic_journal._git_source`); we do not
embed any pure-Python git, do not mock the subprocess call in CI, and do
not silently fall back.

The production path is what the CLI orchestrator (M1, issue #5) will
also call from inside the submission gate to materialise the author's
code repo for downstream gates and AI review.

References
----------
- ``git clone --depth N`` (shallow clone)
  https://git-scm.com/docs/git-clone#Documentation/git-clone.txt---depthltdepthgt
"""

from __future__ import annotations

import shutil
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Iterator

from scitex_agentic_journal._gate1._errors import GateFailure
from scitex_agentic_journal._git_source import GitSourceError, clone_source, run_git
from scitex_agentic_journal._netpolicy import GitTooOldError, OutboundBlockedError

DEFAULT_CLONE_DEPTH: Final[int] = 1
"""Shallow clone by default — we only need HEAD for the structural gate."""

DEFAULT_CLONE_TIMEOUT_S: Final[float] = 60.0
"""Fail loud on slowness; the gate must not hang the pipeline."""

DEFAULT_CLONE_MAX_BYTES: Final[int] = 512 << 20
"""Largest clone on disk (512 MB)."""


@dataclass(frozen=True)
class ClonedRepo:
    """A successfully cloned code repository on local disk.

    Attributes
    ----------
    repo_url :
        The URL we cloned from (verbatim, as the author submitted it).
    path :
        Absolute path of the clone. It has no checked-out files.
    head_commit :
        Full 40-char commit hash at ``HEAD``.
    head_subject :
        First line of the ``HEAD`` commit message (subject).
    """

    repo_url: str
    path: Path
    head_commit: str
    head_subject: str


def clone_code_repo(
    repo_url: str,
    destination: Path,
    *,
    depth: int = DEFAULT_CLONE_DEPTH,
    ref: str | None = None,
    timeout_s: float = DEFAULT_CLONE_TIMEOUT_S,
    allow_local: bool = False,
    max_bytes: int = DEFAULT_CLONE_MAX_BYTES,
) -> ClonedRepo:
    """Shallow-clone ``repo_url`` into ``destination`` via real ``git``.

    Parameters
    ----------
    repo_url :
        A public ``https://`` URL without credentials, checked as in
        admission (:func:`scitex_agentic_journal._netpolicy.git_source_policy`).
    destination :
        Target directory. **Must not already exist** — we refuse to
        clobber an existing path. We create it.
    depth :
        ``git clone --depth N``. ``0`` means full history; default ``1``.
    ref :
        Optional branch / tag to check out. Passed via ``--branch``.
        Note: ``git clone --depth N --branch <commit-sha>`` does not
        work; for a pinned commit, use ``depth=0`` and a separate
        ``checkout`` (out of scope for this gate).
    timeout_s :
        Subprocess timeout.
    allow_local :
        Also accept paths and ``file://`` (operator-run local journals).
    max_bytes :
        Largest clone on disk; git is stopped when it writes more.

    Returns
    -------
    ClonedRepo

    Raises
    ------
    GateFailure
        On empty URL, missing ``git`` binary, pre-existing destination,
        clone failure, timeout or size. Loud, structured, actionable.
    """
    url = (repo_url or "").strip()
    if not url:
        raise GateFailure(
            check="code_repo",
            reason="empty repository url",
            detail="submission bundle did not provide a code repository url",
        )

    if shutil.which("git") is None:
        raise GateFailure(
            check="code_repo",
            reason="git binary not on PATH",
            detail=(
                "scitex-agentic-journal requires the system git client; "
                "install it (e.g. apt-get install git)"
            ),
        )

    destination = Path(destination)
    if destination.exists():
        raise GateFailure(
            check="code_repo",
            reason="destination already exists",
            detail=(
                f"{destination} already exists; refusing to clobber it. "
                "Use a fresh temp dir or remove the existing path."
            ),
        )

    options = ["--no-tags", "--single-branch"]
    if depth and depth > 0:
        options += ["--depth", str(depth)]
    if ref:
        options += ["--branch", ref]

    # Imported here: the admission package itself imports this one.
    from scitex_agentic_journal._admission._proc import child_env

    with tempfile.TemporaryDirectory(prefix="scitex-aj-git-home-") as home:
        try:
            env = clone_source(
                url,
                destination,
                env=child_env(Path(home)),
                timeout_s=timeout_s,
                max_bytes=max_bytes,
                options=options,
                allow_local=allow_local,
            )
        except OutboundBlockedError as exc:
            raise GateFailure(
                check="code_repo",
                reason="repository url not accepted",
                detail=(
                    f"{url!r}: give the https:// address of a public repository, "
                    "without credentials or a port"
                ),
            ) from exc
        except GitTooOldError as exc:
            raise GateFailure(
                check="code_repo", reason="git is too old", detail=str(exc)
            ) from exc
        except GitSourceError as exc:
            raise GateFailure(
                check="code_repo",
                reason=exc.reason,
                detail=f"cloning {url}: {exc.detail}",
            ) from exc
        head_commit, head_subject = _read_head(
            destination, url=url, env=env, max_bytes=max_bytes
        )
    return ClonedRepo(
        repo_url=url,
        path=destination.resolve(),
        head_commit=head_commit,
        head_subject=head_subject,
    )


@contextmanager
def cloned_code_repo(
    repo_url: str,
    *,
    depth: int = DEFAULT_CLONE_DEPTH,
    ref: str | None = None,
    timeout_s: float = DEFAULT_CLONE_TIMEOUT_S,
    allow_local: bool = False,
    max_bytes: int = DEFAULT_CLONE_MAX_BYTES,
) -> Iterator[ClonedRepo]:
    """Clone into a tempdir, yield the :class:`ClonedRepo`, then clean up.

    The CLI orchestrator will use this so the downstream gates see a
    real on-disk repo without the caller having to manage cleanup.
    """
    tmp = Path(tempfile.mkdtemp(prefix="scitex-aj-clone-"))
    # The clone wants an empty target, so use a child path.
    target = tmp / "repo"
    try:
        yield clone_code_repo(
            repo_url,
            target,
            depth=depth,
            ref=ref,
            timeout_s=timeout_s,
            allow_local=allow_local,
            max_bytes=max_bytes,
        )
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _read_head(
    repo_path: Path, *, url: str, env: dict[str, str], max_bytes: int
) -> tuple[str, str]:
    """Return (full commit hash, subject line) of HEAD via real ``git``."""
    try:
        out = run_git(
            ["-C", str(repo_path), "log", "-1", "--no-show-signature", "--format=%H%n%s"],
            repo_path,
            env=env,
            timeout_s=10.0,
            max_bytes=max_bytes,
        )
    except GitSourceError as exc:
        raise GateFailure(
            check="code_repo",
            reason="cloned repo has no readable HEAD",
            detail=f"{url}: {exc}",
        ) from exc
    lines = out.splitlines()
    if not lines or len(lines[0]) != 40:
        raise GateFailure(
            check="code_repo",
            reason="cloned repo HEAD shape unexpected",
            detail=f"git log output: {out[:200]!r}",
        )
    return lines[0], lines[1] if len(lines) > 1 else ""
