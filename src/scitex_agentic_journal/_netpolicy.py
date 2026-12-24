"""Outbound-network policy for fetches a submission can steer.

A submission names URLs the journal then fetches (today: the repository it
clones). Without a policy, an ``https://`` URL could point the journal at
its own loopback services, the cloud metadata endpoint or private networks
(server-side request forgery).

The policy is **resolve-then-connect**:

1. resolve the host once;
2. refuse if *any* resolved address is loopback, private, link-local,
   multicast, reserved, unspecified or otherwise not globally routable
   (IPv4-mapped IPv6 addresses are checked as IPv4);
3. connect only to the vetted address. For git this pins libcurl with
   ``http.curloptResolve`` and disables redirects, so a later DNS answer
   (rebinding) or a redirect cannot reach a different host.
"""

from __future__ import annotations

import ipaddress
import re
import socket
import subprocess
from dataclasses import dataclass
from urllib.parse import urlsplit


#: IPv6 ranges that carry an IPv4 address inside. Named here because Python
#: versions differ in what they call global.
_IPV4_CARRIERS = tuple(
    ipaddress.IPv6Network(net)
    for net in (
        "::/96",  # IPv4-compatible
        "64:ff9b::/96",  # NAT64
        "64:ff9b:1::/48",  # NAT64, local use
        "2001::/32",  # Teredo
        "2002::/16",  # 6to4
    )
)
HTTPS_PORT = 443
#: Older versions ignore ``http.curloptResolve`` without a word.
MIN_GIT = (2, 37)


class OutboundBlockedError(RuntimeError):
    """The destination is not allowed by the outbound-network policy."""


class GitTooOldError(RuntimeError):
    """The installed git cannot be pinned to a checked address."""


@dataclass(frozen=True)
class VettedTarget:
    host: str
    port: int
    address: str


def _is_public(addr: str) -> bool:
    ip = ipaddress.ip_address(addr)
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    if ip.version == 6 and any(ip in net for net in _IPV4_CARRIERS):
        return False
    return ip.is_global and not (
        ip.is_loopback
        or ip.is_private
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def resolve_public(host: str, port: int) -> str:
    """Resolve ``host`` and return one address, refusing any non-public answer."""
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError) as e:
        raise OutboundBlockedError(f"cannot resolve {host!r}: {e}") from e
    addresses = sorted({info[4][0] for info in infos})
    if not addresses:
        raise OutboundBlockedError(f"{host!r} resolved to no address")
    blocked = [a for a in addresses if not _is_public(a)]
    if blocked:
        raise OutboundBlockedError(
            f"{host!r} resolves to non-public address(es) {blocked}; "
            "outbound fetches may only reach globally routable hosts"
        )
    return addresses[0]


def vet_https_url(url: str) -> VettedTarget:
    """Check an ``https://`` URL against the policy and return the pinned target."""
    try:
        parts = urlsplit(url)
        given_port = parts.port
    except ValueError as e:
        raise OutboundBlockedError(f"{url!r} is not a valid URL: {e}") from e
    if parts.scheme != "https" or not parts.hostname:
        raise OutboundBlockedError(f"{url!r} is not an https:// URL with a host")
    if parts.username or parts.password:
        raise OutboundBlockedError(f"{url!r} embeds credentials")
    if given_port not in (None, HTTPS_PORT):
        raise OutboundBlockedError(f"{url!r} names a port other than {HTTPS_PORT}")
    address = resolve_public(parts.hostname, HTTPS_PORT)
    return VettedTarget(parts.hostname, HTTPS_PORT, address)


def git_pin_args(target: VettedTarget) -> list[str]:
    """``git -c`` arguments that pin the connection to the vetted address."""
    address = f"[{target.address}]" if ":" in target.address else target.address
    return [
        "-c",
        f"http.curloptResolve={target.host}:{target.port}:{address}",
        "-c",
        "http.followRedirects=false",
    ]


def require_git_version(said: str) -> None:
    """Refuse a git whose ``git --version`` output ``said`` is below :data:`MIN_GIT`."""
    found = re.search(r"git version (\d+)\.(\d+)", said)
    if found is None or (int(found[1]), int(found[2])) < MIN_GIT:
        raise GitTooOldError(
            f"git {MIN_GIT[0]}.{MIN_GIT[1]} or newer is needed to clone a submitted "
            f"repository; found {said.strip() or 'no version'!r}"
        )


def git_source_policy(
    url: str, *, allow_local: bool = False, git: str = "git"
) -> tuple[list[str], dict[str, str]]:
    """``git`` arguments and environment for cloning a submitted ``url``.

    The one check before any clone of a submitted repository. Only
    ``https://`` URLs that pass :func:`vet_https_url` are accepted.
    ``allow_local`` (tests, operator-run local journals) also admits paths and
    ``file://``; an ``https://`` URL is checked all the same. ``git`` is the
    executable that will clone: it must be able to keep to the checked address.
    """
    if url.startswith("https://"):
        pin = git_pin_args(vet_https_url(url))
        try:
            said = subprocess.run(
                [git, "--version"], capture_output=True, text=True, timeout=10
            ).stdout
        except (OSError, subprocess.TimeoutExpired):
            said = ""
        require_git_version(said)
    elif allow_local:
        pin = []
    else:
        raise OutboundBlockedError(
            f"repository url {url!r} is not https://; only public https "
            "repositories are accepted"
        )
    return pin, {"GIT_ALLOW_PROTOCOL": "https:file" if allow_local else "https"}
