"""The `tickets` commands against a review API on this machine, over real HTTP."""

from __future__ import annotations

import contextlib
import json
import time

import pytest
from click.testing import CliRunner
from scitex_agentic_journal import open_review as rv
from scitex_agentic_journal._cli import main

from tests.scitex_agentic_journal._exchange._hub_server import (
    PROJECT,
    SHA,
    ReviewHub,
    running,
)


def finding(name, **kw):
    row = {
        "id": name,
        "title": f"Problem {name}",
        "severity": "major",
        "basis": "judgement",
        "place": "Results",
        "quote": "recall was high",
        "problem": "It is not shown.",
        "evidence": ["Table 1"],
        "suggestion": "Show it.",
    }
    return {**row, **kw}


REPORT = {
    "format": "paper-review/0.2",
    "paper": {"sha256": "ab"},
    "findings": [finding("F1", claim_id="recall"), finding("F2", claim_id="gone")],
}


def answers(*rows, number=1):
    return {"format": "paper-review-answers/0.1", "round": number, "answers": list(rows)}


def verdicts(*rows, number=1, new=()):
    return {
        "format": "paper-review-verdicts/0.1",
        "round": number,
        "verdicts": [{"reason": "Looked.", "evidence": ["p. 3"], **r} for r in rows],
        "new_findings": list(new),
    }


CHANGED = {"id": "F1", "answer": "changed", "text": "Shown now.", "commit": SHA[:10]}
RESOLVED = {"id": "F1", "verdict": "resolved"}
UNRESOLVED = {"id": "F1", "verdict": "not resolved", "still_missing": "The number."}


class Desk:
    """Runs a command as the reviewer or the author against one hub."""

    def __init__(self, hub, address, folder):
        self.hub, self.address, self.folder = hub, address, folder

    def file(self, name, data):
        path = self.folder / name
        path.write_text(json.dumps(data))
        return str(path)

    def key(self, who, mode=0o600):
        path = self.folder / f"{who}.key"
        path.write_text(f"key-{who}\n")
        path.chmod(mode)
        return str(path)

    def run(self, command, data, who, *more, mode=0o600):
        argument = self.file("in.json", data) if isinstance(data, dict) else str(data)
        connection = ["--hub", self.address, "--project", "owner/paper"]
        connection += ["--key-file", self.key(who, mode)]
        return CliRunner().invoke(main, ["tickets", command, argument, *connection, *more])

    def post(self, command, data, who):
        return self.run(command, data, who, "--yes")

    def tickets(self):
        rows = [self.hub.full(t) for t in rv.list_tickets(self.hub.store)]
        return {row["title"].rpartition("(")[2].rstrip(")"): row for row in rows}


@pytest.fixture
def desk(tmp_path):
    hub = ReviewHub()
    with running(hub) as address:
        yield Desk(hub, address, tmp_path)


@pytest.fixture
def opened(desk):
    desk.post("open-findings", REPORT, "reviewer")
    return desk


def test_a_dry_run_posts_nothing(desk):
    # Arrange
    before = desk.tickets()
    # Act
    result = desk.run("open-findings", REPORT, "reviewer", "--dry-run")
    # Assert
    assert (result.exit_code, "2 to post" in result.output, desk.tickets()) == (0, True, before)


def test_without_yes_the_plan_is_shown_and_nothing_is_posted(desk):
    # Arrange
    before = desk.tickets()
    # Act
    result = desk.run("open-findings", REPORT, "reviewer")
    # Assert
    assert (result.exit_code, "Add --yes" in result.output, desk.tickets()) == (2, True, before)


def test_each_finding_becomes_a_ticket_on_its_claim_if_the_hub_knows_it(desk):
    # Arrange
    report = REPORT
    # Act
    desk.post("open-findings", report, "reviewer")
    # Assert
    assert {k: (t["title"], t["claim"]) for k, t in desk.tickets().items()} == {
        "F1": ("[recall] [major] Problem F1 (F1)", "recall"),
        "F2": ("[major] Problem F2 (F2)", None),
    }


def test_opening_the_same_report_twice_opens_nothing_new(opened):
    # Arrange
    first = opened.tickets()
    # Act
    result = opened.post("open-findings", REPORT, "reviewer")
    # Assert
    assert ("0 to post" in result.output, opened.tickets()) == (True, first)


def test_an_answer_links_its_commit(opened):
    # Arrange
    data = answers(CHANGED)
    # Act
    opened.post("post-answers", data, "author")
    # Assert
    ticket = opened.tickets()["F1"]
    assert (ticket["status"], ticket["thread"][0]["commit"]) == ("addressed", SHA)


