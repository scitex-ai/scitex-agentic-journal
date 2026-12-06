"""Open review of a Live Paper: submit, open tickets, reply, change status.

Every function takes a ``ReviewStore`` for one paper and a ``Viewer`` the
host built from its own permission model, and holds all the rules; the
store only stores. The host turns a ``ReviewError`` into its answer.

* submission = an issue labelled ``Submission`` opened by the owner;
  open = the paper accepts reviews, closed = withdrawn.
* ticket     = an issue labelled ``Review`` + a type label + ``Agent`` or
  ``Human``; its journal data (type, claim, who posted it and how) is the
  ``review`` metadata of its ``created`` event.
* status     = open / addressed (open + ``Addressed``) / resolved (closed).
* reply      = a comment; how it was posted and the commit it links are the
  ``review_reply`` metadata of a ``referenced`` event.

Provenance comes only from metadata written here, never from user text.
"""

from __future__ import annotations

from ._errors import ReviewError, not_found
from ._records import CommentRecord, IssueRecord, Viewer
from ._rules import (
    bad_status,
    commit_marks_addressed,
    may_submit,
    require_viewer,
    status_of,
    transition,
)
from ._store import ReviewStore
from ._validate import check_claim, check_commit, check_kind, check_via, clean_text
from ._vocab import (
    ADDRESSED,
    AGENT,
    BODY_MAX,
    HUMAN,
    REPLY_KEY,
    REVIEW,
    STATUSES,
    SUBMISSION,
    SUBMISSION_KEY,
    TICKET_KEY,
    TITLE_MAX,
    TYPES,
)

# -- reading metadata ------------------------------------------------------


def ticket_meta(issue: IssueRecord) -> dict | None:
    """The ``review`` metadata written when the ticket was opened."""
    for kind, meta in issue.events:
        if kind == "created" and isinstance(meta, dict):
            review = meta.get(TICKET_KEY)
            if isinstance(review, dict):
                return review
    return None


def is_ticket(issue: IssueRecord) -> bool:
    return ticket_meta(issue) is not None


def poster_metadata(viewer: Viewer, via: str, key: str = "") -> dict:
    data = {"via": check_via(via), "user": viewer.username}
    if via == "agent" and key:
        data["key"] = key
    return data


def person(username: str, meta: dict) -> dict:
    """``{username, kind, key}``: who posted and how (``human``/``agent``)."""
    kind = meta.get("via", "human")
    return {
        "username": username,
        "kind": kind,
        "key": meta.get("key") if kind == "agent" else None,
    }


# -- submissions -----------------------------------------------------------


def open_submission(store: ReviewStore) -> IssueRecord | None:
    """The paper's open submission, or ``None``."""
    rows = store.find_issues(label=SUBMISSION, state="open")
    return rows[0] if rows else None


def submit(
    store: ReviewStore,
    viewer: Viewer,
    note: str = "",
    *,
    paper_title: str,
    live_paper_path: str,
) -> IssueRecord:
    """Open the paper for review (owner only; one open submission)."""
    if not may_submit(viewer):
        raise ReviewError(403, "hub.owner_only", "only the owner may submit")
    if open_submission(store) is not None:
        raise ReviewError(409, "hub.already_submitted", "already open for review")
    note = (note or "").strip()[:BODY_MAX]
    body = (note + "\n\n" if note else "") + f"Live Paper: {live_paper_path}"
    return store.create_issue(
        by=viewer,
        title=f"Open for review: {paper_title}",
        body=body,
        labels=(SUBMISSION,),
        created_metadata={SUBMISSION_KEY: {"live_paper": live_paper_path}},
    )


def withdraw(store: ReviewStore, viewer: Viewer) -> IssueRecord:
    """Close the open submission (owner only). Tickets stay as they are."""
    if not may_submit(viewer):
        raise ReviewError(403, "hub.owner_only", "only the owner may withdraw")
    issue = open_submission(store)
    if issue is None:
        raise not_found("not open for review")
    return store.update_issue(issue, by=viewer, close=True)


# -- tickets ---------------------------------------------------------------


def ticket_title(title: str, claim: str) -> str:
    """The stored title: ``[<claim>] <title>`` for a claim ticket (§12.2)."""
    return f"[{claim}] {title}" if claim else title


