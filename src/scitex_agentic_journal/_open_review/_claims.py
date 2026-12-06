"""Claim ids of a Live Paper, read from its bundle's ``claims.json``."""

from __future__ import annotations

import json
from pathlib import Path

#: Where a project keeps its Live Paper bundle, most specific first (the same
#: order as the Live Paper app's ``BUNDLE_LOCATIONS``).
BUNDLE_LOCATIONS = ("data/live_paper/bundle", "data/live_paper/built", ".")


def _items(data):
    claims = data.get("claims", data) if isinstance(data, dict) else data
    if isinstance(claims, dict):
        return [(str(k), v) for k, v in claims.items()]
    if isinstance(claims, list):
        return [
            (str(c.get("id") or c.get("claim_id") or ""), c)
            for c in claims
            if isinstance(c, dict)
        ]
    return []


def _text(body) -> str:
    if isinstance(body, dict):
        for key in ("text", "statement", "claim_value", "label", "context", "value"):
            if body.get(key):
                return " ".join(str(body[key]).split())[:160]
    return ""


def parse_claims(data) -> dict:
    """``{claim id: short text}`` from parsed ``claims.json`` content.

    Accepts the shapes in use: ``{"claims": {id: {...}}}``,
    ``{"claims": [{"id": ...}, ...]}`` or the bare dict/list.
    """
    return {claim_id: _text(body) for claim_id, body in _items(data) if claim_id}


def find_claims_file(root) -> Path | None:
    """The bundle's ``claims.json`` under project ``root``, or ``None``.

    A file reached through a link out of ``root`` is ignored.
    """
    try:
        base = Path(root).resolve()
    except (OSError, TypeError, ValueError):
        return None
    for location in BUNDLE_LOCATIONS:
        candidate = (base / location / "claims.json").resolve()
        if candidate.is_file() and candidate.is_relative_to(base):
            return candidate
    return None


def read_claims(root) -> dict:
    """``{claim id: short text}`` of the Live Paper under project ``root``.

    A missing or unreadable file gives ``{}``: such a paper takes untagged
    tickets only.
    """
    path = find_claims_file(root)
    if path is None:
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return parse_claims(data)


# EOF
