"""GitHub REST API client: read-only, token from the local key file, bounded, never logs the token.

Verified against GitHub's REST documentation (API version 2022-11-28):

- ``GET /user/starred`` lists the authenticated user's starred repositories, 100 per page, newest star first.
  With ``Accept: application/vnd.github.star+json`` every entry is ``{"starred_at", "repo"}``. The next page
  is announced in the ``Link`` header (``rel="next"``).
- ``GET /repos/{owner}/{repo}/readme`` returns the preferred README as base64 JSON with its path and blob sha,
  or 404 when there is none. A conditional request (``If-None-Match`` with the stored ETag) answers 304 when
  it is unchanged, and an authenticated 304 does not count against the rate limit.
- ``GET /repos/{owner}/{repo}/commits/{ref}`` with ``Accept: application/vnd.github.sha`` returns the commit
  sha as text; ``GET /repos/{owner}/{repo}/git/trees/{sha}?recursive=1`` lists files (``truncated`` when
  very large); ``GET /repos/{owner}/{repo}/contents/{path}?ref={sha}`` returns one file (base64, up to 1 MB).
- Primary rate limit: ``x-ratelimit-remaining`` / ``x-ratelimit-reset``. Secondary limits answer 403 or 429,
  usually with ``retry-after``. Requests here stop before the primary limit runs out instead of hitting it.

The token is read from the Git-ignored ``.env.chitragupta-github-local`` (only ``GITHUB_STARS_TOKEN``), held in
a ``Secret``, sent only to api.github.com, and never logged, stored, returned or shown. Failures are fixed codes.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import re
import stat
import time

from ..config_paths import GITHUB_ENV_VARIABLE, REPO_ROOT, configured
from ..contracts import SafeError
from ..learning.providers import Secret

TOKEN_ENV = configured(GITHUB_ENV_VARIABLE, REPO_ROOT / ".env.chitragupta-github-local")
TOKEN_KEY = "GITHUB_STARS_TOKEN"
MAX_ENV_BYTES = 4096
API = "https://api.github.com"
API_VERSION = "2022-11-28"
USER_AGENT = "chitragupta-github-stars"
CONNECT_SECONDS = 10
READ_SECONDS = 30
MAX_BODY_BYTES = 8 * 1024 * 1024
RETRIES = 3                      # network errors and 5xx: at most this many attempts in all, with backoff
RATE_RESERVE = 50                # stop before the primary limit, leaving room for the owner's other tools
MAX_WAIT_SECONDS = 60            # a short secondary-limit wait is honoured once; longer ones stop the run
_NEXT = re.compile(r'<([^>]+)>;\s*rel="next"')


def setup_issue(path: Path = TOKEN_ENV) -> str | None:
    try:
        load_token(path)
    except SafeError as error:
        return error.code
    return None


def load_token(path: Path = TOKEN_ENV) -> Secret:
    """``GITHUB_STARS_TOKEN`` from the local key file; other lines are refused. Fixed error codes only."""
    try:
        info = path.lstat()
    except FileNotFoundError:
        raise SafeError("github_token_missing") from None
    except OSError:
        raise SafeError("github_token_file_invalid") from None
    if (not stat.S_ISREG(info.st_mode) or path.is_symlink() or info.st_size > MAX_ENV_BYTES
            or getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)):
        raise SafeError("github_token_file_invalid")
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except (OSError, UnicodeError):
        raise SafeError("github_token_file_invalid") from None
    value = None
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, raw = line.partition("=")
        key, raw = key.strip(), raw.strip()
        if not sep or key != TOKEN_KEY or value is not None:
            raise SafeError("github_token_file_invalid")
        if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in "\"'":
            raw = raw[1:-1]
        value = raw
    if not value:
        raise SafeError("github_token_missing")
    if not (value.isascii() and value.isprintable()):
        raise SafeError("github_token_file_invalid")
    try:
        return Secret(value)
    except SafeError:
        raise SafeError("github_token_file_invalid") from None


class GitHubFailure(Exception):
    """A fixed code: github_auth_failed, github_rate_limited, github_unreachable, github_error, github_not_found,
    github_request_cap."""

    def __init__(self, code: str, reset: str | None = None):
        super().__init__(code)
        self.code, self.reset = code, reset


class Response:
    def __init__(self, status: int, body: bytes, headers):
        self.status, self.body, self.headers = status, body, headers

    def json(self):
        import json
        return json.loads(self.body.decode("utf-8"))

    @property
    def next_url(self) -> str | None:
        match = _NEXT.search(self.headers.get("link", ""))
        return match.group(1) if match else None


def _reset_iso(value) -> str | None:
    try:
        return datetime.fromtimestamp(int(value), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except (TypeError, ValueError, OverflowError, OSError):
        return None


class GitHubClient:
    """Sequential GET requests to api.github.com only, counted against ``max_requests``."""

    def __init__(self, token: Secret, *, transport=None, max_requests: int = 2000, sleep=time.sleep):
        import httpx
        self._httpx = httpx
        self._token = token
        self._sleep = sleep
        self.max_requests = max_requests
        self.requests = 0
        self.remaining: int | None = None
        self.reset: str | None = None
        self._client = httpx.Client(
            transport=transport or httpx.HTTPTransport(retries=0, trust_env=False),
            timeout=httpx.Timeout(READ_SECONDS, connect=CONNECT_SECONDS), follow_redirects=False, trust_env=False,
            headers={"User-Agent": USER_AGENT, "X-GitHub-Api-Version": API_VERSION})

    def close(self):
        self._client.close()

    def get(self, url: str, *, params=None, accept="application/vnd.github+json", etag: str | None = None,
            allow=(200,)) -> Response:
        """One GET with bounded retries. ``allow`` lists statuses returned to the caller (200 always; 304/404
        when asked); everything else becomes a ``GitHubFailure``."""
        if not url.startswith(API + "/"):
            raise GitHubFailure("github_error")           # never send the token anywhere else
        headers = {"Accept": accept, "Authorization": "Bearer " + self._token.reveal()}
        if etag:
            headers["If-None-Match"] = etag
        waited = False
        for attempt in range(RETRIES):
            if self.requests >= self.max_requests:
                raise GitHubFailure("github_request_cap")
            if self.remaining is not None and self.remaining <= RATE_RESERVE:
                raise GitHubFailure("github_rate_limited", self.reset)
            self.requests += 1
            try:
                response = self._client.get(url, params=params, headers=headers)
                body = response.content[:MAX_BODY_BYTES + 1]
            except self._httpx.HTTPError:
                if attempt + 1 < RETRIES:
                    self._sleep(2 ** attempt)
                    continue
                raise GitHubFailure("github_unreachable") from None
            self._observe(response.headers)
            status = response.status_code
            if status in allow:
                if len(body) > MAX_BODY_BYTES:
                    raise GitHubFailure("github_error")
                return Response(status, body, response.headers)
            if status == 401:
                raise GitHubFailure("github_auth_failed")
            if status in (403, 429):
                retry_after = response.headers.get("retry-after")
                if response.headers.get("x-ratelimit-remaining") == "0":
                    raise GitHubFailure("github_rate_limited", self.reset)
                if retry_after and retry_after.isdigit() and int(retry_after) <= MAX_WAIT_SECONDS and not waited:
                    waited = True
                    self._sleep(int(retry_after))
                    continue
                if status == 429 or retry_after:
                    raise GitHubFailure("github_rate_limited", self.reset)
                raise GitHubFailure("github_auth_failed" if status == 403 else "github_error")
            if status == 404:
                raise GitHubFailure("github_not_found")
            if status >= 500 and attempt + 1 < RETRIES:
                self._sleep(2 ** attempt)
                continue
            raise GitHubFailure("github_error")
        raise GitHubFailure("github_unreachable")

    def _observe(self, headers):
        remaining = headers.get("x-ratelimit-remaining")
        if remaining is not None and remaining.isdigit():
            self.remaining = int(remaining)
        reset = _reset_iso(headers.get("x-ratelimit-reset"))
        if reset:
            self.reset = reset
