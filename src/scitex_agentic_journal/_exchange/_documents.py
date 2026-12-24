"""The three files of a review exchange, and the input of the next round."""

from __future__ import annotations

import json
from pathlib import Path

REPORT = "paper-review/0.2"
ANSWERS = "paper-review-answers/0.1"
VERDICTS = "paper-review-verdicts/0.1"

#: Format -> (the list it must hold, the fields every row must have).
_ROWS = {
    REPORT: ("findings", ("id", "title", "severity", "problem", "suggestion")),
    ANSWERS: ("answers", ("id", "answer")),
    VERDICTS: ("verdicts", ("id", "verdict", "reason")),
}

_CHOICES = {
    "severity": {"fatal", "major", "minor"},
    "answer": {"changed", "not changed", "not answered"},
    "verdict": {"resolved", "not resolved", "withdrawn"},
}


class ExchangeError(Exception):
    """A file or a post that the exchange refuses, with the reason."""


def check_document(data, expected: str) -> dict:
    """``data`` if it is a complete document of format ``expected``."""
    found = data.get("format") if isinstance(data, dict) else None
    if found != expected:
        raise ExchangeError(f"expected format {expected!r}, found {found!r}")
    rows_key, fields = _ROWS[expected]
    rows = data.get(rows_key)
    if not isinstance(rows, list):
        raise ExchangeError(f"{rows_key} is missing")
    seen = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ExchangeError(f"{rows_key}: a row is not an object")
        name = row.get("id") or "a row without id"
        gaps = [f for f in fields if not row.get(f)]
        if gaps:
            raise ExchangeError(f"{name}: missing {', '.join(gaps)}")
        for field, allowed in _CHOICES.items():
            if field in fields and row[field] not in allowed:
                raise ExchangeError(f"{name}: {field} is {row[field]!r}")
        if name in seen:
            raise ExchangeError(f"{name}: the id is used twice")
        seen.add(name)
    if expected != REPORT and not isinstance(data.get("round"), int):
        raise ExchangeError("round is missing")
    return data


def load_document(path, expected: str) -> dict:
    """Read and check one file of the exchange."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except ValueError as exc:
        raise ExchangeError(f"{path} is not JSON: {exc}") from None
    return check_document(data, expected)


def new_findings(verdicts: dict) -> list:
    """This round's new findings, their ids extended by the round (``N1.2``).

    The reviewer starts at N1 in every round; without the round, a later N1
    would be taken for the earlier one.
    """
    rows = verdicts.get("new_findings") or []
    return [{**f, "id": f"{f['id']}.{verdicts['round']}"} for f in rows]


def next_review(previous: dict, verdicts: dict) -> dict:
    """The reviewer's input for the next round: what is still open.

    Unsettled findings keep their id and gain ``still_missing``; the new
    findings of this round follow.
    """
    unsettled = {
        v["id"]: v.get("still_missing", "")
        for v in verdicts["verdicts"]
        if v["verdict"] == "not resolved"
    }
    kept = [
        {**f, "still_missing": unsettled[f["id"]]}
        for f in previous["findings"]
        if f["id"] in unsettled
    ]
    return {**previous, "findings": kept + new_findings(verdicts)}


# EOF
