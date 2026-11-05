"""M6 research drafts over real in-process HTTP (invented data; fake provider run explicitly, never by a request).

Brainstorm and plan drafts were retired with those features (2026-11-05): the API refuses their kinds.
"""
from chitragupta.learning import providers, worker
from chitragupta.library import LibraryRepository
from tests.test_lesson_api import LessonApiCase
from tests import test_research_api   # module import: its tests are not re-collected here


class DraftApiTests(LessonApiCase):
    client = test_research_api.ResearchApiTests.client
    started = test_research_api.ResearchApiTests.started

    def drafts(self):
        with LibraryRepository(self.path) as repo:
            provider = providers.fake_provider()
            self.addCleanup(provider.close)
            return worker.run_workflows(repo, "alice", provider, max_jobs=20, max_seconds=60, drafts=True)

    def examined(self, client, *actions):
        """A research session with one fetched extract and the given extra permissions."""
        base, resource = self.started(client)
        grant = [{"action": a, "resource_id": resource["id"]} for a in ("fetch_exact_url", "save_evidence", *actions)]
        session = client.put(f"{base}/permissions", headers={"If-Match": '"0"'}, json={"grant": grant})
        self.assertEqual(session.status_code, 200, session.text)
        fetched = client.post(f"{base}/fetches", json={"resource_ids": [resource["id"]]})
        self.assertEqual(fetched.status_code, 200, fetched.text)
        return base, base.rsplit("/", 1)[1], session.json()["permission_version"]

    def test_research_drafts_are_proposals_adopted_under_if_match(self):
        client = self.ready()
        base, sid, version = self.examined(client, "disclose_evidence_to_model")
        queued = client.post("/api/v1/drafts", json={"kind": "research_draft", "parent_id": sid,
                                                     "client_operation_id": "draft-op-0001"})
        self.assertEqual((queued.status_code, queued.json()["state"]), (200, "queued"), queued.text)
        run_id = queued.json()["run_id"]
        listed = lambda: client.get("/api/v1/drafts", params={"kind": "research_draft", "parent_id": sid}).json()
        self.assertIsNone(listed()["drafts"][0]["proposal"])                       # a request never runs work
        self.assertEqual(self.drafts()["states"], {"completed": 1})
        [draft] = listed()["drafts"]
        self.assertEqual((draft["proposal"]["author"], draft["proposal"]["fake"], draft["proposal"]["state"]),
                         ("model", True, "proposed"))
        self.error(client.post(f"/api/v1/drafts/{run_id}/adopt"), 400, "invalid_request")            # If-Match
        self.error(self.client("bob").post(f"/api/v1/drafts/{run_id}/adopt", headers={"If-Match": '"0"'}),
                   404, "not_found")
        self.error(client.post(f"/api/v1/drafts/{run_id}/adopt", headers={"If-Match": '"0"'}),
                   403, "permission_required")                                     # saving needs its permission
        granted = client.put(f"{base}/permissions", headers={"If-Match": f'"{version}"'},
                             json={"grant": [{"action": "save_report", "resource_id": None}]})
        self.assertEqual(granted.status_code, 200, granted.text)
        self.error(client.post(f"/api/v1/drafts/{run_id}/adopt", headers={"If-Match": '"7"'}), 412, "version_mismatch")
        adopted = client.post(f"/api/v1/drafts/{run_id}/adopt", headers={"If-Match": '"0"'})
        self.assertEqual(adopted.json(), {"kind": "research_draft", "parent_id": sid}, adopted.text)
        report = client.get(f"{base}/report").json()
        self.assertEqual([(v["author"], v["fake"]) for v in report["versions"]], [("model", True)])

        second = client.post("/api/v1/drafts", json={"kind": "research_draft", "parent_id": sid,
                                                     "client_operation_id": "draft-op-0002"}).json()
        third = client.post("/api/v1/drafts", json={"kind": "research_draft", "parent_id": sid,
                                                    "client_operation_id": "draft-op-0003"}).json()
        self.assertEqual(client.post(f"/api/v1/drafts/{third['run_id']}/cancel").json()["state"], "cancelled")
        self.drafts()
        self.assertEqual(client.post(f"/api/v1/drafts/{second['run_id']}/dismiss").status_code, 204)
        states = {d["run_id"]: (d["state"], d["proposal"] and d["proposal"]["state"]) for d in listed()["drafts"]}
        self.assertEqual({k: states[k] for k in (second["run_id"], third["run_id"])},
                         {second["run_id"]: ("completed", "dismissed"), third["run_id"]: ("cancelled", None)})
        self.error(client.post(f"/api/v1/drafts/{second['run_id']}/adopt", headers={"If-Match": '"1"'}),
                   409, "invalid_state")

    def test_queueing_needs_csrf_policy_a_same_owner_parent_and_an_active_kind(self):
        client = self.client()
        _, sid, _ = self.examined(client, "disclose_evidence_to_model")
        body = {"kind": "research_draft", "parent_id": sid, "client_operation_id": "draft-op-0101"}
        self.error(client.post("/api/v1/drafts", json=body), 409, "policy_required")
        client = self.ready()
        bare = self.client()
        del bare.headers["X-CSRF-Token"]
        self.assertEqual(bare.post("/api/v1/drafts", json=body).status_code, 403)
        self.error(self.client("bob").post("/api/v1/drafts", json=body), 404, "not_found")
        for retired in ("lesson", "plan", "brainstorm"):
            with self.subTest(kind=retired):
                self.error(client.post("/api/v1/drafts", json=body | {"kind": retired}), 400, "invalid_request")
                self.error(client.get("/api/v1/drafts", params={"kind": retired, "parent_id": sid}),
                           400, "invalid_request")
        self.assertEqual(client.post("/api/v1/drafts", json=body).status_code, 200)
