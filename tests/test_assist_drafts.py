"""M6/M7 model-assisted drafts: research answers, brainstorms and plans (invented data, fake provider only).

Invariants: a draft is queued only by an explicit user action under an active policy; a research draft
discloses only extracts with a current ``disclose_evidence_to_model`` permission and a revocation before
acceptance leaves nothing; every citation must quote a permitted extract exactly; output is a proposal
that the user adopts against the version they saw, so a late result never replaces a manual edit; parent
deletion and owner erasure remove drafts; uncertain dispatches are never resent.
"""
import json

from chitragupta import action_plans as plans
from chitragupta.contracts import SafeError
from chitragupta.learning import assist, providers, worker
from chitragupta.library import PHRASE
from chitragupta.research import reports, sessions
from tests.test_research_evidence import EvidenceCase, TEXT


def reply(output):
    return 200, {"id": "fake-1", "model": providers.FAKE_PROFILE_KW["served_model"],
                 "choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": json.dumps(output)}}],
                 "usage": {"prompt_tokens": 100, "completion_tokens": 50}}


class DraftCase(EvidenceCase):
    def setUp(self):
        super().setUp()
        self.activate()
        self.sent = []

    def drafts(self, script=None):
        def recording(payload):
            self.sent.append(payload)
            return script(payload) if script else reply(providers.fake_output(payload))
        return worker.run_workflows(self.repo, "alice", providers.fake_provider(recording), max_jobs=10,
                                    max_seconds=60, clock=self.clock, drafts=True)

    def queue(self, kind, parent, op):
        return assist.queue(self.repo, "alice", kind, parent, client_operation_id=op, at=self.clock())

    def count(self, table):
        return self.rows(f"SELECT count(*) FROM {table} WHERE owner_id='alice'")[0][0]


class ResearchDraftTests(DraftCase):
    def test_only_permitted_evidence_is_disclosed_and_adoption_is_explicit(self):
        with self.assertRaises(SafeError) as e:                      # extracts exist, but none may be disclosed
            self.queue("research_draft", self.session["id"], "draft-op-0001")
        self.assertEqual(e.exception.code, "permission_required")
        self.grant("disclose_evidence_to_model")
        run = self.queue("research_draft", self.session["id"], "draft-op-0001")
        self.assertEqual(self.queue("research_draft", self.session["id"], "draft-op-0001"), run)    # idempotent
        summary = self.drafts()
        self.assertEqual((summary["dispatched"], summary["states"]), (1, {"completed": 1}))
        [request] = self.sent
        self.assertEqual(request["research_request"]["evidence"], [{"evidence_id": self.evidence["id"], "text": TEXT}])
        [draft] = assist.drafts(self.repo, "alice", "research_draft", self.session["id"])
        self.assertEqual((draft["state"], draft["proposal"]["state"], draft["proposal"]["fake"]),
                         ("completed", "proposed", True))
        self.assertEqual(self.count("research_assessments"), 0)      # nothing adopted automatically
        with self.assertRaises(SafeError) as e:                      # saving a report still needs its permission
            assist.adopt(self.repo, "alice", run["run_id"], expected_version=0, at=self.clock())
        self.assertEqual((e.exception.code, self.count("research_assessments")), ("permission_required", 0))
        self.grant("save_report", resource=False)
        report = assist.adopt(self.repo, "alice", run["run_id"], expected_version=0, at=self.clock())
        [version] = report["versions"]
        self.assertEqual((version["author"], version["fake"], version["stale"]), ("model", True, False))
        [claim] = reports.assessments(self.repo, "alice", self.session["id"])
        self.assertEqual((claim["author"], claim["fake"], claim["label"], len(claim["citations"])),
                         ("model", True, "supported", 1))
        with self.assertRaises(SafeError) as e:
            assist.adopt(self.repo, "alice", run["run_id"], expected_version=1, at=self.clock())
        self.assertEqual(e.exception.code, "invalid_state")

    def test_revocation_during_dispatch_publishes_nothing_but_keeps_the_charge(self):
        session = self.grant("disclose_evidence_to_model")
        run = self.queue("research_draft", self.session["id"], "draft-op-0002")
        [permission] = [p["id"] for p in session["permissions"] if p["action"] == "disclose_evidence_to_model"]

        def revoke_then_answer(payload):
            current = sessions.get_session(self.repo, "alice", self.session["id"], at=self.clock())
            sessions.set_permissions(self.repo, "alice", self.session["id"], at=self.clock(),
                                     expected_version=current["permission_version"], revoke=[permission])
            return reply(providers.fake_output(payload))
        summary = self.drafts(revoke_then_answer)
        self.assertEqual(summary["states"], {"superseded": 1})
        [draft] = assist.drafts(self.repo, "alice", "research_draft", self.session["id"])
        self.assertEqual((draft["run_id"], draft["reason"], draft["proposal"]), (run["run_id"], "permission_revoked", None))
        self.assertEqual(self.rows("SELECT state FROM assist_attempts")[0][0], "settled")       # the call happened

    def test_citations_must_quote_a_permitted_extract_and_uncertain_is_never_resent(self):
        self.grant("disclose_evidence_to_model")
        self.queue("research_draft", self.session["id"], "draft-op-0003")
        forged = {"version": 1, "outcome": "supported", "answer": "Forged.", "claims": [{
            "text": "Forged claim.", "label": "supported", "citations": [{
                "evidence_id": self.evidence["id"], "start": 0, "end": 6, "quote": "Forged"}]}]}
        self.assertEqual(self.drafts(lambda p: reply(forged))["states"], {"failed": 1})
        self.assertEqual(self.count("assist_proposals"), 0)
        self.queue("research_draft", self.session["id"], "draft-op-0004")
        self.assertEqual(self.drafts(lambda p: (500, {"error": "synthetic"}))["states"], {"uncertain": 1})
        self.sent.clear()
        self.assertEqual((self.drafts()["claimed"], self.sent), (0, []))

    def test_question_change_before_dispatch_sends_nothing_and_evidence_deletion_removes_drafts(self):
        self.grant("disclose_evidence_to_model")
        self.queue("research_draft", self.session["id"], "draft-op-0005")
        sessions.update_question(self.repo, "alice", self.session["id"], question="Retries, refined?",
                                 expected_version=1, at=self.clock())       # old permissions no longer bind
        self.assertEqual((self.drafts()["states"], self.sent), ({"permission_required": 1}, []))
        self.grant("disclose_evidence_to_model")
        self.queue("research_draft", self.session["id"], "draft-op-0006")
        self.drafts()
        self.assertEqual(self.count("assist_proposals"), 1)
        sessions.delete_evidence(self.repo, "alice", self.session["id"], self.evidence["id"])
        self.assertEqual(self.count("assist_proposals"), 0)          # a draft may quote the deleted extract
        with self.assertRaises(SafeError):                           # nothing left that may be disclosed
            self.queue("research_draft", self.session["id"], "draft-op-0007")


