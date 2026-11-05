"""Exact-URL acquisition with SSRF defences bound to the connected address (plan M5 fetch contract, E4).

One approved URL becomes at most one HTTP GET. The hostname is resolved once; every address must be
public (mixed public/private fails). The socket is opened to the validated address itself and its peer
is checked again after connecting, so no second resolution can redirect us. HTTPS verifies the
certificate against the hostname (SNI). No proxy, netrc, cookie, auth, compression, retry or redirect:
a 3xx response is reported as a *new* resource that needs its own approval. Only HTML or plain text up
to ``MAX_BYTES``, or a PDF up to ``MAX_PDF_BYTES``, is accepted, and nothing in a page (links, scripts, images)
is ever fetched.

Pinned HTTPX cannot bind its connection to a pre-validated address through its public API, so this
uses the standard library's ``http.client`` over a socket we open ourselves (no new dependency).
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import http.client
import ipaddress
import re
import socket
import ssl
import time
from urllib.parse import urljoin, urlsplit

from ..contracts import SafeError

MAX_URL = 2048
MAX_BYTES = 2 * 1024 * 1024
MAX_PDF_BYTES = 8 * 1024 * 1024           # papers are larger than pages (S0: 2 of 6 arXiv PDFs exceed 2 MiB)
TIMEOUT_SECONDS = 20.0
CONNECT_SECONDS = 10.0
ALLOWED_TYPES = ("text/html", "text/plain", "application/pdf")


def max_bytes(content_type: str) -> int:
    return MAX_PDF_BYTES if content_type == "application/pdf" else MAX_BYTES
USER_AGENT = "Chitragupta/0.3 (user-approved exact-URL fetch)"
_BAD_PERCENT = re.compile(r"%(?![0-9A-Fa-f]{2})")
_HOST = re.compile(r"^[A-Za-z0-9.-]{1,253}$")


@dataclass(frozen=True)
class Target:
    url: str          # the requested spelling (fragment kept for display, never sent)
    scheme: str
    host: str         # IDNA/ASCII host, or an IP literal
    port: int
    request_path: str


@dataclass(frozen=True)
class FetchResult:
    outcome: str                      # completed | redirect | refused | failed | uncertain
    reason: str
    status: int | None = None
    content_type: str | None = None
    body: bytes = field(default=b"", repr=False)
    digest: str | None = None
    redirect_to: str | None = None
    address: str | None = None
    charset: str | None = None


def parse_target(url: str) -> Target:
    """Validate an exact URL against the fetch contract; never normalises it silently."""
    if not isinstance(url, str) or not 1 <= len(url) <= MAX_URL or "\\" in url \
            or any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in url) or _BAD_PERCENT.search(url):
        raise SafeError("url_invalid")
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        raise SafeError("url_invalid") from None
    scheme = parts.scheme.lower()
    if scheme not in ("http", "https") or parts.username is not None or parts.password is not None \
            or not parts.hostname:
        raise SafeError("url_invalid")
    default = 80 if scheme == "http" else 443
    if port not in (None, default):
        raise SafeError("url_port_refused")
    raw_host = parts.hostname
    if "%" in raw_host:
        raise SafeError("url_invalid")
    try:
        ipaddress.ip_address(raw_host)
        host = raw_host
    except ValueError:
        try:
            host = raw_host.encode("idna").decode("ascii").lower()
        except UnicodeError:
            raise SafeError("url_invalid") from None
        if not _HOST.match(host) or host.endswith(".") or ".." in host:
            raise SafeError("url_invalid")
    path = parts.path or "/"
    return Target(url, scheme, host, default, path + ("?" + parts.query if parts.query else ""))


def public_address(value: str) -> bool:
    """Only globally routable unicast; IPv4-mapped/compatible IPv6 is judged by its IPv4 address."""
    address = ipaddress.ip_address(value.split("%", 1)[0])
    if isinstance(address, ipaddress.IPv6Address):
        if address.ipv4_mapped is not None:
            address = address.ipv4_mapped
        elif address.sixtofour is not None or address.teredo is not None:
            return False          # tunnelled addresses can hide private endpoints
    return bool(address.is_global and not address.is_multicast and not address.is_reserved
                and not address.is_unspecified and not address.is_loopback and not address.is_link_local)


def charset_of(content_type_header: str | None) -> str | None:
    for part in (content_type_header or "").split(";")[1:]:
        key, _, value = part.strip().partition("=")
        if key.lower() == "charset" and value:
            return value.strip('"').strip()[:40]
    return None


def _resolve(host: str, port: int) -> list[str]:
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM, proto=socket.IPPROTO_TCP)
    return list(dict.fromkeys(info[4][0] for info in infos))


def _connect(address: str, port: int, timeout: float) -> socket.socket:
    return socket.create_connection((address, port), timeout=timeout)


def validated_address(target: Target, resolve=_resolve) -> str:
    try:
        ipaddress.ip_address(target.host)
        addresses = [target.host]
    except ValueError:
        try:
            addresses = resolve(target.host, target.port)
        except OSError:
            raise SafeError("dns_failed") from None
    if not addresses:
        raise SafeError("dns_failed")
    if not all(public_address(a) for a in addresses):
        raise SafeError("address_refused")   # any private/reserved answer refuses the whole name
    return addresses[0]


class _Connection(http.client.HTTPConnection):
    def __init__(self, target: Target, sock_factory, timeout):
        super().__init__(target.host, target.port, timeout=timeout)
        self._factory = sock_factory

    def connect(self):
        self.sock = self._factory()


class _TlsConnection(http.client.HTTPSConnection):
    def __init__(self, target: Target, sock_factory, timeout, context):
        super().__init__(target.host, target.port, timeout=timeout, context=context)
        self._factory, self._tls = sock_factory, context

    def connect(self):
        self.sock = self._tls.wrap_socket(self._factory(), server_hostname=self.host)


def tls_context() -> ssl.SSLContext:
    context = ssl.create_default_context()
    context.check_hostname = True
    context.verify_mode = ssl.CERT_REQUIRED
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    return context


def fetch(url: str, *, resolve=_resolve, connect=_connect, context=None, clock=time.monotonic) -> FetchResult:
    """At most one GET of one approved exact URL. Every failure is a fixed reason, never page text."""
    target = parse_target(url)
    address = validated_address(target, resolve)
    deadline = clock() + TIMEOUT_SECONDS

    def sock_factory():
        sock = connect(address, target.port, CONNECT_SECONDS)
        peer = sock.getpeername()[0]
        if peer.split("%", 1)[0] != address.split("%", 1)[0] or not public_address(peer):
            sock.close()
            raise SafeError("address_changed")    # the connected peer must be the validated address
        sock.settimeout(TIMEOUT_SECONDS)          # per-read bound; the loop below bounds the whole body
        return sock

    connection = (_TlsConnection(target, sock_factory, TIMEOUT_SECONDS, context or tls_context())
                  if target.scheme == "https" else _Connection(target, sock_factory, TIMEOUT_SECONDS))
    host_header = target.host if ":" not in target.host else f"[{target.host}]"
    try:
        try:
            connection.putrequest("GET", target.request_path, skip_host=True, skip_accept_encoding=True)
            for name, value in (("Host", host_header), ("User-Agent", USER_AGENT),
                                ("Accept", "text/html, text/plain;q=0.9"), ("Accept-Encoding", "identity"),
                                ("Connection", "close")):
                connection.putheader(name, value)
            connection.endheaders()
        except SafeError as error:
            return FetchResult("refused", error.code, address=address)
        except (OSError, http.client.HTTPException, ssl.SSLError):
            return FetchResult("failed", "connect_failed", address=address)
        try:
            response = connection.getresponse()
            status = response.status
            if status in (301, 302, 303, 307, 308):
                location = response.getheader("Location")
                return FetchResult("redirect", "redirect_needs_approval", status, address=address,
                                   redirect_to=urljoin(url, location) if location else None)
            if status != 200:
                return FetchResult("failed", f"http_{status}", status, address=address)
            raw_type = response.getheader("Content-Type") or ""
            content_type = raw_type.split(";", 1)[0].strip().lower()
            if content_type not in ALLOWED_TYPES:
                return FetchResult("refused", "unsupported_content", status, content_type, address=address)
            if (response.getheader("Content-Encoding") or "identity").strip().lower() != "identity":
                return FetchResult("refused", "unsupported_encoding", status, content_type, address=address)
            chunks, size = [], 0
            while True:
                if clock() > deadline:
                    return FetchResult("failed", "deadline_exceeded", status, content_type, address=address)
                chunk = response.read(65536)
                if not chunk:
                    break
                size += len(chunk)
                if size > max_bytes(content_type):
                    return FetchResult("refused", "too_large", status, content_type, address=address)
                chunks.append(chunk)
        except (OSError, http.client.HTTPException, ssl.SSLError):
            return FetchResult("failed", "read_failed", address=address)
        body = b"".join(chunks)
        return FetchResult("completed", "ok", status, content_type, body, hashlib.sha256(body).hexdigest(),
                           address=address, charset=charset_of(raw_type))
    finally:
        connection.close()