def test_a_commit_the_hub_does_not_have_stays_in_the_text(opened):
    # Arrange
    data = answers({**CHANGED, "commit": "f" * 40})
    # Act
    result = opened.post("post-answers", data, "author")
    # Assert
    post = opened.tickets()["F1"]["thread"][0]
    assert (post["commit"], "f" * 40 in post["body"], "named in the text only" in result.output) == (
        None,
        True,
        True,
    )


def test_the_same_answers_are_posted_once(opened):
    # Arrange
    opened.post("post-answers", answers(CHANGED), "author")
    # Act
    opened.post("post-answers", answers(CHANGED), "author")
    # Assert
    assert len(opened.tickets()["F1"]["thread"]) == 1


def test_the_reviewer_cannot_answer_for_the_authors(opened):
    # Arrange
    data = answers(CHANGED)
    # Act
    result = opened.post("post-answers", data, "reviewer")
    # Assert
    assert (result.exit_code, opened.tickets()["F1"]["thread"]) == (1, [])


def test_a_resolved_verdict_of_the_reviewer_closes_the_ticket(opened):
    # Arrange
    data = verdicts(RESOLVED)
    # Act
    opened.post("post-verdicts", data, "reviewer")
    # Assert
    assert opened.tickets()["F1"]["status"] == "resolved"


def test_the_author_cannot_close_a_ticket_with_a_verdict(opened):
    # Arrange
    data = verdicts(RESOLVED)
    # Act
    result = opened.post("post-verdicts", data, "author")
    # Assert
    ticket = opened.tickets()["F1"]
    assert (result.exit_code, ticket["status"], ticket["thread"]) == (1, "open", [])


def test_two_unsettled_rounds_ask_for_a_person_and_stay_open(opened):
    # Arrange
    opened.post("post-verdicts", verdicts(UNRESOLVED), "reviewer")
    # Act
    opened.post("post-verdicts", verdicts(UNRESOLVED, number=2), "reviewer")
    # Assert
    ticket = opened.tickets()["F1"]
    asks = ["Needs a person" in post["body"] for post in ticket["thread"]]
    assert (ticket["status"], asks) == ("open", [False, True])


REFUSED = {"id": "F1", "answer": "not changed", "text": "It is in Table 1."}


def test_an_accepted_refusal_of_a_major_finding_stays_open_for_a_person(opened):
    # Arrange
    opened.post("post-answers", answers(REFUSED), "author")
    # Act
    opened.post("post-verdicts", verdicts(RESOLVED), "reviewer")
    # Assert
    ticket = opened.tickets()["F1"]
    assert (ticket["status"], "Needs a person" in ticket["thread"][-1]["body"]) == ("open", True)


def test_an_accepted_refusal_of_a_minor_finding_closes_the_ticket(desk):
    # Arrange
    desk.post("open-findings", {**REPORT, "findings": [finding("F1", severity="minor")]}, "reviewer")
    desk.post("post-answers", answers(REFUSED), "author")
    # Act
    desk.post("post-verdicts", verdicts(RESOLVED), "reviewer")
    # Assert
    assert desk.tickets()["F1"]["status"] == "resolved"


def test_an_accepted_refusal_of_a_new_minor_finding_stays_open_for_a_person(opened):
    # Arrange
    new = finding("N1", severity="minor", caused_by="F2")
    opened.post("post-verdicts", verdicts(new=[new]), "reviewer")
    opened.post("post-answers", answers({**REFUSED, "id": "N1.1"}, number=2), "author")
    # Act
    opened.post("post-verdicts", verdicts({**RESOLVED, "id": "N1.1"}, number=2), "reviewer")
    # Assert
    ticket = opened.tickets()["N1.1"]
    assert (ticket["status"], "Needs a person" in ticket["thread"][-1]["body"]) == ("open", True)


def test_new_findings_of_two_rounds_do_not_collide(opened):
    # Arrange
    opened.post("post-verdicts", verdicts(new=[finding("N1")]), "reviewer")
    # Act
    opened.post("post-verdicts", verdicts(new=[finding("N1")], number=2), "reviewer")
    # Assert
    assert sorted(opened.tickets()) == ["F1", "F2", "N1.1", "N1.2"]


def test_a_new_finding_names_the_correction_it_came_from(opened):
    # Arrange
    data = verdicts(new=[finding("N1", caused_by="F2")])
    # Act
    opened.post("post-verdicts", data, "reviewer")
    # Assert
    assert "Came up with the correction of F2." in opened.tickets()["N1.1"]["body"]


def test_a_restarting_hub_is_asked_again_with_the_same_key(desk):
    # Arrange
    from scitex_agentic_journal._exchange import HubTickets

    tickets = HubTickets(desk.address, PROJECT, "key-reviewer", waits=(0, 0))
    desk.hub.busy = 2
    # Act
    tickets.open(title="t (F9)", body="b")
    # Assert
    assert (len(desk.hub.keys_seen), len(set(desk.hub.keys_seen)), list(desk.tickets())) == (
        3,
        1,
        ["F9"],
    )


