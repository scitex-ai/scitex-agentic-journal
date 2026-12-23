"""Plain records exchanged between the domain and a host's storage."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass(frozen=True)
class Viewer:
    """Who acts, and what the host says they may do on this paper.

    The host computes the booleans from its own permission model; the domain
    only reads them. ``ref`` is the host's own user object, passed back to
    the store untouched (the domain never looks inside it).
    """

    username: str = ""
    authenticated: bool = False
    can_view: bool = False
    can_edit: bool = False
    is_owner: bool = False
    #: A person who signed in themselves; ``False`` for software with a key.
    #: ``False`` unless the host says so.
    is_person: bool = False
    ref: Any = field(default=None, compare=False, repr=False)


@dataclass(frozen=True)
class IssueRecord:
    """One stored issue (a submission or a review ticket) as the store sees it.

    ``events`` are ``(event_type, metadata)`` pairs in order; the domain reads
    its own metadata from them. ``ref`` is the host's own row.
    """

    number: int
    title: str
    body: str
    author: str
    closed: bool
    labels: frozenset = frozenset()
    events: tuple = ()
    comment_count: int = 0
    created_at: datetime | None = None
    updated_at: datetime | None = None
    ref: Any = field(default=None, compare=False, repr=False)


@dataclass(frozen=True)
class CommentRecord:
    """One stored reply."""

    id: int
    body: str
    author: str
    created_at: datetime | None = None
    ref: Any = field(default=None, compare=False, repr=False)


# EOF
