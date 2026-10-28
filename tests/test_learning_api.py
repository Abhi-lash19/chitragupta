"""M1 learning API and CLI: real in-process HTTP over SQLite, invented data and the offline fake only."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import timedelta
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from chitragupta import cli
from chitragupta.api import create_app
from chitragupta.api.settings import Settings
from chitragupta.learning import jobs, providers, worker
from chitragupta.library import LibraryRepository
from tests.helpers import envelope, record, SENTINEL

ORIGIN = "http://127.0.0.1:8000"


def policy(**changes):
    body = dict(provider="fake", currency="USD", price_in_mtok_micros=1_000_000, price_out_mtok_micros=2_000_000,
                margin_percent=10, max_input_tokens=8000, max_output_tokens=1500, day_cap_micros=10**9,
                batch_cap_micros=10**9, session_cap_micros=10**9, day_request_cap=5000,
                expires_at=jobs.iso(jobs.utcnow() + timedelta(days=7)), disclose_source=True, persist_cards=True,
                persist_categories=True)
    return body | changes


class LearningDatabaseCase(unittest.TestCase):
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
        self.path = self.root / "learning.sqlite3"
        with LibraryRepository(self.path) as repo:
            repo.migrate()
            for owner, rows in (("alice", (record(text=f"{SENTINEL} first sentence. More text"), record(2, text=""))),
                                ("bob", (record(3, text=f"{SENTINEL} bob only"),))):
                raw = json.dumps(envelope(*rows)).encode()
                repo.commit_import(owner, raw, hashlib.sha256(raw).hexdigest())
            self.items = sorted(i["id"] for i in repo.list_items("alice")["items"])
            self.bob_item = repo.list_items("bob")["items"][0]["id"]

    def run_fake_worker(self, owner="alice"):
        with LibraryRepository(self.path) as repo:
            provider = providers.fake_provider()
            self.addCleanup(provider.close)
            return worker.run(repo, owner, provider, max_jobs=10, max_seconds=60)


class LearningApiTests(LearningDatabaseCase):
    def client(self, owner="alice", provider="fake"):
        app = create_app(settings=Settings(self.path, owner, learning_provider=provider))
        client = TestClient(app, base_url=ORIGIN, client=("127.0.0.1", 50123), raise_server_exceptions=False)
        self.addCleanup(client.close)
        response = client.post("/api/v1/session", headers={"Origin": ORIGIN},
                               json={"launch_token": app.state.service.sessions.launch_token})
        self.assertEqual(response.status_code, 200, response.text)
        client.headers.update({"Origin": ORIGIN, "X-CSRF-Token": response.json()["csrf_token"]})
        return client

    def error(self, response, status, code):
        self.assertEqual((response.status_code, response.json()), (status, {"error": {"code": code}}))

    def activate(self, client, version='"0"'):
        response = client.put("/api/v1/learning/policy", headers={"If-Match": version}, json=policy())
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_learning_routes_require_session_and_mutations_require_csrf_and_origin(self):
        client = self.client()
        csrf = client.headers.pop("X-CSRF-Token")
        reads = ["/learning", "/learning/policy", "/learning/batches", f"/learning/batches/{self.items[0]}",
                 f"/items/{self.items[0]}/cards", f"/items/{self.items[0]}/cards/{self.items[1]}"]
        writes = [("PUT", "/learning/policy", policy(), {"If-Match": '"0"'}), ("DELETE", "/learning/policy", None, {"If-Match": '"1"'}),
                  ("POST", "/learning/reconcile", {"limit": 5}, {}),
                  ("POST", "/learning/batches", {"client_operation_id": "batch-0001", "limit": 5}, {}),
                  ("POST", f"/learning/batches/{self.items[0]}/control", {"action": "pause"}, {}),
                  ("POST", f"/items/{self.items[0]}/learning", {"client_operation_id": "regen-0001"}, {})]
        anonymous = TestClient(client.app, base_url=ORIGIN, client=("127.0.0.1", 50000), raise_server_exceptions=False)
        self.addCleanup(anonymous.close)
        for path in reads:
            self.error(anonymous.get("/api/v1" + path), 401, "unauthenticated")
        for method, path, body, extra in writes:
            with self.subTest(method=method, path=path):
                args = {"json": body} if body is not None else {}
                self.error(client.request(method, "/api/v1" + path, headers=extra, **args), 403, "csrf_failed")
                self.error(client.request(method, "/api/v1" + path, headers=extra | {"X-CSRF-Token": csrf,
                                          "Origin": "https://attacker.invalid"}, **args), 403, "origin_rejected")
        with LibraryRepository(self.path, readonly=True) as repo:
            self.assertIsNone(jobs.get_policy(repo, "alice"))   # nothing was recorded by a refused mutation

    def test_policy_versions_use_if_match_and_settings_cannot_approve_an_unverified_provider(self):
        disabled = self.client(provider="disabled")
        self.assertEqual(disabled.get("/api/v1/learning/policy").json(), {"policy": None, "allowed_providers": []})
        self.error(disabled.put("/api/v1/learning/policy", headers={"If-Match": '"0"'}, json=policy()),
                   409, "provider_not_verified")
        client = self.client()
        self.error(client.put("/api/v1/learning/policy", headers={"If-Match": '"0"'}, json=policy(provider="groq")),
                   409, "provider_not_verified")
        self.error(client.put("/api/v1/learning/policy", json=policy()), 400, "invalid_request")       # If-Match required
        self.error(client.put("/api/v1/learning/policy", headers={"If-Match": '"1"'}, json=policy()), 412, "version_mismatch")
        first = self.activate(client)
        self.assertEqual((first["version"], first["state"], first["fake"]), (1, "active", True))
        self.error(client.put("/api/v1/learning/policy", headers={"If-Match": '"0"'}, json=policy()), 412, "version_mismatch")
        second = self.activate(client, '"1"')
        self.assertEqual(second["version"], 2)
        self.error(client.delete("/api/v1/learning/policy", headers={"If-Match": '"1"'}), 412, "version_mismatch")
        revoked = client.delete("/api/v1/learning/policy", headers={"If-Match": '"2"'})
        self.assertEqual((revoked.status_code, revoked.json()["state"]), (200, "revoked"))
        self.assertEqual(client.get("/api/v1/learning").json()["paused_reason"], "policy_inactive")
        self.error(client.post("/api/v1/learning/reconcile", json={"limit": 5}), 409, "policy_required")

    def test_queue_fake_run_cards_regeneration_and_batches_without_http_running_work(self):
        client = self.client()
        detail = client.get(f"/api/v1/items/{self.items[0]}").json()["learning"]
        self.assertEqual(detail, {"state": "not_enabled", "reason": "policy_required", "card_id": None, "fake": False})
        self.activate(client)
        with patch.object(worker, "run", side_effect=AssertionError("HTTP must not run the worker")), \
                patch.object(providers.OpenAICompatibleAdapter, "dispatch", side_effect=AssertionError("no provider")):
            self.assertEqual(client.post("/api/v1/learning/reconcile", json={"limit": 1}).json(),
                             {"enqueued": 1, "complete": False})
            self.assertEqual(client.post("/api/v1/learning/reconcile", json={"limit": 1000}).json()["enqueued"], 1)
            self.assertEqual(client.get(f"/api/v1/items/{self.items[0]}").json()["learning"]["state"], "queued")
            self.assertEqual(client.get("/api/v1/learning").json()["buckets"]["waiting"], 2)
        self.assertEqual(self.run_fake_worker()["dispatched"], 2)
        coverage = client.get("/api/v1/learning").json()
        self.assertEqual((coverage["targets"], coverage["buckets"]["full"], coverage["buckets"]["limited"]), (2, 1, 1))
        by_state = {}
        for item in self.items:
            learning = client.get(f"/api/v1/items/{item}").json()["learning"]
            cards = client.get(f"/api/v1/items/{item}/cards")
            self.assertEqual(cards.status_code, 200, cards.text)
            self.assertNotIn(SENTINEL, cards.text)                       # spans and digests, never source text
            [card] = cards.json()["cards"]
            self.assertEqual((card["id"], card["fake"], card["state"], learning["fake"]),
                             (learning["card_id"], True, "current", True))
            self.assertEqual(client.get(f"/api/v1/items/{item}/cards/{card['id']}").json(), card)
            by_state[learning["state"]] = (item, card)
        self.assertEqual(set(by_state), {"completed", "completed_limited"})
        self.assertEqual(by_state["completed_limited"][1]["limitations"], ["metadata_only"])
        full_item, full = by_state["completed"]
        citation = full["claims"][0]["citations"][0]
        self.assertEqual((citation["start"], len(citation["quote_digest"])), (0, 64))
        self.error(client.get(f"/api/v1/items/{full_item}/cards/{by_state['completed_limited'][1]['id']}"),
                   404, "not_found")                                       # a card is read only under its own item

        with patch.object(worker, "run", side_effect=AssertionError("HTTP must not run the worker")):
            regenerated = client.post(f"/api/v1/items/{full_item}/learning", json={"client_operation_id": "regen-0001"})
            self.assertEqual((regenerated.status_code, regenerated.json()["state"], regenerated.json()["generation"]),
                             (202, "queued", 1))
            again = client.post(f"/api/v1/items/{full_item}/learning", json={"client_operation_id": "regen-0001"})
            self.assertEqual(again.json()["id"], regenerated.json()["id"])
            other = by_state["completed_limited"][0]
            self.error(client.post(f"/api/v1/items/{other}/learning", json={"client_operation_id": "regen-0001"}),
                       409, "idempotency_conflict")
            # The prior card stays current until the regenerated run succeeds.
            learning = client.get(f"/api/v1/items/{full_item}").json()["learning"]
            self.assertEqual((learning["state"], learning["card_id"]), ("queued", full["id"]))

            batch = client.post("/api/v1/learning/batches", json={"client_operation_id": "batch-0001", "limit": 2,
                                                                  "item_ids": self.items})
            self.assertEqual((batch.status_code, batch.json()["target_count"], batch.json()["state"]), (200, 2, "active"))
            batch_id = batch.json()["id"]
            self.error(client.post("/api/v1/learning/batches", json={"client_operation_id": "batch-0001", "limit": 1}),
                       409, "idempotency_conflict")
            paused = client.post(f"/api/v1/learning/batches/{batch_id}/control", json={"action": "pause"})
            self.assertEqual(paused.json()["state"], "paused")
            self.error(client.post(f"/api/v1/learning/batches/{batch_id}/control", json={"action": "pause"}),
                       409, "invalid_state")
            self.assertEqual([b["id"] for b in client.get("/api/v1/learning/batches").json()["batches"]], [batch_id])

        bob = self.client("bob")
        for path in (f"/items/{full_item}/cards", f"/items/{full_item}/cards/{full['id']}",
                     f"/learning/batches/{batch_id}"):
            self.error(bob.get("/api/v1" + path), 404, "not_found")
        self.error(bob.post(f"/api/v1/items/{full_item}/learning", json={"client_operation_id": "regen-0002"}),
                   409, "policy_required")
        self.assertEqual(bob.get("/api/v1/learning").json()["targets"], 1)
        self.assertEqual(bob.get("/api/v1/learning/batches").json(), {"batches": []})

    def test_invalid_learning_requests_return_fixed_errors_without_echo(self):
        client = self.client()
        self.activate(client)
        cases = [("PUT", "/learning/policy", policy(note=SENTINEL), {"If-Match": '"1"'}),
                 ("PUT", "/learning/policy", policy(currency=SENTINEL), {"If-Match": '"1"'}),
                 ("PUT", "/learning/policy", policy(expires_at=SENTINEL), {"If-Match": '"1"'}),
                 ("PUT", "/learning/policy", policy(), {"If-Match": SENTINEL}),
                 ("POST", "/learning/reconcile", {"limit": 1001}, {}),
                 ("POST", "/learning/reconcile", {"limit": "5"}, {}),
                 ("POST", "/learning/batches", {"client_operation_id": "batch-0002", "limit": 5, "owner": "bob"}, {}),
                 ("POST", "/learning/batches", {"client_operation_id": SENTINEL + " x", "limit": 5}, {}),
                 ("POST", "/learning/batches", {"client_operation_id": "batch-0003", "limit": 5, "item_ids": [SENTINEL]}, {}),
                 ("POST", f"/learning/batches/{self.items[0]}/control", {"action": SENTINEL}, {}),
                 ("POST", f"/items/{self.items[0]}/learning", {"client_operation_id": "short"}, {})]
        for method, path, body, extra in cases:
            with self.subTest(path=path, body=str(body)[:40]):
                response = client.request(method, "/api/v1" + path, headers=extra, json=body)
                self.assertEqual(response.status_code, 400, response.text)
                self.assertEqual(response.json(), {"error": {"code": "invalid_request"}})
        # Accepted-but-meaningless input fails closed with a fixed code, still without echo.
        response = client.put("/api/v1/learning/policy", headers={"If-Match": '"1"'},
                              json=policy(expires_at="2000-01-01T00:00:00Z"))
        self.error(response, 400, "invalid_request")
        self.error(client.post("/api/v1/learning/batches", json={"client_operation_id": "batch-0004", "limit": 5,
                                                                 "item_ids": [self.bob_item]}), 404, "not_found")
        self.error(client.post("/api/v1/learning/reconcile", headers={"Content-Type": "text/plain"}, content=b'{"limit":1}'),
                   415, "unsupported_media_type")


class LearningCliTests(LearningDatabaseCase):
    def cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = cli.main(list(args))
        self.assertNotIn(SENTINEL, out.getvalue() + err.getvalue())
        return code, json.loads(out.getvalue() or err.getvalue())

    def test_status_reconcile_and_finite_fake_run(self):
        database = str(self.path)
        code, status = self.cli("learning-status", "--database", database, "--owner", "alice")
        self.assertEqual((code, status["targets"], status["buckets"]["paused"], status["paused_reason"]),
                         (0, 2, 2, "policy_required"))
        self.assertEqual(self.cli("learning-reconcile", "--database", database, "--owner", "alice", "--limit", "5"),
                         (2, {"error": "policy_required"}))
        with LibraryRepository(self.path) as repo:
            jobs.set_policy(repo, "alice", policy(), 0, allowed_providers={"fake"})
        self.assertEqual(self.cli("learning-reconcile", "--database", database, "--owner", "alice", "--limit", "5"),
                         (0, {"enqueued": 2, "complete": True}))
        code, summary = self.cli("learning-run", "--database", database, "--owner", "alice", "--max-jobs", "620",
                                 "--max-seconds", "900", "--provider", "fake")
        self.assertEqual((code, summary["dispatched"], summary["stopped"], summary["fake"]), (0, 2, "no_due_work", True))
        self.assertEqual(summary["states"], {"completed": 1, "completed_limited": 1})
        code, status = self.cli("learning-status", "--database", database, "--owner", "alice")
        self.assertEqual((status["buckets"]["full"], status["buckets"]["limited"]), (1, 1))
        self.assertEqual(self.cli("learning-status", "--database", database, "--owner", "bob")[1]["buckets"]["paused"], 1)

    def test_learning_run_refusals_are_fixed_and_create_nothing(self):
        database, missing = str(self.path), str(self.root / "missing.sqlite3")
        base = ["learning-run", "--database", database, "--max-jobs", "1", "--max-seconds", "1"]
        cases = [(base + ["--provider", "groq"], "provider_not_verified"),
                 (base + ["--provider", SENTINEL], "provider_not_verified"),
                 (base + ["--provider", "fake", "--backend", "turso"], "remote_learning_not_authorized"),
                 (["learning-run", "--database", database, "--max-jobs", "621", "--max-seconds", "1", "--provider", "fake"],
                  "invalid_arguments"),
                 (["learning-run", "--database", database, "--max-jobs", "1", "--max-seconds", "901", "--provider", "fake"],
                  "invalid_arguments"),
                 (["learning-run", "--max-jobs", "1", "--max-seconds", "1", "--provider", "fake"], "database_required"),
                 (["learning-run", "--database", missing, "--max-jobs", "1", "--max-seconds", "1", "--provider", "fake"],
                  "database_not_found"),
                 (["learning-status", "--database", missing], "database_not_found"),
                 (["learning-reconcile", "--database", database, "--limit", "1001"], "invalid_arguments")]
        for args, code in cases:
            with self.subTest(code=code, args=args[-2:]):
                self.assertEqual(self.cli(*args), (2, {"error": code}))
        self.assertFalse(Path(missing).exists())
        with LibraryRepository(self.path, readonly=True) as repo:
            self.assertEqual(repo.connection.execute("SELECT count(*) FROM analysis_runs").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()
