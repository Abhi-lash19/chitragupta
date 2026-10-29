"""M2 API on the bounded remote transport (loopback Hrana): the same label/filter/topic behaviour as local."""
import json
from unittest.mock import patch

from fastapi.testclient import TestClient

from chitragupta.api import create_app
from chitragupta.api.settings import Settings
from chitragupta.dev_database import TursoLibraryRepository
from chitragupta.ingestion import parse_export_bytes
from chitragupta.learning import jobs, worker
from tests.helpers import envelope, record
from tests.test_hrana_http import LoopbackCase
from tests.test_learning_jobs import Clock, policy
from tests.test_organization import suggesting

ORIGIN = "http://127.0.0.1:3000"
SESSION_LIMIT = 200   # existing per-session Hrana request bound


class OrganizationApiOverHranaTests(LoopbackCase):
    def test_labels_filters_topics_dashboard_and_related_over_remote_transport(self):
        server, config = self.server(), self.config()
        remote = lambda: TursoLibraryRepository(config, connector=lambda *_a, **_k: self.transport(server, config))
        clock = Clock()
        with remote() as repo:
            repo.migrate()
            repo.commit_export(parse_export_bytes(json.dumps(envelope(record(1), record(2), record(3))).encode()),
                               owner_id="alice")
            jobs.set_policy(repo, "alice", policy(), 0, allowed_providers={"fake"}, at=clock())
            jobs.reconcile(repo, "alice", at=clock())
        with remote() as repo:
            worker.run(repo, "alice", suggesting(), max_jobs=3, max_seconds=60, clock=clock)

        def factory(settings, readonly=False):
            repo = remote()
            repo.readonly = readonly
            return repo
        settings = Settings(None, owner_id="alice", backend="turso", remote=config, learning_provider="fake")
        costs = {}
        with patch("chitragupta.api.service.open_library", factory):
            app = create_app(settings=settings)
            with TestClient(app, base_url=ORIGIN, client=("127.0.0.1", 50124), raise_server_exceptions=False) as client:
                session = client.post("/api/v1/session", headers={"Origin": ORIGIN},
                                      json={"launch_token": app.state.service.sessions.launch_token})
                headers = {"Origin": ORIGIN, "X-CSRF-Token": session.json()["csrf_token"]}

                def get(path, name, **params):
                    before = len(server.requests)
                    response = client.get("/api/v1" + path, params=params)
                    self.assertEqual(response.status_code, 200, (path, response.text))
                    costs[name] = len(server.requests) - before
                    return response.json()

                page = get("/items", "list", category="technology", label_origin="suggested")
                self.assertEqual(page["total"], 3)
                item = page["items"][0]["id"]
                detail = get(f"/items/{item}", "detail")
                self.assertEqual({t["origin"] for t in detail["labels"]["topics"]}, {"suggested"})
                self.assertEqual(detail["labels"]["categories"], [{"id": "technology", "origin": "suggested"}])
                self.assertEqual(get("/learning", "coverage")["buckets"]["full"], 3)

                topics = {t["name"]: t for t in get("/organization/topics", "topics")["topics"]}
                topic = topics["Idempotency"]
                renamed = client.put(f"/api/v1/organization/topics/{topic['id']}", json={"name": "Idempotent Writes"},
                                     headers=headers | {"If-Match": str(topic["version"])})
                self.assertEqual(renamed.status_code, 200, renamed.text)
                stale = client.put(f"/api/v1/organization/topics/{topic['id']}", json={"name": "Again"},
                                   headers=headers | {"If-Match": str(topic["version"])})
                self.assertEqual(stale.status_code, 412)
                self.assertEqual(get("/items", "topic_new", topic="Idempotent Writes")["total"], 3)
                self.assertEqual(get("/items", "topic_old", topic="Idempotency")["total"], 0)
                self.assertEqual(len(get(f"/topics/{topic['id']}/items", "topic_items")["items"]), 3)

                version = detail["annotation"]["version"]
                cleared = client.put(f"/api/v1/items/{item}/categories", json={"override_set": True, "categories": []},
                                     headers=headers | {"If-Match": str(version)})
                self.assertEqual(cleared.status_code, 200, cleared.text)
                self.assertEqual(get(f"/items/{item}", "detail_after")["labels"]["categories"], [])
                self.assertEqual(get("/items", "list_after", category="technology")["total"], 2)

                shelves = {s["kind"] for s in get("/dashboard", "dashboard")["shelves"]}
                self.assertEqual(shelves, {"recent", "categories", "topics"})
                related = get(f"/items/{item}/related", "related")
                self.assertTrue(related["related"])
                self.assertTrue(all(r["reasons"] for r in related["related"]))

        with remote() as repo:
            self.assertEqual(repo.reindex(check_only=True)["mismatches"], 0)
        print(f"\n[organization-hrana] HTTP requests per API call: {costs}")
        self.assertTrue(all(cost <= SESSION_LIMIT for cost in costs.values()), costs)

    def test_full_api_page_with_labels_stays_within_the_session_bound(self):
        server, config = self.server(), self.config()
        remote = lambda: TursoLibraryRepository(config, connector=lambda *_a, **_k: self.transport(server, config))
        with remote() as repo:
            repo.migrate()
            repo.commit_export(parse_export_bytes(json.dumps(envelope(*(record(n) for n in range(1, 61)))).encode()),
                               owner_id="alice")

        def factory(settings, readonly=False):
            repo = remote()
            repo.readonly = readonly
            return repo
        settings = Settings(None, owner_id="alice", backend="turso", remote=config)
        with patch("chitragupta.api.service.open_library", factory):
            app = create_app(settings=settings)
            with TestClient(app, base_url=ORIGIN, client=("127.0.0.1", 50125), raise_server_exceptions=False) as client:
                client.post("/api/v1/session", headers={"Origin": ORIGIN},
                            json={"launch_token": app.state.service.sessions.launch_token})
                before = len(server.requests)
                page = client.get("/api/v1/items", params={"limit": 50})
                cost = len(server.requests) - before
        self.assertEqual((page.status_code, len(page.json()["items"])), (200, 50))
        print(f"\n[organization-hrana] 50-item API page with labels: {cost} HTTP requests")
        self.assertLessEqual(cost, SESSION_LIMIT)
