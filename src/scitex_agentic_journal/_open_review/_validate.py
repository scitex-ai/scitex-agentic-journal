"""Input checks: text fields, ticket type, claim ids, commit shas."""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping

from ._errors import ReviewError, invalid
from ._vocab import CLAIM_MAX, TYPES, VIAS

_SHA = re.compile(r"^[0-9a-fA-F]{7,40}$")
_CLAIM_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:/-]*$")


def clean_text(value, limit: int, field: str) -> str:
    """``value`` stripped; 400 if empty or longer than ``limit``."""
    text = (value or "").strip()
    if not text:
        raise invalid(f"{field} is required")
    if len(text) > limit:
        raise invalid(f"{field} is longer than {limit} characters")
    return text


def check_kind(kind: str) -> str:
    if kind not in TYPES:
        raise invalid(f"type must be one of {', '.join(TYPES)}")
    return kind


def check_via(via: str) -> str:
    """A programming error (not a user error) if ``via`` is unknown."""
    if via not in VIAS:
        raise ValueError(f"via must be one of {VIAS}")
    return via


def _unknown_claim() -> ReviewError:
    return ReviewError(400, "hub.unknown_claim", "not a claim of this paper")


def check_claim(claim: str, claims: Callable[[], Mapping[str, str]]) -> str:
    """``claim`` if it is a claim id of the paper, ``""`` if none was given.

    ``claims`` is called only for a well-formed id, so a paper's claims file
    is not read for an empty or malformed value.
    """
    claim = (claim or "").strip()
    if not claim:
        return ""
    if len(claim) > CLAIM_MAX or not _CLAIM_ID.match(claim):
        raise _unknown_claim()
    if claim not in claims():
        raise _unknown_claim()
    return claim


def is_sha(value: str) -> bool:
    return bool(_SHA.match(value or ""))


def check_commit(sha: str, resolve: Callable[[str], str | None]) -> str:
    """The full lower-case sha of ``sha`` in the paper's repository, else 400.

    ``resolve`` is the host's lookup (``None`` when the commit is absent).
    """
    sha = (sha or "").strip()
    if not is_sha(sha):
        raise ReviewError(400, "hub.unknown_commit", "not a commit sha")
    full = (resolve(sha) or "").strip()
    if not is_sha(full):
        raise ReviewError(400, "hub.unknown_commit", "commit not found in this project")
    return full.lower()


# EOF
