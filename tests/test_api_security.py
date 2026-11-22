"""M4 real API-to-SQLite tests. Only in-process HTTP and invented source data."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from chitragupta.api import create_app
from chitragupta.api.settings import Settings
from chitragupta.api.security import COOKIE, HEADERS, MAX_UPLOAD, Sessions
from chitragupta.contracts import SafeError
from chitragupta.library import LibraryRepository, PHRASE
from chitragupta.storage import Repository
from tests.helpers import envelope, record, SENTINEL

ORIGIN = "http://127.0.0.1:8000"


class ApiSecurityTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        if os.name == "nt":
            from chitragupta.windows_security import protect_private_path
            protect_private_path(self.root)
        for target in ("socket.create_connection", "socket.getaddrinfo"):
            blocker = patch(target, side_effect=AssertionError("Outbound access forbidden"))
            blocker.start()
            self.addCleanup(blocker.stop)
        self.path = self.root / "api.sqlite3"
        self.raw = json.dumps(envelope(record(text="aliceunique sqlite"), record(2, text=""))).encode()
        with LibraryRepository(self.path) as repo:
            repo.migrate()
            repo.commit_import("alice", self.raw, hashlib.sha256(self.raw).hexdigest())
            bobraw = json.dumps(envelope(record(3, text="bobunique sqlite"))).encode()
            repo.commit_import("bob", bobraw, hashlib.sha256(bobraw).hexdigest())
            self.item = repo.list_items("alice")["items"][0]["id"]
            self.revision = repo.get_item("alice", self.item)["current_revision_id"]
            self.bob = repo.list_items("bob")["items"][0]["id"]
            self.bob_revision = repo.get_item("bob", self.bob)["current_revision_id"]
            self.bob_run = repo.list_imports("bob")["runs"][0]["id"]
        self.app, self.client, self.csrf = self.authenticated()

    def authenticated(self, owner="alice", *, settings=None):
        app = create_app(settings=settings or Settings(self.path, owner))
        client = TestClient(app, base_url=ORIGIN, client=("127.0.0.1", 50123), raise_server_exceptions=False)
        self.addCleanup(client.close)
        self.addCleanup(self.stop_organizer, app.state.service.organizer)
        response = client.post("/api/v1/session", headers={"Origin": ORIGIN}, json={"launch_token": app.state.service.sessions.launch_token})
        self.assertEqual(response.status_code, 200, response.text)
        return app, client, response.json()["csrf_token"]

    @staticmethod
    def stop_organizer(organizer):
        """An import starts organizing in the background; it must not hold the database while the directory is deleted."""
        organizer.stop_all()
        if organizer.thread is not None:
            organizer.thread.join(timeout=30)

    def headers(self, csrf=None):
        return {"Origin": ORIGIN, "X-CSRF-Token": csrf or self.csrf}

    def error(self, response, status, code):
        self.assertEqual((response.status_code, response.json()), (status, {"error": {"code": code}}))
        for name, value in HEADERS.items():
            self.assertEqual(response.headers[name], value)
        self.assertNotIn("access-control-allow-origin", response.headers)

    def test_real_preview_commit_search_detail_triage_provenance_and_removal(self):
        raw = json.dumps(envelope(record(4, text="zephyrquill evidence"))).encode()
        preview = self.client.post("/api/v1/imports/preview", headers=self.headers() | {"Content-Type": "application/json"}, content=raw)
        self.assertEqual(preview.status_code, 200, preview.text)
        self.assertEqual(preview.json()["effects"]["inserted"], 1)
        before = self.client.get("/api/v1/items").json()["total"]
        commit = self.client.post("/api/v1/imports", params={"expected_digest": preview.json()["file_digest"]},
                                  headers=self.headers() | {"Content-Type": "application/json"}, content=raw)
        self.assertEqual(commit.status_code, 200, commit.text)
        self.assertEqual(commit.json()["status"], "completed")
        self.assertEqual(self.client.get("/api/v1/items").json()["total"], before + 1)
        results = self.client.get("/api/v1/search", params={"q": "zephyrquill"}).json()
        self.assertEqual(results["total"], 1)
        item = results["items"][0]["id"]
        detail = self.client.get(f"/api/v1/items/{item}")
        self.assertEqual(detail.json()["text"], "zephyrquill evidence")
        self.assertEqual(detail.json()["learning"],
                         {"state": "not_enabled", "reason": "policy_required", "card_id": None, "fake": False})
        annotation = self.client.put(f"/api/v1/items/{item}/annotation", headers=self.headers() | {"If-Match": "0"},
                                    json={"user_title": "renamedterm", "note": "secret_not_searchable", "workflow_state": "archived"})
        self.assertEqual(annotation.status_code, 200, annotation.text)
        self.assertEqual(self.client.get("/api/v1/search?q=renamedterm").json()["total"], 1)
        self.assertEqual(self.client.get("/api/v1/search?q=secret_not_searchable").json()["total"], 0)
        provenance = self.client.get(f"/api/v1/items/{item}/provenance")
        self.assertEqual(len(provenance.json()["observations"]), 1)
        for path in (f"/items/{item}", f"/items/{item}/provenance", "/imports", f"/imports/{commit.json()['id']}"):
            response = self.client.get("/api/v1" + path)
            self.assertEqual(response.status_code, 200, response.text)
            self.assertNotIn('"raw_json"', response.text)
            self.assertNotIn('"envelope', response.text)
            self.assertNotIn('"owner_id"', response.text)
            for name, value in HEADERS.items():
                self.assertEqual(response.headers[name], value)
        self.assertEqual(self.client.post(f"/api/v1/items/{item}/removal", headers=self.headers()).status_code, 200)
        self.assertEqual(self.client.get("/api/v1/search?q=zephyrquill").json()["total"], 0)
        self.assertEqual(self.client.delete(f"/api/v1/items/{item}/removal", headers=self.headers()).status_code, 200)

    def test_every_data_route_requires_authentication_and_all_mutations_require_csrf_origin(self):
        read_paths = ["/session", "/items", f"/items/{self.item}", f"/items/{self.item}/revisions",
            f"/items/{self.item}/revisions/{self.revision}", f"/items/{self.item}/provenance", "/search?q=sqlite",
            "/imports", f"/imports/{self.bob_run}", "/erasure"]
        writes = [("DELETE", "/session", None), ("PUT", f"/items/{self.item}/annotation", {}),
            ("POST", f"/items/{self.item}/current-revision", {"revision_id": self.revision, "expected_current_revision_id": self.revision}),
            ("POST", f"/items/{self.item}/removal", None), ("DELETE", f"/items/{self.item}/removal", None),
            ("POST", "/imports/preview", {}), ("POST", "/imports?expected_digest=" + "a" * 64, {}),
            ("POST", "/erasure", {"confirmation": PHRASE})]
        anonymous = TestClient(self.app, base_url=ORIGIN, client=("127.0.0.1", 50000), raise_server_exceptions=False)
        self.addCleanup(anonymous.close)
        for path in read_paths:
            self.error(anonymous.get("/api/v1" + path), 401, "unauthenticated")
        for method, path, body in writes:
            args = {"json": body} if body is not None else {}
            self.error(anonymous.request(method, "/api/v1" + path, headers=self.headers(), **args), 401, "unauthenticated")
            self.error(self.client.request(method, "/api/v1" + path, headers={"Origin": ORIGIN}, **args), 403, "csrf_failed")
            self.error(self.client.request(method, "/api/v1" + path, headers=self.headers("x" * 43), **args), 403, "csrf_failed")
            self.error(self.client.request(method, "/api/v1" + path, headers=self.headers() | {"Origin": "https://attacker.invalid"}, **args), 403, "origin_rejected")
        self.assertEqual(anonymous.get("/api/v1/health").json(), {"status": "ok"})

    def test_host_origin_fetch_metadata_forwarded_headers_and_nonloopback_client(self):
        for host in ("attacker.invalid:8000", "127.0.0.1:8001", "localhost", "127.0.0.1:8000.attacker.invalid"):
            self.error(self.client.get("/api/v1/health", headers={"Host": host, "X-Forwarded-Host": "127.0.0.1:8000"}), 421, "host_rejected")
        # Forwarded headers never grant access. The Next transport proxy replaces Host with the API origin and
        # forwards the browser's host as X-Forwarded-Host, so that value must also be allowlisted (M5:
        # DNS-rebinding through the routed hop). The standard Forwarded header stays ignored.
        self.assertEqual(self.client.get("/api/v1/health", headers={"Forwarded": "host=attacker.invalid"}).status_code, 200)
        self.assertEqual(self.client.get("/api/v1/health", headers={"X-Forwarded-Host": "127.0.0.1:3000"}).status_code, 200)
        for forwarded in ("attacker.invalid", "attacker.invalid:3000", "127.0.0.1:3001", "localhost"):
            self.error(self.client.get("/api/v1/health", headers={"X-Forwarded-Host": forwarded}), 421, "host_rejected")
        self.error(self.client.get("/api/v1/health", headers=[("X-Forwarded-Host", "127.0.0.1:3000"), ("X-Forwarded-Host", "127.0.0.1:3000")]), 400, "invalid_request")
        self.error(self.client.get("/api/v1/items", headers={"Sec-Fetch-Site": "cross-site"}), 403, "origin_rejected")
        self.error(self.client.post(f"/api/v1/items/{self.item}/removal", headers={"X-CSRF-Token": self.csrf}), 403, "origin_rejected")
        self.error(self.client.options("/api/v1/items", headers={"Origin": "https://attacker.invalid", "Access-Control-Request-Method": "PUT"}), 400, "invalid_request")
        other = TestClient(self.app, base_url=ORIGIN, client=("10.0.0.1", 50123), raise_server_exceptions=False)
        self.addCleanup(other.close)
        self.error(other.get("/api/v1/health", headers={"X-Forwarded-For": "127.0.0.1"}), 421, "host_rejected")
        with self.assertRaisesRegex(SafeError, "invalid_configuration"):
            Settings(self.path, host="0.0.0.0")

    def test_session_one_time_cookie_logout_expiry_rate_and_cross_session_csrf(self):
        app = create_app(settings=Settings(self.path, "alice", idle_seconds=10, absolute_seconds=25))
        clock = [100.0]
        app.state.service.sessions = Sessions(app.state.service.settings, clock=lambda: clock[0])
        token = app.state.service.sessions.launch_token
        client = TestClient(app, base_url=ORIGIN, client=("127.0.0.1", 50000), raise_server_exceptions=False)
        self.addCleanup(client.close)
        first = client.post("/api/v1/session", headers={"Origin": ORIGIN}, json={"launch_token": token})
        self.assertEqual(first.status_code, 200)
        cookie = first.headers["set-cookie"].lower()
        for attribute in ("httponly", "samesite=strict", "path=/api"):
            self.assertIn(attribute, cookie)
        self.assertNotIn("domain=", cookie)
        self.assertNotIn("secure", cookie)  # Explicit HTTP-loopback exception.
        self.error(client.post("/api/v1/session", headers={"Origin": ORIGIN}, json={"launch_token": token}), 401, "unauthenticated")
        self.error(client.post(f"/api/v1/items/{self.item}/removal", headers=self.headers()), 403, "csrf_failed")
        clock[0] += 10
        self.error(client.get("/api/v1/session"), 401, "unauthenticated")
        for _ in range(3):
            self.error(client.post("/api/v1/session", headers={"Origin": ORIGIN}, json={"launch_token": "invalid-launch-token"}), 401, "unauthenticated")
        self.error(client.post("/api/v1/session", headers={"Origin": ORIGIN}, json={"launch_token": "invalid-launch-token"}), 429, "rate_limited")
        self.assertEqual(self.client.delete("/api/v1/session", headers=self.headers()).status_code, 204)
        self.error(self.client.get("/api/v1/session"), 401, "unauthenticated")

    def test_absolute_expiry_is_not_extended_by_activity(self):
        settings = Settings(self.path, "alice", idle_seconds=10, absolute_seconds=25)
        app, client, _ = self.authenticated(settings=settings)
        clock = [0.0]
        store = app.state.service.sessions
        store.clock = lambda: clock[0]
        session = next(iter(store.sessions.values()))
        session.created = session.touched = 0
        for time in (8, 16, 24):
            clock[0] = time
            self.assertEqual(client.get("/api/v1/session").status_code, 200)
        clock[0] = 25
        self.error(client.get("/api/v1/session"), 401, "unauthenticated")

    def test_other_owner_and_nonexistent_ids_are_indistinguishable(self):
        for item in (self.bob, "f" * 32):
            for tail in ("", "/revisions", f"/revisions/{self.bob_revision}", "/provenance"):
                self.error(self.client.get(f"/api/v1/items/{item}{tail}"), 404, "not_found")
            self.error(self.client.put(f"/api/v1/items/{item}/annotation", headers=self.headers() | {"If-Match": "0"}, json={}), 404, "not_found")
            self.error(self.client.post(f"/api/v1/items/{item}/removal", headers=self.headers()), 404, "not_found")
            self.error(self.client.post(f"/api/v1/items/{item}/current-revision", headers=self.headers(),
                json={"revision_id": self.bob_revision, "expected_current_revision_id": self.bob_revision}), 404, "not_found")
        self.error(self.client.get(f"/api/v1/imports/{self.bob_run}"), 404, "not_found")
        self.error(self.client.get(f"/api/v1/items/{self.item}/revisions/{self.bob_revision}"), 404, "not_found")
        self.assertEqual(self.client.get("/api/v1/search?q=bobunique").json()["total"], 0)
        self.assertEqual(self.client.get("/api/v1/items").json()["total"], 2)

    def test_bounded_input_fixed_errors_query_owner_and_log_redaction(self):
        for query in ("owner=bob", "limit=51", "limit=1&limit=2", "cursor=" + SENTINEL):
            self.error(self.client.get("/api/v1/items?" + query), 400, "invalid_request")
        self.error(self.client.get(f"/api/v1/items/{self.item}?owner=bob"), 400, "invalid_request")
        for body in ({"owner": SENTINEL}, {"note": SENTINEL * 400}, {"intent_override_set": "true"}, {"topics": ["x"]}):
            self.error(self.client.put(f"/api/v1/items/{self.item}/annotation", headers=self.headers() | {"If-Match": "0"}, json=body), 400, "invalid_request")
        self.error(self.client.put(f"/api/v1/items/{self.item}/annotation", headers=self.headers() | {"If-Match": "0", "Content-Type": "application/json"},
                                  content=b'{"note":"one","note":"two"}'), 400, "invalid_request")
        self.error(self.client.post("/api/v1/imports/preview", headers=self.headers() | {"Content-Type": "multipart/form-data"}, content=b"x"), 415, "unsupported_media_type")
        self.error(self.client.post("/api/v1/imports/preview", headers=self.headers() | {"Content-Type": "application/json"}, content=b'{"count":0,"count":0,"tweets":[]}'), 422, "invalid_json")
        captured = io.StringIO()
        with redirect_stdout(captured), redirect_stderr(captured), patch.object(LibraryRepository, "get_item", side_effect=RuntimeError(SENTINEL)):
            self.error(self.client.get(f"/api/v1/items/{self.item}"), 500, "internal_error")
        self.assertNotIn(SENTINEL, captured.getvalue())

    def test_exact_upload_bound_and_chunked_one_over_are_rejected_before_parsing(self):
        raw = json.dumps(envelope()).encode()
        exact = raw + b" " * (MAX_UPLOAD - len(raw))
        response = self.client.post("/api/v1/imports/preview", headers=self.headers() | {"Content-Type": "application/json"}, content=exact)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["total"], 0)
        self.error(self.client.post("/api/v1/imports/preview", headers=self.headers() | {"Content-Type": "application/json"}, content=exact + b" "), 413, "payload_too_large")
        consumed = []
        chunks = iter((exact, b" ", b"must-not-read"))
        messages = []
        async def receive():
            chunk = next(chunks)
            consumed.append(len(chunk))
            return {"type": "http.request", "body": chunk, "more_body": True}
        async def send(message):
            messages.append(message)
        headers = [(b"host", b"127.0.0.1:8000"), (b"origin", ORIGIN.encode()), (b"x-csrf-token", self.csrf.encode()),
            (b"cookie", f"{COOKIE}={self.client.cookies.get(COOKIE)}".encode()), (b"content-type", b"application/json")]
        scope = dict(type="http", asgi={"version": "3.0"}, http_version="1.1", method="POST", scheme="http", path="/api/v1/imports/preview",
                     raw_path=b"/api/v1/imports/preview", query_string=b"", root_path="", headers=headers, client=("127.0.0.1", 50000), server=("127.0.0.1", 8000))
        asyncio.run(self.app(scope, receive, send))
        self.assertEqual(consumed, [MAX_UPLOAD, 1])
        self.assertEqual(next(m["status"] for m in messages if m["type"] == "http.response.start"), 413)

    def test_early_rejection_drains_the_body_or_closes_the_connection(self):
        # M5: an error sent before the request body is read must leave a reusable connection (drain, bounded)
        # or say Connection: close. Otherwise a keep-alive proxy (such as the former Next rewrite) either sends its
        # next request into the unread body (ECONNRESET) or, if the API simply closes, turns 413 into 500.
        from chitragupta.api.security import DRAIN_LIMIT
        consumed = []

        def call(method, path, headers, chunks):
            sent, pending = [], iter(chunks)
            consumed.clear()
            async def receive():
                chunk, more = next(pending, (b"", False))
                consumed.append(len(chunk))
                return {"type": "http.request", "body": chunk, "more_body": more}
            async def send(message):
                sent.append(message)
            scope = dict(type="http", asgi={"version": "3.0"}, http_version="1.1", method=method, scheme="http", path=path,
                         raw_path=path.encode(), query_string=b"", root_path="", client=("127.0.0.1", 50000), server=("127.0.0.1", 8000),
                         headers=[(b"host", b"127.0.0.1:8000"), (b"origin", ORIGIN.encode()), (b"content-type", b"application/json"), *headers])
            asyncio.run(self.app(scope, receive, send))
            start = next(m for m in sent if m["type"] == "http.response.start")
            return start["status"], dict((k.lower(), v) for k, v in start["headers"]).get(b"connection")
        session = [(b"x-csrf-token", self.csrf.encode()), (b"cookie", f"{COOKIE}={self.client.cookies.get(COOKIE)}".encode())]
        preview = "/api/v1/imports/preview"
        mib = b"x" * (1024 * 1024)
        # One byte over, delivered in full: refused by Content-Length, drained, connection reusable.
        over = [(mib, True)] * 10 + [(b"x", False)]
        self.assertEqual(call("POST", preview, [*session, (b"content-length", str(MAX_UPLOAD + 1).encode())], over), (413, None))
        self.assertEqual(sum(consumed), MAX_UPLOAD + 1)
        # Declared beyond the drain bound: refused without reading, connection closed.
        self.assertEqual(call("POST", preview, [*session, (b"content-length", str(DRAIN_LIMIT + 1).encode())], [(mib, True)] * 20), (413, b"close"))
        self.assertEqual(consumed, [])
        # An endless chunked body: reading stops just past the drain bound and the connection closes.
        endless = iter(lambda: (mib, True), None)
        self.assertEqual(call("POST", preview, [*session, (b"transfer-encoding", b"chunked")], endless), (413, b"close"))
        self.assertLessEqual(sum(consumed), DRAIN_LIMIT + len(mib))
        # Unauthenticated with a small body: drained, reusable.
        self.assertEqual(call("POST", preview, [(b"content-length", b"4")], [(b"{}  ", False)]), (401, None))
        self.assertEqual(call("POST", f"/api/v1/items/{self.item}/removal", [*session[1:], (b"content-length", b"0")], []), (403, None))
        self.assertEqual(call("GET", "/api/v1/items/" + "0" * 32, session, []), (404, None))
        self.assertEqual(call("POST", preview, [*session, (b"content-length", b"4")], [(b"null", False)]), (422, None),
                         "a fully read body keeps the connection reusable")

    def test_startup_never_migrates_and_missing_db_is_not_created(self):
        old_path = self.root / "old.sqlite3"
        with Repository(old_path) as repo:
            repo.migrate()
        app, client, csrf = self.authenticated(settings=Settings(old_path, "alice"))
        self.assertEqual(client.get("/api/v1/health").json(), {"status": "migration_required"})
        self.error(client.get("/api/v1/items"), 503, "migration_required")
        self.error(client.post("/api/v1/imports/preview", headers=self.headers(csrf) | {"Content-Type": "application/json"}, content=self.raw), 503, "migration_required")
        with Repository(old_path, readonly=True) as repo:
            self.assertEqual(repo.connection.execute("SELECT count(*) FROM schema_migrations").fetchone()[0], 8)
        missing = self.root / "missing.sqlite3"
        _, client, csrf = self.authenticated(settings=Settings(missing, "alice"))
        self.error(client.get("/api/v1/health"), 503, "database_unavailable")
        self.error(client.post(f"/api/v1/items/{self.item}/removal", headers=self.headers(csrf)), 503, "database_unavailable")
        self.assertFalse(missing.exists())

    def test_concurrent_annotation_updates_preserve_one_winner(self):
        barrier = threading.Barrier(2)
        def save(title):
            barrier.wait(timeout=10)
            return self.client.put(f"/api/v1/items/{self.item}/annotation", headers=self.headers() | {"If-Match": "0"}, json={"user_title": title})
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(save, ["first", "second"]))
        self.assertEqual(sorted(r.status_code for r in results), [200, 412])
        winner = next(r.json() for r in results if r.status_code == 200)
        self.assertEqual(self.client.get(f"/api/v1/items/{self.item}").json()["annotation"], winner)

    def test_inflight_upload_blocks_second_import_and_cannot_repopulate_after_erasure(self):
        reached, release = threading.Event(), threading.Event()
        raw = json.dumps(envelope(record(7, text="late_import"))).encode()
        def chunks():
            reached.set()
            yield raw[:5]
            if not release.wait(10):
                raise RuntimeError("test_timeout")
            yield raw[5:]
        def upload():
            return self.client.post("/api/v1/imports", params={"expected_digest": hashlib.sha256(raw).hexdigest()},
                headers=self.headers() | {"Content-Type": "application/json"}, content=chunks())
        with ThreadPoolExecutor(1) as pool:
            pending = pool.submit(upload)
            try:
                self.assertTrue(reached.wait(10))
                second = self.client.post("/api/v1/imports", params={"expected_digest": hashlib.sha256(raw).hexdigest()},
                    headers=self.headers() | {"Content-Type": "application/json"}, content=raw)
                self.error(second, 409, "import_in_progress")
                erased = self.client.post("/api/v1/erasure", headers=self.headers(), json={"confirmation": PHRASE})
                self.assertEqual(erased.status_code, 200, erased.text)
                self.assertEqual(erased.json()["items"], 2)
            finally:
                release.set()
            self.error(pending.result(timeout=10), 409, "import_in_progress")
        self.assertEqual(self.client.get("/api/v1/items").json()["total"], 0)
        _, bob, _ = self.authenticated("bob")
        self.assertEqual(bob.get("/api/v1/search?q=bobunique").json()["total"], 1)
        self.assertFalse(self.app.state.service.import_lock.locked())

    def test_rate_limits_and_failed_import_release(self):
        def freeze_clock(app):
            store = app.state.service.sessions
            now = [store.clock()]
            store.clock = lambda: now[0]
            return now

        # Request processing can take longer than a rate window on a busy runner.
        # Advance only the session clock so the assertions measure the limits.
        freeze_clock(self.app)
        for _ in range(10):
            self.error(self.client.post("/api/v1/imports/preview", headers=self.headers() | {"Content-Type": "application/json"}, content=b"broken"), 422, "invalid_json")
        self.error(self.client.post("/api/v1/imports/preview", headers=self.headers() | {"Content-Type": "application/json"}, content=self.raw), 429, "rate_limited")
        app, client, csrf = self.authenticated()
        clock = freeze_clock(app)
        for _ in range(60):
            self.assertEqual(client.post(f"/api/v1/items/{self.item}/removal", headers=self.headers(csrf)).status_code, 200)
        self.error(client.post(f"/api/v1/items/{self.item}/removal", headers=self.headers(csrf)), 429, "rate_limited")
        clock[0] += 59
        self.error(client.post(f"/api/v1/items/{self.item}/removal", headers=self.headers(csrf)), 429, "rate_limited")
        clock[0] += 1
        self.assertEqual(client.post(f"/api/v1/items/{self.item}/removal", headers=self.headers(csrf)).status_code, 200)
        app, client, _ = self.authenticated()
        clock = freeze_clock(app)
        for _ in range(300):
            self.assertEqual(client.get("/api/v1/session").status_code, 200)
        self.error(client.get("/api/v1/session"), 429, "rate_limited")
        clock[0] += 59
        self.error(client.get("/api/v1/session"), 429, "rate_limited")
        clock[0] += 1
        self.assertEqual(client.get("/api/v1/session").status_code, 200)
        _, client, csrf = self.authenticated()
        self.error(client.post("/api/v1/imports?expected_digest=" + "0" * 64,
            headers=self.headers(csrf) | {"Content-Type": "application/json"}, content=b"broken"), 422, "invalid_json")
        response = client.post("/api/v1/imports?expected_digest=" + hashlib.sha256(self.raw).hexdigest(),
            headers=self.headers(csrf) | {"Content-Type": "application/json"}, content=self.raw)
        self.assertEqual(response.status_code, 200, response.text)

    def test_revision_conflict_import_refusal_and_atomic_api_failure_recovery(self):
        raw = json.dumps(envelope(record(text="changed evidence"))).encode()
        digest = hashlib.sha256(raw).hexdigest()
        self.error(self.client.post("/api/v1/imports?expected_digest=" + "0" * 64,
            headers=self.headers() | {"Content-Type": "application/json"}, content=raw), 409, "upload_changed")
        with patch("chitragupta.search.sync_item", side_effect=RuntimeError(SENTINEL)):
            self.error(self.client.post("/api/v1/imports?expected_digest=" + digest,
                headers=self.headers() | {"Content-Type": "application/json"}, content=raw), 500, "internal_error")
        self.assertEqual(self.client.get("/api/v1/search?q=changed").json()["total"], 0)
        self.assertEqual(self.client.post("/api/v1/imports?expected_digest=" + digest,
            headers=self.headers() | {"Content-Type": "application/json"}, content=raw).status_code, 200)
        item = next(i["id"] for i in self.client.get("/api/v1/items").json()["items"] if i["body_state"] == "text_present")
        revisions = self.client.get(f"/api/v1/items/{item}/revisions").json()["revisions"]
        old = next(r["id"] for r in revisions if r["is_current"])
        new = next(r["id"] for r in revisions if not r["is_current"])
        body = {"revision_id": new, "expected_current_revision_id": old}
        result = self.client.post(f"/api/v1/items/{item}/current-revision", headers=self.headers(), json=body)
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json()["text"], "changed evidence")
        self.error(self.client.post(f"/api/v1/items/{item}/current-revision", headers=self.headers(), json=body), 409, "revision_changed")
        self.assertEqual(self.client.get("/api/v1/search?q=changed").json()["total"], 1)
        bad = json.dumps(envelope({"id": "bad"})).encode()
        refused = self.client.post("/api/v1/imports?expected_digest=" + hashlib.sha256(bad).hexdigest(),
            headers=self.headers() | {"Content-Type": "application/json"}, content=bad)
        self.assertEqual(refused.json()["status"], "refused")
        self.error(self.client.post("/api/v1/erasure", headers=self.headers(), json={"confirmation": "wrong"}), 422, "confirmation_mismatch")

    def test_cli_serve_checks_schema_and_disables_proxy_and_access_logging(self):
        from chitragupta.cli import parser, execute
        captured = io.StringIO()
        # Learn's startup status reads a key file: point it at a missing one so the test never reads real keys.
        with redirect_stdout(captured), patch("uvicorn.run") as server, \
                patch("chitragupta.learn.runner.AI_ENV", self.path.parent / "no-such-key-file"):
            result = execute(parser().parse_args(["serve", "--database", str(self.path), "--owner", "alice"]))
        self.assertEqual(result, ({"status": "stopped"}, 0))
        self.assertTrue(captured.getvalue().startswith("One-time local launch token: "))
        self.assertIn("Learn: not set up (learn_key_missing)", captured.getvalue())
        self.assertEqual(server.call_args.kwargs["host"], "127.0.0.1")
        self.assertFalse(server.call_args.kwargs["access_log"])
        self.assertFalse(server.call_args.kwargs["proxy_headers"])
        self.assertEqual(server.call_args.kwargs["workers"], 1)
        with self.assertRaisesRegex(SafeError, "invalid_arguments"):
            parser().parse_args(["serve", "--database", str(self.path), "--host", "0.0.0.0"])

    def test_review_removal_uses_configured_and_filtered_collection_scope(self):
        with LibraryRepository(self.path) as repo:
            repo.commit_import("alice", self.raw, hashlib.sha256(self.raw).hexdigest(), collection="second")
            collections = dict(repo.connection.execute("SELECT collection_key,id FROM collections WHERE owner_id='alice'"))
        removed = self.client.post(f"/api/v1/items/{self.item}/removal", headers=self.headers())
        self.assertEqual(removed.json(), {"removed": True})
        self.assertTrue(self.client.get(f"/api/v1/items/{self.item}").json()["removed"])
        self.assertNotIn(self.item, [i["id"] for i in self.client.get("/api/v1/items").json()["items"]])
        for key, expected in (("x-bookmarks", True), ("second", False)):
            page = self.client.get("/api/v1/items", params={"collection": collections[key], "include_removed": True}).json()
            self.assertEqual(next(i for i in page["items"] if i["id"] == self.item)["removed"], expected)
        restored = self.client.delete(f"/api/v1/items/{self.item}/removal", headers=self.headers())
        self.assertEqual(restored.json(), {"removed": False})
        self.assertFalse(self.client.get(f"/api/v1/items/{self.item}").json()["removed"])
        # A server configured for a different collection uses it for reads and writes.
        _, second, csrf = self.authenticated(settings=Settings(self.path, "alice", collection="second"))
        self.assertEqual(second.post(f"/api/v1/items/{self.item}/removal", headers=self.headers(csrf)).json(), {"removed": True})
        self.assertTrue(second.get(f"/api/v1/items/{self.item}").json()["removed"])
        self.assertFalse(self.client.get(f"/api/v1/items/{self.item}").json()["removed"])
        self.assertNotIn(self.item, [i["id"] for i in second.get("/api/v1/items").json()["items"]])
        self.error(second.delete(f"/api/v1/items/{self.bob}/removal", headers=self.headers(csrf)), 404, "not_found")
        self.assertEqual(second.get("/api/v1/items", params={"collection": "0" * 32}).json()["total"], 0)

    def test_review_api_additive_import_does_not_create_conflict(self):
        raw = json.dumps(envelope(record(text="aliceunique sqlite", enriched=True))).encode()
        response = self.client.post("/api/v1/imports?expected_digest=" + hashlib.sha256(raw).hexdigest(),
            headers=self.headers() | {"Content-Type": "application/json"}, content=raw)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual((response.json()["effects"]["promoted"], response.json()["effects"]["conflict"]), (1, 0))
        self.assertEqual(self.client.get("/api/v1/items?has_conflict=true").json()["total"], 0)
        match = self.client.get("/api/v1/search?q=sqlite&has_conflict=false").json()["items"][0]
        self.assertEqual(match["conflict_count"], 0)
        self.assertEqual(self.client.get(f"/api/v1/items/{match['id']}").json()["conflict_count"], 0)
