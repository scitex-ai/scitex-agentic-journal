"""The Hub's review tickets over its HTTP API (``/api/v1/hub/reviews``)."""

from __future__ import annotations

import stat
import time
import uuid
from pathlib import Path
from urllib.parse import urlsplit

import requests

from ._documents import ExchangeError

TIMEOUT_S = 30
PAGE = 200
#: Seconds to wait before each further try while the Hub restarts.
WAITS_S = (2, 5, 15, 30)
#: The longest wait a busy Hub (429) may ask for; a longer one is reported instead.
MAX_WAIT_S = 120
_BUSY = 429
_RESTARTING = {502, 503}
_LOCAL = {"localhost", "127.0.0.1", "::1"}


def read_key(path) -> str:
    """The API key in ``path``; refused if others can read the file."""
    file = Path(path).expanduser()
    if stat.S_IMODE(file.stat().st_mode) & 0o077:
        raise ExchangeError(f"{file} can be read by others; run: chmod 600 {file}")
    key = file.read_text(encoding="utf-8").strip()
    if not key:
        raise ExchangeError(f"{file} is empty")
    return key


def _asked_wait(answer) -> int:
    """The seconds in ``Retry-After``; 0 when the Hub names none."""
    value = answer.headers.get("Retry-After", "").strip()
    return int(value) if value.isdecimal() else 0


class HubTickets:
    """The review tickets of one project, seen by one account."""

    def __init__(self, base_url: str, project: str, key: str, session=None, waits=WAITS_S, page=PAGE):
        parts = urlsplit(base_url)
        if parts.scheme != "https" and parts.hostname not in _LOCAL:
            raise ExchangeError("the Hub address must start with https://")
        self._url = f"{base_url.rstrip('/')}/api/v1/hub"
        self._project = project.replace("/", "~")
        self._key = key
        self._session = session or requests.Session()
        self._waits = tuple(waits)
        self._page = page

    def _call(self, method: str, path: str, **kwargs):
        """The ``data`` of the Hub's answer."""
        return self._request(method, path, **kwargs)["data"]

    def _request(self, method: str, path: str, **kwargs) -> dict:
        headers = {"Authorization": f"Bearer {self._key}"}
        if method != "GET":
            headers["Idempotency-Key"] = str(uuid.uuid4())
        # The same Idempotency-Key in every try: a post that did arrive counts once.
        for wait in (*self._waits, None):
            try:
                answer = self._session.request(
                    method,
                    f"{self._url}/{path}",
                    headers=headers,
                    timeout=TIMEOUT_S,
                    allow_redirects=False,
                    **kwargs,
                )
            except requests.RequestException as exc:
                raise ExchangeError(f"{method} {path}: {type(exc).__name__}") from None
            if answer.status_code not in {_BUSY, *_RESTARTING} or wait is None:
                break
            if answer.status_code == _BUSY:
                wait = max(wait, _asked_wait(answer))
                if wait > MAX_WAIT_S:
                    break
            time.sleep(wait)
        try:
            data = answer.json()
        except ValueError:
            data = {}
        if not answer.ok or "data" not in data:
            code = data.get("code") or "no code"
            detail = data.get("detail") or data.get("title") or ""
            if answer.status_code == _BUSY:
                asked = _asked_wait(answer)
                detail += f" (try again in {asked} s)" if asked else " (try again later)"
            raise HubRefusal(f"{method} {path}: {answer.status_code} {code} {detail}", code)
        return data

    def username(self) -> str:
        """The account this key belongs to (needs the scope ``hub:users:read``)."""
        return self._call("GET", "users/me")["username"]

    def list(self) -> list:
        """Every ticket of the project, each with its thread."""
        params = {"project": self._project, "limit": self._page}
        rows = []
        while True:
            answer = self._request("GET", "reviews", params=params)
            rows += answer["data"]
            if not answer.get("next_cursor"):
                return [self._call("GET", f"reviews/{row['id']}") for row in rows]
            params = {**params, "cursor": answer["next_cursor"]}

    def open(self, *, title: str, body: str, claim: str = "", kind: str = "concern"):
        data = {"project": self._project, "title": title, "body": body, "type": kind}
        if claim:
            data["claim"] = claim
        return self._call("POST", "reviews", json=data)

    def reply(self, ticket: str, *, body: str, commit: str = ""):
        data = {"review": ticket, "body": body}
        if commit:
            data["commit"] = commit
        return self._call("POST", "review-replies", json=data)

    def resolve(self, ticket: str):
        return self._call("PATCH", f"reviews/{ticket}", json={"status": "resolved"})


class HubRefusal(ExchangeError):
    """The Hub said no; ``code`` is its stable error code."""

    def __init__(self, message: str, code: str):
        super().__init__(message)
        self.code = code


# EOF
