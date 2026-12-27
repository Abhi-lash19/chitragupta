"""Loopback session boundary and bounded ASGI request handling.

Forwarded headers never grant access: X-Forwarded-Host, set by the Next transport proxy, must also be an
allowed host, and every other forwarding header is ignored. No authentication material is logged. On the local
backend sessions persist as the SHA-256 of their id (D-83, ``chitragupta.access``); the passphrase only as a
scrypt hash. The only deliberate token display is the explicit CLI's one-time launch prompt.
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
DRAIN_LIMIT = MAX_UPLOAD + 1024 * 1024   # bytes read and discarded at most before an early error response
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
    persisted_touch: float = 0.0       # wall time last written to the store (0: not persisted)


class Sessions:
    """Sign-in sessions. With a ``store`` (local backend, D-83) they also persist across restarts and the owner
    passphrase works any number of times; the printed launch token still works once."""

    def __init__(self, settings, *, clock=time.monotonic, wall_clock=time.time, store=None):
        self.settings = settings
        self.clock, self.wall_clock = clock, wall_clock
        self.store = store
        self.launch_token = secrets.token_urlsafe(32)
        self.sessions = {}
        self.bootstrap_attempts = deque()
        self.lock = threading.RLock()

    def _forget(self, sid):
        self.sessions.pop(sid, None)
        if self.store is not None:
            from ..access import id_hash
            try:
                self.store.delete(id_hash(sid))
            except Exception:
                pass

    def _restore(self, sid):
        """A session saved before a restart, rebuilt with monotonic times; None when unknown or expired."""
        from ..access import id_hash
        try:
            row = self.store.load(id_hash(sid))
        except Exception:
            return None
        if row is None:
            return None
        owner, csrf, created_wall, touched_wall, expires_wall = row
        wall, current = self.wall_clock(), self.clock()
        if (owner != self.settings.owner_id or wall >= expires_wall or wall - created_wall >= self.settings.absolute_seconds
                or wall - touched_wall >= self.settings.idle_seconds):
            self._forget(sid)
            return None
        session = Session(owner, csrf, current - (wall - created_wall), current - (wall - touched_wall), expires_wall,
                          persisted_touch=touched_wall)
        self.sessions[sid] = session
        return session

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

    def create(self, token=None, *, passphrase=None):
        """Exchange the one-time launch token, or the owner passphrase, for a new session."""
        if passphrase is not None:
            # scrypt runs outside the lock; a wrong, missing or unset passphrase is indistinguishable.
            if token is not None or self.store is None or not self.store.verify(self.settings.owner_id, passphrase):
                raise ApiError("unauthenticated")
        with self.lock:
            if passphrase is None:
                if (self.launch_token is None or not isinstance(token, str) or not token.isascii()
                        or not secrets.compare_digest(token, self.launch_token)):
                    raise ApiError("unauthenticated")
                self.launch_token = None
            sid, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
            current, wall = self.clock(), self.wall_clock()
            session = Session(self.settings.owner_id, csrf, current, current, wall + self.settings.absolute_seconds)
            if self.store is not None:
                from ..access import id_hash
                try:
                    self.store.save(id_hash(sid), session.owner, csrf, wall, session.expires_wall)
                    session.persisted_touch = wall
                except Exception:
                    pass                    # still valid in memory; it just will not survive a restart
            self.sessions[sid] = session
            return sid, session

    def get(self, sid):
        with self.lock:
            session = self.sessions.get(sid)
            if session is None and self.store is not None:
                session = self._restore(sid)
            current = self.clock()
            if session is None:
                raise ApiError("unauthenticated")
            if current - session.created >= self.settings.absolute_seconds or current - session.touched >= self.settings.idle_seconds:
                self._forget(sid)
                raise ApiError("unauthenticated")
            session.touched = current
            if self.store is not None and session.persisted_touch:
                from ..access import TOUCH_SECONDS, id_hash
                wall = self.wall_clock()
                if wall - session.persisted_touch >= TOUCH_SECONDS:
                    try:
                        alive = self.store.touch(id_hash(sid), wall)
                    except Exception:
                        alive = None        # storage trouble: never fails the request
                    if alive is False:      # revoked elsewhere: takes effect within TOUCH_SECONDS
                        self._forget(sid)
                        raise ApiError("unauthenticated")
                    if alive:
                        session.persisted_touch = wall
            return session

    def delete(self, sid):
        with self.lock:
            self._forget(sid)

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
        # A request rejected before its body is read still has body bytes on the connection. Before an error
        # response they are drained (bounded) so a keep-alive client or proxy can reuse the connection; if
        # that is impossible the response says Connection: close. Closing without draining would make the
        # Next proxy, still writing the body, report a 500 instead of this API's fixed error.
        raw = {k.lower(): v for k, v in scope.get("headers", [])}
        body_pending = b"transfer-encoding" in raw or raw.get(b"content-length", b"0").strip() not in (b"0", b"")
        received = 0

        async def drain() -> bool:
            nonlocal received
            declared = raw.get(b"content-length", b"").strip()
            if declared.isdigit() and int(declared) > DRAIN_LIMIT:
                return False
            while received <= DRAIN_LIMIT:
                message = await receive()
                if message["type"] != "http.request":
                    return False
                received += len(message.get("body", b""))
                if not message.get("more_body", False):
                    return received <= DRAIN_LIMIT
            return False

        transport_done = False

        async def settle_body():
            """Drain unread body bytes before an error response; otherwise the response closes the connection."""
            nonlocal body_pending
            if body_pending and not transport_done:
                try:
                    body_pending = not await drain()
                except Exception:
                    body_pending = True

        async def secured_send(message):
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                fields = [(k, v) for k, v in message.get("headers", []) if k.lower().decode() not in HEADERS]
                extra = [(b"connection", b"close")] if body_pending else []
                message = dict(message, headers=fields + [(k.encode(), v.encode()) for k, v in HEADERS.items()] + extra)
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
            # The Next transport proxy connects with this API's origin as Host and forwards the browser's Host here.
            # It can only narrow access: a rebinding hostname routed through Next is refused like a direct one.
            forwarded_host = one(headers, "x-forwarded-host")
            if forwarded_host is not None and forwarded_host not in settings.hosts:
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
                allowed = {"collection", "workflow", "intent", "body_state", "has_conflict", "topic", "category",
                           "label_origin", "include_removed", "sort", "cursor", "limit"}
                if path.endswith("search"):
                    allowed.add("q")
            elif method == "GET" and path == "/api/v1/organization/topics":
                allowed = {"after", "limit"}
            elif method == "GET" and path == "/api/v1/knowledge":
                allowed = {"limit"}
            elif method == "GET" and path == "/api/v1/knowledge/neighborhood":
                allowed = {"item_id", "limit"}
            elif method == "GET" and (path.startswith("/api/v1/topics/") and path.endswith("/items")
                                      or path == "/api/v1/github/repos"):
                allowed = {"cursor", "limit"}
            elif method == "GET" and path == "/api/v1/drafts":
                allowed = {"kind", "parent_id"}
            elif method == "GET" and path == "/api/v1/library-map/search":
                allowed = {"q"}
            elif method == "GET" and path == "/api/v1/research":
                allowed = {"anchor_item_id"}
            elif method == "GET" and path == "/api/v1/library-map/review":
                allowed = {"status", "cursor"}
            elif method == "GET" and path.startswith("/api/v1/library-map/nodes/"):
                allowed = {"sort", "cursor"}
            elif method == "DELETE" and path.startswith("/api/v1/organization/topics/"):
                allowed = {"preview"}
            elif path == "/api/v1/imports" and method == "POST":
                allowed = {"expected_digest", "allow_partial"}
            elif method == "GET" and (path == "/api/v1/imports" or path.startswith("/api/v1/imports/")):
                allowed = {"cursor", "limit"}
            query = parse_qsl(scope.get("query_string", b"").decode("utf-8"), keep_blank_values=True, max_num_fields=20)
            if any(k not in allowed for k, _ in query) or len({k for k, _ in query}) != len(query):
                raise ApiError("invalid_request")
            upload = method == "POST" and path in ("/api/v1/imports", "/api/v1/imports/preview")
            json_body = (upload or bootstrap or method == "PUT"
                         or method == "POST" and (path == "/api/v1/erasure" or path.endswith("/current-revision")
                                                  or path in ("/api/v1/learning/reconcile", "/api/v1/learning/batches")
                                                  or path.startswith("/api/v1/learning/batches/") and path.endswith("/control")
                                                  or path.startswith("/api/v1/items/") and path.endswith("/learning")
                                                  or path.startswith("/api/v1/items/") and path.endswith("/learn/messages")
                                                  or path == "/api/v1/ask/messages"
                                                  or path.startswith("/api/v1/items/") and path.endswith("/placements")
                                                  or path in ("/api/v1/library-map/decide", "/api/v1/library-map/nodes")
                                                  or path == "/api/v1/organization/topics"
                                                  or path.startswith("/api/v1/organization/topics/") and path.endswith("/merge")
                                                  or path == "/api/v1/lessons"
                                                  or path.startswith("/api/v1/lessons/")
                                                  and path.endswith(("/versions", "/messages"))
                                                  or path == "/api/v1/memory/clear"
                                                  or path == "/api/v1/drafts"
                                                  or path == "/api/v1/knowledge/feedback"
                                                  or path.startswith("/api/v1/knowledge/discoveries/")
                                                  or path.startswith("/api/v1/learning-path/concepts/")
                                                  and path.endswith("/correction")
                                                  or path == "/api/v1/research"
                                                  or path.startswith("/api/v1/research/")
                                                  and path.endswith(("/resources", "/fetches", "/assessments",
                                                                     "/report/versions", "/review",
                                                                     "/investigations"))))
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
            chunks = []
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return
                if message["type"] != "http.request":
                    raise ApiError("invalid_request")
                chunk = message.get("body", b"")
                received += len(chunk)
                last = not message.get("more_body", False)
                if received > cap:
                    transport_done = last
                    raise ApiError("payload_too_large")
                chunks.append(chunk)
                if last:
                    transport_done = True
                    break
            if length is not None and received != int(length):
                raise ApiError("invalid_request")   # framing is in doubt: the response closes the connection
            body_pending = False                    # every body byte was read; the connection is reusable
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
                # The body is fully read; later receives wait for the real disconnect. Reporting a disconnect
                # here would make a streaming response (Learn answers) stop as soon as it starts.
                return await receive()

            await self.app(scope, replay, secured_send)
        except ApiError as error:
            if not started:
                await settle_body()
                await error_response(error.code)(scope, receive, secured_send)
        except (ValueError, UnicodeError):
            if not started:
                await settle_body()
                await error_response("invalid_request")(scope, receive, secured_send)
        except Exception:
            if not started:
                await settle_body()
                await error_response("internal_error")(scope, receive, secured_send)
        finally:
            if import_acquired:
                self.service.import_lock.release()
