"""Open review on a real in-memory store: who may do what, claims, status, provenance."""

from __future__ import annotations

import pytest

from scitex_agentic_journal import open_review as rv

SHA = "0123456789abcdef0123456789abcdef01234567"
CLAIMS = {"throughput": "Requests per second", "memory": "Peak memory"}


def viewer(name, *, view=True, edit=False, owner=False, person=True):
    return rv.Viewer(
        username=name,
        authenticated=True,
        can_view=view,
        can_edit=edit,
        is_owner=owner,
        is_person=person,
    )


OWNER = viewer("owner", edit=True, owner=True)
AUTHOR = viewer("author", edit=True)
MEMBER = viewer("member")
STRANGER = viewer("stranger", view=False)
ANONYMOUS = rv.Viewer()


@pytest.fixture
def store():
    return rv.MemoryReviewStore(claims=CLAIMS, commits=[SHA])


def submit(store):
    return rv.submit(
        store, OWNER, paper_title="paper", live_paper_path="/o/paper/live/"
    )


def open_one(store, who=MEMBER, **kw):
    submit(store)
    args = {"title": "Is n large enough?", "body": "Why 3 runs?", "kind": "question"}
    args.update(kw)
    return rv.open_ticket(store, who, **args)


def code_of(fn, *args, **kw):
    try:
        fn(*args, **kw)
    except rv.ReviewError as exc:
        return exc.code
    return None


def test_only_the_owner_submits_and_only_once(store):
    # Arrange
    refusals = []
    # Act
    for who in (MEMBER, OWNER, OWNER):
        refusals.append(
            code_of(rv.submit, store, who, paper_title="p", live_paper_path="/l/")
        )
    # Assert
    assert refusals == [
        "hub.owner_only",
        None,
        "hub.already_submitted",
    ] and rv.open_submission(store)


def test_a_submission_body_carries_the_note_and_the_live_paper_link(store):
    # Arrange
    note = "  Check the numbers  "
    # Act
    issue = rv.submit(
        store, OWNER, note, paper_title="paper", live_paper_path="/o/paper/live/"
    )
    # Assert
    assert (issue.title, issue.body, issue.labels, issue.events[0][1]) == (
        "Open for review: paper",
        "Check the numbers\n\nLive Paper: /o/paper/live/",
        frozenset({"Submission"}),
        {"submission": {"live_paper": "/o/paper/live/"}},
    )


def test_no_ticket_before_submission(store):
    # Arrange
    args = {"title": "t", "body": "b", "kind": "question"}
    # Act
    code = code_of(rv.open_ticket, store, MEMBER, **args)
    # Assert
    assert code == "hub.not_open_for_review"


def test_a_viewer_who_cannot_see_the_paper_gets_404(store):
    # Arrange
    submit(store)
    statuses = []
    # Act
    for who in (STRANGER, ANONYMOUS):
        try:
            rv.open_ticket(store, who, title="t", body="b", kind="concern")
        except rv.ReviewError as exc:
            statuses.append(exc.status)
    # Assert
    assert statuses == [404, 404]


def test_type_title_and_body_are_checked_in_order(store):
    # Arrange
    submit(store)
    cases = (
        {"title": "t", "body": "b", "kind": "praise"},
        {"title": " ", "body": "b", "kind": "question"},
        {"title": "t", "body": "x" * (rv.BODY_MAX + 1), "kind": "question"},
    )
    # Act
    messages = []
    for args in cases:
        try:
            rv.open_ticket(store, MEMBER, **args)
        except rv.ReviewError as exc:
            messages.append((exc.status, exc.message))
    # Assert
    assert messages == [
        (400, "type must be one of question, concern, suggestion, reproduced"),
        (400, "title is required"),
        (400, f"body is longer than {rv.BODY_MAX} characters"),
    ]


def test_an_unknown_via_is_a_programming_error(store):
    # Arrange
    submit(store)
    raised = None
    # Act
    try:
        rv.open_ticket(store, MEMBER, title="t", body="b", kind="question", via="bot")
    except ValueError as exc:
        raised = exc
    # Assert
    assert isinstance(raised, ValueError) and not rv.list_tickets(store)


def test_a_claim_ticket_is_tagged_and_unknown_claims_are_refused(store):
    # Arrange
    issue = open_one(store, claim="throughput")
    # Act
    codes = [
        code_of(
            rv.open_ticket, store, MEMBER, title="t", body="b", kind="concern", claim=c
        )
        for c in ("nope", "../etc", "x" * (rv.CLAIM_MAX + 1))
    ]
    data = rv.ticket_fields(issue)
    # Assert
    assert (data["claim"], issue.title, codes) == (
        "throughput",
        "[throughput] Is n large enough?",
        ["hub.unknown_claim"] * 3,
    )


def test_agent_and_human_are_told_apart_with_the_key_name(store):
    # Arrange
    agent = open_one(store, kind="reproduced", via="agent", key="reviewer-bot")
    human = rv.open_ticket(store, MEMBER, title="t", body="b", kind="question")
    # Act
    authors = (rv.ticket_fields(agent)["author"], rv.ticket_fields(human)["author"])
    # Assert
    assert (authors, sorted(agent.labels)) == (
        (
            {"username": "member", "kind": "agent", "key": "reviewer-bot"},
            {"username": "member", "kind": "human", "key": None},
        ),
        ["Agent", "Reproduced", "Review"],
    )


