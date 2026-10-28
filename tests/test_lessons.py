"""M3 lessons/tutor and M4 memory (3B): invented data and the fake provider only."""
from datetime import timedelta
import json

from chitragupta.contracts import SafeError
from chitragupta.learning import lessons, memory, providers, worker, workflows
from chitragupta.library import LibraryRepository, PHRASE
from tests.helpers import envelope, record
from tests.test_learning_jobs import LearningCase

ALL_ON = {"extraction": True, "storage": True, "use_in_context": True, "disclosure": True}


def scripted(output_fn):
    def script(payload):
        return 200, {"id": "w", "model": "fake-card-v1", "usage": {"prompt_tokens": 80, "completion_tokens": 60},
                     "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(output_fn(payload))}}]}
    return providers.fake_provider(script)


class LessonCase(LearningCase):
    def setUp(self):
        super().setUp()
        self.load(envelope(record(1, text="Retries can duplicate effects. Use an idempotency key."),
                           record(2, text="A queue may deliver twice.")))
        self.load(envelope(record(7, text="Other owner's private note.")), owner="bob")
        self.activate()
        self.items = [self.rows("SELECT id FROM items WHERE external_id=? AND owner_id='alice'", record(n)["id"])[0][0]
                      for n in (1, 2)]

    def create(self, key="lesson-op-1", items=None):
        return lessons.create_lesson(self.repo, "alice", title="Retries", objective="Understand safe retries",
                                     depth="intro", item_ids=items or self.items, client_operation_id=key,
                                     at=self.clock())

    def work(self, provider=None, owner="alice"):
        return worker.run_workflows(self.repo, owner, provider or providers.fake_provider(), max_jobs=20,
                                    max_seconds=60, clock=self.clock)


class LessonTests(LessonCase):
    def test_generated_versions_restart_and_progress_stay_on_their_version(self):
        lesson = self.create()
        self.assertEqual(self.create()["id"], lesson["id"])                     # idempotent creation
        self.work()
        v1 = lessons.get_lesson(self.repo, "alice", lesson["id"])
        labels = {s["kind"]: s["label"] for s in v1["sections"]}
        self.assertEqual((labels["analogy"], labels["explanation"]), ("explanatory", "source_supported"))
        supported = [s for s in v1["sections"] if s["label"] == "source_supported"]
        self.assertTrue(all(s["citations"] for s in supported))
        lessons.set_progress(self.repo, "alice", lesson["id"], version_id=v1["current_version_id"], section=2,
                             state="in_progress", expected_version=0)
        with self.assertRaisesRegex(SafeError, "version_mismatch"):
            lessons.set_progress(self.repo, "alice", lesson["id"], version_id=v1["current_version_id"], section=2,
                                 state="completed", expected_version=0)
        lessons.regenerate(self.repo, "alice", lesson["id"], "regen-lesson-1", at=self.clock())
        self.work()
        self.repo.close()
        self.repo = LibraryRepository(self.root / "library.sqlite3")             # restart
        self.addCleanup(self.repo.close)
        after = lessons.get_lesson(self.repo, "alice", lesson["id"])
        self.assertEqual([v["number"] for v in after["versions"]], [1, 2])
        self.assertNotEqual(after["current_version_id"], v1["current_version_id"])
        self.assertEqual(after["progress"], [{"version_id": v1["current_version_id"], "section": 2,
                                              "state": "in_progress", "version": 1}])
        old = lessons.get_lesson(self.repo, "alice", lesson["id"], version_id=v1["current_version_id"])
        self.assertEqual(old["sections"], v1["sections"])                       # v1 retained intact

    def test_user_edit_wins_over_concurrent_regeneration_and_is_labelled(self):
        lesson = self.create()
        self.work()
        state = lessons.get_lesson(self.repo, "alice", lesson["id"])
        lessons.regenerate(self.repo, "alice", lesson["id"], "regen-lesson-2", at=self.clock())
        edited = lessons.author_version(self.repo, "alice", lesson["id"], expected_version=state["version"],
                                        sections=[{"kind": "summary", "title": "My notes", "body": "Mine."}])
        self.work()
        final = lessons.get_lesson(self.repo, "alice", lesson["id"])
        self.assertEqual(final["current_version_id"], edited["current_version_id"])
        self.assertEqual(final["sections"][0]["label"], "user_interpretation")
        self.assertEqual([v["author"] for v in final["versions"]], ["generated", "user", "generated"])

    def test_only_explicitly_selected_same_owner_sources(self):
        bob_item = self.rows("SELECT id FROM items WHERE owner_id='bob'")[0][0]
        with self.assertRaisesRegex(SafeError, "not_found"):
            self.create("lesson-op-x", items=[self.items[0], bob_item])
        lesson = self.create(items=[self.items[0]])

        def unselected(payload):
            out = providers.fake_output(payload)
            out["sections"][1]["citations"][0]["source"] = 2                    # a source never selected
            return out
        self.assertEqual(self.work(scripted(unselected))["states"], {"failed": 1})
        reason = self.rows("SELECT reason FROM workflow_runs WHERE lesson_id=?", lesson["id"])[0][0]
        self.assertEqual(reason, "citation_unselected_source")

    def test_source_revision_change_marks_versions_stale(self):
        lesson = self.create(items=[self.items[0]])
        self.work()
        self.load(envelope(record(1, text="An invented newer revision of note one.")))
        current = self.rows("SELECT current_revision_id FROM items WHERE id=?", self.items[0])[0][0]
        other = self.rows("SELECT id FROM item_revisions WHERE item_id=? AND id<>?", self.items[0], current)[0][0]
        self.repo.select_current_revision("alice", self.items[0], other, current)
        view = lessons.get_lesson(self.repo, "alice", lesson["id"])
        self.assertTrue(view["sources"][0]["stale"])
        self.assertTrue(view["versions"][0]["stale"])

    def test_deleting_a_lesson_refuses_the_late_result(self):
        lesson = self.create()
        claim = workflows.claim_next(self.repo, "alice", "a" * 32, at=self.clock())
        request = lessons.build_request(self.repo, "alice", claim["run"], method="fake_quarter_bytes")
        dispatch = workflows.begin(self.repo, "alice", claim, request, at=self.clock())
        lessons.delete_lesson(self.repo, "alice", lesson["id"])
        result = providers.fake_provider().dispatch(request)
        state = workflows.finalize(self.repo, "alice", claim, dispatch, result, model=lessons.LessonOutput,
                                   accept=lessons.accept_lesson(self.repo, "alice", True, self.clock()),
                                   at=self.clock())
        self.assertEqual(state, "superseded")
        for table in ("lesson_sections", "lesson_versions", "tutor_messages", "lesson_sources"):
            self.assertEqual(self.rows(f"SELECT count(*) FROM {table}")[0][0], 0, table)


class TutorCase(LessonCase):
    """Shared fixture only: a generated lesson plus a turn helper (no tests, so nothing runs twice)."""

    def setUp(self):
        super().setUp()
        self.lesson = self.create()["id"]
        self.work()

    def ask(self, n, action="ask", text=None):
        return lessons.ask(self.repo, "alice", self.lesson, turn_key=f"turn-{n:04d}", action=action,
                           text=text or f"Question {n}", at=self.clock())


class TutorTests(TutorCase):
    def test_turn_keys_are_idempotent_and_answers_are_attributed(self):
        first = self.ask(1)
        self.assertEqual(self.ask(1), first)
        with self.assertRaisesRegex(SafeError, "idempotency_conflict"):
            self.ask(1, text="changed")
        self.work()
        history = lessons.messages(self.repo, "alice", self.lesson)
        self.assertEqual([(m["role"], m["reply_to_id"]) for m in history],
                         [("user", None), ("assistant", first["message_id"])])

    def test_long_history_uses_a_bounded_attributed_window(self):
        for n in range(12):
            self.ask(n)
        context = lessons.tutor_context(self.repo, "alice", self.lesson)
        self.assertEqual(len(context["recent"]), lessons.WINDOW)
        self.assertEqual(len(context["summary_covers"]) + context["omitted_messages"], 4)
        self.assertLessEqual(len(context["summary"].encode()), lessons.SUMMARY_LIMIT)

    def test_clearing_history_refuses_an_in_flight_answer(self):
        self.ask(1)
        claim = workflows.claim_next(self.repo, "alice", "a" * 32, at=self.clock())
        request = lessons.build_request(self.repo, "alice", claim["run"], method="fake_quarter_bytes")
        dispatch = workflows.begin(self.repo, "alice", claim, request, at=self.clock())
        lessons.clear_history(self.repo, "alice", self.lesson)
        state = workflows.finalize(self.repo, "alice", claim, dispatch, providers.fake_provider().dispatch(request),
                                   model=lessons.TutorOutput,
                                   accept=lessons.accept_tutor(self.repo, "alice", True, self.clock()),
                                   at=self.clock())
        self.assertEqual(state, "superseded")
        self.assertEqual(lessons.messages(self.repo, "alice", self.lesson), [])


class MemoryTests(TutorCase):
    def enable(self, body=ALL_ON):
        return memory.update_settings(self.repo, "alice", body, memory.settings(self.repo, "alice")["version"])

    def examples(self, start=0):
        for n in range(start, start + 3):
            self.ask(n, action="show_example", text=f"Show a shorter Python example {n}")
        self.work()

    def test_disabled_by_default_then_automatic_inferred_preference_with_support(self):
        self.examples()
        self.assertEqual(memory.entries(self.repo, "alice"), [])                 # off by default
        self.enable()
        self.examples(10)
        [entry] = memory.entries(self.repo, "alice")
        self.assertEqual((entry["key"], entry["state"], entry["origin"]),
                         ("short-practical-examples", "inferred", "inferred"))
        self.assertGreaterEqual(entry["support_count"], 3)
        self.assertEqual(memory.for_context(self.repo, "alice")[0]["state"], "inferred")
        memory.update_settings(self.repo, "alice", ALL_ON | {"use_in_context": False}, 1)
        self.assertEqual(memory.for_context(self.repo, "alice"), [])            # use controlled independently

    def test_rejected_memory_is_not_recreated_from_the_same_evidence(self):
        self.enable()
        self.examples()
        [entry] = memory.entries(self.repo, "alice")
        memory.update_entry(self.repo, "alice", entry["id"], "reject", entry["version"])
        lessons.ask(self.repo, "alice", self.lesson, turn_key="turn-zzzz", action="ask", text="Unrelated question",
                    at=self.clock())
        self.work()                                                           # re-extraction over the same evidence
        self.assertEqual(memory.entries(self.repo, "alice"), [])

    def test_sensitive_inferences_are_never_stored(self):
        self.enable()
        sensitive = lambda payload: ({"version": 1, "candidates": [
            {"key": "votes-left-wing", "kind": "interest", "text": "Leans left in politics", "evidence": [1]},
            {"key": "health-condition", "kind": "preference", "text": "Has a medical condition", "evidence": [1]}]}
            if "memory_request" in payload else providers.fake_output(payload))
        for n in range(3):
            self.ask(n, action="show_example", text="Show an example about an election post")
        self.work(scripted(sensitive))
        self.assertEqual(memory.entries(self.repo, "alice"), [])

    def test_clearing_history_or_memory_removes_dependent_memory_and_fences_late_results(self):
        self.enable()
        self.examples()
        self.assertEqual(len(memory.entries(self.repo, "alice")), 1)
        lessons.clear_history(self.repo, "alice", self.lesson)
        self.assertEqual(memory.entries(self.repo, "alice"), [])                 # support gone -> inference gone
        self.examples(20)
        run = self.rows("SELECT count(*) FROM workflow_runs WHERE kind='memory' AND state='completed'")[0][0]
        self.assertGreaterEqual(run, 1)
        lessons.ask(self.repo, "alice", self.lesson, turn_key="turn-late", action="show_example", text="One more",
                    at=self.clock())
        claim = None
        while True:
            claim = workflows.claim_next(self.repo, "alice", "b" * 32, kinds=("memory",), at=self.clock())
            if claim is None or claim["run"]["kind"] == "memory":
                break
        self.assertIsNotNone(claim)
        request = memory.build_request(self.repo, "alice", claim["run"], method="fake_quarter_bytes", at=self.clock())
        dispatch = workflows.begin(self.repo, "alice", claim, request, at=self.clock())
        memory.clear(self.repo, "alice", "clear my memory", at=self.clock())
        state = workflows.finalize(self.repo, "alice", claim, dispatch, providers.fake_provider().dispatch(request),
                                   model=memory.MemoryOutput, accept=memory.accept(self.repo, "alice", self.clock()),
                                   at=self.clock())
        self.assertEqual(state, "superseded")
        self.assertEqual(memory.entries(self.repo, "alice"), [])

    def test_ninety_day_staleness_and_owner_erasure(self):
        self.enable()
        self.examples()
        later = self.clock() + timedelta(days=memory.STALE_DAYS + 1)
        self.assertTrue(memory.entries(self.repo, "alice", at=later)[0]["stale"])
        self.assertEqual(memory.for_context(self.repo, "alice", at=later), [])
        self.repo.erase_library("alice", PHRASE)
        for table in ("lessons", "lesson_versions", "tutor_messages", "memory_entries", "memory_settings",
                      "workflow_runs", "workflow_attempts", "learning_activities"):
            self.assertEqual(self.rows(f"SELECT count(*) FROM {table} WHERE owner_id='alice'")[0][0], 0, table)
        self.assertEqual(self.rows("SELECT sum(reserved_micros) FROM learning_budgets")[0][0], 0)
