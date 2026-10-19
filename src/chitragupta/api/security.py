"""Loopback session boundary and bounded ASGI request handling.

Forwarded headers are ignored. No authentication material is logged or persisted.
The only deliberate token display is the explicit CLI's one-time launch prompt.
"""
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
import secrets
import json
import threading
import time
from urllib.parse import parse_qsl

from .errors import ApiError, error_response

COOKIE = "chitragupta_session"
MAX_UPLOAD = 10 * 1024 * 1024
HEADERS = {
    "cache-control": "private, no-store",
    "x-content-type-options": "nosniff",
    "referrer-policy": "no-referrer",
    "cross-origin-resource-policy": "same-origin",
}


@dataclass
class Session:
    owner: str
    csrf: str
    created: float
    touched: float
    expires_wall: float
    buckets: dict = field(default_factory=dict)


class Sessions:
    def __init__(self, settings, *, clock=time.monotonic, wall_clock=time.time):
        self.settings = settings
        self.clock, self.wall_clock = clock, wall_clock
        self.launch_token = secrets.token_urlsafe(32)
        self.sessions = {}
        self.bootstrap_attempts = deque()
        self.lock = threading.RLock()

    def _consume(self, bucket, count, seconds):
        current = self.clock()
        while bucket and bucket[0] <= current - seconds:
            bucket.popleft()
        if len(bucket) >= count:
            raise ApiError("rate_limited")
        bucket.append(current)

    def bootstrap_limit(self):
        with self.lock:
            self._consume(self.bootstrap_attempts, 5, 60)

    def create(self, token):
        with self.lock:
            if self.launch_token is None or not isinstance(token, str) or not token.isascii() or not secrets.compare_digest(token, self.launch_token):
                raise ApiError("unauthenticated")
            sid, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
            current = self.clock()
            session = Session(self.settings.owner_id, csrf, current, current, self.wall_clock() + self.settings.absolute_seconds)
            self.sessions[sid] = session
            self.launch_token = None
            return sid, session

    def get(self, sid):
        with self.lock:
            session = self.sessions.get(sid)
            current = self.clock()
            if session is None:
                raise ApiError("unauthenticated")
            if current - session.created >= self.settings.absolute_seconds or current - session.touched >= self.settings.idle_seconds:
                del self.sessions[sid]
                raise ApiError("unauthenticated")
            session.touched = current
            return session

    def delete(self, sid):
        with self.lock:
            self.sessions.pop(sid, None)

    def rate(self, session, kind):
        with self.lock:
            count, seconds = {"read": (300, 60), "mutation": (60, 60), "import": (10, 3600)}[kind]
            self._consume(session.buckets.setdefault(kind, deque()), count, seconds)

    def state(self, session):
        remaining = min(self.settings.idle_seconds, self.settings.absolute_seconds - (self.clock() - session.created))
        expires = min(session.expires_wall, self.wall_clock() + remaining)
        return {"authenticated": True, "csrf_token": session.csrf,
                "expires_at": datetime.fromtimestamp(expires, timezone.utc).isoformat().replace("+00:00", "Z")}


def one(headers, name, *, required=False):
    values = [value.decode("latin-1") for key, value in headers if key.lower() == name.encode()]
    if len(values) > 1 or required and not values:
        raise ApiError("invalid_request")
    return values[0] if values else None


def cookie_id(headers):
    cookie = one(headers, "cookie") or ""
    values = [part.strip().split("=", 1)[1] for part in cookie.split(";") if "=" in part and part.strip().split("=", 1)[0] == COOKIE]
    if len(values) != 1 or not 32 <= len(values[0]) <= 128:
        raise ApiError("unauthenticated")
    return values[0]


