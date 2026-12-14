"""SSRF-guarded HTTP download helper shared across providers.

Validates every URL/hop against private/loopback/link-local address ranges,
enforces a hard byte cap, and optionally streams straight to a file.
"""
from __future__ import annotations

import ipaddress
import os
import socket
from contextlib import ExitStack
from pathlib import Path
from urllib.parse import urljoin, urlparse

MAX_DOWNLOAD_BYTES = 80 * 1024 * 1024

_MAX_REDIRECTS = 5
_CHUNK_SIZE = 64 * 1024
# RFC 2544 benchmark block reused by TUN/Fake-IP resolvers (Clash/sing-box).
_FAKE_IP_NET = ipaddress.ip_network("198.18.0.0/15")

_BLOCKED_ATTRS = (
    "is_private",
    "is_loopback",
    "is_link_local",
    "is_multicast",
    "is_reserved",
    "is_unspecified",
)


class SafeDownloadError(Exception):
    def __init__(self, reason: str, detail: str = ""):
        self.reason = reason
        self.detail = detail
        super().__init__(f"{reason}:{detail}" if detail else reason)


def _allow_fake_ip_dns() -> bool:
    return os.environ.get("SAFE_DOWNLOAD_ALLOW_FAKE_IP", "false").lower() == "true"


def _is_blocked(
    ip: ipaddress.IPv4Address | ipaddress.IPv6Address,
    *,
    allow_fake_ip: bool = False,
) -> bool:
    if allow_fake_ip and isinstance(ip, ipaddress.IPv4Address) and ip in _FAKE_IP_NET:
        return False
    return any(getattr(ip, attr) for attr in _BLOCKED_ATTRS)


def validate_download_url(url: str) -> str:
    parsed = urlparse(url)
    if (parsed.scheme or "").lower() not in {"http", "https"}:
        raise SafeDownloadError("blocked_scheme", parsed.scheme or "")

    host = parsed.hostname
    if not host:
        raise SafeDownloadError("missing_host")

    # Literal IP hosts are NEVER exempted by SAFE_DOWNLOAD_ALLOW_FAKE_IP.
    try:
        literal_ip = ipaddress.ip_address(host)
    except ValueError:
        literal_ip = None
    if literal_ip is not None:
        if _is_blocked(literal_ip, allow_fake_ip=False):
            raise SafeDownloadError("blocked_ip", str(literal_ip))
        return url

    try:
        infos = socket.getaddrinfo(host, parsed.port, proto=socket.IPPROTO_TCP)
    except OSError:
        # Non-resolving hosts cannot be connected to; bail out early without
        # raising. Note the TOCTOU limit: the connect resolves again later.
        return url

    allow_fake_ip = _allow_fake_ip_dns()
    for info in infos:
        try:
            ip = ipaddress.ip_address(info[4][0])
        except ValueError:
            continue
        if _is_blocked(ip, allow_fake_ip=allow_fake_ip):
            raise SafeDownloadError("blocked_ip", str(ip))

    return url


def safe_http_download(
    url: str,
    *,
    session=None,
    headers: dict | None = None,
    params: dict | None = None,
    timeout: int = 45,
    max_bytes: int = MAX_DOWNLOAD_BYTES,
    dest=None,
    headers_out: dict | None = None,
) -> bytes:
    if session is None:
        from app.http_client import session as http_session

        session = http_session

    current = validate_download_url(url)
    resp = None
    for hop in range(_MAX_REDIRECTS + 1):
        resp = session.get(
            current,
            headers=headers,
            params=params,
            timeout=timeout,
            stream=True,
            allow_redirects=False,
        )
        if resp.is_redirect is True:
            if hop >= _MAX_REDIRECTS:
                raise SafeDownloadError("too_many_redirects")
            location = resp.headers.get("Location") if resp.headers else None
            if not location:
                raise SafeDownloadError("redirect_without_location")
            current = urljoin(current, location)
            validate_download_url(current)
            continue
        break

    resp.raise_for_status()

    if headers_out is not None:
        headers_out.update(dict(resp.headers or {}))

    dest_path = Path(dest) if dest is not None else None
    written = 0
    chunks: list[bytes] = []
    with ExitStack() as stack:
        handle = (
            stack.enter_context(dest_path.open("wb")) if dest_path is not None else None
        )
        for chunk in resp.iter_content(chunk_size=_CHUNK_SIZE):
            if not chunk:
                continue
            written += len(chunk)
            if written > max_bytes:
                raise SafeDownloadError("max_size_exceeded")
            if handle is not None:
                handle.write(chunk)
            else:
                chunks.append(chunk)

    if written <= 0:
        raise SafeDownloadError("empty_download")

    if dest_path is not None:
        return b""
    return b"".join(chunks)
