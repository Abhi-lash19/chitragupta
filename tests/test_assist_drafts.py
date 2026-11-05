"""M6 model-assisted research drafts (invented data, fake provider only).

Invariants: a draft is queued only by an explicit user action under an active policy; a research draft
discloses only extracts with a current ``disclose_evidence_to_model`` permission and a revocation before
acceptance leaves nothing; every citation must quote a permitted extract exactly; output is a proposal
that the user adopts against the version they saw, so a late result never replaces a manual edit; parent
deletion and owner erasure remove drafts; uncertain dispatches are never resent. Brainstorm and plan
drafts are retired: new ones are refused, historical rows are never claimed, sent, listed, adopted,
dismissed or cancelled, and owner erasure still removes them.
"""
import json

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


class DraftLifecycleTests(DraftCase):
    def setUp(self):
        super().setUp()
        self.grant("disclose_evidence_to_model")

    def test_cancel_and_erasure_remove_every_draft_row(self):
        second = self.queue("research_draft", self.session["id"], "draft-op-0202")
        self.assertEqual(assist.cancel(self.repo, "alice", second["run_id"], at=self.clock())["state"], "cancelled")
        self.assertEqual(self.drafts()["claimed"], 0)
        with self.assertRaises(SafeError):
            assist.cancel(self.repo, "alice", second["run_id"], at=self.clock())
        self.queue("research_draft", self.session["id"], "draft-op-0203")
        self.drafts(lambda p: (500, {"error": "synthetic"}))                 # an uncertain hold at erasure
        self.repo.erase_library("alice", PHRASE)
        for table in ("assist_runs", "assist_attempts", "assist_budget_links", "assist_proposals"):
            self.assertEqual(self.count(table), 0, table)

    def test_other_owner_retired_kinds_and_bad_requests_are_refused(self):
        sid = self.session["id"]
        for kind, op, owner in (("research_draft", "draft-op-0301", "bob"), ("unknown", "draft-op-0302", "alice"),
                                ("research_draft", "short", "alice"), ("plan", "draft-op-0303", "alice"),
                                ("brainstorm", "draft-op-0305", "alice")):
            with self.subTest(kind=kind, owner=owner), self.assertRaises(SafeError):
                assist.queue(self.repo, owner, kind, sid, client_operation_id=op, at=self.clock())
        self.assertEqual(self.count("assist_runs"), 0)
        run = self.queue("research_draft", sid, "draft-op-0304")
        with self.assertRaises(SafeError) as e:
            self.queue("research_draft", "f" * 32, "draft-op-0304")
        self.assertEqual(e.exception.code, "idempotency_conflict")
        with self.assertRaises(SafeError):
            assist.cancel(self.repo, "bob", run["run_id"], at=self.clock())


class RetiredDraftKindTests(DraftCase):
    """Historical brainstorm/plan rows written before the 2026-11-05 cleanup stay inert until erasure."""

    def legacy(self, kind, template, run_id, proposal=False):
        cols = [r[1] for r in self.rows("PRAGMA table_info(assist_runs)")]
        values = {"id": run_id, "kind": kind, "client_operation_id": f"legacy-{kind}-{run_id[:8]}",
                  "state": "queued"}
        select = ", ".join("?" if c in values else c for c in cols)
        with self.repo.transaction():
            self.repo._batch([(f"INSERT INTO assist_runs SELECT {select} FROM assist_runs WHERE id=?",
                               (*(values[c] for c in cols if c in values), template))])
            if proposal:
                self.repo._batch([("INSERT INTO assist_proposals VALUES (?,?,?,?,?,?,'proposed',?)",
                                   ("alice", run_id, kind, "e" * 32, '{"version":1,"uses":["Legacy"]}', 1,
                                    "2026-10-01T00:00:00Z"))])

    def test_legacy_runs_are_never_claimed_sent_or_reachable_and_erasure_removes_them(self):
        self.grant("disclose_evidence_to_model")
        template = self.queue("research_draft", self.session["id"], "draft-op-0401")["run_id"]
        self.assertEqual(assist.cancel(self.repo, "alice", template, at=self.clock())["state"], "cancelled")
        plan_run, brainstorm_run = "a" * 32, "b" * 32
        self.legacy("plan", template, plan_run)
        self.legacy("brainstorm", template, brainstorm_run, proposal=True)
        self.assertEqual(self.rows("SELECT count(*) FROM assist_runs WHERE state='queued'")[0][0], 2)
        summary = self.drafts()
        self.assertEqual((summary["claimed"], self.sent), (0, []))          # never claimed, nothing disclosed
        for call in (lambda: assist.adopt(self.repo, "alice", brainstorm_run, expected_version=0, at=self.clock()),
                     lambda: assist.dismiss(self.repo, "alice", brainstorm_run),
                     lambda: assist.cancel(self.repo, "alice", plan_run, at=self.clock())):
            with self.assertRaises(SafeError) as e:
                call()
            self.assertEqual(e.exception.code, "not_found")
        with self.assertRaises(SafeError) as e:
            assist.drafts(self.repo, "alice", "plan", "e" * 32)
        self.assertEqual(e.exception.code, "invalid_request")
        self.assertEqual(self.rows("SELECT state FROM assist_runs WHERE id=?", plan_run)[0][0], "queued")
        self.repo.erase_library("alice", PHRASE)
        self.assertEqual((self.count("assist_runs"), self.count("assist_proposals")), (0, 0))