def test_a_hub_with_too_many_requests_is_asked_again_with_the_same_key(desk):
    # Arrange
    from scitex_agentic_journal._exchange import HubTickets

    tickets = HubTickets(desk.address, PROJECT, "key-reviewer", waits=(0, 0))
    desk.hub.limited = 2
    # Act
    tickets.open(title="t (F9)", body="b")
    # Assert
    assert (len(desk.hub.keys_seen), len(set(desk.hub.keys_seen)), list(desk.tickets())) == (
        3,
        1,
        ["F9"],
    )


def test_the_wait_that_the_hub_asks_for_is_kept(desk):
    # Arrange
    from scitex_agentic_journal._exchange import HubTickets

    tickets = HubTickets(desk.address, PROJECT, "key-reviewer", waits=(0,))
    desk.hub.limited, desk.hub.retry_after = 1, "1"
    start = time.monotonic()
    # Act
    tickets.list()
    # Assert
    assert time.monotonic() - start >= 1


@pytest.mark.parametrize(
    "asked, said", [("3600", "try again in 3600 s"), ("soon", "try again later")]
)
def test_a_hub_that_stays_closed_is_reported_with_its_time(desk, asked, said):
    # Arrange
    from scitex_agentic_journal._exchange import HubTickets
    from scitex_agentic_journal._exchange._hub import HubRefusal

    tickets = HubTickets(desk.address, PROJECT, "key-reviewer", waits=(0,))
    desk.hub.limited, desk.hub.retry_after = 9, asked
    # Act
    ctx = pytest.raises(HubRefusal, match=said)
    # Assert
    with ctx:
        tickets.list()


def test_a_wait_longer_than_the_limit_is_not_tried_again(desk):
    # Arrange
    from scitex_agentic_journal._exchange import HubTickets
    from scitex_agentic_journal._exchange._hub import HubRefusal

    tickets = HubTickets(desk.address, PROJECT, "key-reviewer", waits=(0, 0))
    desk.hub.limited, desk.hub.retry_after = 9, "3600"
    # Act
    with contextlib.suppress(HubRefusal):
        tickets.list()
    # Assert
    assert len(desk.hub.keys_seen) == 1


def test_a_list_longer_than_one_page_is_read_to_the_end(desk):
    # Arrange
    from scitex_agentic_journal._exchange import HubTickets

    tickets = HubTickets(desk.address, PROJECT, "key-reviewer", page=2)
    for n in range(5):
        tickets.open(title=f"t (F{n})", body="b")
    # Act
    rows = tickets.list()
    # Assert
    assert sorted(row["number"] for row in rows) == [2, 3, 4, 5, 6]


def test_a_key_file_that_others_can_read_is_refused(desk):
    # Arrange
    open_to_all = 0o644
    # Act
    result = desk.run("open-findings", REPORT, "reviewer", "--dry-run", mode=open_to_all)
    # Assert
    assert (result.exit_code, "chmod 600" in result.output) == (1, True)


def test_the_export_does_not_replace_a_file_unasked(opened):
    # Arrange
    out = opened.folder / "tickets.json"
    out.write_text("earlier round")
    # Act
    result = opened.run("export", out, "reviewer")
    # Assert
    assert (result.exit_code, out.read_text()) == (2, "earlier round")


def test_a_dry_run_of_the_export_writes_nothing(opened):
    # Arrange
    out = opened.folder / "tickets.json"
    # Act
    result = opened.run("export", out, "reviewer", "--dry-run")
    # Assert
    assert ("2 tickets to write" in result.output, out.exists()) == (True, False)


def test_the_export_holds_every_ticket_with_its_replies(opened):
    # Arrange
    opened.post("post-answers", answers(CHANGED), "author")
    out = opened.folder / "tickets.json"
    # Act
    opened.run("export", out, "reviewer")
    # Assert
    rows = json.loads(out.read_text())["tickets"]
    assert [(r["number"], len(r["thread"])) for r in rows] == [(2, 1), (3, 0)]


def test_the_next_round_holds_only_what_is_still_open(desk):
    # Arrange
    review = desk.file("review.json", REPORT)
    settled = {"id": "F2", "verdict": "withdrawn"}
    judged = desk.file("verdicts.json", verdicts(UNRESOLVED, settled, new=[finding("N1")]))
    out = desk.folder / "next.json"
    # Act
    CliRunner().invoke(main, ["tickets", "prepare-round", review, judged, str(out)])
    # Assert
    rows = json.loads(out.read_text())["findings"]
    assert [(r["id"], r.get("still_missing")) for r in rows] == [
        ("F1", "The number."),
        ("N1.1", None),
    ]


# EOF
