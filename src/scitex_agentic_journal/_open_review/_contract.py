"""The versioned contract between this domain and a host that stores it.

``CONTRACT_VERSION`` is ``MAJOR.MINOR``. MAJOR changes when a host must
change: a ``ReviewStore`` method or convention, a label or metadata key, an
error code, or a rule's outcome. MINOR changes when something is added that
an older host can ignore. A host states the version it was written for and
calls ``check_contract`` at startup, so the two release independently and a
mismatch fails loudly at boot instead of mid-request.
"""

from __future__ import annotations

from ._errors import ContractMismatch

CONTRACT_NAME = "scitex-agentic-journal.open-review"
CONTRACT_VERSION = "1.0"


def _parse(version: str) -> tuple[int, int]:
    try:
        major, minor = (int(part) for part in str(version).split("."))
    except ValueError:
        raise ContractMismatch(
            f"{CONTRACT_NAME}: version must be MAJOR.MINOR, got {version!r}"
        ) from None
    return major, minor


def is_compatible(expected: str, offered: str = CONTRACT_VERSION) -> bool:
    """Same MAJOR, and the offered MINOR is at least the expected one."""
    want, have = _parse(expected), _parse(offered)
    return want[0] == have[0] and have[1] >= want[1]


def check_contract(expected: str) -> str:
    """Return ``CONTRACT_VERSION`` if it satisfies ``expected``; else raise.

    ``expected`` is the version the host was written for.
    """
    if not is_compatible(expected):
        raise ContractMismatch(
            f"{CONTRACT_NAME}: host expects {expected}, "
            f"scitex-agentic-journal offers {CONTRACT_VERSION}"
        )
    return CONTRACT_VERSION


# EOF
