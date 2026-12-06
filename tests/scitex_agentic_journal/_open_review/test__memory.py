"""``MemoryReviewStore`` keeps the store conventions every host keeps."""

from __future__ import annotations

from scitex_agentic_journal import open_review as rv

ME = rv.Viewer("me", authenticated=True, can_view=True)


def create(store, title, labels=("Review",), meta=None):
    return store.create_issue(
        by=ME,
        title=title,
        body="b",
        labels=labels,
        created_metadata=meta or {"review": {"type": "question"}},
    )


def test_it_satisfies_the_store_protocol():
    # Arrange
    store = rv.MemoryReviewStore()
    # Act
    ok = isinstance(store, rv.ReviewStore)
    # Assert
    assert ok


def test_listings_are_newest_first_and_filter():
    # Arrange
    store = rv.MemoryReviewStore()
    create(store, "a")
    create(store, "s", labels=("Submission",), meta={"submission": {}})
    b = create(store, "b")
    store.update_issue(b, by=ME, close=True)
    # Act
    numbers = [i.number for i in store.find_issues()]
    tickets = [i.title for i in store.find_issues(created_with="review")]
    closed = [i.title for i in store.find_issues(state="closed")]
    subs = [i.title for i in store.find_issues(label="Submission", state="open")]
    # Assert
    assert (numbers, tickets, closed, subs) == ([3, 2, 1], ["b", "a"], ["b"], ["s"])


def test_a_comment_writes_its_event_with_the_new_id_and_labels():
    # Arrange
    store = rv.MemoryReviewStore()
    issue = create(store, "a")
    # Act
    comment = store.add_comment(
        issue,
        by=ME,
        body="hi",
        event_key="review_reply",
        event_payload={"via": "human"},
        add_labels=("Addressed",),
    )
    after = store.find_issues(number=issue.number)[0]
    # Assert
    assert (after.events[-1], after.comment_count, "Addressed" in after.labels) == (
        ("referenced", {"review_reply": {"comment_id": comment.id, "via": "human"}}),
        1,
        True,
    )


def test_labels_are_created_with_their_style():
    # Arrange
    store = rv.MemoryReviewStore()
    # Act
    create(store, "a", labels=("Review", "Custom"))
    # Assert
    assert store.labels == {
        "Review": rv.label_style("Review"),
        "Custom": ("#506b7a", ""),
    }


def test_a_short_sha_resolves_only_when_unique():
    # Arrange
    store = rv.MemoryReviewStore(commits=["abc1234aaaa", "abc1234bbbb", "def5678cccc"])
    # Act
    found = (store.resolve_commit("def5678"), store.resolve_commit("abc1234"))
    # Assert
    assert found == ("def5678cccc", None)


# EOF
