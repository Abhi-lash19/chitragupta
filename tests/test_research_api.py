"""M5 research API: real in-process HTTP over SQLite, invented data, injected fetch/extraction fakes."""
from fastapi.testclient import TestClient

from chitragupta.api import create_app
from chitragupta.api.settings import Settings
from chitragupta.research import fetch
from chitragupta.research.extract import Extract
from tests.test_learning_api import ORIGIN
from tests.test_lesson_api import OTHER_ID, LessonApiCase

URL = "https://example.org/article"


class ResearchApiTests(LessonApiCase):
    def client(self, owner="alice", research_fetch=True):
        app = create_app(settings=Settings(self.path, owner, learning_provider="fake", research_fetch=research_fetch))
        self.fetched = []

        def fetcher(url):
            self.fetched.append(url)
            return fetch.FetchResult("completed", "ok", 200, "text/html", b"<p>x</p>", "d" * 64, charset="utf-8")
        app.state.service.research_fetcher = fetcher
        app.state.service.research_extractor = lambda body, kind, charset: Extract("T", "Examined text.", False, 0,
                                                                                    "e" * 64)
        client = TestClient(app, base_url=ORIGIN, client=("127.0.0.1", 50123), raise_server_exceptions=False)
        self.addCleanup(client.close)
        response = client.post("/api/v1/session", headers={"Origin": ORIGIN},
                               json={"launch_token": app.state.service.sessions.launch_token})
        client.headers.update({"Origin": ORIGIN, "X-CSRF-Token": response.json()["csrf_token"]})
        return client

    def started(self, client):
        session = client.post("/api/v1/research", json={"question": "How do retries work?",
                                                         "client_operation_id": "research-op-0001"})
        self.assertEqual(session.status_code, 200, session.text)
        base = f"/api/v1/research/{session.json()['id']}"
        resource = client.post(f"{base}/resources", json={"url": URL})
        self.assertEqual(resource.status_code, 200, resource.text)
        return base, resource.json()

    def test_fetch_needs_permission_and_saves_text_only_when_allowed(self):
        client = self.client()
        base, resource = self.started(client)
        self.error(client.post(f"{base}/fetches", json={"resource_ids": [resource["id"]]}), 403, "permission_required")
        self.assertEqual(self.fetched, [])
        grant = {"grant": [{"action": "fetch_exact_url", "resource_id": resource["id"]},
                           {"action": "save_evidence", "resource_id": resource["id"]}]}
        self.error(client.put(f"{base}/permissions", headers={"If-Match": '"5"'}, json=grant), 412, "version_mismatch")
        session = client.put(f"{base}/permissions", headers={"If-Match": '"0"'}, json=grant).json()
        self.assertEqual([p["active"] for p in session["permissions"]], [True, True])
        fetched = client.post(f"{base}/fetches", json={"resource_ids": [resource["id"]]})
        self.assertEqual(fetched.status_code, 200, fetched.text)
        self.assertEqual((fetched.json()["fetches"][0]["outcome"], self.fetched), ("completed", [URL]))
        [summary] = client.get(base).json()["evidence"]
        self.assertNotIn("text", summary)
        evidence = client.get(f"{base}/evidence/{summary['id']}").json()
        self.assertEqual(evidence["text"], "Examined text.")
        self.assertEqual(self.client("bob").get(f"{base}/evidence/{summary['id']}").status_code, 404)
        deleted = client.delete(f"{base}/evidence/{summary['id']}")
        self.assertEqual(deleted.status_code, 204)
        self.assertEqual(client.get(base).json()["evidence"], [])

    def test_assessments_and_report_versions_over_http(self):
        client = self.client()
        base, resource = self.started(client)
        client.put(f"{base}/permissions", headers={"If-Match": '"0"'}, json={"grant": [
            {"action": "fetch_exact_url", "resource_id": resource["id"]},
            {"action": "save_evidence", "resource_id": resource["id"]}, {"action": "save_report"}]})
        client.post(f"{base}/fetches", json={"resource_ids": [resource["id"]]})
        [evidence] = client.get(base).json()["evidence"]
        cite = {"evidence_id": evidence["id"], "start": 0, "end": 8, "quote": "Examined"}
        self.error(client.post(f"{base}/assessments", json={"claim": "c", "label": "supported",
                                                            "citations": [cite | {"quote": "Invented"}]}),
                   422, "citation_mismatch")
        made = client.post(f"{base}/assessments", json={"claim": "Retries exist.", "label": "supported",
                                                        "citations": [cite]})
        self.assertEqual(made.status_code, 200, made.text)
        self.assertEqual(client.get(f"{base}/assessments").json()["assessments"][0]["independent_extracts"], 1)
        saved = client.post(f"{base}/report/versions", json={"body": "Draft.", "expected_number": 0})
        self.assertEqual(saved.status_code, 200, saved.text)
        version = saved.json()["versions"][0]["id"]
        reviewed = client.post(f"{base}/report/versions/{version}/review", json={"decision": "accepted"})
        self.assertEqual(reviewed.json()["versions"][0]["review"]["decision"], "accepted")
        self.error(client.post(f"{base}/report/versions", json={"body": "Late.", "expected_number": 0}),
                   412, "version_mismatch")
        self.assertEqual(self.client("bob").get(f"{base}/report").status_code, 404)

    def test_question_change_invalidates_approvals_and_fetch_switch_is_off_by_default(self):
        client = self.client()
        base, resource = self.started(client)
        client.put(f"{base}/permissions", headers={"If-Match": '"0"'},
                   json={"grant": [{"action": "fetch_exact_url", "resource_id": resource["id"]}]})
        updated = client.put(base, headers={"If-Match": '"1"'}, json={"question": "Retries, narrower?"})
        self.assertEqual(updated.json()["question_version"], 2)
        self.assertFalse(updated.json()["permissions"][0]["active"])
        self.error(client.post(f"{base}/fetches", json={"resource_ids": [resource["id"]]}), 403, "permission_required")
        off = self.client(research_fetch=False)
        self.error(off.post(f"{base}/fetches", json={"resource_ids": [resource["id"]]}), 409, "research_fetch_disabled")
        self.assertEqual(self.fetched, [])

    def test_input_rules_and_owner_scope(self):
        client = self.client()
        base, _ = self.started(client)
        for url in ("http://example.org:8080/", "ftp://example.org/", "http://user@example.org/"):
            self.assertEqual(client.post(f"{base}/resources", json={"url": url}).status_code, 422, url)
        self.error(client.post(f"{base}/fetches", json={"resource_ids": [OTHER_ID] * 4}), 400, "invalid_request")
        self.error(client.post(f"{base}/resources", json={"url": URL, "extra": 1}), 400, "invalid_request")
        bob = self.client("bob")
        self.assertEqual(bob.get("/api/v1/research").json(), {"sessions": []})
        self.error(bob.get(base), 404, "not_found")
        closed = client.post(f"{base}/close")
        self.assertEqual(closed.json()["state"], "closed")
        self.error(client.post(f"{base}/resources", json={"url": "https://example.org/b"}), 409, "session_closed")
        csrf = client.headers.pop("X-CSRF-Token")
        self.error(client.post("/api/v1/research", json={"question": "q", "client_operation_id": "research-op-0002"}),
                   403, "csrf_failed")
        client.headers["X-CSRF-Token"] = csrf