def open_ticket(
    store: ReviewStore,
    viewer: Viewer,
    *,
    title,
    body,
    kind,
    claim="",
    via: str = "human",
    key: str = "",
) -> IssueRecord:
    """Open a review ticket on the paper's current submission."""
    require_viewer(viewer)
    if open_submission(store) is None:
        raise ReviewError(409, "hub.not_open_for_review", "not open for review")
    check_kind(kind)
    check_via(via)
    title = clean_text(title, TITLE_MAX, "title")
    body = clean_text(body, BODY_MAX, "body")
    claim = check_claim(claim, store.claims)
    meta = {"type": kind, "claim": claim or None, **poster_metadata(viewer, via, key)}
    return store.create_issue(
        by=viewer,
        title=ticket_title(title, claim),
        body=body,
        labels=(REVIEW, TYPES[kind], AGENT if via == "agent" else HUMAN),
        created_metadata={TICKET_KEY: meta},
    )


def get_ticket(store: ReviewStore, number: int) -> IssueRecord:
    """Ticket ``number``; 404 if there is none or the issue is not a ticket."""
    rows = store.find_issues(created_with=TICKET_KEY, number=number)
    if not rows:
        raise not_found()
    return rows[0]


def list_tickets(store: ReviewStore, *, status="", claim="", kind="") -> list:
    """Tickets of the paper, newest first, optionally filtered."""
    if status and status not in STATUSES:
        raise bad_status()
    rows = store.find_issues(created_with=TICKET_KEY)
    return [
        t
        for t in rows
        if (not status or status_of(t) == status)
        and (not claim or (ticket_meta(t) or {}).get("claim") == claim)
        and (not kind or (ticket_meta(t) or {}).get("type") == kind)
    ]


def open_ticket_count(store: ReviewStore) -> int:
    """Tickets not yet resolved (open or addressed)."""
    return len(store.find_issues(created_with=TICKET_KEY, state="open"))


def reply(
    store: ReviewStore,
    viewer: Viewer,
    ticket: IssueRecord,
    *,
    body,
    commit="",
    via: str = "human",
    key: str = "",
) -> CommentRecord:
    """Reply on a ticket; a commit linked by an author marks it addressed."""
    require_viewer(viewer)
    body = clean_text(body, BODY_MAX, "body")
    full_sha = (
        check_commit(commit, store.resolve_commit) if (commit or "").strip() else ""
    )
    payload = poster_metadata(viewer, via, key)
    if full_sha:
        payload["commit"] = full_sha
    mark = bool(full_sha) and commit_marks_addressed(viewer, ticket)
    return store.add_comment(
        ticket,
        by=viewer,
        body=body,
        event_key=REPLY_KEY,
        event_payload=payload,
        add_labels=(ADDRESSED,) if mark else (),
    )


def set_status(
    store: ReviewStore, viewer: Viewer, ticket: IssueRecord, status: str
) -> IssueRecord:
    """Move a ticket to ``status`` (see ``_rules.transition`` for who may)."""
    change = transition(viewer, ticket, status)
    return store.update_issue(
        ticket,
        by=viewer,
        close=change.close,
        reopen=change.reopen,
        add_labels=change.add_labels,
        remove_labels=change.remove_labels,
    )


# -- plain data ------------------------------------------------------------


def ticket_fields(ticket: IssueRecord) -> dict:
    """The journal's view of a ticket: type, claim, status and its poster."""
    meta = ticket_meta(ticket) or {}
    return {
        "type": meta.get("type"),
        "type_label": TYPES.get(meta.get("type"), ""),
        "claim": meta.get("claim"),
        "status": status_of(ticket),
        "author": person(ticket.author, meta),
    }


def thread(store: ReviewStore, ticket: IssueRecord) -> list:
    """Replies in order: ``{id, body, author, commit, created_at, comment}``.

    ``created_at`` is the store's value and ``comment`` the stored record, so
    a host formats time and links its own way.
    """
    provenance = {}
    for kind, meta in ticket.events:
        if kind == "referenced" and isinstance(meta, dict):
            data = meta.get(REPLY_KEY)
            if isinstance(data, dict) and data.get("comment_id"):
                provenance[data["comment_id"]] = data
    out = []
    for comment in store.comments(ticket):
        meta = provenance.get(comment.id, {})
        out.append(
            {
                "id": comment.id,
                "body": comment.body,
                "author": person(comment.author, meta),
                "commit": meta.get("commit"),
                "created_at": comment.created_at,
                "comment": comment,
            }
        )
    return out


# EOF
