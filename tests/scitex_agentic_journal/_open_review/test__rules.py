"""The status state machine and permission rules as plain functions."""

from __future__ import annotations

from scitex_agentic_journal import open_review as rv


def ticket(*, closed=False, labels=(), author="rev"):
    return rv.IssueRecord(
        number=1,
        title="t",
        body="b",
        author=author,
        closed=closed,
        labels=frozenset(labels),
    )


EDITOR = rv.Viewer("ed", authenticated=True, can_view=True, can_edit=True)
REVIEWER = rv.Viewer("rev", authenticated=True, can_view=True)


def test_status_of_maps_closed_and_the_addressed_label():
    # Arrange
    cases = (ticket(), ticket(labels=["Addressed"]), ticket(closed=True))
    # Act
    statuses = [rv.status_of(t) for t in cases]
    # Assert
    assert statuses == ["open", "addressed", "resolved"]


def test_marking_a_closed_ticket_addressed_reopens_it():
    # Arrange
    closed = ticket(closed=True, author="ed")
    # Act
    change = rv.transition(EDITOR, closed, "addressed")
    # Assert
    assert change == rv.Transition(reopen=True, add_labels=("Addressed",))


def refused(viewer, seen, status):
    """The HTTP status of the refusal, or ``None`` when it is allowed."""
    try:
        rv.transition(viewer, seen, status)
    except rv.ReviewError as exc:
        return exc.status
    return None


def test_the_authors_only_mark_addressed():
    # Arrange
    open_, closed = ticket(), ticket(closed=True)
    asked = (
        (open_, "addressed"),
        (open_, "resolved"),
        (closed, "open"),
        (closed, "addressed"),
    )
    # Act
    answers = [refused(EDITOR, seen, status) for seen, status in asked]
    # Assert
    assert answers == [None, 403, 403, 403]


def test_the_owner_settles_in_person_but_not_with_a_key():
    # Arrange
    owner = dict(
        username="o", authenticated=True, can_view=True, can_edit=True, is_owner=True
    )
    # Act
    answers = [
        refused(rv.Viewer(**owner, is_person=person), ticket(), "resolved")
        for person in (True, False)
    ]
    # Assert
    assert answers == [None, 403]


def test_a_person_who_is_not_the_owner_settles_nothing():
    # Arrange
    editor = rv.Viewer(
        "ed", authenticated=True, can_view=True, can_edit=True, is_person=True
    )
    # Act
    answer = refused(editor, ticket(), "resolved")
    # Assert
    assert answer == 403


def test_reopening_drops_the_addressed_label():
    # Arrange
    addressed = ticket(labels=["Addressed"])
    # Act
    change = rv.transition(REVIEWER, addressed, "open")
    # Assert
    assert change == rv.Transition(remove_labels=("Addressed",))


def test_resolving_a_resolved_ticket_changes_nothing():
    # Arrange
    closed = ticket(closed=True)
    # Act
    change = rv.transition(REVIEWER, closed, "resolved")
    # Assert
    assert change == rv.Transition()


def test_an_unknown_status_is_refused_before_visibility():
    # Arrange
    nobody = rv.Viewer()
    # Act
    try:
        rv.transition(nobody, ticket(), "done")
        status = None
    except rv.ReviewError as exc:
        status = exc.status
    # Assert
    assert status == 400


def test_rights_are_plain_functions_of_the_viewer():
    # Arrange
    owner = rv.Viewer("o", authenticated=True, can_view=True, is_owner=True)
    t = ticket(author="rev")
    # Act
    rights = (
        rv.may_submit(owner),
        rv.may_submit(REVIEWER),
        rv.may_mark_addressed(REVIEWER),
        rv.may_resolve_or_reopen(REVIEWER, t),
        rv.may_resolve_or_reopen(rv.Viewer(), ticket(author="")),
        rv.commit_marks_addressed(EDITOR, t),
        rv.commit_marks_addressed(EDITOR, ticket(closed=True)),
    )
    # Assert
    assert rights == (True, False, False, True, False, True, False)


def test_require_viewer_hides_the_paper_as_404():
    # Arrange
    unseen = rv.Viewer("x", authenticated=True, can_view=False)
    # Act
    try:
        rv.require_viewer(unseen)
        code = None
    except rv.ReviewError as exc:
        code = (exc.status, exc.code)
    # Assert
    assert code == (404, "api.not_found")


# EOF
