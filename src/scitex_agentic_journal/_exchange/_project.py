"""The authors' code for a reviewer: committed files only, scanned for secrets.

The project is not trusted. Files are read from git's object store, so no hook,
filter or script of the project runs. The scan cannot be switched off from
inside the project: gitleaks would otherwise obey a config file, an ignore file
or a comment that it finds there.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from collections.abc import Iterable
from pathlib import Path, PurePosixPath

from ._documents import ExchangeError

MAX_PROJECT_BYTES = 200 * 1024 * 1024
#: Files that steer gitleaks. They are left out of the reviewer's copy.
SCAN_CONTROLS = (".gitleaksignore", ".gitleaks.toml")
_OWN_CONFIG = 'title = "review inputs"\n[extend]\nuseDefault = true\n'
_LINK, _SUBMODULE = "120000", "160000"
_TIMEOUT_S = 600


def _git(project: Path, *args: str, stdin: bytes | None = None) -> bytes:
    # No lazy fetch: a prepared clone could name a program as its remote.
    env = {**os.environ, "GIT_NO_LAZY_FETCH": "1", "GIT_TERMINAL_PROMPT": "0"}
    try:
        return subprocess.run(
            ["git", "-C", str(project), *args],
            input=stdin,
            capture_output=True,
            check=True,
            timeout=_TIMEOUT_S,
            env=env,
        ).stdout
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        raise ExchangeError(f"{project}: no committed files could be read") from None


def _safe(name: str) -> bool:
    path = PurePosixPath(name)
    inner = {part.lower() for part in path.parts}
    return bool(path.parts) and not path.is_absolute() and not inner & {"..", ".git"}


def _committed(project: Path) -> list[tuple[str, str]]:
    """``(object id, path)`` of every regular file in the last commit."""
    rows, total = [], 0
    for line in _git(project, "ls-tree", "-r", "-l", "-z", "HEAD").split(b"\0"):
        if not line:
            continue
        head, name = line.split(b"\t", 1)
        mode, _, oid, size = head.decode().split()
        path = name.decode("utf-8", "surrogateescape")
        if mode in (_LINK, _SUBMODULE) or PurePosixPath(path).name in SCAN_CONTROLS:
            continue
        if not _safe(path):
            raise ExchangeError(f"{project}: the path {path!r} is not allowed")
        total += int(size)
        rows.append((oid, path))
    if not rows:
        raise ExchangeError(f"{project}: the last commit holds no files")
    if total > MAX_PROJECT_BYTES:
        raise ExchangeError(
            f"{project}: {total} bytes committed, at most {MAX_PROJECT_BYTES}"
        )
    return rows


def _write_files(project: Path, rows: list[tuple[str, str]], target: Path) -> None:
    stream = _git(
        project, "cat-file", "--batch", stdin="".join(f"{o}\n" for o, _ in rows).encode()
    )
    at = 0
    for oid, name in rows:
        end = stream.index(b"\n", at)
        found, kind, size = stream[at:end].decode().split()
        if (found, kind) != (oid, "blob"):
            raise ExchangeError(f"{project}: {name} could not be read")
        at = end + 1 + int(size)
        path = target / name
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        path.write_bytes(stream[end + 1 : at])
        path.chmod(0o600)
        at += 1  # the newline after each object


def find_secrets(folder: Path) -> list[str]:
    """``path:rule:line`` of everything that looks like a secret, never its value."""
    if shutil.which("gitleaks") is None:
        raise ExchangeError("gitleaks is not installed; the project cannot be scanned")
    with tempfile.TemporaryDirectory() as scratch:
        config, report = Path(scratch) / "own.toml", Path(scratch) / "found.json"
        config.write_text(_OWN_CONFIG, encoding="utf-8")
        done = subprocess.run(
            [
                "gitleaks", "dir", ".", "--no-banner", "--redact=100",
                "--config", str(config), "--ignore-gitleaks-allow",
                "--gitleaks-ignore-path", scratch, "--max-archive-depth", "3",
                "--report-format", "json", "--report-path", str(report),
            ],
            cwd=folder,
            capture_output=True,
            timeout=_TIMEOUT_S,
        )  # fmt: skip
        if done.returncode not in (0, 1) or not report.is_file():
            raise ExchangeError("gitleaks did not finish; the project was not scanned")
        rows = json.loads(report.read_text(encoding="utf-8")) or []
    return sorted({f"{r['File']}:{r['RuleID']}:{r['StartLine']}" for r in rows})


def copy_project(project: Path, target: Path, accepted: Iterable[str] = ()) -> str:
    """Copy the last commit of ``project`` to ``target``; return the commit.

    Refused if anything looks like a secret. ``accepted`` names findings that a
    person has looked at, as ``find_secrets`` writes them.
    """
    commit = _git(project, "rev-parse", "HEAD").decode().strip()
    _write_files(project, _committed(project), target)
    found = [f for f in find_secrets(target) if f not in set(accepted)]
    if found:
        raise ExchangeError(
            "the project may hold secrets; nothing was written:\n"
            + "\n".join(f"  {f}" for f in found)
        )
    return commit


# EOF
