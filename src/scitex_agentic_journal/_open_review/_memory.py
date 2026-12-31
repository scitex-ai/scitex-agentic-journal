"""``MemoryReviewStore``: a complete in-process ``ReviewStore``.

The ``local`` venue of design §12.6 (no host at all) and the store the
domain's own tests run against. It keeps the same conventions as any host
store, so a rule proven here holds on the hub.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone

from ._records import CommentRecord, IssueRecord, Viewer
from ._vocab import label_style


def _now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class _Issue:
    record: IssueRecord
    comments: list = field(default_factory=list)


class MemoryReviewStore:
    """One paper's review, held in memory.

    ``claims`` is the paper's ``{claim id: text}``; ``commits`` the full shas
    of its repository (a short sha resolves to the unique full sha it
    prefixes).
    """

    def __init__(
        self,
        *,
        claims: Mapping[str, str] | None = None,
        commits: Iterable[str] = (),
    ):
        self._claims = dict(claims or {})
        self._commits = [c.lower() for c in commits]
        self._issues: dict[int, _Issue] = {}
        self._next_comment = 1
        #: Label name -> (colour, description) of every label created so far.
        self.labels: dict[str, tuple[str, str]] = {}

    # -- helpers -----------------------------------------------------------
    def _ensure_labels(self, names: Iterable[str]) -> None:
        for name in names:
            self.labels.setdefault(name, label_style(name))

    def _put(self, record: IssueRecord) -> IssueRecord:
        record = replace(record, ref=record.number)
        self._issues[record.number].record = record
        return record

    # -- ReviewStore -------------------------------------------------------
    def find_issues(self, *, label=None, created_with=None, state=None, number=None):
        rows = []
        for held in self._issues.values():
            r = held.record
            if label is not None and label not in r.labels:
                continue
            if state == "open" and r.closed or state == "closed" and not r.closed:
                continue
            if number is not None and r.number != number:
                continue
            if created_with is not None and not any(
                kind == "created" and isinstance(meta, dict) and created_with in meta
                for kind, meta in r.events
            ):
                continue
            rows.append(r)
        return sorted(rows, key=lambda r: (r.created_at, r.number), reverse=True)

    def create_issue(
        self,
        *,
        by: Viewer,
        title: str,
        body: str,
        labels: Sequence[str],
        created_metadata: Mapping,
    ) -> IssueRecord:
        number = len(self._issues) + 1
        self._ensure_labels(labels)
        now = _now()
        record = IssueRecord(
            number=number,
            title=title,
            body=body,
            author=by.username,
            closed=False,
            labels=frozenset(labels),
            events=(("created", dict(created_metadata)),),
            created_at=now,
            updated_at=now,
        )
        self._issues[number] = _Issue(record)
        return self._put(record)

    def add_comment(
        self,
        issue: IssueRecord,
        *,
        by: Viewer,
        body: str,
        event_key: str,
        event_payload: Mapping,
        add_labels: Sequence[str] = (),
    ) -> CommentRecord:
        held = self._issues[issue.number]
        comment = CommentRecord(
            id=self._next_comment, body=body, author=by.username, created_at=_now()
        )
        self._next_comment += 1
        held.comments.append(comment)
        self._ensure_labels(add_labels)
        r = held.record
        event = ("referenced", {event_key: {"comment_id": comment.id, **event_payload}})
        self._put(
            replace(
                r,
                labels=r.labels | frozenset(add_labels),
                events=r.events + (event,),
                comment_count=len(held.comments),
                updated_at=_now(),
            )
        )
        return comment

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
        r = self._issues[issue.number].record
        self._ensure_labels(add_labels)
        closed = True if close else False if reopen else r.closed
        labels = (r.labels | frozenset(add_labels)) - frozenset(remove_labels)
        events = r.events
        if closed != r.closed:
            events = events + (("closed" if closed else "reopened", {}),)
        return self._put(
            replace(r, closed=closed, labels=labels, events=events, updated_at=_now())
        )

    def comments(self, issue: IssueRecord) -> list[CommentRecord]:
        return list(self._issues[issue.number].comments)

    def resolve_commit(self, sha: str) -> str | None:
        sha = sha.lower()
        hits = [c for c in self._commits if c.startswith(sha)]
        return hits[0] if len(hits) == 1 else None

    def claims(self) -> Mapping[str, str]:
        return dict(self._claims)


# EOF
