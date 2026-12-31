"""Shared helpers for the journal's on-disk JSON records.

Every record lives under ``<home>/submissions/<submission_id>/``, where
``<home>`` is ``$SCITEX_AGENTIC_JOURNAL_HOME`` or ``~/.scitex/agentic-journal``
(the layout the legacy intake already uses). Records are written atomically
(temp file + rename) and hashed over canonical JSON so a record can be cited
by its hash.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import re
import shutil
import stat
import tempfile
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

#: Stands where a file has its size, so that a link never hashes like a file.
_LINK_MARK = (1 << 64) - 1

_SUBMISSION_ID_RE = re.compile(r"^aj-[0-9a-f]{16}$")


class RecordError(RuntimeError):
    """A record is missing, malformed, or an id is not a valid record id."""


class RecordNotFoundError(RecordError):
    """No record exists at the requested path."""


def journal_home(home: Path | None = None) -> Path:
    """Resolve the journal home directory (explicit > env > default)."""
    if home is not None:
        return Path(home)
    explicit = os.environ.get("SCITEX_AGENTIC_JOURNAL_HOME")
    if explicit:
        # Check before Path drops the leading dot in a literal ./~/ folder.
        path = Path(explicit)
        return (path.expanduser() if explicit.startswith("~") else path).resolve()
    return Path.home() / ".scitex" / "agentic-journal"


def is_submission_id(value: object) -> bool:
    """Check the shape of a contract submission ID without looking it up."""
    return isinstance(value, str) and _SUBMISSION_ID_RE.fullmatch(value) is not None


def submission_dir(submission_id: str, home: Path | None = None) -> Path:
    """Directory of one contract-based submission; validates the id shape."""
    if not is_submission_id(submission_id):
        raise RecordError(
            f"invalid submission id {submission_id!r}; expected 'aj-' + 16 hex digits"
        )
    return journal_home(home) / "submissions" / submission_id


def _generation(path: Path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    return info.st_dev, info.st_ino, info.st_ctime_ns, info.st_size


@contextmanager
def record_lock(
    record_dir: Path,
    *,
    busy_message: str | None = None,
    unchanged: tuple[Path, ...] = (),
    directory_only: bool = False,
) -> Iterator[None]:
    """Serialize read/check/write. Reject a replacement planned on stale inputs.

    Append and merge operations instead reload their inputs after acquisition.
    For author directories, lock the directory itself to avoid adding a file.
    """
    before = [_generation(p) for p in unchanged]
    record_dir.mkdir(parents=True, exist_ok=True)
    with ExitStack() as stack:
        if directory_only:
            fh = os.open(record_dir, os.O_RDONLY | os.O_DIRECTORY)
            stack.callback(os.close, fh)
        else:
            fh = stack.enter_context((record_dir / ".lock").open("a"))
        flags = fcntl.LOCK_EX
        if busy_message is not None:
            flags |= fcntl.LOCK_NB
        try:
            fcntl.flock(fh, flags)
        except BlockingIOError as exc:
            if busy_message is None:
                raise
            raise RecordError(busy_message) from exc
        try:
            if before != [_generation(p) for p in unchanged]:
                raise RecordError(
                    "Another writer changed the records. Read the latest version and retry."
                )
            yield
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


def canonical_json(obj: Any) -> bytes:
    """Deterministic JSON bytes used for hashing (sorted keys, no spaces)."""
    return json.dumps(
        obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def tree_sha256(root: Path) -> str:
    """sha256 over the names and contents of all files below ``root``.

    A link to something inside ``root`` counts by where it points. A link that
    leaves ``root`` raises :class:`RecordError`: what it shows can change without
    any change below ``root``.
    """
    root = Path(root)
    if not root.is_dir():
        raise RecordError(f"the folder {root} is missing")
    base = root.resolve()
    digest = hashlib.sha256()

    def add_name(path: Path, size: int) -> None:
        name = os.fsencode(path.relative_to(root).as_posix())
        digest.update(len(name).to_bytes(8, "big"))
        digest.update(name)
        digest.update(size.to_bytes(8, "big"))

    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            if not path.resolve().is_relative_to(base):
                raise RecordError(
                    f"{path} is a link to something outside {root}; "
                    "put the file itself into the folder"
                )
            target = os.fsencode(os.readlink(path))
            add_name(path, _LINK_MARK)
            digest.update(len(target).to_bytes(8, "big"))
            digest.update(target)
        elif path.is_file():
            add_name(path, path.stat().st_size)
            with path.open("rb") as fh:
                for chunk in iter(lambda: fh.read(1 << 20), b""):
                    digest.update(chunk)
    return digest.hexdigest()


def submission_sha256(bundle_dir: Path, project_dir: Path | None = None) -> str:
    """sha256 over the paper folder, and over a Clew project outside it."""
    bundle = Path(bundle_dir).resolve()
    digest = tree_sha256(bundle)
    if project_dir is not None:
        project = Path(project_dir).resolve()
        if not project.is_relative_to(bundle):
            digest = sha256_hex(canonical_json([digest, tree_sha256(project)]))
    return digest


def utcnow_iso(now: datetime | None = None) -> str:
    return (now or datetime.now(timezone.utc)).isoformat()


def record_temporaries(path: Path, *, pid_suffix: bool = False) -> list[Path]:
    """Find regular files left by this record's writer while holding its lock."""
    # Legacy write_record used a PID. mkstemp uses eight lowercase letters, digits
    # or underscores. Never mistake a directory or a link for a partial write.
    pattern = (
        rf"\.{re.escape(path.name)}\.tmp-[1-9][0-9]*"
        if pid_suffix
        else rf"\.{re.escape(path.stem)}-[a-z0-9_]{{8}}"
    )
    return [
        entry
        for entry in path.parent.iterdir()
        if re.fullmatch(pattern, entry.name) and stat.S_ISREG(entry.lstat().st_mode)
    ]