class PlanningDraftTests(DraftCase):
    def setUp(self):
        super().setUp()
        self.item = self.repo.list_items("alice")["items"][0]["id"]

    def test_brainstorm_draft_never_replaces_a_manual_edit(self):
        b = plans.create_brainstorm(self.repo, "alice", question="Where could retries help?", item_ids=[self.item],
                                    client_operation_id="brainstorm-op-1", at=self.clock())
        run = self.queue("brainstorm", b["id"], "draft-op-0101")
        self.assertEqual(self.drafts()["states"], {"completed": 1})
        self.assertIn("text", self.sent[0]["brainstorm_request"]["items"][0])
        plans.add_brainstorm_version(self.repo, "alice", b["id"], body={"uses": ["Mine"]}, expected_number=0,
                                     at=self.clock())                      # the user edits meanwhile
        with self.assertRaises(SafeError) as e:
            assist.adopt(self.repo, "alice", run["run_id"], expected_version=0, at=self.clock())
        self.assertEqual(e.exception.code, "version_mismatch")
        adopted = assist.adopt(self.repo, "alice", run["run_id"], expected_version=1, at=self.clock())
        self.assertEqual([(v["number"], v["author"], v["fake"]) for v in adopted["versions"]],
                         [(1, "user", False), (2, "model", True)])
        plans.delete_brainstorm(self.repo, "alice", b["id"])
        self.assertEqual(self.count("assist_proposals"), 0)

    def test_plan_draft_adoption_is_attributed_and_cancel_and_erasure_work(self):
        plan = plans.create_plan(self.repo, "alice", client_operation_id="plan-op-0001", at=self.clock(),
                                 body={"goal": "Try idempotent retries", "references": [self.item], "steps": []})
        run = self.queue("plan", plan["id"], "draft-op-0201")
        self.drafts()
        adopted = assist.adopt(self.repo, "alice", run["run_id"], expected_version=1, at=self.clock())
        self.assertEqual((adopted["version"], adopted["versions"][-1]["author"], adopted["versions"][-1]["fake"]),
                         (2, "model", True))
        self.assertEqual((adopted["body"]["references"], len(adopted["body"]["steps"])), ([self.item], 2))
        second = self.queue("plan", plan["id"], "draft-op-0202")
        self.assertEqual(assist.cancel(self.repo, "alice", second["run_id"], at=self.clock())["state"], "cancelled")
        self.assertEqual(self.drafts()["claimed"], 0)
        with self.assertRaises(SafeError):
            assist.cancel(self.repo, "alice", second["run_id"], at=self.clock())
        self.queue("plan", plan["id"], "draft-op-0203")
        self.drafts(lambda p: (500, {"error": "synthetic"}))                 # an uncertain hold at erasure
        self.repo.erase_library("alice", PHRASE)
        for table in ("assist_runs", "assist_attempts", "assist_budget_links", "assist_proposals"):
            self.assertEqual(self.count(table), 0, table)

    def test_other_owner_and_bad_requests_are_refused(self):
        plan = plans.create_plan(self.repo, "alice", client_operation_id="plan-op-0002", at=self.clock(),
                                 body={"goal": "Try idempotent retries", "steps": []})
        for kind, parent, op, owner in (("plan", plan["id"], "draft-op-0301", "bob"),
                                        ("unknown", plan["id"], "draft-op-0302", "alice"),
                                        ("plan", plan["id"], "short", "alice"),
                                        ("brainstorm", plan["id"], "draft-op-0303", "alice")):
            with self.subTest(kind=kind, owner=owner), self.assertRaises(SafeError):
                assist.queue(self.repo, owner, kind, parent, client_operation_id=op, at=self.clock())
        run = self.queue("plan", plan["id"], "draft-op-0304")
        with self.assertRaises(SafeError) as e:
            self.queue("brainstorm", plan["id"], "draft-op-0304")
        self.assertEqual(e.exception.code, "idempotency_conflict")
        with self.assertRaises(SafeError):
            assist.cancel(self.repo, "bob", run["run_id"], at=self.clock())
