"""M3 lesson/tutor API: real in-process HTTP over SQLite, invented data and the offline fake provider only."""
from fastapi.testclient import TestClient

from chitragupta.api import create_app
from chitragupta.api.settings import Settings
from chitragupta.learning import jobs, lessons, providers, worker, workflows
from chitragupta.library import LibraryRepository
from tests.helpers import SENTINEL
from tests.test_learning_api import ORIGIN, LearningDatabaseCase, policy

OTHER_ID = "f" * 32


class LessonApiCase(LearningDatabaseCase):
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

    def ready(self, owner="alice"):
        client = self.client(owner)
        response = client.put("/api/v1/learning/policy", headers={"If-Match": '"0"'}, json=policy())
        self.assertEqual(response.status_code, 200, response.text)
        detail = client.get(f"/api/v1/items/{self.items[0]}").json()
        self.text_item = self.items[0] if detail["text"] else self.items[1]
        self.revision = client.get(f"/api/v1/items/{self.text_item}").json()["current_revision_id"]
        return client

    def body(self, op="lesson-op-0001", **changes):
        return {"title": "Retries", "objective": "Understand safe retries", "depth": "intro",
                "sources": [{"item_id": self.text_item, "revision_id": self.revision}],
                "client_operation_id": op} | changes

    def work(self, owner="alice"):
        with LibraryRepository(self.path) as repo:
            provider = providers.fake_provider()
            self.addCleanup(provider.close)
            return worker.run_workflows(repo, owner, provider, max_jobs=20, max_seconds=60)

    def generated(self, client):
        lesson = client.post("/api/v1/lessons", json=self.body())
        self.assertEqual(lesson.status_code, 200, lesson.text)
        self.work()
        return client.get(f"/api/v1/lessons/{lesson.json()['id']}").json()