class SecurityMiddleware:
    def __init__(self, app, service=None):
        self.app, self.service = app, service

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = False
        import_acquired = False

        async def secured_send(message):
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                fields = [(k, v) for k, v in message.get("headers", []) if k.lower().decode() not in HEADERS]
                message = dict(message, headers=fields + [(k.encode(), v.encode()) for k, v in HEADERS.items()])
            await send(message)

        try:
            service = self.service
            if service is None:  # Database-free contract app exposes no source data.
                await self.app(scope, receive, secured_send)
                return
            settings, sessions = service.settings, service.sessions
            headers, method, path = scope["headers"], scope["method"], scope["path"]
            host = one(headers, "host", required=True)
            if host not in settings.hosts:
                raise ApiError("host_rejected")
            if not scope.get("client") or scope["client"][0] != "127.0.0.1":
                raise ApiError("host_rejected")
            if one(headers, "sec-fetch-site") == "cross-site":
                raise ApiError("origin_rejected")
            write = method not in ("GET", "HEAD", "OPTIONS")
            if write and one(headers, "origin") not in settings.origins:
                raise ApiError("origin_rejected")
            if method in ("HEAD", "OPTIONS"):
                raise ApiError("invalid_request")
            state = scope.setdefault("state", {})
            state["epoch"] = service.epoch
            bootstrap = path == "/api/v1/session" and method == "POST"
            if bootstrap:
                sessions.bootstrap_limit()
            elif not (path == "/api/v1/health" and method == "GET"):
                sid = cookie_id(headers)
                session = sessions.get(sid)
                state.update(session=session, session_id=sid)
                if write:
                    csrf = one(headers, "x-csrf-token")
                    if csrf is None or not csrf.isascii() or not secrets.compare_digest(csrf, session.csrf):
                        raise ApiError("csrf_failed")
                sessions.rate(session, "mutation" if write else "read")
                if path in ("/api/v1/imports", "/api/v1/imports/preview") and method == "POST":
                    sessions.rate(session, "import")
            allowed = set()
            if method == "GET" and path in ("/api/v1/items", "/api/v1/search"):
                allowed = {"collection", "workflow", "intent", "body_state", "has_conflict", "topic", "include_removed", "sort", "cursor", "limit"}
                if path.endswith("search"):
                    allowed.add("q")
            elif path == "/api/v1/imports" and method == "POST":
                allowed = {"expected_digest", "allow_partial"}
            elif method == "GET" and (path == "/api/v1/imports" or path.startswith("/api/v1/imports/")):
                allowed = {"cursor", "limit"}
            query = parse_qsl(scope.get("query_string", b"").decode("utf-8"), keep_blank_values=True, max_num_fields=20)
            if any(k not in allowed for k, _ in query) or len({k for k, _ in query}) != len(query):
                raise ApiError("invalid_request")
            upload = method == "POST" and path in ("/api/v1/imports", "/api/v1/imports/preview")
            json_body = (upload or bootstrap or method == "PUT"
                         or method == "POST" and (path == "/api/v1/erasure" or path.endswith("/current-revision")))
            if json_body and (one(headers, "content-type") or "").split(";", 1)[0].strip().lower() != "application/json":
                raise ApiError("unsupported_media_type")
            if one(headers, "content-encoding") not in (None, "identity"):
                raise ApiError("unsupported_media_type")
            cap = MAX_UPLOAD if upload else 65536 if json_body else 0
            length = one(headers, "content-length")
            if length is not None and (not length.isascii() or not length.isdigit()):
                raise ApiError("invalid_request")
            if length is not None and int(length) > cap:
                raise ApiError("payload_too_large")
            if path == "/api/v1/imports" and method == "POST":
                import_acquired = service.import_lock.acquire(blocking=False)
                if not import_acquired:
                    raise ApiError("import_in_progress")
            chunks, size = [], 0
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return
                if message["type"] != "http.request":
                    raise ApiError("invalid_request")
                chunk = message.get("body", b"")
                size += len(chunk)
                if size > cap:
                    raise ApiError("payload_too_large")
                chunks.append(chunk)
                if not message.get("more_body", False):
                    break
            if length is not None and size != int(length):
                raise ApiError("invalid_request")
            body = b"".join(chunks)
            if json_body and not upload:
                from ..ingestion import _unique_object, _check_depth, _nonfinite
                from ..contracts import SafeError
                try:
                    text = body.decode("utf-8")
                    _check_depth(text, 32)
                    json.loads(text, object_pairs_hook=_unique_object, parse_constant=_nonfinite)
                except (ValueError, UnicodeError, RecursionError, SafeError):
                    raise ApiError("invalid_request") from None
            delivered = False

            async def replay():
                nonlocal delivered
                if not delivered:
                    delivered = True
                    return {"type": "http.request", "body": body, "more_body": False}
                return {"type": "http.disconnect"}

            await self.app(scope, replay, secured_send)
        except ApiError as error:
            if not started:
                await error_response(error.code)(scope, receive, secured_send)
        except (ValueError, UnicodeError):
            if not started:
                await error_response("invalid_request")(scope, receive, secured_send)
        except Exception:
            if not started:
                await error_response("internal_error")(scope, receive, secured_send)
        finally:
            if import_acquired:
                self.service.import_lock.release()
