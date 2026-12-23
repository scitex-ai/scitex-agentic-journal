"""What to post for a report, answers or verdicts, decided without any network.

A finding's ticket is recognised by its id at the end of the title, ``(F5)``;
a reply by its first line, which names its kind and round. So a plan made
again from the same files leaves out what is already there.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ._documents import ExchangeError

#: Number of "not resolved" verdicts after which a person has to decide.
MAX_ROUNDS = 2
NEEDS_A_PERSON = "**Needs a person.**"
_FINDING_ID = re.compile(r"\(([A-Z]\d+(?:\.\d+)?)\)$")


@dataclass(frozen=True)
class Action:
    """One post: open a ticket, or reply (and then perhaps resolve it)."""

    kind: str  # "open" or "reply"
    finding: str
    body: str
    title: str = ""
    claim: str = ""
    ticket: str = ""
    commit: str = ""
    resolve: bool = False
    #: Account that has to make this post ("" = any).
    must_be: str = ""
    #: Account that must not make this post ("" = none).
    must_not_be: str = ""


def _marker(finding_id: str) -> str:
    return f"({finding_id})"


def tickets_by_finding(tickets) -> dict:
    """``{finding id: ticket}`` from the ids at the end of the titles."""
    out = {}
    for ticket in tickets:
        match = _FINDING_ID.search(ticket["title"])
        if match is None:
            continue
        name = match.group(1)
        if name in out:
            raise ExchangeError(f"{name}: two tickets, {out[name]['id']} and {ticket['id']}")
        out[name] = ticket
    return out


def _section(title: str, text) -> str:
    return f"## {title}\n\n{text}\n" if text else ""


def _bullets(items) -> str:
    return "\n".join(f"- {item}" for item in items or [])


def _finding_body(finding: dict, paper: dict, version: str) -> str:
    claim = finding.get("claim_id") or ""
    quote = "\n".join(f"> {line}" for line in str(finding.get("quote") or "").splitlines())
    said = "\n\n".join(
        part
        for part in (
            quote,
            f"Place: {finding['place']}" if finding.get("place") else "",
            f"Registered claim: `{claim}`" if claim else "",
        )
        if part
    )
    read = f"commit {version}" if version else "commit not given"
    if paper.get("sha256"):
        read += f", PDF sha256 {paper['sha256']}"
    parts = (
        f"**Severity: {finding['severity']}.** Basis: {finding.get('basis') or 'not given'}.\n",
        f"Came up with the correction of {finding['caused_by']}.\n" if finding.get("caused_by") else "",
        _section("Claim", said),
        _section("Objection", finding["problem"]),
        _section("Evidence", _bullets(finding.get("evidence"))),
        _section("What would settle it", finding["suggestion"]),
        _section("Version", read),
    )
    return "\n".join(part for part in parts if part)


def plan_findings(findings, tickets, *, paper=None, version="") -> list:
    """Open one ticket for every finding that has none yet."""
    known = tickets_by_finding(tickets)
    return [
        Action(
            kind="open",
            finding=f["id"],
            title=f"[{f['severity']}] {f['title']} {_marker(f['id'])}",
            body=_finding_body(f, paper or {}, version),
            claim=f.get("claim_id") or "",
        )
        for f in findings
        if f["id"] not in known
    ]


def _ticket_of(finding_id: str, known: dict) -> dict:
    if finding_id not in known:
        raise ExchangeError(f"{finding_id}: there is no ticket for it")
    return known[finding_id]


def _first_lines(ticket: dict) -> list:
    return [post["body"].split("\n", 1)[0] for post in ticket.get("thread") or []]


def _claim_line(claim: dict) -> str:
    return f"- `{claim['id']}`: {claim.get('old', '?')} → {claim.get('new', '?')}"


def plan_answers(answers: dict, tickets) -> list:
    """Reply to the findings that the authors answered."""
    known = tickets_by_finding(tickets)
    plan = []
    for row in answers["answers"]:
        ticket = _ticket_of(row["id"], known)
        if row["answer"] == "not answered":
            continue
        lead = f"**Answer, round {answers['round']}:"
        if any(line.startswith(lead) for line in _first_lines(ticket)):
            continue
        if not row.get("text"):
            raise ExchangeError(f"{row['id']}: an answer needs a text")
        commit = row.get("commit") or ""
        if row["answer"] == "changed" and not commit:
            raise ExchangeError(f"{row['id']}: 'changed' needs the commit")
        claims = "\n".join(_claim_line(c) for c in row.get("claims") or [])
        body = "\n".join(
            part
            for part in (
                f"{lead} {row['answer']}**\n",
                f"{row['text']}\n",
                f"Commit: {commit}\n" if row["answer"] == "changed" else "",
                _section("Changed values", claims),
            )
            if part
        )
        plan.append(
            Action(
                kind="reply",
                finding=row["id"],
                body=body,
                ticket=ticket["id"],
                commit=commit if row["answer"] == "changed" else "",
                must_not_be=ticket["author"]["username"],
            )
        )
    return plan


def _count_unresolved(ticket: dict) -> int:
    return sum(
        line.startswith("**Verdict, round") and line.endswith(": not resolved**")
        for line in _first_lines(ticket)
    )


def _refusal_for_a_person(finding_id: str, ticket: dict, round_: int) -> str:
    """Why a person has to look at a refusal of this round ("" = nobody has to)."""
    if f"**Answer, round {round_}: not changed**" not in _first_lines(ticket):
        return ""
    if finding_id.startswith("N"):
        return "The authors did not change this, and a correction of theirs caused it."
    if any(f"[{s}] " in ticket["title"] for s in ("fatal", "major")):
        return "The authors did not change this, and the finding is serious."
    return ""


def plan_verdicts(verdicts: dict, tickets) -> list:
    """Reply with each verdict; close what is resolved or withdrawn.

    Whether a reason for not changing something is good enough is a judgement
    that can differ from run to run. So a serious finding that the authors
    refused stays open for a person, even if the reviewer accepts the reason. So
    does a new finding (``N…``) that a correction caused, whatever its severity:
    reviewers rate the severity of these differently from run to run.
    """
    known = tickets_by_finding(tickets)
    plan = []
    for row in verdicts["verdicts"]:
        ticket = _ticket_of(row["id"], known)
        first = f"**Verdict, round {verdicts['round']}: {row['verdict']}**"
        settled = row["verdict"] != "not resolved"
        posted = [
            line
            for line in _first_lines(ticket)
            if line.startswith(f"**Verdict, round {verdicts['round']}:")
        ]
        why = _refusal_for_a_person(row["id"], ticket, verdicts["round"]) if settled else ""
        close = settled and not why
        if posted and (not close or ticket["status"] == "resolved"):
            continue
        if posted and posted[0] != first:
            raise ExchangeError(f"{row['id']}: this round already has another verdict")
        last_round = not settled and _count_unresolved(ticket) + 1 >= MAX_ROUNDS
        body = "\n".join(
            part
            for part in (
                f"{first}\n",
                f"{row['reason']}\n",
                _section("Quote", f"> {row['quote']}" if row.get("quote") else ""),
                _section("Evidence", _bullets(row.get("evidence"))),
                _section("Still missing", row.get("still_missing")),
                f"{NEEDS_A_PERSON} Two rounds did not settle this finding.\n" if last_round else "",
                f"{NEEDS_A_PERSON} {why}\n" if why else "",
            )
            if part
        )
        plan.append(
            Action(
                kind="reply",
                finding=row["id"],
                body="" if posted else body,
                ticket=ticket["id"],
                resolve=close,
                must_be=ticket["author"]["username"],
            )
        )
    return plan


# EOF
