"""Load + validate ``<bundle>/bundle.yaml`` into a :class:`Submission`.

Schema-strict by design: every gate-1 input is required, and the
loader raises :class:`SubmissionLoadError` with an actionable message
on every malformed-manifest path. No silent defaults beyond
``clew_project_path`` falling back to the bundle root.
"""

from __future__ import annotations

import stat
from pathlib import Path
from typing import Any

import yaml

from scitex_agentic_journal._submit._types import Submission

MANIFEST_FILENAME = "bundle.yaml"
"""Canonical filename for the submission manifest inside a bundle."""

_FIELD_GUIDANCE = {
    "orcid_id": "Enter your ORCID iD, including the hyphens.",
    "code_repo_url": "Enter the repository URL for your code.",
}


class SubmissionLoadError(Exception):
    """Bundle / manifest is missing, unparseable, or under-specified."""


def _read_manifest(path: Path) -> str:
    try:
        if not stat.S_ISREG(path.stat().st_mode):
            raise SubmissionLoadError(f"manifest {path} must be a regular file.")
        return path.read_text(encoding="utf-8")
    except FileNotFoundError as e:
        raise SubmissionLoadError(
            f"bundle is missing the {MANIFEST_FILENAME} manifest: {path}"
        ) from e
    except UnicodeDecodeError as e:
        raise SubmissionLoadError(
            f"Cannot decode {path}. Save the manifest as UTF-8 and retry."
        ) from e
    except OSError as e:
        raise SubmissionLoadError(f"Cannot read {path}: {e.strerror}") from e


def _read_yaml_text(text: str, manifest_path: Path) -> dict[str, Any]:
    try:
        payload = yaml.safe_load(text)
    except yaml.YAMLError as e:
        mark = getattr(e, "problem_mark", None)
        location = ""
        if mark is not None:
            location = f" at line {mark.line + 1}, column {mark.column + 1}"
        raise SubmissionLoadError(
            f"manifest {manifest_path} is not valid YAML{location}. "
            "Check the syntax and use spaces for indentation."
        ) from e
    except (ValueError, OverflowError) as e:
        raise SubmissionLoadError(
            f"Cannot read a value in {manifest_path}. Check dates and numbers "
            "or quote values intended as text."
        ) from e
    if payload is None:
        raise SubmissionLoadError(
            f"manifest {manifest_path} is empty — expected at least "
            f"`orcid_id:` and `code_repo_url:`."
        )
    if not isinstance(payload, dict):
        raise SubmissionLoadError(
            f"manifest {manifest_path} must be a YAML mapping at the "
            f"top level; got {type(payload).__name__}."
        )
    return payload


def _require_string(payload: dict[str, Any], key: str, manifest_path: Path) -> str:
    if key not in payload:
        raise SubmissionLoadError(
            f"manifest {manifest_path} is missing required key {key!r}. "
            f"{_FIELD_GUIDANCE[key]}"
        )
    value = payload[key]
    if not isinstance(value, str) or not value.strip():
        raise SubmissionLoadError(
            f"manifest {manifest_path} key {key!r} must be a non-empty "
            f"string. {_FIELD_GUIDANCE[key]}"
        )
    return value.strip()


def _resolve_clew_project_dir(
    payload: dict[str, Any], bundle_dir: Path, manifest_path: Path
) -> Path:
    if "clew_project_path" not in payload:
        return bundle_dir
    raw = payload["clew_project_path"]
    if not isinstance(raw, str) or not raw.strip():
        raise SubmissionLoadError(
            f"manifest {manifest_path} key 'clew_project_path' must be "
            "a non-empty string when present. Enter the Clew project folder. "
            'Omit the key or set it to "." to start in the bundle folder.'
        )
    candidate = Path(raw)
    if not candidate.is_absolute():
        candidate = (bundle_dir / candidate).resolve()
    return candidate


def load_submission(bundle_dir: Path | str) -> Submission:
    """Parse ``<bundle_dir>/bundle.yaml`` into a :class:`Submission`.

    Parameters
    ----------
    bundle_dir :
        Path to a directory containing a ``bundle.yaml`` manifest.

    Returns
    -------
    Submission
        Frozen dataclass with resolved absolute paths.

    Raises
    ------
    SubmissionLoadError
        - bundle_dir does not exist or is not a directory.
        - manifest is missing, unreadable, not UTF-8, empty, invalid YAML,
          not a mapping, or missing a required key.
        - `clew_project_path` is set to a non-string / empty value.

    Notes
    -----
    The loader does not validate the *values* — it only enforces the
    schema. ``verify_orcid`` raises on a malformed ORCID id;
    ``cloned_code_repo`` raises on an unreachable URL; ``verify_clew_dag``
    raises on a bundle that lacks a ``.clew/`` marker. Errors surface
    at gate execution time with the proper structured ``GateFailure``.
    """
    root = Path(bundle_dir).expanduser().resolve()
    if not root.exists():
        raise SubmissionLoadError(
            f"bundle directory does not exist: {root}"
        )
    if not root.is_dir():
        raise SubmissionLoadError(
            f"bundle path is not a directory: {root}"
        )
    manifest_path = root / MANIFEST_FILENAME
    payload = _read_yaml_text(_read_manifest(manifest_path), manifest_path)
    return Submission(
        bundle_dir=root,
        orcid_id=_require_string(payload, "orcid_id", manifest_path),
        code_repo_url=_require_string(payload, "code_repo_url", manifest_path),
        clew_project_dir=_resolve_clew_project_dir(payload, root, manifest_path),
    )
