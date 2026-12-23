"""Who may do what, and the ticket status state machine.

Every rule is a plain function of ``Viewer`` booleans and record fields, so
any host (hub, local records, a git host) applies the same rules.

* submit / withdraw: the paper's owner.
* see, open a ticket, reply: anyone the host lets view the paper (signed in).
* mark addressed: the paper's authors (editors).
* resolve / reopen: the account that opened the ticket, or the paper's owner in
  person. The authors cannot settle a finding about their own paper, and
  neither can software that holds the owner's key.
"""

from __future__ import annotations

from dataclasses import dataclass

from ._errors import ReviewError, forbidden, invalid, not_found
from ._records import IssueRecord, Viewer
from ._vocab import ADDRESSED, STATUSES

WHO_SETTLES = (
    "only the account that opened the ticket, or the paper's owner in person, "
    "may resolve or reopen it"
)


def require_viewer(viewer: Viewer) -> None:
    """Signed in and allowed to see the paper; else the same 404 as absent."""
    if not viewer.authenticated or not viewer.can_view:
        raise not_found()


def may_submit(viewer: Viewer) -> bool:
    return viewer.is_owner


def may_mark_addressed(viewer: Viewer) -> bool:
    return viewer.can_edit


def may_resolve_or_reopen(viewer: Viewer, ticket: IssueRecord) -> bool:
    opened_it = bool(viewer.username) and ticket.author == viewer.username
    return opened_it or (viewer.is_owner and viewer.is_person)


def commit_marks_addressed(viewer: Viewer, ticket: IssueRecord) -> bool:
    """An author's reply linking a commit marks an open ticket addressed."""
    return viewer.can_edit and not ticket.closed


def status_of(ticket: IssueRecord) -> str:
    """``resolved`` (closed), ``addressed`` (open + label) or ``open``."""
    if ticket.closed:
        return "resolved"
    return "addressed" if ADDRESSED in ticket.labels else "open"


def bad_status() -> ReviewError:
    return invalid(f"status must be one of {', '.join(STATUSES)}")


@dataclass(frozen=True)
class Transition:
    """What the store must change to move a ticket to a status."""

    close: bool = False
    reopen: bool = False
    add_labels: tuple = ()
    remove_labels: tuple = ()


def transition(viewer: Viewer, ticket: IssueRecord, status: str) -> Transition:
    """The change that moves ``ticket`` to ``status``, or a ``ReviewError``.

    The order of checks is part of the contract: an unknown status is 400
    before anything else, an invisible paper 404, then the rights (403).
    """
    if status not in STATUSES:
        raise bad_status()
    require_viewer(viewer)
    if status == "addressed":
        if not may_mark_addressed(viewer):
            raise forbidden("only the authors may mark addressed")
        if ticket.closed and not may_resolve_or_reopen(viewer, ticket):
            raise forbidden(WHO_SETTLES)  # it would open the ticket again
        return Transition(reopen=ticket.closed, add_labels=(ADDRESSED,))
    if not may_resolve_or_reopen(viewer, ticket):
        raise forbidden(WHO_SETTLES)
    if status == "resolved":
        return Transition(close=not ticket.closed)
    return Transition(reopen=ticket.closed, remove_labels=(ADDRESSED,))


# EOF
