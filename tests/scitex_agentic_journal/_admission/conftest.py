"""Check host capabilities only for tests that need them."""

import pytest

from scitex_agentic_journal._admission._sandbox_proc import cgroup_delegation


@pytest.fixture
def cgroup_status():
    """An inaccessible session bus must not interrupt test collection."""
    try:
        return cgroup_delegation()
    except OSError as exc:
        pytest.skip(f"Cannot check cgroup delegation: {exc}")
