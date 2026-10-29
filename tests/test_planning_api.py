"""M7 connections, brainstorms and plans over real in-process HTTP (invented data; no provider)."""
from tests.test_lesson_api import OTHER_ID, LessonApiCase

STEP = "a" * 32


class PlanningApiTests(LessonApiCase):
    def plan_body(self, **changes):
        return {"goal": "Try idempotent retries", "references": [self.items[0]],
                "steps": [{"id": STEP, "title": "Write the test"}]} | changes

    def test_plans_need_if_match_keep_history_and_have_no_execution_path(self):
        client = self.client()
        created = client.post("/api/v1/plans", json={"body": self.plan_body(), "client_operation_id": "plan-op-0001"})
        self.assertEqual(created.status_code, 200, created.text)
        base = f"/api/v1/plans/{created.json()['id']}"
        self.error(client.put(base, json={"body": self.plan_body(goal="x")}), 400, "invalid_request")       # If-Match
        self.error(client.put(base, headers={"If-Match": '"9"'}, json={"body": self.plan_body()}), 412, "version_mismatch")
        step = client.put(f"{base}/steps/{STEP}", headers={"If-Match": '"1"'}, json={"status": "done"})
        self.assertEqual(step.json()["body"]["steps"][0]["status"], "done")
        paused = client.post(f"{base}/control", headers={"If-Match": '"2"'}, json={"action": "pause"})
        self.assertEqual(paused.json()["state"], "paused")
        first = client.get(f"{base}/versions/{paused.json()['versions'][0]['id']}").json()
        self.assertEqual(first["body"]["steps"][0]["status"], "todo")
        self.assertEqual([p["id"] for p in client.get("/api/v1/plans").json()["plans"]], [created.json()["id"]])
        self.error(self.client("bob").get(base), 404, "not_found")
        self.error(client.post(f"{base}/steps/{STEP}/run"), 404, "not_found")   # no execution endpoint exists
        self.assertEqual(client.delete(base).status_code, 204)
        self.error(client.get(base), 404, "not_found")

    def test_brainstorms_and_connections(self):
        client = self.client()
        made = client.post("/api/v1/brainstorms", json={"question": "What could I try?", "item_ids": self.items[:2],
                                                        "client_operation_id": "brain-op-0001"})
        self.assertEqual(made.status_code, 200, made.text)
        base = f"/api/v1/brainstorms/{made.json()['id']}"
        version = client.post(f"{base}/versions", json={"body": {"uses": ["An experiment"]}, "expected_number": 0})
        self.assertEqual((version.json()["speculative"], version.json()["versions"][0]["uses"]), (True, ["An experiment"]))
        self.error(client.post("/api/v1/brainstorms", json={"question": "q", "item_ids": [OTHER_ID],
                                                            "client_operation_id": "brain-op-0002"}), 404, "not_found")
        listed = client.get("/api/v1/connections").json()["connections"]
        self.assertTrue(all(c["reasons"] for c in listed))
        if listed:
            pair = {"item_a": listed[0]["item_a"], "item_b": listed[0]["item_b"]}
            self.assertEqual(client.post("/api/v1/connections/dismiss", json=pair).status_code, 204)
            self.assertNotIn(pair, [{"item_a": c["item_a"], "item_b": c["item_b"]}
                                    for c in client.get("/api/v1/connections").json()["connections"]])
        self.assertEqual([b["id"] for b in client.get("/api/v1/brainstorms").json()["brainstorms"]],
                         [made.json()["id"]])
        self.assertEqual(self.client("bob").get("/api/v1/brainstorms").json(), {"brainstorms": []})
        self.assertEqual(client.delete(base).status_code, 204)
