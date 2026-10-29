"""M7 connections, brainstorms and editable plans (invented data; no provider)."""
import sqlite3

from chitragupta import action_plans as plans, connections
from chitragupta.contracts import SafeError
from tests.helpers import envelope, record
from tests.test_learning_jobs import LearningCase

STEP_A, STEP_B = "a" * 32, "b" * 32


class PlanCase(LearningCase):
    def setUp(self):
        super().setUp()
        self.load(envelope(*(record(n, enriched=True) for n in range(1, 4))))        # one shared author
        self.load(envelope(record(9, enriched=True, author="bob_author")), owner="bob")
        self.items = [i["id"] for i in self.repo.list_items("alice")["items"]]
        self.bob_item = self.repo.list_items("bob")["items"][0]["id"]

    def body(self, **changes):
        return {"goal": "Try idempotent retries in a toy service", "references": self.items[:1],
                "assumptions": ["A local test service exists"], "success_criteria": ["No duplicate writes in 100 runs"],
                "steps": [{"id": STEP_A, "title": "Write the test"}, {"id": STEP_B, "title": "Add the key"}]} | changes


class PlanTests(PlanCase):
    def test_edits_status_and_reorder_append_attributed_versions_under_if_match(self):
        plan = plans.create_plan(self.repo, "alice", body=self.body(), client_operation_id="plan-op-0001",
                                 at=self.clock())
        self.assertEqual((plan["version"], plan["state"], [v["author"] for v in plan["versions"]]),
                         (1, "active", ["user"]))
        self.assertEqual(plans.create_plan(self.repo, "alice", body=self.body(), client_operation_id="plan-op-0001",
                                           at=self.clock())["id"], plan["id"])
        done = plans.set_step(self.repo, "alice", plan["id"], STEP_A, status="done", expected_version=1, at=self.clock())
        self.assertEqual(done["body"]["steps"][0]["status"], "done")
        with self.assertRaises(SafeError) as e:                       # a stale write never overwrites
            plans.update_plan(self.repo, "alice", plan["id"], body=self.body(goal="Stale"), expected_version=1,
                              at=self.clock())
        self.assertEqual(e.exception.code, "version_mismatch")
        reordered = self.body(steps=[{"id": STEP_B, "title": "Add the key"},
                                     {"id": STEP_A, "title": "Write the test", "status": "done"}])
        edited = plans.update_plan(self.repo, "alice", plan["id"], body=reordered, expected_version=2, at=self.clock())
        self.assertEqual([s["id"] for s in edited["body"]["steps"]], [STEP_B, STEP_A])
        self.assertEqual(len(edited["versions"]), 3)
        first = plans.plan_version(self.repo, "alice", plan["id"], edited["versions"][0]["id"])
        self.assertEqual(first["body"]["steps"][0]["status"], "todo")        # history is kept
        with self.assertRaises(sqlite3.DatabaseError):
            self.repo.connection.execute("UPDATE plan_versions SET body_json='{}'")
        paused = plans.control(self.repo, "alice", plan["id"], action="pause", expected_version=3, at=self.clock())
        abandoned = plans.control(self.repo, "alice", plan["id"], action="abandon", expected_version=paused["version"],
                                  at=self.clock())
        with self.assertRaises(SafeError):
            plans.set_step(self.repo, "alice", plan["id"], STEP_B, status="done",
                           expected_version=abandoned["version"], at=self.clock())

    def test_bounds_and_same_owner_references(self):
        for body in (self.body(goal="x" * 501), self.body(steps=[{"id": STEP_A, "title": "t"}] * 2),
                     self.body(references=[self.bob_item]), self.body(assumptions=["a"] * 11),
                     self.body(steps=[{"id": f"{n:032x}", "title": "t"} for n in range(31)]),
                     self.body(extra="field")):
            with self.assertRaises(SafeError):
                plans.create_plan(self.repo, "alice", body=body, client_operation_id="plan-op-0002", at=self.clock())
        plan = plans.create_plan(self.repo, "alice", body=self.body(), client_operation_id="plan-op-0003",
                                 at=self.clock())
        with self.assertRaises(SafeError):
            plans.get_plan(self.repo, "bob", plan["id"])
        self.repo.set_removed("alice", self.items[0], True, collection="x-bookmarks")
        self.assertEqual(plans.get_plan(self.repo, "alice", plan["id"])["references"],
                         [{"item_id": self.items[0], "available": False}])
        plans.delete_plan(self.repo, "alice", plan["id"])
        with self.assertRaises(SafeError):
            plans.get_plan(self.repo, "alice", plan["id"])

    def test_brainstorms_are_explicit_speculative_and_versioned(self):
        with self.assertRaises(SafeError):
            plans.create_brainstorm(self.repo, "alice", question="Ideas?", item_ids=[self.bob_item],
                                    client_operation_id="brain-op-0001", at=self.clock())
        b = plans.create_brainstorm(self.repo, "alice", question="What could I try?", item_ids=self.items[:2],
                                    client_operation_id="brain-op-0002", at=self.clock())
        b = plans.add_brainstorm_version(self.repo, "alice", b["id"], expected_number=0, at=self.clock(),
                                         body={"uses": ["A retry experiment"], "risks": ["May not generalise"]})
        self.assertTrue(b["speculative"])
        self.assertEqual((b["versions"][0]["uses"], b["versions"][0]["author"]), (["A retry experiment"], "user"))
        with self.assertRaises(SafeError):
            plans.add_brainstorm_version(self.repo, "alice", b["id"], expected_number=0, body={}, at=self.clock())
        plan = plans.create_plan(self.repo, "alice", body=self.body(), brainstorm_id=b["id"],
                                 client_operation_id="plan-op-0004", at=self.clock())
        plans.delete_brainstorm(self.repo, "alice", b["id"])
        self.assertIsNone(plans.get_plan(self.repo, "alice", plan["id"])["brainstorm_id"])

    def test_connections_have_reasons_and_dismissals_hold_until_reasons_change(self):
        shown = connections.connections(self.repo, "alice")
        self.assertEqual(len(shown), 3)                                   # three same-author pairs, owner-scoped
        self.assertTrue(all(c["reasons"] == [{"kind": "same_author", "author_handle": "synth_author"}] for c in shown))
        first = shown[0]
        connections.dismiss(self.repo, "alice", first["item_b"], first["item_a"], at=self.clock())
        self.assertNotIn((first["item_a"], first["item_b"]),
                         {(c["item_a"], c["item_b"]) for c in connections.connections(self.repo, "alice")})
        self.repo.connection.execute("UPDATE connection_dismissals SET reason_digest=?", ("0" * 64,))  # reasons changed
        self.assertEqual(len(connections.connections(self.repo, "alice")), 3)
        with self.assertRaises(SafeError):
            connections.dismiss(self.repo, "alice", self.items[0], self.bob_item, at=self.clock())
        self.repo.erase_library("alice", "erase my library")
        for table in plans.ERASE_TABLES:
            self.assertEqual(self.rows(f"SELECT count(*) FROM {table} WHERE owner_id='alice'")[0][0], 0, table)