class LessonApiTests(LessonApiCase):
    def test_lesson_routes_require_session_and_mutations_require_csrf(self):
        client = self.ready()
        lesson = self.generated(client)
        base = f"/api/v1/lessons/{lesson['id']}"
        anonymous = TestClient(client.app, base_url=client.base_url, client=("127.0.0.1", 50000),
                               raise_server_exceptions=False)
        self.addCleanup(anonymous.close)
        for path in ("/api/v1/lessons", base, f"{base}/messages", f"{base}/versions/{lesson['current_version_id']}"):
            self.error(anonymous.get(path), 401, "unauthenticated")
        csrf = client.headers.pop("X-CSRF-Token")
        writes = [("POST", "/api/v1/lessons", self.body("lesson-op-0002")),
                  ("POST", f"{base}/versions", {"mode": "regenerate", "client_operation_id": "regen-op-0001"}),
                  ("POST", f"{base}/messages", {"turn_key": "turn-0001", "action": "ask", "text": "Why?"}),
                  ("DELETE", f"{base}/history", None), ("DELETE", base, None)]
        for method, path, body in writes:
            with self.subTest(method=method, path=path):
                args = {"json": body} if body is not None else {}
                self.error(client.request(method, path, **args), 403, "csrf_failed")
        client.headers["X-CSRF-Token"] = csrf
        self.assertEqual([entry["id"] for entry in client.get("/api/v1/lessons").json()["lessons"]], [lesson["id"]])
        self.assertEqual(len(client.get(base).json()["versions"]), 1)              # refused mutations changed nothing

    def test_restart_resumes_version_and_progress_and_regeneration_preserves_v1(self):
        client = self.ready()
        created = client.post("/api/v1/lessons", json=self.body())
        self.assertEqual(created.status_code, 200, created.text)
        lesson_id = created.json()["id"]
        self.assertEqual(client.post("/api/v1/lessons", json=self.body()).json()["id"], lesson_id)     # same op
        self.error(client.post("/api/v1/lessons", json=self.body(objective="Changed")), 409, "idempotency_conflict")
        self.assertEqual(self.work()["states"], {"completed": 1})
        base = f"/api/v1/lessons/{lesson_id}"
        v1 = client.get(base).json()
        self.assertEqual([(v["number"], v["author"], v["fake"]) for v in v1["versions"]], [(1, "generated", True)])
        self.assertTrue(all(c["revision_id"] == self.revision for s in v1["sections"] for c in s["citations"]))

        progress = {"version_id": v1["current_version_id"], "section": 2, "state": "in_progress"}
        self.error(client.put(f"{base}/progress", json=progress), 400, "invalid_request")       # If-Match required
        self.assertEqual(client.put(f"{base}/progress", headers={"If-Match": '"0"'}, json=progress).status_code, 200)
        self.error(client.put(f"{base}/progress", headers={"If-Match": '"0"'}, json=progress | {"state": "completed"}),
                   412, "version_mismatch")
        self.error(client.put(f"{base}/progress", headers={"If-Match": '"0"'}, json=progress | {"section": 12}),
                   404, "not_found")                                                      # no such section

        regen = {"mode": "regenerate", "client_operation_id": "regen-op-0001"}
        queued = client.post(f"{base}/versions", json=regen)
        self.assertEqual((queued.status_code, queued.json()["mode"], queued.json()["run"]["state"]),
                         (200, "regenerate", "queued"))
        self.assertEqual(client.post(f"{base}/versions", json=regen).json(), queued.json())   # one run per key
        self.work()

        restarted = self.client()                                                 # a new server process view
        after = restarted.get(base).json()
        self.assertEqual([v["number"] for v in after["versions"]], [1, 2])
        self.assertNotEqual(after["current_version_id"], v1["current_version_id"])
        self.assertEqual(after["progress"], [{"version_id": v1["current_version_id"], "section": 2,
                                              "state": "in_progress", "version": 1}])
        old = restarted.get(f"{base}/versions/{v1['current_version_id']}").json()
        self.assertEqual((old["shown_version_id"], old["sections"]), (v1["current_version_id"], v1["sections"]))

        authored = {"mode": "authored", "expected_version": v1["version"],
                    "sections": [{"kind": "summary", "title": "My notes", "body": "Mine."}]}
        self.error(restarted.post(f"{base}/versions", json=authored), 412, "version_mismatch")
        edited = restarted.post(f"{base}/versions", json=authored | {"expected_version": after["version"]})
        self.assertEqual(edited.status_code, 200, edited.text)
        lesson = edited.json()["lesson"]
        self.assertEqual(([s["label"] for s in lesson["sections"]], lesson["versions"][-1]["author"]),
                         (["user_interpretation"], "user"))

    def test_only_selected_current_same_owner_sources_and_no_cross_lesson_reads(self):
        client = self.client()
        detail = client.get(f"/api/v1/items/{self.items[0]}").json()
        self.text_item, self.revision = self.items[0], detail["current_revision_id"]
        self.error(client.post("/api/v1/lessons", json=self.body()), 409, "policy_required")
        client = self.ready()
        self.error(client.post("/api/v1/lessons", json=self.body(sources=[
            {"item_id": self.text_item, "revision_id": self.revision},
            {"item_id": self.bob_item, "revision_id": self.revision}])), 404, "not_found")     # other owner's item
        self.error(client.post("/api/v1/lessons", json=self.body(sources=[
            {"item_id": self.text_item, "revision_id": OTHER_ID}])), 409, "stale_input")      # not the selected revision
        refused = client.post("/api/v1/lessons", json=self.body(title=SENTINEL, unexpected=SENTINEL))
        self.error(refused, 400, "invalid_request")
        self.assertNotIn(SENTINEL, refused.text)
        self.error(client.post("/api/v1/lessons", json=self.body(sources=[
            {"item_id": self.text_item, "revision_id": self.revision}] * 9)), 400, "invalid_request")

        first = self.generated(client)
        second = client.post("/api/v1/lessons", json=self.body("lesson-op-0002", title="Second")).json()
        self.work()
        # A version of another lesson is not a version of this one, even for the same owner.
        self.error(client.get(f"/api/v1/lessons/{second['id']}/versions/{first['current_version_id']}"), 404, "not_found")
        bob = self.client("bob")
        self.assertEqual(bob.get("/api/v1/lessons").json(), {"lessons": []})
        for path in ("", "/messages", f"/versions/{first['current_version_id']}"):
            self.error(bob.get(f"/api/v1/lessons/{first['id']}{path}"), 404, "not_found")
        self.error(bob.post(f"/api/v1/lessons/{first['id']}/messages",
                            json={"turn_key": "turn-0001", "action": "ask", "text": "Why?"}), 404, "not_found")
        self.error(bob.delete(f"/api/v1/lessons/{first['id']}"), 404, "not_found")
        self.assertEqual(len(client.get(f"/api/v1/lessons/{first['id']}").json()["versions"]), 1)

    def test_tutor_turns_are_idempotent_labelled_editable_and_clearable(self):
        client = self.ready()
        lesson = self.generated(client)
        other = client.post("/api/v1/lessons", json=self.body("lesson-op-0002")).json()
        base = f"/api/v1/lessons/{lesson['id']}"
        turn = {"turn_key": "turn-0001", "action": "explain_simply", "text": "Explain retries"}
        first = client.post(f"{base}/messages", json=turn)
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(client.post(f"{base}/messages", json=turn).json(), first.json())
        self.error(client.post(f"{base}/messages", json=turn | {"text": "Changed"}), 409, "idempotency_conflict")
        self.work()
        history = client.get(f"{base}/messages").json()["messages"]
        self.assertEqual([(m["role"], m["action"], m["fake"]) for m in history],
                         [("user", "explain_simply", False), ("assistant", "answer", True)])
        self.assertEqual(history[1]["reply_to_id"], first.json()["message_id"])

        message = f"{base}/messages/{first.json()['message_id']}"
        edit = {"turn_key": "turn-0002", "text": "Explain retries again"}
        self.error(client.put(f"/api/v1/lessons/{other['id']}/messages/{first.json()['message_id']}", json=edit),
                   404, "not_found")                                              # message of another lesson
        self.error(client.put(f"{base}/messages/{OTHER_ID}", json=edit), 404, "not_found")
        edited = client.put(message, json=edit)
        self.assertEqual(edited.status_code, 200, edited.text)
        self.assertEqual([(m["id"], m["text"]) for m in client.get(f"{base}/messages").json()["messages"]],
                         [(edited.json()["message_id"], "Explain retries again")])   # original and answer superseded
        self.error(client.put(message, json=edit | {"turn_key": "turn-0003"}), 409, "invalid_state")

        cleared = client.delete(f"{base}/history")
        self.assertEqual((cleared.status_code, cleared.content), (204, b""))
        self.assertEqual(client.get(f"{base}/messages").json(), {"messages": []})
        self.assertEqual(self.work()["states"], {"history_cleared": 1})          # the edited turn's queued answer
        self.assertEqual(client.get(f"{base}/messages").json(), {"messages": []})  # a late answer cannot reappear

    def test_deleting_one_question_removes_its_edits_and_answers_only(self):
        client = self.ready()
        base = f"/api/v1/lessons/{self.generated(client)['id']}"
        keep = client.post(f"{base}/messages", json={"turn_key": "turn-keep1", "action": "ask", "text": "Keep me"})
        gone = client.post(f"{base}/messages", json={"turn_key": "turn-gone1", "action": "ask", "text": "Drop me"})
        self.work()
        edited = client.put(f"{base}/messages/{gone.json()['message_id']}",
                            json={"turn_key": "turn-gone2", "text": "Drop me too"})
        answers = [m for m in client.get(f"{base}/messages").json()["messages"] if m["role"] == "assistant"]
        self.error(client.delete(f"{base}/messages/{answers[0]['id']}"), 409, "invalid_state")
        self.error(client.delete(f"{base}/messages/{OTHER_ID}"), 404, "not_found")
        deleted = client.delete(f"{base}/messages/{gone.json()['message_id']}")   # the superseded original
        self.assertEqual((deleted.status_code, deleted.content), (204, b""))
        remaining = client.get(f"{base}/messages").json()["messages"]
        self.assertEqual([(m["role"], m["text"]) for m in remaining if m["role"] == "user"], [("user", "Keep me")])
        self.assertTrue(all(m.get("reply_to_id") in (None, keep.json()["message_id"]) for m in remaining))
        self.assertEqual(self.work()["states"], {})              # the edit's queued answer was superseded unsent
        self.assertNotIn(edited.json()["message_id"], {m["id"] for m in client.get(f"{base}/messages").json()["messages"]})

    def test_deleted_lesson_cannot_be_recreated_by_in_flight_work(self):
        client = self.ready()
        lesson_id = client.post("/api/v1/lessons", json=self.body()).json()["id"]
        with LibraryRepository(self.path) as repo:
            claim = workflows.claim_next(repo, "alice", "a" * 32, at=jobs.utcnow())
            request = lessons.build_request(repo, "alice", claim["run"], method="fake_quarter_bytes")
            dispatch = workflows.begin(repo, "alice", claim, request, at=jobs.utcnow())
        deleted = client.delete(f"/api/v1/lessons/{lesson_id}")
        self.assertEqual((deleted.status_code, deleted.content), (204, b""))
        with LibraryRepository(self.path) as repo:
            provider = providers.fake_provider()
            self.addCleanup(provider.close)
            state = workflows.finalize(repo, "alice", claim, dispatch, provider.dispatch(request),
                                       model=lessons.LessonOutput,
                                       accept=lessons.accept_lesson(repo, "alice", True, jobs.utcnow()),
                                       at=jobs.utcnow())
        self.assertEqual(state, "superseded")
        base = f"/api/v1/lessons/{lesson_id}"
        for path in ("", "/messages"):
            self.error(client.get(base + path), 404, "not_found")
        self.error(client.post(f"{base}/messages", json={"turn_key": "turn-0001", "action": "ask", "text": "Why?"}),
                   404, "not_found")
        self.error(client.delete(base), 404, "not_found")
        self.assertEqual(client.get("/api/v1/lessons").json(), {"lessons": []})


if __name__ == "__main__":
    import unittest
    unittest.main()
