"""D-83 owner passphrase and persistent sessions. In-process HTTP, invented data, no network."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from chitragupta import access, cli
from chitragupta.api import create_app
from chitragupta.api.security import COOKIE, Sessions
from chitragupta.api.settings import Settings
from chitragupta.library import LibraryRepository
from tests.helpers import envelope, record

ORIGIN = "http://127.0.0.1:8000"
PASSPHRASE = "invented correct horse battery"


class AccessTests(unittest.TestCase):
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
        self.path = self.root / "access.sqlite3"
        raw = json.dumps(envelope(record(text="aliceunique access"))).encode()
        with LibraryRepository(self.path) as repo:
            repo.migrate()
            repo.commit_import("alice", raw, hashlib.sha256(raw).hexdigest())
            access.set_passphrase(repo, "alice", PASSPHRASE)

    def app(self, owner="alice", **limits):
        """A fresh service over the same library: a new app is a server restart (in-memory state is gone)."""
        app = create_app(settings=Settings(self.path, owner, **limits))
        self.addCleanup(app.state.service.organizer.stop_all)
        client = TestClient(app, base_url=ORIGIN, client=("127.0.0.1", 50200), raise_server_exceptions=False)
        self.addCleanup(client.close)
        return app, client

    @staticmethod
    def sign_in(client, **body):
        return client.post("/api/v1/session", headers={"Origin": ORIGIN}, json=body)

    def code(self, response, status, code):
        self.assertEqual((response.status_code, response.json()), (status, {"error": {"code": code}}))

    def rows(self, sql, *args):
        with LibraryRepository(self.path, readonly=True) as repo:
            return [tuple(r) for r in repo.connection.execute(sql, args)]

    def test_passphrase_works_repeatedly_and_only_hashes_are_stored(self):
        _, client = self.app()
        first, second = self.sign_in(client, passphrase=PASSPHRASE), self.sign_in(client, passphrase=PASSPHRASE)
        self.assertEqual((first.status_code, second.status_code), (200, 200))
        self.assertNotEqual(first.json()["csrf_token"], second.json()["csrf_token"])
        sid = first.cookies[COOKIE]
        stored = self.rows("SELECT id_hash FROM owner_sessions")
        self.assertIn((hashlib.sha256(sid.encode()).hexdigest(),), stored)
        raw = self.path.read_bytes() + b"".join(p.read_bytes() for p in self.root.glob("access.sqlite3-*"))
        for secret in (PASSPHRASE.encode(), sid.encode()):
            self.assertNotIn(secret, raw)                 # neither the passphrase nor a session id is on disk

    def test_wrong_unset_malformed_and_ambiguous_credentials_are_refused(self):
        app, client = self.app()
        self.code(self.sign_in(client, passphrase="invented wrong passphrase"), 401, "unauthenticated")
        self.code(self.sign_in(client, passphrase="short"), 401, "unauthenticated")
        self.code(self.sign_in(client, launch_token=app.state.service.sessions.launch_token, passphrase=PASSPHRASE),
                  400, "invalid_request")
        self.code(self.sign_in(client), 400, "invalid_request")
        _, bob = self.app("bob")                          # bob has no passphrase
        self.code(self.sign_in(bob, passphrase=PASSPHRASE), 401, "unauthenticated")
        for _ in range(4):                                # 5 attempts a minute per server are allowed
            self.code(self.sign_in(bob, passphrase=PASSPHRASE), 401, "unauthenticated")
        self.code(self.sign_in(bob, passphrase=PASSPHRASE), 429, "rate_limited")   # the 5-per-minute sign-in limit

    def test_launch_token_still_works_once(self):
        app, client = self.app()
        token = app.state.service.sessions.launch_token
        self.assertEqual(self.sign_in(client, launch_token=token).status_code, 200)
        self.code(self.sign_in(client, launch_token=token), 401, "unauthenticated")

    def test_session_survives_a_restart_and_sign_out_revokes_it(self):
        _, client = self.app()
        csrf = self.sign_in(client, passphrase=PASSPHRASE).json()["csrf_token"]
        sid = client.cookies[COOKIE]
        _, restarted = self.app()
        restarted.cookies.set(COOKIE, sid, domain="127.0.0.1", path="/api")
        state = restarted.get("/api/v1/session")
        self.assertEqual((state.status_code, state.json()["csrf_token"]), (200, csrf))
        self.assertEqual(restarted.get("/api/v1/items").status_code, 200)
        self.assertEqual(restarted.delete("/api/v1/session", headers={"Origin": ORIGIN, "X-CSRF-Token": csrf}).status_code, 204)
        self.assertEqual(self.rows("SELECT count(*) FROM owner_sessions"), [(0,)])
        _, again = self.app()
        again.cookies.set(COOKIE, sid, domain="127.0.0.1", path="/api")
        self.code(again.get("/api/v1/session"), 401, "unauthenticated")

    def test_expired_saved_session_is_refused_and_removed(self):
        _, client = self.app(idle_seconds=10, absolute_seconds=20)
        self.sign_in(client, passphrase=PASSPHRASE)
        sid = client.cookies[COOKIE]
        app, later = self.app(idle_seconds=10, absolute_seconds=20)
        sessions = app.state.service.sessions
        real = sessions.wall_clock
        sessions.wall_clock = lambda: real() + 11          # past the idle limit while the server was down
        later.cookies.set(COOKIE, sid, domain="127.0.0.1", path="/api")
        self.code(later.get("/api/v1/session"), 401, "unauthenticated")
        self.assertEqual(self.rows("SELECT count(*) FROM owner_sessions"), [(0,)])

    def test_passphrase_change_signs_out_every_session_within_a_minute(self):
        app, client = self.app()
        self.sign_in(client, passphrase=PASSPHRASE)
        self.assertEqual(client.get("/api/v1/session").status_code, 200)
        with LibraryRepository(self.path) as repo:
            access.set_passphrase(repo, "alice", "invented new passphrase words")
        sessions = app.state.service.sessions
        real = sessions.wall_clock
        sessions.wall_clock = lambda: real() + access.TOUCH_SECONDS   # the next last-use check notices
        self.code(client.get("/api/v1/session"), 401, "unauthenticated")
        self.code(self.sign_in(client, passphrase=PASSPHRASE), 401, "unauthenticated")
        self.assertEqual(self.sign_in(client, passphrase="invented new passphrase words").status_code, 200)

    def test_without_a_store_the_passphrase_is_never_accepted(self):
        sessions = Sessions(Settings(self.path, "alice"))            # the Turso backend has no store
        with self.assertRaises(Exception) as refused:
            sessions.create(passphrase=PASSPHRASE)
        self.assertEqual(getattr(refused.exception, "code", None), "unauthenticated")

    def run_cli(self, *argv, answers=(PASSPHRASE, PASSPHRASE)):
        out, err = io.StringIO(), io.StringIO()
        with patch("chitragupta.cli.getpass.getpass", side_effect=list(answers)), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(list(argv))
        return code, out.getvalue() + err.getvalue()

    def test_cli_sets_the_passphrase_without_printing_it(self):
        _, client = self.app()
        self.sign_in(client, passphrase=PASSPHRASE)
        new = "invented cli passphrase words"
        code, output = self.run_cli("set-passphrase", "--database", str(self.path), "--owner", "alice", answers=(new, new))
        self.assertEqual((code, json.loads(output)), (0, {"status": "passphrase_set", "sessions": "signed_out"}))
        self.assertNotIn(new, output)
        self.assertEqual(self.rows("SELECT count(*) FROM owner_sessions"), [(0,)])
        _, fresh = self.app()
        self.assertEqual(self.sign_in(fresh, passphrase=new).status_code, 200)
        code, output = self.run_cli("set-passphrase", "--database", str(self.path), answers=(new, "different words here"))
        self.assertEqual((code, json.loads(output)), (2, {"error": "passphrase_mismatch"}))
        code, output = self.run_cli("set-passphrase", "--database", str(self.path), answers=("short", "short"))
        self.assertEqual((code, json.loads(output)), (2, {"error": "invalid_passphrase"}))
        code, output = self.run_cli("set-passphrase", "--database", str(self.root / "missing.sqlite3"))
        self.assertEqual((code, json.loads(output)), (2, {"error": "database_not_found"}))
        self.assertFalse((self.root / "missing.sqlite3").exists())


if __name__ == "__main__":
    unittest.main()
