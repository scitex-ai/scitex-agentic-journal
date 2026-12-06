"""Open review of a Live Paper: framework-free domain (design §12).

Ticket-based open peer review that anyone allowed to see a paper can join,
agents and humans alike. This package holds the concepts and every rule:
ticket types and statuses, who may open, reply, address and resolve, claim
anchoring, agent-vs-human attribution and opening/withdrawing a submission.
A host (the SciTeX Hub, a git host, local records) only provides screens and
a ``ReviewStore``; ``MemoryReviewStore`` is a complete one in memory.

Use it as ``from scitex_agentic_journal import open_review``. Nothing here
imports Django or any web framework. The contract with a host is versioned
by ``CONTRACT_VERSION``; a host calls ``check_contract(<its version>)`` at
startup.
"""

from __future__ import annotations

from ._claims import BUNDLE_LOCATIONS, find_claims_file, parse_claims, read_claims
from ._contract import CONTRACT_NAME, CONTRACT_VERSION, check_contract, is_compatible
from ._errors import ContractMismatch, ReviewError
from ._memory import MemoryReviewStore
from ._records import CommentRecord, IssueRecord, Viewer
from ._rules import (
    Transition,
    commit_marks_addressed,
    may_mark_addressed,
    may_resolve_or_reopen,
    may_submit,
    require_viewer,
    status_of,
    transition,
)
from ._service import (
    get_ticket,
    is_ticket,
    list_tickets,
    open_submission,
    open_ticket,
    open_ticket_count,
    person,
    reply,
    set_status,
    submit,
    thread,
    ticket_fields,
    ticket_meta,
    ticket_title,
    withdraw,
)
from ._store import ReviewStore
from ._validate import check_claim, check_commit, check_kind, clean_text, is_sha
from ._vocab import (
    ADDRESSED,
    AGENT,
    BODY_MAX,
    CLAIM_MAX,
    HUMAN,
    LABEL_STYLES,
    REPLY_KEY,
    REVIEW,
    STATUSES,
    SUBMISSION,
    SUBMISSION_KEY,
    TICKET_KEY,
    TITLE_MAX,
    TYPES,
    VIAS,
    label_style,
)

__all__ = [
    "ADDRESSED",
    "AGENT",
    "BODY_MAX",
    "BUNDLE_LOCATIONS",
    "CLAIM_MAX",
    "CONTRACT_NAME",
    "CONTRACT_VERSION",
    "HUMAN",
    "LABEL_STYLES",
    "REPLY_KEY",
    "REVIEW",
    "STATUSES",
    "SUBMISSION",
    "SUBMISSION_KEY",
    "TICKET_KEY",
    "TITLE_MAX",
    "TYPES",
    "VIAS",
    "CommentRecord",
    "ContractMismatch",
    "IssueRecord",
    "MemoryReviewStore",
    "ReviewError",
    "ReviewStore",
    "Transition",
    "Viewer",
    "check_claim",
    "check_commit",
    "check_contract",
    "check_kind",
    "clean_text",
    "commit_marks_addressed",
    "find_claims_file",
    "get_ticket",
    "is_compatible",
    "is_sha",
    "is_ticket",
    "label_style",
    "list_tickets",
    "may_mark_addressed",
    "may_resolve_or_reopen",
    "may_submit",
    "open_submission",
    "open_ticket",
    "open_ticket_count",
    "parse_claims",
    "person",
    "read_claims",
    "reply",
    "require_viewer",
    "set_status",
    "status_of",
    "submit",
    "thread",
    "ticket_fields",
    "ticket_meta",
    "ticket_title",
    "transition",
    "withdraw",
]

# EOF