def test_an_author_commit_marks_addressed_and_is_linked(store):
    # Arrange
    issue = open_one(store)
    # Act
    rv.reply(store, OWNER, issue, body="Fixed", commit=SHA[:8])
    issue = rv.get_ticket(store, issue.number)
    first = rv.thread(store, issue)[0]
    # Assert
    assert (rv.status_of(issue), first["commit"], first["author"]["kind"]) == (
        "addressed",
        SHA,
        "human",
    )


def test_a_commit_not_in_the_paper_or_not_a_sha_is_refused(store):
    # Arrange
    issue = open_one(store)
    # Act
    missing = code_of(rv.reply, store, OWNER, issue, body="x", commit="deadbeef")
    malformed = code_of(rv.reply, store, OWNER, issue, body="x", commit="HEAD~1")
    # Assert
    assert (missing, malformed, store.comments(issue)) == (
        "hub.unknown_commit",
        "hub.unknown_commit",
        [],
    )


def test_a_reviewer_commit_reply_does_not_mark_addressed(store):
    # Arrange
    issue = open_one(store)
    # Act
    rv.reply(store, MEMBER, issue, body="Reproduced at", commit=SHA)
    # Assert
    assert rv.status_of(rv.get_ticket(store, issue.number)) == "open"


def test_status_changes_follow_author_and_reviewer_rights(store):
    # Arrange
    issue = open_one(store)
    outcomes = []
    # Act
    for who, status in (
        (MEMBER, "addressed"),  # a reviewer cannot mark addressed
        (OWNER, "addressed"),
        (STRANGER, "resolved"),  # cannot see the paper
        (AUTHOR, "resolved"),  # an author of the paper settles nothing
        (MEMBER, "resolved"),  # who opened the ticket may resolve
        (AUTHOR, "open"),
        (OWNER, "open"),  # the owner in person
        (OWNER, "closed"),  # not a status
    ):
        try:
            issue = rv.set_status(store, who, issue, status)
            outcomes.append(rv.status_of(issue))
        except rv.ReviewError as exc:
            outcomes.append(exc.status)
    # Assert
    assert outcomes == [403, "addressed", 404, 403, "resolved", 403, "open", 400]


def test_another_reviewer_cannot_resolve_someone_elses_ticket(store):
    # Arrange
    issue = open_one(store)
    other = viewer("other")
    # Act
    code = code_of(rv.set_status, store, other, issue, "resolved")
    # Assert
    assert code == "api.forbidden"


def test_listing_filters_by_status_claim_and_type(store):
    # Arrange
    a = open_one(store, claim="memory", kind="concern")
    rv.open_ticket(store, MEMBER, title="t", body="b", kind="question")
    rv.set_status(store, OWNER, a, "resolved")
    # Act
    resolved = [t.number for t in rv.list_tickets(store, status="resolved")]
    on_memory = [t.number for t in rv.list_tickets(store, claim="memory")]
    questions = len(rv.list_tickets(store, kind="question"))
    bad = code_of(rv.list_tickets, store, status="done")
    # Assert
    assert (resolved, on_memory, questions, bad) == (
        [a.number],
        [a.number],
        1,
        "api.invalid_parameter",
    )


def test_the_submission_is_not_a_ticket(store):
    # Arrange
    sub = submit(store)
    # Act
    tickets = rv.list_tickets(store)
    missing = code_of(rv.get_ticket, store, sub.number)
    # Assert
    assert (tickets, missing) == ([], "api.not_found")


def test_withdraw_keeps_tickets_and_stops_new_ones(store):
    # Arrange
    open_one(store)
    not_owner = code_of(rv.withdraw, store, MEMBER)
    rv.withdraw(store, OWNER)
    # Act
    code = code_of(rv.open_ticket, store, MEMBER, title="t", body="b", kind="question")
    again = code_of(rv.withdraw, store, OWNER)
    # Assert
    assert (not_owner, code, again, len(rv.list_tickets(store))) == (
        "hub.owner_only",
        "hub.not_open_for_review",
        "api.not_found",
        1,
    )


def test_open_ticket_count_ignores_resolved_tickets(store):
    # Arrange
    a = open_one(store)
    rv.open_ticket(store, MEMBER, title="t", body="b", kind="question")
    rv.set_status(store, OWNER, a, "resolved")
    # Act
    count = rv.open_ticket_count(store)
    # Assert
    assert count == 1


def test_reply_provenance_is_kept_per_comment(store):
    # Arrange
    issue = open_one(store)
    rv.reply(store, MEMBER, issue, body="first", via="agent", key="bot")
    rv.reply(store, OWNER, issue, body="second")
    # Act
    rows = rv.thread(store, rv.get_ticket(store, issue.number))
    # Assert
    assert [(r["body"], r["author"]) for r in rows] == [
        ("first", {"username": "member", "kind": "agent", "key": "bot"}),
        ("second", {"username": "owner", "kind": "human", "key": None}),
    ]


# EOF
