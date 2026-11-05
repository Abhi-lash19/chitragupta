"""`learning-run --work workflows`: the explicit, bounded CLI path for queued lesson, tutor and memory runs.

Invented data, the offline fake provider only and patched sockets. Card processing (the default
`--work cards`) is shown to be unchanged and separate: neither loop claims the other's work.
"""
import json
from unittest.mock import patch

from chitragupta.learning import jobs, lessons, memory, providers
from chitragupta.library import LibraryRepository
from tests.test_learning_api import LearningCliTests, LearningDatabaseCase, policy

ALL_ON = {"extraction": True, "storage": True, "use_in_context": True, "disclosure": True}


class WorkflowCliTests(LearningDatabaseCase):
    cli = LearningCliTests.cli

    def setUp(self):
        super().setUp()
        self.database = str(self.path)
        with LibraryRepository(self.path) as repo:
            self.item = next(i["id"] for i in repo.list_items("alice")["items"]
                             if repo.get_item("alice", i["id"])["text"])

    def setup_policy(self, **changes):
        with LibraryRepository(self.path) as repo:
            jobs.set_policy(repo, "alice", policy(**changes), 0, allowed_providers={"fake"})

    def lesson(self, op="lesson-op-0001"):
        with LibraryRepository(self.path) as repo:
            return lessons.create_lesson(repo, "alice", title="Retries", objective="Understand safe retries",
                                         depth="intro", item_ids=[self.item], client_operation_id=op)["id"]

    def run_workflows(self, *extra):
        return self.cli("learning-run", "--database", self.database, "--owner", "alice", "--max-jobs", "20",
                        "--max-seconds", "60", "--provider", "fake", "--work", "workflows", *extra)

    def test_queued_lesson_tutor_and_memory_finish_and_cards_stay_separate(self):
        self.setup_policy()
        self.assertEqual(self.cli("learning-reconcile", "--database", self.database, "--owner", "alice",
                                  "--limit", "5"), (0, {"enqueued": 2, "complete": True}))
        lesson_id = self.lesson()
        code, summary = self.run_workflows()
        self.assertEqual((code, summary["work"], summary["fake"], summary["states"], summary["stopped"]),
                         (0, "workflows", True, {"completed": 1}, "no_due_work"))   # only the lesson, no cards
        with LibraryRepository(self.path) as repo:
            self.assertEqual(len(lessons.get_lesson(repo, "alice", lesson_id)["versions"]), 1)
            memory.update_settings(repo, "alice", ALL_ON, 0)
            for n in range(3):
                lessons.ask(repo, "alice", lesson_id, turn_key=f"turn-key-{n}", action="show_example",
                            text="Show me a short example")
        code, summary = self.run_workflows()
        self.assertEqual((code, summary["dispatched"], summary["states"]), (0, 4, {"completed": 4}))  # 3 tutor + memory
        with LibraryRepository(self.path) as repo:
            answers = [m for m in lessons.messages(repo, "alice", lesson_id) if m["role"] == "assistant"]
            self.assertEqual((len(answers), all(m["fake"] for m in answers)), (3, True))
            self.assertEqual([e["kind"] for e in memory.entries(repo, "alice")], ["preference"])
        code, cards = self.cli("learning-run", "--database", self.database, "--owner", "alice", "--max-jobs", "20",
                               "--max-seconds", "60", "--provider", "fake")              # default: cards, unchanged
        self.assertEqual((code, cards["work"], cards["states"]), (0, "cards", {"completed": 1, "completed_limited": 1}))
        self.assertEqual(self.run_workflows()[1]["stopped"], "no_due_work")

    def test_actual_failure_states_are_reported_without_retry(self):
        self.setup_policy()
        lesson_id = self.lesson()
        with LibraryRepository(self.path) as repo:
            lessons.ask(repo, "alice", lesson_id, turn_key="turn-key-cleared", action="ask", text="Why?")
            lessons.clear_history(repo, "alice", lesson_id)                    # the queued answer has no question
        original = providers.fake_provider
        scripted = lambda: original(lambda payload: (500, {"error": "synthetic upstream failure"}))
        with patch("chitragupta.learning.providers.fake_provider", scripted):
            code, summary = self.run_workflows()
        self.assertEqual(code, 0, summary)
        self.assertEqual(summary["states"], {"uncertain": 1, "history_cleared": 1})  # lesson: 5xx after send
        self.assertEqual(summary["diagnostics"], {"http_500/code_-/-": 1})            # redacted: no message text
        self.assertNotIn("synthetic upstream failure", json.dumps(summary))
        self.assertEqual(self.run_workflows("--diagnostic-log", str(self.root / "outside.jsonl"))[1],
                         {"error": "diagnostic_log_outside_tmp"})                   # opt-in log only under tmp/
        code, again = self.run_workflows()
        self.assertEqual((again["claimed"], again["stopped"]), (0, "no_due_work"))   # uncertain is never retried

    def test_budget_exhaustion_stops_the_run_and_refusals_touch_nothing(self):
        self.setup_policy(day_request_cap=1)
        self.lesson("lesson-op-0001")
        self.lesson("lesson-op-0002")
        code, summary = self.run_workflows()
        self.assertEqual((code, summary["dispatched"], summary["stopped"]), (0, 1, "budget_exhausted"))
        self.assertEqual(summary["states"], {"completed": 1, "budget_exhausted": 1})
        for provider in ("openrouter", "groq"):
            self.assertEqual(self.run_workflows("--provider", provider)[0:2], (2, {"error": "provider_not_verified"}))
        self.assertEqual(self.cli("learning-run", "--database", self.database, "--max-jobs", "1", "--max-seconds", "1",
                                  "--provider", "fake", "--work", "everything")[0], 2)

    def test_drafts_run_only_with_work_drafts_and_the_fake_provider(self):
        from chitragupta.learning import assist
        from chitragupta.research import reports, sessions
        from tests.test_research_permissions import URL, Fetcher, extractor
        self.setup_policy()
        with LibraryRepository(self.path) as repo:
            session = sessions.create_session(repo, "alice", question="How do retries work?",
                                              client_operation_id="research-op-0001")
            resource = sessions.add_resource(repo, "alice", session["id"], url=URL)
            sessions.set_permissions(repo, "alice", session["id"], expected_version=0, grant=[
                {"action": a, "resource_id": resource["id"]}
                for a in ("fetch_exact_url", "save_evidence", "disclose_evidence_to_model")])
            sessions.run_fetch(repo, "alice", session["id"], resource["id"], fetcher=Fetcher(), extractor=extractor)
            assist.queue(repo, "alice", "research_draft", session["id"], client_operation_id="draft-op-0001")
        self.assertEqual(self.run_workflows()[1]["stopped"], "no_due_work")          # lesson loop ignores drafts
        self.assertEqual(self.run_workflows("--work", "drafts", "--provider", "openrouter")[0:2],
                         (2, {"error": "provider_not_verified"}))
        code, summary = self.run_workflows("--work", "drafts")
        self.assertEqual((code, summary["work"], summary["states"]), (0, "drafts", {"completed": 1}))
        with LibraryRepository(self.path) as repo:
            [draft] = assist.drafts(repo, "alice", "research_draft", session["id"])
            self.assertEqual((draft["proposal"]["state"], reports.assessments(repo, "alice", session["id"])),
                             ("proposed", []))                                   # proposed, never applied
