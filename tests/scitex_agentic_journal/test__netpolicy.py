"""Outbound-network policy: resolve-then-connect, refusing non-public targets.

IP-literal URLs resolve without DNS, so these tests run offline.
"""

from __future__ import annotations

import pytest
from scitex_agentic_journal._netpolicy import (
    OutboundBlockedError,
    git_pin_args,
    GitTooOldError,
    git_source_policy,
    require_git_version,
    vet_https_url,
)

BLOCKED = [
    "https://127.0.0.1/repo.git",
    "https://localhost/repo.git",
    "https://169.254.169.254/latest/meta-data/",
    "https://10.1.2.3/repo.git",
    "https://192.168.1.10/repo.git",
    "https://100.64.0.6/repo.git",
    "https://0.0.0.0/repo.git",
    "https://[::1]/repo.git",
    "https://[::ffff:127.0.0.1]/repo.git",
    "https://[fe80::1]/repo.git",
    "https://[::7f00:1]/repo.git",
    "https://[64:ff9b::7f00:1]/repo.git",
    "https://[64:ff9b:1::a01:203]/repo.git",
    "https://[2001:0:7f00:1::1]/repo.git",
    "https://[2002:7f00:1::1]/repo.git",
]


@pytest.mark.parametrize("url", BLOCKED)
def test_non_public_destinations_are_refused(url):
    # Arrange
    target = url
    # Act
    call = lambda: vet_https_url(target)
    # Assert
    with pytest.raises(OutboundBlockedError):
        call()


@pytest.mark.parametrize(
    "url",
    ["http://1.1.1.1/repo.git", "https://user:pw@1.1.1.1/repo.git", "file:///etc"],
)
def test_non_https_or_credentialed_urls_are_refused(url):
    # Arrange
    target = url
    # Act
    call = lambda: vet_https_url(target)
    # Assert
    with pytest.raises(OutboundBlockedError):
        call()


def test_public_address_is_vetted_and_pinned():
    # Arrange
    target = vet_https_url("https://1.1.1.1:443/repo.git")
    # Act
    args = git_pin_args(target)
    # Assert
    assert args == [
        "-c",
        "http.curloptResolve=1.1.1.1:443:1.1.1.1",
        "-c",
        "http.followRedirects=false",
    ]


def test_public_ipv6_address_is_bracketed_in_the_pin():
    # Arrange
    target = vet_https_url("https://[2606:4700:4700::1111]/repo.git")
    # Act
    args = git_pin_args(target)
    # Assert
    assert (
        args[1] == "http.curloptResolve=2606:4700:4700::1111:443:[2606:4700:4700::1111]"
    )


@pytest.mark.parametrize("url", [*BLOCKED, "/srv/repo", "file:///srv/repo"])
def test_git_source_policy_refuses_what_is_not_public_https(url):
    # Arrange
    target = url
    # Act
    call = lambda: git_source_policy(target)
    # Assert
    with pytest.raises(OutboundBlockedError):
        call()


@pytest.mark.parametrize("url", BLOCKED)
def test_git_source_policy_checks_https_also_where_local_paths_are_allowed(url):
    # Arrange
    target = url
    # Act
    call = lambda: git_source_policy(target, allow_local=True)
    # Assert
    with pytest.raises(OutboundBlockedError):
        call()


def test_git_source_policy_turns_redirects_off():
    # Arrange
    url = "https://1.1.1.1/repo.git"
    # Act
    args, _ = git_source_policy(url)
    # Assert
    assert "http.followRedirects=false" in args


def test_git_source_policy_limits_git_to_https():
    # Arrange
    url = "https://1.1.1.1/repo.git"
    # Act
    _, env = git_source_policy(url)
    # Assert
    assert env == {"GIT_ALLOW_PROTOCOL": "https"}


@pytest.mark.parametrize("url", ["https://1.1.1.1:port/x", "https://[::1/x"])
def test_malformed_https_urls_are_refused(url):
    # Arrange
    target = url
    # Act
    call = lambda: vet_https_url(target)
    # Assert
    with pytest.raises(OutboundBlockedError):
        call()


@pytest.mark.parametrize("port", ["0", "22", "80", "8443"])
def test_only_the_https_port_is_accepted(port):
    # Arrange
    url = f"https://1.1.1.1:{port}/repo.git"
    # Act
    call = lambda: vet_https_url(url)
    # Assert
    with pytest.raises(OutboundBlockedError):
        call()


@pytest.mark.parametrize(
    "said", ["git version 2.36.9\n", "git version 1.8.3.1\n", "", "unknown"]
)
def test_git_that_ignores_the_checked_address_is_refused(said):
    # Arrange
    text = said
    # Act
    call = lambda: require_git_version(text)
    # Assert
    with pytest.raises(GitTooOldError, match="git 2.37 or newer is needed"):
        call()


@pytest.mark.parametrize(
    "said",
    ["git version 2.37.0\n", "git version 2.39.3 (Apple Git-146)\n", "git version 3.0.1"],
)
def test_git_that_keeps_to_the_checked_address_is_accepted(said):
    # Arrange
    text = said
    # Act
    outcome = require_git_version(text)
    # Assert
    assert outcome is None


def test_git_source_policy_asks_the_git_that_will_clone(tmp_path):
    # Arrange
    missing = str(tmp_path / "no-git-here")
    # Act
    call = lambda: git_source_policy("https://1.1.1.1/repo.git", git=missing)
    # Assert
    with pytest.raises(GitTooOldError):
        call()
