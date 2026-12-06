"""Input checks: text, type, claim ids, commit shas."""

from __future__ import annotations

from scitex_agentic_journal import open_review as rv


def refusal(fn, *args):
    try:
        fn(*args)
    except rv.ReviewError as exc:
        return exc.code
    return None


def test_clean_text_strips_and_bounds():
    # Arrange
    values = ("  hi  ", "", "abcdef")
    # Act
    results = [refusal(rv.clean_text, v, 5, "title") for v in values]
    # Assert
    assert (rv.clean_text("  hi  ", 5, "t"), results) == (
        "hi",
        [None, "api.invalid_parameter", "api.invalid_parameter"],
    )


def test_check_kind_accepts_only_the_four_types():
    # Arrange
    kinds = list(rv.TYPES) + ["praise"]
    # Act
    codes = [refusal(rv.check_kind, k) for k in kinds]
    # Assert
    assert codes == [None, None, None, None, "api.invalid_parameter"]


def test_check_claim_reads_claims_only_for_a_well_formed_id():
    # Arrange
    reads = []

    def claims():
        reads.append(1)
        return {"C1": "text"}

    # Act
    results = (
        rv.check_claim("", claims),
        rv.check_claim(" C1 ", claims),
        refusal(rv.check_claim, "-bad", claims),
    )
    # Assert
    assert (results, len(reads)) == (("", "C1", "hub.unknown_claim"), 1)


def test_check_commit_returns_the_full_lower_case_sha():
    # Arrange
    full = "ABCDEF0123456789ABCDEF0123456789ABCDEF01"
    # Act
    sha = rv.check_commit("abcdef0", lambda s: full)
    absent = refusal(rv.check_commit, "abcdef0", lambda s: None)
    # Assert
    assert (sha, absent, rv.is_sha("xyz")) == (
        full.lower(),
        "hub.unknown_commit",
        False,
    )


# EOF
