"""M6/M7 drafts over real in-process HTTP (invented data; fake provider run explicitly, never by a request)."""
from chitragupta.learning import providers, worker
from chitragupta.library import LibraryRepository
from tests.test_lesson_api import LessonApiCase


class DraftApiTests(LessonApiCase):
    def drafts(self):
        with LibraryRepository(self.path) as repo:
            provider = providers.fake_provider()
            self.addCleanup(provider.close)
            return worker.run_workflows(repo, "alice", provider, max_jobs=20, max_seconds=60, drafts=True)

    def test_plan_and_brainstorm_drafts_are_proposals_adopted_under_if_match(self):
        client = self.ready()
        plan = client.post("/api/v1/plans", json={"body": {"goal": "Try idempotent retries"},
                                                   "client_operation_id": "plan-op-0001"}).json()
        queued = client.post("/api/v1/drafts", json={"kind": "plan", "parent_id": plan["id"],
                                                     "client_operation_id": "draft-op-0001"})
        self.assertEqual((queued.status_code, queued.json()["state"]), (200, "queued"), queued.text)
        run_id = queued.json()["run_id"]
        listed = lambda kind, parent: client.get("/api/v1/drafts", params={"kind": kind, "parent_id": parent}).json()
        self.assertIsNone(listed("plan", plan["id"])["drafts"][0]["proposal"])         # a request never runs work
        self.assertEqual(self.drafts()["states"], {"completed": 1})
        [draft] = listed("plan", plan["id"])["drafts"]
        self.assertEqual((draft["proposal"]["author"], draft["proposal"]["fake"], draft["proposal"]["state"]),
                         ("model", True, "proposed"))
        self.error(client.post(f"/api/v1/drafts/{run_id}/adopt"), 400, "invalid_request")            # If-Match
        self.error(client.post(f"/api/v1/drafts/{run_id}/adopt", headers={"If-Match": '"7"'}), 412, "version_mismatch")
        self.error(self.client("bob").post(f"/api/v1/drafts/{run_id}/adopt", headers={"If-Match": '"1"'}),
                   404, "not_found")
        adopted = client.post(f"/api/v1/drafts/{run_id}/adopt", headers={"If-Match": '"1"'})
        self.assertEqual(adopted.json(), {"kind": "plan", "parent_id": plan["id"]}, adopted.text)
        current = client.get(f"/api/v1/plans/{plan['id']}").json()
        self.assertEqual([(v["author"], v["fake"]) for v in current["versions"]], [("user", False), ("model", True)])

        brainstorm = client.post("/api/v1/brainstorms", json={"question": "Where could retries help?",
                                                              "item_ids": [self.text_item],
                                                              "client_operation_id": "brain-op-0001"}).json()
        second = client.post("/api/v1/drafts", json={"kind": "brainstorm", "parent_id": brainstorm["id"],
                                                     "client_operation_id": "draft-op-0002"}).json()
        third = client.post("/api/v1/drafts", json={"kind": "brainstorm", "parent_id": brainstorm["id"],
                                                    "client_operation_id": "draft-op-0003"}).json()
        self.assertEqual(client.post(f"/api/v1/drafts/{third['run_id']}/cancel").json()["state"], "cancelled")
        self.drafts()
        self.assertEqual(client.post(f"/api/v1/drafts/{second['run_id']}/dismiss").status_code, 204)
        states = {d["run_id"]: (d["state"], d["proposal"] and d["proposal"]["state"])
                  for d in listed("brainstorm", brainstorm["id"])["drafts"]}
        self.assertEqual(states, {second["run_id"]: ("completed", "dismissed"), third["run_id"]: ("cancelled", None)})
        self.error(client.post(f"/api/v1/drafts/{second['run_id']}/adopt", headers={"If-Match": '"0"'}),
                   409, "invalid_state")

    def test_queueing_needs_csrf_policy_and_a_same_owner_parent(self):
        client = self.client()
        plan = client.post("/api/v1/plans", json={"body": {"goal": "Try"}, "client_operation_id": "plan-op-0002"}).json()
        body = {"kind": "plan", "parent_id": plan["id"], "client_operation_id": "draft-op-0101"}
        self.error(client.post("/api/v1/drafts", json=body), 409, "policy_required")
        client = self.ready()
        bare = self.client()
        del bare.headers["X-CSRF-Token"]
        self.assertEqual(bare.post("/api/v1/drafts", json=body).status_code, 403)
        self.error(self.client("bob").post("/api/v1/drafts", json=body), 404, "not_found")
        self.error(client.post("/api/v1/drafts", json=body | {"kind": "lesson"}), 400, "invalid_request")
        self.assertEqual(client.post("/api/v1/drafts", json=body).status_code, 200)
