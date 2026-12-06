"""The versioned open-review contract a host checks at startup."""

from __future__ import annotations

from scitex_agentic_journal import open_review as rv


def test_the_offered_version_is_major_minor():
    # Arrange
    version = rv.CONTRACT_VERSION
    # Act
    parts = version.split(".")
    # Assert
    assert len(parts) == 2 and all(p.isdigit() for p in parts)


def test_a_host_for_the_same_major_and_an_older_minor_is_accepted():
    # Arrange
    major = rv.CONTRACT_VERSION.split(".")[0]
    # Act
    ok = rv.check_contract(f"{major}.0")
    # Assert
    assert ok == rv.CONTRACT_VERSION


def test_another_major_or_a_newer_minor_fails_loudly():
    # Arrange
    major, minor = (int(p) for p in rv.CONTRACT_VERSION.split("."))
    wanted = (f"{major + 1}.0", f"{major}.{minor + 1}", "one")
    # Act
    failures = []
    for expected in wanted:
        try:
            rv.check_contract(expected)
        except rv.ContractMismatch:
            failures.append(expected)
    # Assert
    assert failures == list(wanted)


def test_is_compatible_compares_major_and_minor():
    # Arrange
    pairs = (("1.0", "1.3"), ("1.4", "1.3"), ("2.0", "1.9"))
    # Act
    results = [rv.is_compatible(want, have) for want, have in pairs]
    # Assert
    assert results == [True, False, False]


# EOF
