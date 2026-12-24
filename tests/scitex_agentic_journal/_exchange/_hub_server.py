"""A small Hub for the tests: the review API over real HTTP on this machine.

It runs the package's own open-review rules on a ``MemoryReviewStore``, so a
test sees the refusals that a Hub gives; paging uses the API's own cursors. ``busy`` answers 503 that many times,
``limited`` 429 with ``retry_after`` in the header of that name.
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from scitex_agentic_journal import open_review as rv
from scitex_sdk.app.api_exec import decode_cursor, encode_cursor

SHA = "0123456789abcdef0123456789abcdef01234567"
PROJECT = "owner~paper"
ACCOUNTS = {"key-reviewer": ("reviewer", False), "key-author": ("author", True)}


def viewer(key):
    name, edit = ACCOUNTS[key]
    return rv.Viewer(username=name, authenticated=True, can_view=True, can_edit=edit)


class ReviewHub:
    """The state behind the server."""

    def __init__(self):
        self.store = rv.MemoryReviewStore(claims={"recall": "0.98"}, commits=[SHA])
        owner = rv.Viewer(
            username="owner", authenticated=True, can_view=True, can_edit=True, is_owner=True
        )
        rv.submit(self.store, owner, paper_title="paper", live_paper_path="/live/")
        self.busy = 0
        self.limited = 0
        self.retry_after = "0"
        self.keys_seen = []

    def full(self, ticket):
        fields = rv.ticket_fields(ticket)
        thread = [
            {k: row[k] for k in ("id", "body", "author", "commit")}
            for row in rv.thread(self.store, ticket)
        ]
        return {
            "id": f"{PROJECT}~{ticket.number}",
            "number": ticket.number,
            "title": ticket.title,
            "body": ticket.body,
            "claim": fields["claim"],
            "status": fields["status"],
            "author": fields["author"],
            "thread": thread,
        }

    def ticket(self, ticket_id):
        return rv.get_ticket(self.store, int(ticket_id.rpartition("~")[2]))

    def page(self, query):
        unknown = set(query) - {"project", "limit", "cursor"}
        if unknown:
            raise rv.ReviewError(400, "api.unknown_parameter", str(unknown))
        rows = [self.full(t) for t in rv.list_tickets(self.store)]
        start = decode_cursor(query.get("cursor", [None])[0])
        end = start + int(query["limit"][0])
        more = end < len(rows)
        return {
            "data": [{k: v for k, v in r.items() if k != "thread"} for r in rows[start:end]],
            "has_more": more,
            "next_cursor": encode_cursor(end) if more else None,
        }

    def answer(self, method, path, data, who):
        if path == "users/me":
            return {"username": who.username}
        if method == "GET":
            return self.full(self.ticket(path))
        if method == "PATCH":
            return self.full(rv.set_status(self.store, who, self.ticket(path), data["status"]))
        if path == "reviews":
            made = rv.open_ticket(
                self.store,
                who,
                title=data["title"],
                body=data["body"],
                kind=data["type"],
                claim=data.get("claim", ""),
                via="agent",
            )
            return self.full(made)
        ticket = self.ticket(data["review"])
        rv.reply(
            self.store, who, ticket, body=data["body"], commit=data.get("commit", ""), via="agent"
        )
        return self.full(self.ticket(data["review"]))


def _handler(hub):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            """Keep the test output quiet."""

        def _send(self, status, payload, headers=()):
            raw = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Length", str(len(raw)))
            for name, value in headers:
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(raw)

        def _serve(self):
            size = int(self.headers.get("Content-Length") or 0)
            data = json.loads(self.rfile.read(size) or b"{}")
            hub.keys_seen.append(self.headers.get("Idempotency-Key"))
            if hub.busy:
                hub.busy -= 1
                return self._send(503, {})
            if hub.limited:
                hub.limited -= 1
                refusal = {"code": "api.rate_limited", "detail": "slow down"}
                return self._send(429, refusal, [("Retry-After", hub.retry_after)])
            url = urlsplit(self.path)
            path = url.path.removeprefix("/api/v1/hub/")
            who = viewer(self.headers["Authorization"].removeprefix("Bearer "))
            try:
                if (self.command, path) == ("GET", "reviews"):
                    return self._send(200, hub.page(parse_qs(url.query)))
                found = hub.answer(self.command, path, data, who)
            except rv.ReviewError as exc:
                return self._send(exc.status, {"code": exc.code, "detail": exc.message})
            return self._send(200, {"data": found})

        do_GET = do_POST = do_PATCH = _serve

    return Handler


class running:
    """``with running(hub) as address``: serve ``hub`` until the block ends."""

    def __init__(self, hub):
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), _handler(hub))

    def __enter__(self):
        threading.Thread(target=self._server.serve_forever, daemon=True).start()
        return f"http://127.0.0.1:{self._server.server_port}"

    def __exit__(self, *exc):
        self._server.shutdown()
        self._server.server_close()


# EOF
