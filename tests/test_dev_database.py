"""Dev library integration: invented data, real Hrana protocol on loopback only."""
import json
import os
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from chitragupta.api import create_app

from chitragupta.api.settings import Settings
from chitragupta.contracts import SafeError
from chitragupta.dev_database import TursoLibraryRepository, load_dev_config, ENV_KEYS
from chitragupta.dev_verification import preflight, run_verification
from chitragupta.ingestion import parse_export_bytes
from tests.helpers import envelope, record
from tests.test_hrana_http import LoopbackCase
from chitragupta.storage import migration_files
from chitragupta.library import LibraryRepository
from tests.synthetic620 import export_payload
from tests.test_libsql_compat import valid_settings


class DevLibraryTests(LoopbackCase):
    def remote_library(self, server, **changes):
        config = self.config(**changes)
        return TursoLibraryRepository(config, connector=lambda *_a, **_k: self.transport(server, config))

    def source(self, *rows):
        return parse_export_bytes(json.dumps(envelope(*rows)).encode())

    def test_explicit_modes_and_redaction(self):
        config = self.config()
        settings = Settings(None, backend="turso", remote=config)
        self.assertNotIn(config.auth_token, repr(settings))
        for args in ((None, {}), (self.root / "local.db", dict(backend="turso", remote=config)),
                     (None, dict(backend="turso")), (self.root / "local.db", dict(remote=config))):
            with self.assertRaises(SafeError):
                Settings(args[0], **args[1])

    def test_import_620_and_full_page_within_existing_session_bounds(self):
        server = self.server()
        source = parse_export_bytes(json.dumps(export_payload()).encode())
        with self.remote_library(server) as repo:
            repo.migrate()
        with self.remote_library(server) as repo:
            self.assertEqual(repo.commit_export(source, owner_id="alice").status, "completed")
            print(f"\n[dev-library] 620 import: {repo.connection.transport_request_count} HTTP requests before close")
        with self.remote_library(server) as repo:
            page = repo.list_items("alice", limit=50)
            self.assertEqual((page["total"], len(page["items"])), (620, 50))
            self.assertIsNotNone(page["next_cursor"])
            print(f"[dev-library] 50-item page: {repo.connection.transport_request_count} HTTP requests before close")
        if os.name == "nt":
            from chitragupta.windows_security import protect_private_path
            protect_private_path(Path(server.database))
        else:
            os.chmod(server.database, 0o600)      # the fake server's file, made owner-only as the library requires
        with LibraryRepository(server.database, readonly=True) as local:
            self.assertEqual(local.list_items("alice", limit=50), page)
            self.assertEqual(local.reindex(check_only=True), {"items": 620, "mismatches": 0})

    def test_env_loader_accepts_only_explicit_dev_keys_and_redacts_values(self):
        values = {k: v for k, v in valid_settings().items() if k in ENV_KEYS}
        values["CHITRAGUPTA_DB_BACKEND"] = "turso-dev"
        path = self.root / ".env.chitragupta-dev"
        def write(changes=None, suffix=""):
            path.write_text("\n".join(f"{k}={v}" for k, v in (values | (changes or {})).items()) + suffix)
        with patch("chitragupta.dev_database.DEV_ENV", path):
            write()
            config = load_dev_config()
            self.assertEqual(config.max_requests, 100)
            self.assertNotIn(values["CHITRAGUPTA_TURSO_AUTH_TOKEN"], repr(config))
            for changes, suffix in (({"CHITRAGUPTA_TURSO_DATABASE_NAME": "chitragupta-personal"}, ""),
                                    ({"UNAPPROVED_KEY": "invented"}, ""),
                                    ({}, "\nCHITRAGUPTA_DB_BACKEND=turso")):
                write(changes, suffix)
                with self.assertRaises(SafeError):
                    load_dev_config()

    def test_smaller_reimport_does_not_overflow_stored_state_response(self):
        server = self.server()
        first = self.source(*(record(i, text="Invented " + "x" * 200_000) for i in range(1, 11)))
        small = self.source(*(record(i, text="") for i in range(1, 11)))
        with self.remote_library(server) as repo:
            repo.migrate()
        with self.remote_library(server) as repo:
            repo.commit_export(first, owner_id="alice")
        with self.remote_library(server) as repo:
            self.assertEqual(repo.commit_export(small, owner_id="alice").status, "completed")

    def test_notes_search_provenance_conflicts_and_remote_erasure_refusal(self):
        server = self.server()
        with self.remote_library(server) as repo:
            repo.migrate()
            repo.commit_export(self.source(record(text="Invented quasar evidence")), owner_id="alice")
        with self.remote_library(server) as repo:
            item = repo.list_items("alice")["items"][0]["id"]
            note = repo.update_annotation("alice", item, {"note": "privatenotesentinel"}, 0)
            self.assertEqual(note["version"], 1)
            self.assertEqual(repo.list_items("alice", q="quasar")["total"], 1)
            self.assertEqual(repo.list_items("alice", q="privatenotesentinel")["total"], 0)
            self.assertEqual(repo.list_items("bob")["total"], 0)
            self.assertEqual(len(repo.get_provenance("alice", item)["observations"]), 1)
        with self.remote_library(server) as repo:
            detail = repo.get_item("alice", item)
            revision = detail["current_revision_id"]
            repo.select_current_revision("alice", item, revision, revision)
            before = len(server.requests)
            with self.assertRaisesRegex(SafeError, "remote_erasure_not_authorized"):
                repo.erase_library("alice", "erase my library")
            self.assertEqual(len(server.requests), before)
            with self.assertRaises(SafeError):
                with repo.transaction():
                    repo.connection.execute("DELETE FROM revision_selections WHERE owner_id=?", ("alice",))
        with self.remote_library(server) as repo:
            self.assertEqual(repo.get_item("alice", item)["annotation"]["note"], "privatenotesentinel")
            self.assertEqual(repo.reindex(check_only=True)["mismatches"], 0)

    def test_bounded_verification_matches_real_harness_and_rejects_second_attempt(self):
        server = self.server(idle_close_after=3)
        config = self.config(CHITRAGUPTA_PHASE1B_MAX_REQUESTS="100")
        transports = []
        def repository(config, **kwargs):
            def connector(*_a, **_k):
                transport = self.transport(server, config)
                transports.append(transport)
                return transport
            return TursoLibraryRepository(config, connector=connector, **kwargs)
        with patch("chitragupta.dev_verification.load_dev_config", return_value=config), \
             patch("chitragupta.dev_verification.TursoLibraryRepository", repository), \
             patch("chitragupta.dev_verification.RECEIPT", self.root / "receipt.json"):
            report = run_verification()
            self.assertEqual(report["status"], "PASS", report)
            self.assertEqual(report["requests"], len(server.requests))
            self.assertEqual(len(transports), 1)
            self.assertLessEqual(report["requests"], 100)
            self.assertNotIn(config.auth_token, json.dumps(report))
            self.assertNotIn(config.expected_host, json.dumps(report))
            before = len(server.requests)
            with self.assertRaisesRegex(SafeError, "dev_verification_already_attempted"):
                run_verification()
            self.assertEqual(len(server.requests), before)
            print(f"[dev-verification] complete rehearsal including close: {report['requests']}/100 HTTP requests")

    def test_preflight_refuses_unknown_schema_and_populated_upgrade_without_mutation(self):
        server = self.server()
        with self.remote_library(server) as repo:
            repo.migrate(migration_files())
            self.assertEqual(preflight(repo)["applied"], 8)
        # Seed a legitimate old schema with the established Phase 1 repository.
        with self.remote(server) as repo:
            repo.commit_export(self.source(record()), owner_id="existing")
        with self.remote_library(server) as repo:
            with self.assertRaisesRegex(SafeError, "dev_populated_upgrade_requires_backup"):
                preflight(repo)
            with repo.transaction():
                repo.connection.execute("CREATE TABLE unexpected (id INTEGER)")
            before = len(server.requests)
            with self.assertRaisesRegex(SafeError, "dev_schema_mismatch"):
                preflight(repo)
            self.assertFalse(any(sql.lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE", "CREATE", "DROP"))
                                 for r in server.requests[before:] for sql in r["sql"]))

    def test_api_auth_upload_notes_and_fail_stop_on_uncertain_write(self):
        server = self.server()
        with self.remote_library(server) as repo:
            repo.migrate()
        config = self.config()
        settings = Settings(None, owner_id="alice", backend="turso", remote=config)
        def factory(settings, readonly=False):
            repo = self.remote_library(server)
            repo.readonly = readonly
            return repo
        with patch("chitragupta.api.service.open_library", factory):
            app = create_app(settings=settings)
            with TestClient(app, base_url="http://127.0.0.1:3000", client=("127.0.0.1", 50123), raise_server_exceptions=False) as client:
                before = len(server.requests)
                self.assertEqual(client.get("/api/v1/items").status_code, 401)
                self.assertEqual(len(server.requests), before)
                session = client.post("/api/v1/session", headers={"Origin": "http://127.0.0.1:3000"},
                                      json={"launch_token": app.state.service.sessions.launch_token})
                self.assertEqual(session.status_code, 200)
                headers = {"Origin": "http://127.0.0.1:3000", "X-CSRF-Token": session.json()["csrf_token"]}
                self.assertEqual(client.get("/api/v1/items").json()["total"], 0)
                raw = json.dumps(envelope(record(text="Invented apiquasar evidence"))).encode()
                before = len(server.requests)
                self.assertEqual(client.post("/api/v1/imports/preview", content=raw,
                    headers={"Origin": headers["Origin"], "Content-Type": "application/json"}).status_code, 403)
                self.assertEqual(len(server.requests), before)
                preview = client.post("/api/v1/imports/preview", content=raw,
                    headers=headers | {"Content-Type": "application/json"})
                self.assertEqual(preview.status_code, 200, preview.text)
                result = client.post("/api/v1/imports", params={"expected_digest": preview.json()["file_digest"]},
                    content=raw, headers=headers | {"Content-Type": "application/json"})
                self.assertEqual(result.status_code, 200, result.text)
                page = client.get("/api/v1/search?q=apiquasar").json()
                self.assertEqual(page["total"], 1)
                item = page["items"][0]["id"]
                note = client.put(f"/api/v1/items/{item}/annotation", json={"note": "noteprivatesentinel"},
                    headers=headers | {"If-Match": "0"})
                self.assertEqual(note.status_code, 200, note.text)
                self.assertEqual(client.get(f"/api/v1/items/{item}").json()["annotation"]["note"], "noteprivatesentinel")
                self.assertEqual(client.get("/api/v1/search?q=noteprivatesentinel").json()["total"], 0)
                self.assertEqual(client.get(f"/api/v1/items/{item}/provenance").status_code, 200)
                self.assertEqual(client.post(f"/api/v1/items/{item}/removal", headers=headers).status_code, 200)
                self.assertEqual(client.delete(f"/api/v1/items/{item}/removal", headers=headers).status_code, 200)
                # Inject at the repository boundary: subsequent reads and writes must
                # refuse without opening a new connection, including health polling.
                with patch("chitragupta.api.service.open_library", side_effect=SafeError("remote_commit_unknown")) as failed:
                    self.assertEqual(client.get("/api/v1/items").status_code, 503)
                    self.assertEqual(client.get("/api/v1/items").status_code, 503)
                    self.assertEqual(failed.call_count, 1)

    def test_constructor_failure_is_charged_and_receipt_is_redacted(self):
        server = self.server(fault=lambda *_: {"status": 500})
        config = self.config(CHITRAGUPTA_PHASE1B_MAX_REQUESTS="100")
        def repository(config, **kwargs):
            return TursoLibraryRepository(config, connector=lambda *_a, **_k: self.transport(server, config), **kwargs)
        with patch("chitragupta.dev_verification.load_dev_config", return_value=config), \
             patch("chitragupta.dev_verification.TursoLibraryRepository", repository), \
             patch("chitragupta.dev_verification.RECEIPT", self.root / "receipt.json"):
            report = run_verification()
        self.assertEqual(report["status"], "BLOCKED")
        self.assertEqual(report["requests"], len(server.requests))
        self.assertGreater(report["requests"], 0)

    def test_verification_budget_exhaustion_and_uncertainty_never_retry(self):
        for uncertain in (False, True):
            with self.subTest(uncertain=uncertain):
                commits = []
                def fault(_index, entry):
                    if uncertain and entry["sql"] == ["COMMIT"]:
                        commits.append(1)
                        if len(commits) == 3:  # Migration, stage, then finalize.
                            return {"drop_response": True}
                    return None
                server = self.server(f"bounded-{uncertain}.db", fault=fault)
                config = self.config(CHITRAGUPTA_PHASE1B_MAX_REQUESTS="100" if uncertain else "15")
                def repository(config, **kwargs):
                    return TursoLibraryRepository(config, connector=lambda *_a, **_k: self.transport(server, config), **kwargs)
                with patch("chitragupta.dev_verification.load_dev_config", return_value=config), \
                     patch("chitragupta.dev_verification.TursoLibraryRepository", repository), \
                     patch("chitragupta.dev_verification.RECEIPT", self.root / f"receipt-{uncertain}.json"):
                    report = run_verification()
                self.assertEqual(report["status"], "BLOCKED")
                self.assertEqual(report["requests"], len(server.requests))
                self.assertLessEqual(report["requests"], config.max_requests)
                if uncertain:
                    self.assertEqual(report["error"], "remote_commit_unknown")
                    self.assertEqual(server.requests[-1]["sql"], ["COMMIT"])