def write_text_atomic(
    path: Path, text: str, *, replace: bool = True, scratch: Path | None = None
) -> None:
    """Commit a record only after its complete serialized bytes are flushed."""
    scratch = scratch or path
    descriptor, name = tempfile.mkstemp(prefix=f".{scratch.stem}-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        if replace:
            os.replace(name, path)
        else:
            # Publish the complete file only if the destination is still absent.
            os.link(name, path)
        if hasattr(os, "O_DIRECTORY"):
            directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
    finally:
        Path(name).unlink(missing_ok=True)
    tidy_record(scratch, legacy=scratch == path)


def tidy_record(path: Path, *, legacy: bool = True) -> None:
    """Only after successful publication or verification, under the writer lock."""
    for pid in (False, True) if legacy else (False,):
        for partial in record_temporaries(path, pid_suffix=pid):
            partial.unlink(missing_ok=True)


def resume_copy(source: Path, stage: Path) -> None:
    """Continue only a genuine partial copy. Never remove unknown entries."""
    if stage.exists() or stage.is_symlink():
        _check_stage(stage, {p.relative_to(source): p for p in source.rglob("*")})
    shutil.copytree(source, stage, symlinks=True, dirs_exist_ok=True)


def _check_stage(stage: Path, sources: dict[Path, Path | bytes]) -> None:
    problem = RecordError(
        f"Keep {stage} intact and ask the journal administrator to compare it "
        "with the original files before retrying."
    )
    if stage.is_symlink() or (stage.exists() and not stage.is_dir()):
        raise problem
    for entry in stage.rglob("*"):
        original = sources.get(entry.relative_to(stage))
        if original is None:
            raise problem
        if isinstance(original, bytes):
            if (
                entry.is_symlink()
                or not entry.is_file()
                or entry.stat().st_nlink != 1
                or not original.startswith(entry.read_bytes())
            ):
                raise problem
            continue
        if entry.is_symlink() or original.is_symlink():
            raise problem
        if entry.is_dir() and original.is_dir():
            continue
        if not entry.is_file() or not original.is_file() or entry.stat().st_nlink != 1:
            raise problem
        with entry.open("rb") as partial, original.open("rb") as full:
            while chunk := partial.read(1 << 20):
                if full.read(len(chunk)) != chunk:
                    raise problem


def output_scratch(path: Path) -> Path:
    """Keep temporary names specific to this output, even in shared folders."""
    return path.with_name(
        "journal-output-" + sha256_hex(bytes(path.name, "utf-8")) + ".tmp"
    )


def save_output(
    path: Path,
    render: Callable[[], str],
    *,
    replace: bool = True,
    append: bool = False,
    reuse: bool = False,
) -> None:
    """Lock user-selected output without leaving a lock file in the user's folder."""
    with record_lock(
        path.parent, unchanged=() if append else (path,), directory_only=True
    ):
        scratch = output_scratch(path)
        if not replace and (path.exists() or path.is_symlink()):
            if path.is_file() and not path.is_symlink():
                tidy_record(scratch, legacy=False)
                if reuse and path.read_bytes() == render().encode("utf-8"):
                    return
            raise FileExistsError(
                f"{path} exists already. Inspect it or choose another destination."
            )
        text = render()
        if append and path.exists():
            previous = path.read_text(encoding="utf-8")
            if previous and not previous.endswith("\n"):
                previous += "\n"
            text = previous + text
        write_text_atomic(path, text, replace=replace, scratch=scratch)


def export_tree(
    out: Path, sources: dict[str, Path | bytes], *, empty=(), executable=False
) -> None:
    """Publish a private folder under its parent lock, reusing verified prefixes."""
    stage = out.with_name(
        ".journal-" + sha256_hex(bytes(out.name, "utf-8")) + ".staging"
    )
    expected = {
        Path(name): path.resolve() if isinstance(path, Path) else path
        for name, path in sources.items()
    }
    directories = {p for name in expected for p in name.parents if p != Path(".")}
    directories.update(Path(d) for d in empty)
    _check_stage(stage, {**expected, **{d: out.parent for d in directories}})
    stage.mkdir(mode=0o700, exist_ok=True)
    for directory in directories:
        (stage / directory).mkdir(mode=0o700, parents=True, exist_ok=True)
    for name, source in expected.items():
        target = stage / name
        if isinstance(source, bytes):
            target.write_bytes(source)
            target.chmod(0o600)
        else:
            shutil.copyfile(source, target)
            target.chmod(
                0o700 if executable and source.stat().st_mode & 0o100 else 0o600
            )
    if out.exists() or out.is_symlink():
        raise FileExistsError(f"{out} exists already. Choose another destination.")
    stage.rename(out)


def write_record(
    path: Path, payload: dict[str, Any], *, scratch: Path | None = None
) -> str:
    """Atomically write ``payload`` as pretty JSON; return its canonical sha256."""
    path.parent.mkdir(parents=True, exist_ok=True)
    # Preserve an occupied legacy temporary path, including directories and links.
    legacy = path.with_name(f".{path.name}.tmp-{os.getpid()}")
    if legacy.is_symlink() or (legacy.exists() and not legacy.is_file()):
        raise FileExistsError(f"Check the unexpected entry {legacy} before retrying")
    write_text_atomic(
        path,
        json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        scratch=scratch,
    )
    return sha256_hex(canonical_json(payload))


def persistent_id_for(payload: dict, submission_id: str) -> str | None:
    """Prefer the nested ID. Older records may omit the submission ID."""
    record = payload.get("record")
    nested = record if isinstance(record, dict) else {}
    for block in (payload, nested):
        if block.get("submission_id", submission_id) != submission_id:
            raise RecordError(f"expected submission_id {submission_id}")
    for block in (nested, payload):
        value = block.get("persistent_id")
        if isinstance(value, str) and value:
            return value
    return None


def read_submission_record(path: Path, submission_id: str) -> dict[str, Any]:
    """Read a saved record and check that it belongs to the requested submission."""
    record = read_record(path)
    if record.get("submission_id") != submission_id:
        raise RecordError(f"invalid {path}: expected submission_id {submission_id}")
    return record


def read_record(path: Path) -> dict[str, Any]:
    """Read a JSON record, raising :class:`RecordError` with the path on failure."""
    try:
        if not stat.S_ISREG(path.stat().st_mode):
            raise RecordError(f"record {path} is not a regular file")
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as e:
        raise RecordNotFoundError(f"record not found: {path}") from e
    except OSError as e:
        raise RecordError(f"cannot read record {path}: {e}") from e
    except UnicodeDecodeError as e:
        raise RecordError(f"record {path} is not valid UTF-8") from e
    except RecursionError as e:
        raise RecordError(f"record {path} contains too many nested levels") from e
    except ValueError as e:
        raise RecordError(f"record {path} is not valid JSON: {e}") from e
    if not isinstance(payload, dict):
        raise RecordError(f"record {path} must be a JSON object")
    return payload
