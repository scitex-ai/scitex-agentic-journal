"""Carry out a plan, and stop when the wrong account is posting."""

from __future__ import annotations

from ._documents import ExchangeError
from ._hub import HubRefusal


def _check_poster(action, username: str) -> None:
    if action.must_be and username != action.must_be:
        raise ExchangeError(
            f"{action.finding}: only the reviewer ({action.must_be}) gives verdicts, "
            f"but this key belongs to {username}; the ticket stays open"
        )
    if action.must_not_be and username == action.must_not_be:
        raise ExchangeError(
            f"{action.finding}: this key belongs to the reviewer ({username}), "
            "who cannot answer for the authors"
        )


def _open(hub, action):
    try:
        return hub.open(title=action.title, body=action.body, claim=action.claim), ""
    except HubRefusal as exc:
        if exc.code != "hub.unknown_claim":
            raise
    ticket = hub.open(title=action.title, body=action.body)
    return ticket, f"claim {action.claim} is not in the paper on the Hub; opened without it"


def _reply(hub, action) -> str:
    """Reply; the commit is linked if the Hub's copy of the project has it."""
    try:
        hub.reply(action.ticket, body=action.body, commit=action.commit)
        return ""
    except HubRefusal as exc:
        if exc.code != "hub.unknown_commit":
            raise
    hub.reply(action.ticket, body=action.body)
    return f"commit {action.commit} is not in the project on the Hub; named in the text only"


def apply(plan, hub, *, username: str) -> list:
    """Post every action; one line per post says what happened.

    ``username`` is the account of the key. It is checked for the whole plan
    before the first post, because a Hub with an older rule also lets authors close tickets.
    """
    for action in plan:
        _check_poster(action, username)
    done = []
    for action in plan:
        if action.kind == "open":
            ticket, note = _open(hub, action)
            done.append(f"{action.finding}: opened {ticket['id']}" + (f" ({note})" if note else ""))
            continue
        note = _reply(hub, action) if action.body else ""
        if action.resolve:
            hub.resolve(action.ticket)
        done.append(
            f"{action.finding}: replied"
            + (" and closed" if action.resolve else "")
            + (f" ({note})" if note else "")
        )
    return done


# EOF
