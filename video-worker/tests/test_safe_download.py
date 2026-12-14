from __future__ import annotations

import socket

import pytest

from app.safe_download import (
    SafeDownloadError,
    safe_http_download,
    validate_download_url,
)


class _FakeResponse:
    def __init__(self, chunks, *, headers=None, is_redirect=False):
        self._chunks = chunks
        self.headers = {} if headers is None else headers
        self.is_redirect = is_redirect
        self.raise_for_status_called = False

    def raise_for_status(self):
        self.raise_for_status_called = True

    def iter_content(self, chunk_size=1024):
        yield from self._chunks


class _FakeSession:
    def __init__(self, response):
        self._response = response
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return self._response


def _public_dns(monkeypatch):
    def fake_getaddrinfo(host, port, *args, **kwargs):
        return [
            (
                socket.AF_INET,
                socket.SOCK_STREAM,
                socket.IPPROTO_TCP,
                "",
                ("93.184.216.34", port or 443),
            )
        ]

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)


def test_validate_rejects_non_http_scheme():
    with pytest.raises(SafeDownloadError) as exc:
        validate_download_url("ftp://example.com/file.bin")
    assert exc.value.reason == "blocked_scheme"


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/a",
        "http://169.254.169.254/",
        "http://10.0.0.1/",
    ],
)
def test_validate_blocks_literal_internal_ips(url):
    with pytest.raises(SafeDownloadError) as exc:
        validate_download_url(url)
    assert exc.value.reason == "blocked_ip"


def test_validate_allows_public_host(monkeypatch):
    _public_dns(monkeypatch)
    assert validate_download_url("https://example.com/media.bin") == (
        "https://example.com/media.bin"
    )


def test_size_cap_raises_before_buffering_past_limit(monkeypatch):
    _public_dns(monkeypatch)
    response = _FakeResponse([b"x" * 8, b"x" * 8])
    session = _FakeSession(response)

    with pytest.raises(SafeDownloadError) as exc:
        safe_http_download(
            "https://example.com/big.bin",
            session=session,
            max_bytes=10,
        )

    assert exc.value.reason == "max_size_exceeded"
    assert session.calls[0][1]["allow_redirects"] is False
    assert session.calls[0][1]["stream"] is True


def test_happy_path_returns_bytes(monkeypatch):
    _public_dns(monkeypatch)
    response = _FakeResponse([b"hello ", b"world"])
    session = _FakeSession(response)

    data = safe_http_download("https://example.com/a.bin", session=session)

    assert data == b"hello world"
    assert response.raise_for_status_called is True


def test_dest_writes_file(monkeypatch, tmp_path):
    _public_dns(monkeypatch)
    response = _FakeResponse([b"abc", b"def"])
    session = _FakeSession(response)
    dest = tmp_path / "out.bin"

    result = safe_http_download(
        "https://example.com/a.bin",
        session=session,
        dest=dest,
    )

    assert result == b""
    assert dest.read_bytes() == b"abcdef"


def test_redirect_without_location_rejected(monkeypatch):
    _public_dns(monkeypatch)
    response = _FakeResponse([], headers={}, is_redirect=True)
    session = _FakeSession(response)

    with pytest.raises(SafeDownloadError) as exc:
        safe_http_download("https://example.com/a.bin", session=session)

    assert exc.value.reason == "redirect_without_location"


def test_fake_ip_dns_blocked_by_default_and_allowed_when_opted_in(monkeypatch):
    def fake_tun_dns(host, port, *args, **kwargs):
        return [
            (
                socket.AF_INET,
                socket.SOCK_STREAM,
                socket.IPPROTO_TCP,
                "",
                ("198.18.0.42", port or 443),
            )
        ]

    monkeypatch.setattr(socket, "getaddrinfo", fake_tun_dns)
    monkeypatch.delenv("SAFE_DOWNLOAD_ALLOW_FAKE_IP", raising=False)
    with pytest.raises(SafeDownloadError) as exc:
        validate_download_url("https://upload.wikimedia.org/a.jpg")
    assert exc.value.reason == "blocked_ip"

    monkeypatch.setenv("SAFE_DOWNLOAD_ALLOW_FAKE_IP", "true")
    assert (
        validate_download_url("https://upload.wikimedia.org/a.jpg")
        == "https://upload.wikimedia.org/a.jpg"
    )
    # Direct literal IP in 198.18.0.0/15 or RFC1918/metadata MUST stay blocked
    for bad in ("http://198.18.0.42/a.jpg", "http://169.254.169.254/", "http://127.0.0.1/"):
        with pytest.raises(SafeDownloadError) as lit_exc:
            validate_download_url(bad)
        assert lit_exc.value.reason == "blocked_ip"
