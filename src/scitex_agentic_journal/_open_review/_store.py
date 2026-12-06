"""The storage a host provides for one paper's open review.

A host (the SciTeX Hub on its issue tables, a git host, local records)
implements ``ReviewStore`` for one paper; the domain functions in
``_service`` hold every rule and call only these methods. The store holds
no rules: it stores what it is told and returns plain records.

Conventions every store keeps (part of the contract):

* issues are numbered per paper; listings are newest first (created time,
  then number, both descending);
* ``create_issue`` stores the issue, its labels and one ``created`` event
  with ``created_metadata``, atomically;
* ``add_comment`` stores the reply and one ``referenced`` event whose
  metadata is ``{event_key: {"comment_id": <new id>, **event_payload}}``,
  adds ``add_labels`` and bumps the issue's updated time, atomically;
* a label that does not exist yet is created with ``label_style(name)``.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Protocol, runtime_checkable

from ._records import CommentRecord, IssueRecord, Viewer


@runtime_checkable
class ReviewStore(Protocol):
    """Storage of one paper's submissions, tickets and replies."""

    def find_issues(
        self,
        *,
        label: str | None = None,
        created_with: str | None = None,
        state: str | None = None,
        number: int | None = None,
    ) -> list[IssueRecord]:
        """Issues matching every given filter, newest first.

        ``created_with``: the ``created`` event's metadata has this key.
        ``state``: ``"open"`` or ``"closed"``.
        """
        ...

    def create_issue(
        self,
        *,
        by: Viewer,
        title: str,
        body: str,
        labels: Sequence[str],
        created_metadata: Mapping,
    ) -> IssueRecord: ...

    def add_comment(
        self,
        issue: IssueRecord,
        *,
        by: Viewer,
        body: str,
        event_key: str,
        event_payload: Mapping,
        add_labels: Sequence[str] = (),
    ) -> CommentRecord: ...

    def update_issue(
        self,
        issue: IssueRecord,
        *,
        by: Viewer,
        close: bool = False,
        reopen: bool = False,
        add_labels: Sequence[str] = (),
        remove_labels: Sequence[str] = (),
    ) -> IssueRecord:
        """Apply the changes and return the issue as stored afterwards."""
        ...

    def comments(self, issue: IssueRecord) -> list[CommentRecord]:
        """Replies on ``issue`` in order (created time, then id)."""
        ...

    def resolve_commit(self, sha: str) -> str | None:
        """The full sha of ``sha`` in the paper's repository, or ``None``."""
        ...

    def claims(self) -> Mapping[str, str]:
        """``{claim id: short text}`` of the paper (``{}`` if it has none)."""
        ...


# EOF
