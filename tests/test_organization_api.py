"""M2 organization/discovery API: real in-process HTTP over SQLite, invented data and the offline fake only."""
from contextlib import redirect_stdout
import io
from unittest.mock import patch

from chitragupta.contracts import SafeError
from chitragupta.learning import worker
from chitragupta.library import LibraryRepository
from tests.helpers import SENTINEL
from fastapi.testclient import TestClient

from chitragupta.api import create_app
from chitragupta.api.settings import Settings
from tests.test_learning_api import ORIGIN, LearningDatabaseCase, policy
from tests.test_organization import suggesting


class OrganizationApiTests(LearningDatabaseCase):
    def client(self, owner="alice"):
        app = create_app(settings=Settings(self.path, owner, learning_provider="fake"))
        client = TestClient(app, base_url=ORIGIN, client=("127.0.0.1", 50123), raise_server_exceptions=False)
        self.addCleanup(client.close)
        response = client.post("/api/v1/session", headers={"Origin": ORIGIN},
                               json={"launch_token": app.state.service.sessions.launch_token})
        self.assertEqual(response.status_code, 200, response.text)
        client.headers.update({"Origin": ORIGIN, "X-CSRF-Token": response.json()["csrf_token"]})
        return client

    def error(self, response, status, code):
        self.assertEqual((response.status_code, response.json()), (status, {"error": {"code": code}}))

    def labelled(self):
        """Activate the fake policy over HTTP, queue every item and let one finite worker run add suggestions."""
        client = self.client()
        self.assertEqual(client.put("/api/v1/learning/policy", headers={"If-Match": '"0"'}, json=policy()).status_code, 200)
        self.assertEqual(client.post("/api/v1/learning/reconcile", json={"limit": 10}).status_code, 200)
        self.run_worker()
        self.text_item = next(i for i in self.items if client.get(f"/api/v1/items/{i}").json()["text"])
        self.other_item = next(i for i in self.items if i != self.text_item)
        return client

    def run_worker(self):
        with LibraryRepository(self.path) as repo:
            provider = suggesting()
            self.addCleanup(provider.close)
            return worker.run(repo, "alice", provider, max_jobs=10, max_seconds=60)

    def ids(self, client, path, **params):
        response = client.get("/api/v1" + path, params=params)
        self.assertEqual(response.status_code, 200, response.text)
        return {i["id"] for i in response.json()["items"]}

    def topics(self, client):
        return {t["name"]: t for t in client.get("/api/v1/organization/topics").json()["topics"]}

    def test_mutations_require_csrf_and_origin_and_reads_require_a_session(self):
        client = self.client()
        csrf = client.headers.pop("X-CSRF-Token")
        topic = client.post("/api/v1/organization/topics", headers={"X-CSRF-Token": csrf}, json={"name": "Queues"}).json()
        item = self.items[0]
        writes = [("POST", "/organization/topics", {"name": "Other"}, {}),
                  ("PUT", f"/organization/topics/{topic['id']}", {"name": "Renamed"}, {"If-Match": '"1"'}),
                  ("POST", f"/organization/topics/{topic['id']}/merge", {"target_id": item}, {"If-Match": '"1"'}),
                  ("DELETE", f"/organization/topics/{topic['id']}", None, {"If-Match": '"1"'}),
                  ("PUT", f"/items/{item}/categories", {"override_set": True, "categories": []}, {"If-Match": '"0"'})]
        for method, path, body, extra in writes:
            with self.subTest(method=method, path=path):
                args = {"json": body} if body is not None else {}
                self.error(client.request(method, "/api/v1" + path, headers=extra, **args), 403, "csrf_failed")
                self.error(client.request(method, "/api/v1" + path, headers=extra | {
                    "X-CSRF-Token": csrf, "Origin": "https://attacker.invalid"}, **args), 403, "origin_rejected")
        anonymous = TestClient(client.app, base_url=client.base_url, client=("127.0.0.1", 50000),
                               raise_server_exceptions=False)
        self.addCleanup(anonymous.close)
        for path in ("/organization/categories", "/organization/topics", f"/topics/{topic['id']}/items",
                     "/dashboard", f"/items/{item}/related"):
            self.error(anonymous.get("/api/v1" + path), 401, "unauthenticated")
        client.headers["X-CSRF-Token"] = csrf
        self.assertEqual(set(self.topics(client)), {"Queues"})          # refused mutations changed nothing
        detail = client.get(f"/api/v1/items/{item}").json()
        self.assertEqual((detail["annotation"]["version"], detail["category_override"]),
                         (0, {"override_set": False, "categories": []}))

    def test_topic_versions_conflicts_and_owner_isolation(self):
        client, bob = self.client(), self.client("bob")
        created = client.post("/api/v1/organization/topics", json={"name": "  Async   Patterns "})
        self.assertEqual(created.status_code, 200, created.text)
        topic = created.json()
        self.assertEqual((topic["name"], topic["version"]), ("Async Patterns", 1))
        self.error(client.post("/api/v1/organization/topics", json={"name": "async patterns"}), 409, "topic_exists")
        other = client.post("/api/v1/organization/topics", json={"name": "Batching"}).json()
        path = f"/api/v1/organization/topics/{topic['id']}"
        self.error(client.put(path, json={"name": "Concurrency"}), 400, "invalid_request")       # If-Match required
        self.error(client.put(path, headers={"If-Match": '"2"'}, json={"name": "Concurrency"}), 412, "version_mismatch")
        self.error(client.put(path, headers={"If-Match": '"1"'}, json={"name": "batching"}), 409, "topic_exists")
        renamed = client.put(path, headers={"If-Match": '"1"'}, json={"name": "Concurrency"})
        self.assertEqual((renamed.status_code, renamed.json()["name"], renamed.json()["version"]), (200, "Concurrency", 2))
        self.error(client.post(path + "/merge", headers={"If-Match": '"2"'}, json={"target_id": topic["id"]}),
                   400, "invalid_request")                                                  # merging into itself
        page = client.get("/api/v1/organization/topics", params={"limit": 1}).json()
        self.assertEqual(([t["name"] for t in page["topics"]], page["next_after"]), (["Batching"], "batching"))
        rest = client.get("/api/v1/organization/topics", params={"after": page["next_after"]}).json()
        self.assertEqual(([t["name"] for t in rest["topics"]], rest["next_after"]), (["Concurrency"], None))

        # Another owner's topics and items are indistinguishable from unknown ids, and nothing leaks into lists.
        self.assertEqual(bob.get("/api/v1/organization/topics").json(), {"topics": [], "next_after": None})
        self.error(bob.put(path, headers={"If-Match": '"2"'}, json={"name": "Taken"}), 404, "not_found")
        self.error(bob.post(path + "/merge", headers={"If-Match": '"2"'}, json={"target_id": other["id"]}), 404, "not_found")
        self.error(bob.delete(path, headers={"If-Match": '"2"'}), 404, "not_found")
        self.error(bob.get(f"/api/v1/topics/{topic['id']}/items"), 404, "not_found")
        for owner_client, foreign in ((bob, self.items[0]), (client, self.bob_item)):
            self.error(owner_client.get(f"/api/v1/items/{foreign}/related"), 404, "not_found")
            self.error(owner_client.put(f"/api/v1/items/{foreign}/categories", headers={"If-Match": '"0"'},
                                        json={"override_set": True, "categories": ["science"]}), 404, "not_found")
        self.assertEqual(bob.post("/api/v1/organization/topics", json={"name": "Concurrency"}).status_code, 200)
        self.assertEqual(self.topics(client)["Concurrency"]["id"], topic["id"])

    def test_effective_labels_filters_and_explicit_empty_categories_survive_a_fake_rerun(self):
        client = self.labelled()
        item, other = self.text_item, self.other_item
        detail = client.get(f"/api/v1/items/{item}").json()
        self.assertEqual(detail["labels"]["intent"], {"value": "research", "origin": "suggested"})
        self.assertEqual(detail["labels"]["categories"], [{"id": "technology", "origin": "suggested"}])
        self.assertEqual({(t["name"], t["origin"]) for t in detail["labels"]["topics"]},
                         {("Database Reliability", "suggested"), ("Idempotency", "suggested")})
        self.assertEqual((detail["annotation"]["intent"], detail["annotation"]["topics"]), (None, []))  # manual unchanged
        summary = next(i for i in client.get("/api/v1/items").json()["items"] if i["id"] == item)
        self.assertEqual(summary["labels"], detail["labels"])
        self.assertIn(item, self.ids(client, "/items", category="technology", label_origin="suggested"))
        self.assertNotIn(item, self.ids(client, "/items", label_origin="manual"))
        technology = next(c for c in client.get("/api/v1/organization/categories").json()["categories"]
                          if c["id"] == "technology")
        self.assertEqual(technology["item_count"], len(self.ids(client, "/items", category="technology")))

        url = f"/api/v1/items/{item}/categories"
        version = detail["annotation"]["version"]
        cleared = client.put(url, headers={"If-Match": f'"{version}"'}, json={"override_set": True, "categories": []})
        self.assertEqual(cleared.status_code, 200, cleared.text)
        self.assertEqual(cleared.json()["category_override"], {"override_set": True, "categories": []})
        self.assertEqual((cleared.json()["version"], cleared.json()["labels"]["categories"]), (version + 1, []))
        self.error(client.put(url, headers={"If-Match": f'"{version}"'}, json={"override_set": True, "categories": ["science"]}),
                   412, "version_mismatch")
        self.error(client.put(url, headers={"If-Match": f'"{version + 1}"'},
                              json={"override_set": False, "categories": ["science"]}), 400, "invalid_request")
        self.assertNotIn(item, self.ids(client, "/items", category="technology"))

        # A successful regeneration with the same suggestions does not undo the deliberate empty choice.
        regenerated = client.post(f"/api/v1/items/{item}/learning", json={"client_operation_id": "regen-org-01"})
        self.assertEqual(regenerated.status_code, 202, regenerated.text)
        self.assertEqual(self.run_worker()["dispatched"], 1)
        after = client.get(f"/api/v1/items/{item}").json()
        self.assertEqual((after["category_override"], after["labels"]["categories"]),
                         ({"override_set": True, "categories": []}, []))
        self.assertEqual(after["learning"]["state"], "completed")

        chosen = client.put(url, headers={"If-Match": f'"{version + 1}"'},
                            json={"override_set": True, "categories": ["science", "other"]}).json()
        self.assertEqual(chosen["labels"]["categories"], [{"id": "science", "origin": "manual"},
                                                          {"id": "other", "origin": "manual"}])
        self.assertIn(item, self.ids(client, "/items", category="science", label_origin="manual"))
        self.assertNotIn(item, self.ids(client, "/items", category="science", label_origin="suggested"))
        self.assertIn(item, self.ids(client, "/items", label_origin="manual"))
        self.assertEqual(self.ids(client, "/search", q=SENTINEL, category="science"), {item})
        self.assertNotIn(other, self.ids(client, "/search", q=SENTINEL, category="science"))

        # Cursors bind the new filters: a cursor from one filter set is refused under another.
        cursor = client.get("/api/v1/items", params={"limit": 1}).json()["next_cursor"]
        self.assertIsNotNone(cursor)
        for extra in ({"category": "science"}, {"label_origin": "manual"}):
            with self.subTest(extra=extra):
                self.error(client.get("/api/v1/items", params={"limit": 1, "cursor": cursor} | extra), 400, "invalid_request")

    def test_topic_rename_merge_and_delete_follow_topic_items_and_search(self):
        client = self.labelled()
        item = self.text_item
        topics = self.topics(client)
        idem, reliability = topics["Idempotency"], topics["Database Reliability"]
        page = client.get(f"/api/v1/topics/{idem['id']}/items").json()
        self.assertIn(item, {i["id"] for i in page["items"]})
        self.assertEqual((page["topic"]["name"], page["total"]), ("Idempotency", len(page["items"])))
        self.assertIn(item, self.ids(client, "/items", topic="Idempotency"))

        renamed = client.put(f"/api/v1/organization/topics/{idem['id']}", headers={"If-Match": f'"{idem["version"]}"'},
                             json={"name": "Retry Keys"}).json()
        page = client.get(f"/api/v1/topics/{idem['id']}/items").json()
        self.assertEqual(page["topic"]["name"], "Retry Keys")
        self.assertIn(item, {i["id"] for i in page["items"]})
        self.assertIn(item, self.ids(client, "/items", topic="Retry Keys"))
        self.assertIn(item, self.ids(client, "/search", q=SENTINEL, topic="Retry Keys"))
        self.assertNotIn(item, self.ids(client, "/items", topic="Idempotency"))
        self.assertIn("Retry Keys", {t["name"] for t in client.get(f"/api/v1/items/{item}").json()["labels"]["topics"]})

        merge = f"/api/v1/organization/topics/{renamed['id']}/merge"
        preview = client.post(merge, headers={"If-Match": f'"{renamed["version"]}"'},
                              json={"target_id": reliability["id"], "preview": True}).json()
        self.assertEqual((preview["target"], preview["affected_items"] >= 1), (None, True))
        self.assertIn("Retry Keys", self.topics(client))                              # a preview changes nothing
        merged = client.post(merge, headers={"If-Match": f'"{renamed["version"]}"'}, json={"target_id": reliability["id"]})
        self.assertEqual((merged.status_code, merged.json()["target"]["id"]), (200, reliability["id"]), merged.text)
        self.error(client.get(f"/api/v1/topics/{idem['id']}/items"), 404, "not_found")
        self.assertNotIn(item, self.ids(client, "/items", topic="Retry Keys"))

        target = self.topics(client)["Database Reliability"]
        path = f"/api/v1/organization/topics/{target['id']}"
        counted = client.delete(path, headers={"If-Match": f'"{target["version"]}"'}, params={"preview": "true"}).json()
        self.assertGreaterEqual(counted["affected_items"], 1)
        self.assertEqual(client.get(f"/api/v1/topics/{target['id']}/items").json()["total"], counted["affected_items"])
        deleted = client.delete(path, headers={"If-Match": f'"{target["version"]}"'})
        self.assertEqual(deleted.json(), counted)
        self.assertEqual(client.get(f"/api/v1/items/{item}").json()["labels"]["topics"], [])
        self.assertNotIn(item, self.ids(client, "/items", topic="Database Reliability"))
        with LibraryRepository(self.path, readonly=True) as repo:
            self.assertEqual(repo.reindex(check_only=True)["mismatches"], 0)

    def test_topic_items_page_with_a_bound_cursor(self):
        client = self.client()
        topic = client.post("/api/v1/organization/topics", json={"name": "Paging"}).json()
        for item in self.items:
            version = client.get(f"/api/v1/items/{item}").json()["annotation"]["version"]
            body = {"topics_override_set": True, "topics": ["paging"]}
            self.assertEqual(client.put(f"/api/v1/items/{item}/annotation", headers={"If-Match": str(version)},
                                        json=body).status_code, 200)
        first = client.get(f"/api/v1/topics/{topic['id']}/items", params={"limit": 1}).json()
        second = client.get(f"/api/v1/topics/{topic['id']}/items", params={"limit": 1, "cursor": first["next_cursor"]}).json()
        self.assertEqual((first["total"], second["next_cursor"]), (2, None))
        self.assertEqual({i["id"] for i in first["items"] + second["items"]}, set(self.items))
        self.assertEqual(first["items"][0]["labels"]["topics"], [{"id": topic["id"], "name": "Paging", "origin": "manual"}])
        self.error(client.get(f"/api/v1/topics/{topic['id']}/items", params={"limit": 2, "cursor": first["next_cursor"]}),
                   400, "invalid_request")
        removed = client.post(f"/api/v1/items/{self.items[0]}/removal")
        self.assertEqual(removed.status_code, 200)
        self.assertEqual(client.get(f"/api/v1/topics/{topic['id']}/items").json()["total"], 1)

    def test_dashboard_omits_empty_shelves_and_related_items_name_exact_reasons(self):
        self.assertEqual(self.client("carol").get("/api/v1/dashboard").json(), {"shelves": [], "items": []})
        bob = self.client("bob").get("/api/v1/dashboard").json()
        self.assertEqual(([s["kind"] for s in bob["shelves"]], [i["id"] for i in bob["items"]]),
                         (["recent"], [self.bob_item]))
        client = self.labelled()
        board = client.get("/api/v1/dashboard").json()
        kinds = [s["kind"] for s in board["shelves"]]
        self.assertEqual(kinds, ["recent", "categories", "topics"])                 # no resume shelf without data
        self.assertEqual({i["id"] for i in board["items"]}, set(self.items))
        topic_shelf = next(s for s in board["shelves"] if s["kind"] == "topics")
        self.assertIn("Idempotency", {t["name"] for t in topic_shelf["topics"]})
        version = client.get(f"/api/v1/items/{self.text_item}").json()["annotation"]["version"]
        client.put(f"/api/v1/items/{self.text_item}/annotation", headers={"If-Match": str(version)},
                   json={"workflow_state": "in_progress"})
        resume = next(s for s in client.get("/api/v1/dashboard").json()["shelves"] if s["kind"] == "resume")
        self.assertEqual(resume["item_ids"], [self.text_item])

        related = client.get(f"/api/v1/items/{self.text_item}/related").json()["related"]
        self.assertEqual([r["item"]["id"] for r in related], [self.other_item])
        reasons = related[0]["reasons"]
        self.assertIn({"kind": "same_author", "author_handle": "synth_author"}, reasons)
        shared = {r["topic"] for r in reasons if r["kind"] == "shared_topic"}
        other_topics = {t["name"] for t in client.get(f"/api/v1/items/{self.other_item}").json()["labels"]["topics"]}
        mine = {t["name"] for t in client.get(f"/api/v1/items/{self.text_item}").json()["labels"]["topics"]}
        self.assertEqual(shared, mine & other_topics)                               # only exact, real overlap
        client.post(f"/api/v1/items/{self.other_item}/removal")
        self.assertEqual(client.get(f"/api/v1/items/{self.text_item}/related").json(), {"related": []})
        board = client.get("/api/v1/dashboard").json()
        self.assertNotIn(self.other_item, {i["id"] for i in board["items"]})

    def test_invalid_organization_requests_return_fixed_errors_without_echo(self):
        client = self.client()
        topic = client.post("/api/v1/organization/topics", json={"name": "Fixed"}).json()
        path, item = f"/organization/topics/{topic['id']}", self.items[0]
        cases = [("POST", "/organization/topics", {"json": {"name": SENTINEL * 2}}),
                 ("POST", "/organization/topics", {"json": {"name": "ok", "owner": SENTINEL}}),
                 ("POST", "/organization/topics", {"json": {"name": "bad\u0007" + SENTINEL[:20]}}),
                 ("PUT", path, {"json": {"name": SENTINEL}, "headers": {"If-Match": SENTINEL}}),
                 ("POST", path + "/merge", {"json": {"target_id": SENTINEL}, "headers": {"If-Match": '"1"'}}),
                 ("DELETE", path, {"params": {"preview": SENTINEL}, "headers": {"If-Match": '"1"'}}),
                 ("GET", "/organization/topics", {"params": {"after": SENTINEL * 8}}),
                 ("GET", "/organization/topics", {"params": {"owner": SENTINEL}}),
                 ("GET", "/items", {"params": {"category": SENTINEL}}),
                 ("GET", "/items", {"params": {"label_origin": SENTINEL}}),
                 ("GET", "/search", {"params": {"q": "x", "category": SENTINEL}}),
                 ("GET", f"/topics/{topic['id']}/items", {"params": {"cursor": SENTINEL}}),
                 ("PUT", f"/items/{item}/categories", {"json": {"override_set": True, "categories": [SENTINEL]},
                                                       "headers": {"If-Match": '"0"'}}),
                 ("PUT", f"/items/{item}/categories", {"json": {"override_set": "yes", "categories": []},
                                                       "headers": {"If-Match": '"0"'}})]
        for method, route, kwargs in cases:
            with self.subTest(method=method, route=route, kwargs=str(kwargs)[:50]):
                response = client.request(method, "/api/v1" + route, **kwargs)
                self.assertNotIn(SENTINEL, response.text)
                self.error(response, 400, "invalid_request")
        duplicate = client.post("/api/v1/organization/topics", json={"name": "FIXED"})
        self.assertEqual(duplicate.json(), {"error": {"code": "topic_exists"}})
        self.assertNotIn("FIXED", duplicate.text)
        self.error(client.post("/api/v1/organization/topics", headers={"Content-Type": "text/plain"},
                               content=b'{"name":"x"}'), 415, "unsupported_media_type")

    def test_cli_serve_learning_provider_is_disabled_unless_fake_is_explicit(self):
        from chitragupta.cli import execute, parser
        for extra, expected in (([], "disabled"), (["--learning-provider", "fake"], "fake")):
            with self.subTest(expected=expected), redirect_stdout(io.StringIO()), patch("uvicorn.run") as server:
                execute(parser().parse_args(["serve", "--database", str(self.path), *extra]))
                self.assertEqual(server.call_args.args[0].state.service.settings.learning_provider, expected)
        for value in ("groq", SENTINEL):
            with self.assertRaisesRegex(SafeError, "invalid_arguments"):
                parser().parse_args(["serve", "--database", str(self.path), "--learning-provider", value])
