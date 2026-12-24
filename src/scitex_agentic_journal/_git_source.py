"""The one way this package clones a repository that a submission names.

Web intake, ``submit`` and ``admission evaluate`` all come through
:func:`clone_source`. The address passes
:func:`scitex_agentic_journal._netpolicy.git_source_policy` first; git then
runs without a checkout, submodules or templates, in its own process group,
with a time limit and a limit on what it may write.
"""

from __future__ import annotations

import shutil
from collections.abc import Sequence
from pathlib import Path
from typing import Final

from scitex_agentic_journal._netpolicy import git_source_policy

DISK_POLL_S: Final[float] = 0.25
_REASON_CHARS: Final[int] = 400


class GitSourceError(RuntimeError):
    """git did not finish; ``reason`` is one short phrase, ``detail`` explains it."""

    def __init__(self, reason: str, detail: str) -> None:
        self.reason, self.detail = reason, detail
        super().__init__(f"{reason}: {detail}" if detail else reason)


def run_git(
    args: Sequence[str],
    dest: Path,
    *,
    env: dict[str, str],
    timeout_s: float,
    max_bytes: int,
) -> str:
    """Run git and return its output; on any failure remove ``dest`` and raise.

    ``dest`` is watched while git runs and measured once more afterwards. At
    either limit the whole process group is killed, helpers included.
    """
    # Imported here: the admission package itself imports this module.
    from scitex_agentic_journal._admission._sandbox_proc import dir_bytes, run_limited

    problem = None
    try:
        done = run_limited(
            [git_executable(env), *args],
            env=env,
            timeout_s=timeout_s,
            watch=(dest, max_bytes, DISK_POLL_S),
        )
        if done["disk_exceeded"] or dir_bytes(dest) > max_bytes:
            problem = GitSourceError(
                "repository is too large",
                f"more than {max_bytes / (1 << 20):.0f} MB on disk",
            )
        elif done["timed_out"]:
            problem = GitSourceError("git timed out", f"after {timeout_s:.1f}s")
        elif done["exit_code"] != 0:
            said = done["stderr"].strip().replace(str(dest), "the clone directory")
            said = said[-_REASON_CHARS:] or "<empty stderr>"
            problem = GitSourceError("git failed", f"exit {done['exit_code']}: {said}")
        else:
            return done["stdout"]
    except BaseException:
        shutil.rmtree(dest, ignore_errors=True)
        raise
    shutil.rmtree(dest, ignore_errors=True)
    raise problem


def git_executable(env: dict[str, str]) -> str:
    """The git found on the child's own PATH, so that the checked one runs."""
    found = shutil.which("git", path=env.get("PATH"))
    if found is None:
        raise GitSourceError("git is not installed", f"not on {env.get('PATH')}")
    return found


def clone_source(
    url: str,
    dest: Path,
    *,
    env: dict[str, str],
    timeout_s: float,
    max_bytes: int,
    options: Sequence[str] = (),
    allow_local: bool = False,
) -> dict[str, str]:
    """Clone ``url`` into the new directory ``dest``, without a checkout.

    ``options`` are further ``git clone`` options of the caller, never text of
    a submission. Returns the environment for later git calls on ``dest``.

    Raises
    ------
    OutboundBlockedError, GitTooOldError
        The address or the installed git is refused; nothing was started.
    GitSourceError
        git failed or met a limit; ``dest`` is removed.
    """
    pin, git_env = git_source_policy(
        url, allow_local=allow_local, git=git_executable(env)
    )
    env = {**env, **git_env}
    run_git(
        [
            *pin,
            "clone",
            "--quiet",
            "--no-checkout",
            "--no-recurse-submodules",
            "--template=",
            *options,
            "--",
            url,
            str(dest),
        ],
        dest,
        env=env,
        timeout_s=timeout_s,
        max_bytes=max_bytes,
    )
    return env
