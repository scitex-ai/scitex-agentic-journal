"""Refusals raised by the open-review domain."""

from __future__ import annotations


class ReviewError(Exception):
    """A refused review action.

    ``status`` is the HTTP-style status a host answers with (400, 403, 404,
    409), ``code`` the stable error code (part of the contract) and
    ``message`` a short human sentence.
    """

    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


class ContractMismatch(RuntimeError):
    """The host expects an open-review contract this package does not offer."""


def not_found(message: str = "not found") -> ReviewError:
    return ReviewError(404, "api.not_found", message)


def invalid(message: str) -> ReviewError:
    return ReviewError(400, "api.invalid_parameter", message)


def forbidden(message: str) -> ReviewError:
    return ReviewError(403, "api.forbidden", message)


# EOF
