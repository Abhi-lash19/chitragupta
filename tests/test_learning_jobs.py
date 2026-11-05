"""M1 durable budgeted learning (P3-01..P3-06 backend): invented data and fake providers only."""
from datetime import datetime, timedelta, timezone
import json
import sqlite3
from unittest.mock import patch

from chitragupta.contracts import SafeError
from chitragupta.ingestion import parse_export_bytes
from chitragupta.learning import jobs, providers, worker
from chitragupta.learning.contracts import DispatchResult, Usage
from chitragupta.learning.context import card_request
from chitragupta.library import LibraryRepository, PHRASE
from tests.helpers import OfflineCase, envelope, record
from tests.synthetic620 import export_payload
from tests.phase3_cases import completion
from tests.test_hrana_http import LoopbackCase

T0 = datetime(2026, 10, 28, 12, 0, tzinfo=timezone.utc)


def policy(**changes):
    body = dict(provider="fake", currency="USD", price_in_mtok_micros=1_000_000, price_out_mtok_micros=2_000_000,
                margin_percent=10, max_input_tokens=8000, max_output_tokens=1500, day_cap_micros=10**9,
                batch_cap_micros=10**9, session_cap_micros=10**9, day_request_cap=5000,
                expires_at=jobs.iso(T0 + timedelta(days=7)), disclose_source=True, persist_cards=True,
                persist_categories=True)
    body.update(changes)
    return body


class Clock:
    def __init__(self, at=T0):
        self.at = at

    def __call__(self):
        self.at += timedelta(milliseconds=1)
        return self.at


class LearningCase(OfflineCase):
    def setUp(self):
        super().setUp()
        self.repo = LibraryRepository(self.root / "library.sqlite3")
        self.addCleanup(self.repo.close)
        self.repo.migrate()
        self.clock = Clock()
        # Repository writes (import, revision selection, removal) queue learning work through
        # jobs.sync_learning, which reads jobs.utcnow() as production must. Give those paths the same fake
        # clock as every explicit call, so a policy made at T0 is judged at test time, not at the wall clock
        # (it used to expire for real at T0 + 7 days, failing whatever ran after 2026-11-04 12:00 UTC).
        patcher = patch.object(jobs, "utcnow", self.clock)
        patcher.start()
        self.addCleanup(patcher.stop)

    def load(self, payload, owner="alice"):
        return self.repo.commit_export(parse_export_bytes(json.dumps(payload).encode()), owner_id=owner)

    def activate(self, owner="alice", expected=0, **changes):
        return jobs.set_policy(self.repo, owner, policy(**changes), expected, allowed_providers={"fake"}, at=self.clock())

    def cov(self, owner="alice"):
        return jobs.coverage(self.repo, owner, at=self.clock())

    def rows(self, sql, *args):
        return self.repo.connection.execute(sql, args).fetchall()

    def run_worker(self, provider=None, owner="alice", max_jobs=620):
        return worker.run(self.repo, owner, provider or providers.fake_provider(), max_jobs=max_jobs, max_seconds=900,
                          clock=self.clock)


class CoverageTests(LearningCase):
    def test_p3_01_synthetic620_reaches_618_full_and_2_limited_without_duplicates(self):
        self.load(export_payload())
        before = self.cov()
        self.assertEqual((before["targets"], before["buckets"]["paused"], before["paused_reason"]),
                         (620, 620, "policy_required"))
        self.activate()
        self.assertEqual(jobs.reconcile(self.repo, "alice", limit=1000, at=self.clock()),
                         {"enqueued": 620, "complete": True})
        self.assertEqual(jobs.reconcile(self.repo, "alice", limit=1000, at=self.clock())["enqueued"], 0)
        self.load(export_payload())                                   # exact replay adds no work
        self.assertEqual(self.rows("SELECT count(*) FROM analysis_runs")[0][0], 620)
        summary = self.run_worker()
        self.assertEqual(summary["dispatched"], 620, summary)
        after = self.cov()
        self.assertEqual((after["buckets"]["full"], after["buckets"]["limited"], after["targets"]), (618, 2, 620))
        self.assertEqual(sum(after["buckets"].values()), 620)
        self.assertEqual(self.run_worker()["stopped"], "no_due_work")   # restart adds/redoes nothing
        spent = self.rows("SELECT sum(spent_micros) FROM analysis_attempts")[0][0]
        day = self.rows("SELECT reserved_micros, spent_micros, used_requests FROM learning_budgets WHERE kind='day'")
        self.assertEqual((day[0][0], day[0][1], day[0][2]), (0, spent, 620))
        self.assertEqual(self.rows("SELECT count(*) FROM knowledge_cards WHERE state='current' AND fake=1")[0][0], 620)

    def test_policy_gates_consent_expiry_versions_and_config_changes(self):
        self.load(envelope(record(1), record(2)))
        with self.assertRaisesRegex(SafeError, "provider_not_verified"):
            jobs.set_policy(self.repo, "alice", policy(provider="groq"), 0, allowed_providers={"fake"}, at=self.clock())
        self.activate(disclose_source=False)
        with self.assertRaisesRegex(SafeError, "policy_required"):
            jobs.reconcile(self.repo, "alice", at=self.clock())
        with self.assertRaisesRegex(SafeError, "version_mismatch"):
            self.activate(expected=0)
        self.activate(expected=1)
        self.assertEqual(jobs.reconcile(self.repo, "alice", at=self.clock())["enqueued"], 2)
        self.activate(expected=2, max_output_tokens=1000)        # new config: unstarted old work retires
        self.assertEqual(self.rows("SELECT count(*) FROM analysis_runs WHERE state='superseded' "
                                   "AND reason='config_changed'")[0][0], 2)
        self.clock.at = T0 + timedelta(days=8)                   # expired policy dispatches nothing
        self.assertIsNone(jobs.claim_next(self.repo, "alice", "a" * 32, at=self.clock()))
        self.assertEqual(self.cov()["paused_reason"], "policy_inactive")


class LoopbackHranaParityTests(LoopbackCase):
    """P3-02 on the bounded remote transport: the same domain code, the same outcomes as local SQLite."""

    def test_remote_and_local_runs_agree_including_crash_recovery(self):
        from chitragupta.dev_database import TursoLibraryRepository
        server, config = self.server(), self.config()
        remote = lambda: TursoLibraryRepository(config, connector=lambda *_a, **_k: self.transport(server, config))
        payload = envelope(record(1), record(2), record(3, text=""))
        outcomes = {}
        for name in ("local", "remote"):
            clock = Clock()
            open_repo = (lambda: LibraryRepository(self.root / "parity.sqlite3")) if name == "local" else remote
            with open_repo() as repo:
                repo.migrate()
                repo.commit_export(parse_export_bytes(json.dumps(payload).encode()), owner_id="alice")
                jobs.set_policy(repo, "alice", policy(), 0, allowed_providers={"fake"}, at=clock())
                jobs.reconcile(repo, "alice", at=clock())
            with open_repo() as repo:                      # crash after the dispatch marker
                claim = jobs.claim_next(repo, "alice", "a" * 32, at=clock())
                request = card_request(jobs.source_revision(repo, "alice", claim["run"]), method="fake_quarter_bytes")
                jobs.begin_dispatch(repo, "alice", claim, request, at=clock())
            clock.at += timedelta(seconds=jobs.LEASE_SECONDS + 1)
            with open_repo() as repo:
                worker.run(repo, "alice", providers.fake_provider(), max_jobs=5, max_seconds=60, clock=clock)
                rows = repo._batch([("SELECT i.external_id, r.state FROM analysis_runs r JOIN items i "
                                     "ON i.owner_id=r.owner_id AND i.id=r.item_id", ())])[0]
                outcomes[name] = ({x[0]: x[1] for x in rows}, jobs.coverage(repo, "alice", at=clock())["buckets"])
        expected = {record(1)["id"]: "completed", record(2)["id"]: "completed",
                    record(3)["id"]: "completed_limited"}
        for name, (states, buckets) in outcomes.items():   # which run crashed depends on random ids
            crashed = [k for k, v in states.items() if v == "uncertain"]
            self.assertEqual(len(crashed), 1, name)
            self.assertEqual({k: v for k, v in states.items() if k not in crashed},
                             {k: v for k, v in expected.items() if k not in crashed}, name)
            self.assertEqual(sum(buckets.values()), 3)


class Small(LearningCase):
    def setUp(self):
        super().setUp()
        self.load(envelope(record(1), record(2), record(3)))
        self.activate()
        jobs.reconcile(self.repo, "alice", at=self.clock())
        self.calls = []

    def scripted(self, handler):
        import httpx

        def counted(request):
            self.calls.append(request)
            return handler(request)
        adapter = providers.OpenAICompatibleAdapter(providers.ProviderProfile(**providers.FAKE_PROFILE_KW), None,
                                                    transport=httpx.MockTransport(counted))
        adapter.fake = True
        return adapter

    def reply(self, card_fn, *, status=200, **kw):
        import httpx

        def handler(request):
            payload = json.loads(json.loads(request.content)["messages"][1]["content"].split("\n", 1)[1])
            body = completion(json.dumps(card_fn(payload)), **kw) if status == 200 else {"error": "x"}
            return httpx.Response(status, content=json.dumps(body).encode())
        return self.scripted(handler)

    def begin(self, session="a" * 32):
        claim = jobs.claim_next(self.repo, "alice", session, at=self.clock())
        revision = jobs.source_revision(self.repo, "alice", claim["run"])
        request = card_request(revision, method="fake_quarter_bytes")
        return claim, revision, request, jobs.begin_dispatch(self.repo, "alice", claim, request, at=self.clock())

    def held(self):
        return self.rows("SELECT coalesce(sum(reserved_micros),0) FROM learning_budgets WHERE kind='day'")[0][0]


class CrashAndFenceTests(Small):
    def test_crash_before_dispatch_releases_work_without_any_attempt(self):
        first = jobs.claim_next(self.repo, "alice", "a" * 32, at=self.clock())
        self.clock.at += timedelta(seconds=jobs.LEASE_SECONDS + 1)            # worker died holding the lease
        again = [jobs.claim_next(self.repo, "alice", s * 32, at=self.clock())["run"]["id"] for s in "bcd"]
        self.assertIn(first["run"]["id"], again)
        self.assertEqual((self.rows("SELECT count(*) FROM analysis_attempts")[0][0], self.held()), (0, 0))

    def test_crash_after_dispatch_marker_is_uncertain_and_never_redispatched(self):
        claim, revision, _request, _dispatch = self.begin()
        self.assertGreater(self.held(), 0)
        self.clock.at += timedelta(seconds=jobs.LEASE_SECONDS + 1)
        summary = self.run_worker(self.reply(providers.fake_card))
        self.assertEqual(len(self.calls), 2)                                  # the crashed run is not resent
        state, reason = self.rows("SELECT state, reason FROM analysis_runs WHERE id=?", claim["run"]["id"])[0]
        self.assertEqual((state, reason), ("uncertain", "lease_expired_after_dispatch"))
        self.assertGreater(self.held(), 0)                                    # worst case stays held
        late = providers.fake_provider().dispatch(card_request(revision, method="fake_quarter_bytes"))
        self.assertEqual(jobs.finalize(self.repo, "alice", claim, _dispatch, late, revision, fake=True,
                                       at=self.clock()), "fence_lost")
        self.assertFalse(self.rows("SELECT 1 FROM knowledge_cards WHERE run_id=?", claim["run"]["id"]))
        self.assertEqual(self.cov()["buckets"]["uncertain"], 1)
        self.assertEqual(summary["states"], {"completed": 2})

    def test_competing_claimers_never_share_a_run(self):
        ids = [jobs.claim_next(self.repo, "alice", s * 32, at=self.clock()) for s in "abcd"]
        self.assertEqual(len({c["run"]["id"] for c in ids[:3]}), 3)
        self.assertIsNone(ids[3])
        self.assertEqual(len({c["fence"] for c in ids[:3]}), 3)


class BudgetTests(Small):
    R = 12_100  # worst case: (8000 x 1 + 1500 x 2) USD micro per Mtok, +10% margin

    def test_day_cap_pauses_before_dispatch_and_uncertain_holds_carry_over_midnight(self):
        jobs.set_policy(self.repo, "alice", policy(day_cap_micros=self.R + 100, provider="fake"), 1,
                        allowed_providers={"fake"}, at=self.clock())
        limited = self.reply(providers.fake_card, status=429)
        first = self.run_worker(limited)
        self.assertEqual((first["dispatched"], first["stopped"]), (1, "budget_exhausted"))
        self.assertEqual(self.held(), self.R)                         # 429: execution unproven, hold kept
        self.clock.at = T0 + timedelta(days=1)                        # a new UTC day does not hide it
        second = self.run_worker(self.reply(providers.fake_card))
        self.assertEqual((second["dispatched"], second["stopped"]), (0, "budget_exhausted"))
        buckets = self.cov()["buckets"]
        self.assertEqual((buckets["uncertain"], buckets["paused"], buckets["waiting"]), (1, 1, 1))
        for row in self.rows("SELECT reserved_micros, spent_micros, cap_micros FROM learning_budgets"):
            self.assertLessEqual(row[0] + row[1], row[2])

    def test_batch_and_session_caps_and_invalid_paid_output(self):
        jobs.set_policy(self.repo, "alice", policy(batch_cap_micros=self.R + 100), 1, allowed_providers={"fake"},
                        at=self.clock())
        batch = jobs.create_batch(self.repo, "alice", limit=3, client_operation_id="batch-op-1", at=self.clock())
        self.assertEqual(jobs.create_batch(self.repo, "alice", limit=3, client_operation_id="batch-op-1",
                                           at=self.clock())["id"], batch["id"])
        with self.assertRaisesRegex(SafeError, "idempotency_conflict"):
            jobs.create_batch(self.repo, "alice", limit=2, client_operation_id="batch-op-1", at=self.clock())
        invalid = self.reply(lambda _p: {"version": 1})                 # billed, contract-invalid
        summary = self.run_worker(invalid)
        self.assertEqual(summary["states"], {"failed": 3})              # reconciled (non-batch) work runs
        spent = self.rows("SELECT sum(spent_micros) FROM analysis_attempts WHERE state='settled'")[0][0]
        self.assertGreater(spent, 0)
        self.assertEqual(self.rows("SELECT count(*) FROM knowledge_cards")[0][0], 0)
        self.assertEqual(set(r[0] for r in self.rows("SELECT reason FROM analysis_runs")), {"schema_violation"})

    def test_not_sent_retries_twice_with_backoff_then_fails_and_releases(self):
        import httpx

        def refuse(request):
            raise httpx.ConnectError("synthetic", request=request)
        provider = self.scripted(refuse)
        for _ in range(3):
            self.run_worker(provider, max_jobs=3)
            self.clock.at += timedelta(seconds=200)
        self.assertEqual(len(self.calls), 9)
        self.assertEqual(set(r[0] for r in self.rows("SELECT state FROM analysis_runs")), {"failed"})
        self.assertEqual((self.held(), self.rows("SELECT sum(spent_micros) FROM learning_budgets")[0][0]), (0, 0))

    def test_cancelling_a_batch_stops_new_work_but_settles_the_call_in_flight(self):
        repo = self.repo
        jobs.set_policy(repo, "alice", policy(max_output_tokens=1000), 1, allowed_providers={"fake"}, at=self.clock())
        batch = jobs.create_batch(repo, "alice", limit=3, client_operation_id="batch-op-2", at=self.clock())
        claim, revision, request, dispatch = self.begin()
        jobs.control_batch(repo, "alice", batch["id"], "cancel", at=self.clock())
        result = providers.fake_provider().dispatch(request)
        self.assertEqual(jobs.finalize(repo, "alice", claim, dispatch, result, revision, fake=True, at=self.clock()),
                         "completed")
        self.assertEqual(jobs.batch_status(repo, "alice", batch["id"])["states"],
                         {"completed": 1, "cancelled": 2})
        self.assertEqual(self.held(), 0)


class CardIntegrityTests(Small):
    def card_for(self, payload, **claim):
        from tests.phase3_cases import valid_card
        text = payload["source"]["text"]
        quote = claim.pop("quote", text[:20])
        start = claim.pop("start", text.find(quote))
        return valid_card(claims=[{"id": "c1", "label": "source_report", "text": "x",
                                   "citations": [{"start": start, "end": start + len(quote), "quote": quote}]}])

    def test_forged_shifted_and_non_bmp_citations(self):
        self.run_worker()                                          # finish the three plain notes first
        self.load(envelope(record(9, text="🦘 QuokkaDB retries. QuokkaDB retries.")))
        item = self.rows("SELECT id FROM items WHERE external_id=?", record(9)["id"])[0][0]
        repeated = lambda p: self.card_for(p, quote="QuokkaDB retries.", start=p["source"]["text"].rfind("QuokkaDB"))
        cases = [("forged", lambda p: self.card_for(p, quote="QuokkaDB is certified", start=3), "failed"),
                 ("shifted", lambda p: self.card_for(p, quote="QuokkaDB retries.", start=1), "failed"),
                 ("repeated-exact", repeated, "completed")]
        for index, (name, fn, expected) in enumerate(cases):
            with self.subTest(name):
                jobs.regenerate(self.repo, "alice", item, f"citation-{index}-key", at=self.clock())
                claim, revision, request, dispatch = self.begin()
                self.assertEqual(claim["run"]["item_id"], item)
                result = self.reply(fn).dispatch(request)
                self.assertEqual(jobs.finalize(self.repo, "alice", claim, dispatch, result, revision, fake=True,
                                               at=self.clock()), expected)
        span = self.rows("SELECT start_cp, end_cp FROM claim_citations WHERE item_id=?", item)[0]
        self.assertEqual(tuple(span), (20, 37))                          # code points, not UTF-16 units
        self.assertEqual(set(r[0] for r in self.rows("SELECT reason FROM analysis_runs WHERE state='failed'")),
                         {"citation_mismatch"})

    def test_p3_05_failed_regeneration_keeps_the_prior_card_and_keys_are_idempotent(self):
        self.run_worker()
        item = self.rows("SELECT item_id, id FROM knowledge_cards WHERE state='current' ORDER BY item_id")[0]
        run = jobs.regenerate(self.repo, "alice", item[0], "regen-key-1", at=self.clock())
        self.assertEqual(jobs.regenerate(self.repo, "alice", item[0], "regen-key-1", at=self.clock())["id"], run["id"])
        other = self.rows("SELECT item_id FROM knowledge_cards WHERE item_id<>?", item[0])[0][0]
        with self.assertRaisesRegex(SafeError, "idempotency_conflict"):
            jobs.regenerate(self.repo, "alice", other, "regen-key-1", at=self.clock())
        self.run_worker(self.reply(lambda _p: {"version": 1}))
        self.assertEqual(self.rows("SELECT state FROM knowledge_cards WHERE id=?", item[1])[0][0], "current")
        self.assertEqual(self.rows("SELECT state FROM analysis_runs WHERE id=?", run["id"])[0][0], "failed")

    def test_removal_and_revision_change_during_generation_refuse_the_late_result(self):
        claim, revision, request, dispatch = self.begin()
        self.repo.set_removed("alice", claim["run"]["item_id"], True)
        result = providers.fake_provider().dispatch(request)
        self.assertEqual(jobs.finalize(self.repo, "alice", claim, dispatch, result, revision, fake=True,
                                       at=self.clock()), "cancelled")
        self.assertFalse(self.rows("SELECT 1 FROM knowledge_cards WHERE run_id=?", claim["run"]["id"]))
        self.assertEqual(self.held(), 0)                                  # incurred cost is settled, not held
        self.repo.set_removed("alice", claim["run"]["item_id"], False)   # restore never resumes cancelled work
        self.assertEqual(self.rows("SELECT count(*) FROM analysis_runs WHERE item_id=?", claim["run"]["item_id"])[0][0],
                         1)

    def test_reselecting_a_carded_revision_restores_its_card_and_coverage_stays_honest(self):
        # Review D3: r1 -> r2 -> r1 left coverage "full" with no current card and nothing queued.
        self.load(envelope(record(1, text="A different invented revision of note one.")))
        self.run_worker()
        item_id = self.rows("SELECT id FROM items WHERE external_id=?", record(1)["id"])[0][0]
        first = self.rows("SELECT current_revision_id FROM items WHERE id=?", item_id)[0][0]
        other = self.rows("SELECT id FROM item_revisions WHERE item_id=? AND id<>?", item_id, first)[0][0]
        card = self.rows("SELECT id FROM knowledge_cards WHERE item_id=? AND state='current'", item_id)[0][0]
        self.repo.select_current_revision("alice", item_id, other, first)
        self.assertEqual(self.cov()["buckets"]["full"], 2)                 # the other revision has no card
        self.repo.select_current_revision("alice", item_id, first, other)
        self.assertEqual(self.rows("SELECT state FROM knowledge_cards WHERE id=?", card)[0][0], "current")
        self.assertEqual(self.cov()["buckets"]["full"], 3)
        from chitragupta import organization
        self.assertTrue(organization.effective(self.repo, "alice", item_id)["topics"])

    def test_completed_work_without_a_current_card_is_not_counted_as_covered(self):
        self.run_worker()
        conn = self.repo.connection
        conn.execute("UPDATE knowledge_cards SET state='superseded'")       # e.g. superseded with no successor
        buckets = self.cov()["buckets"]
        self.assertEqual((buckets["full"], buckets["superseded"]), (0, 3))

    def test_selecting_another_revision_stales_the_card_and_queues_the_new_revision(self):
        self.load(envelope(record(1, text="A different invented revision of note one.")))
        self.run_worker()
        item_id = self.rows("SELECT id FROM items WHERE external_id=?", record(1)["id"])[0][0]
        revisions = [r[0] for r in self.rows("SELECT id FROM item_revisions WHERE item_id=? ORDER BY created_at",
                                             item_id)]
        current = self.rows("SELECT current_revision_id FROM items WHERE id=?", item_id)[0][0]
        other = next(r for r in revisions if r != current)
        self.repo.select_current_revision("alice", item_id, other, current)
        self.assertEqual(self.rows("SELECT state FROM knowledge_cards WHERE item_id=? AND revision_id=?", item_id,
                                   current)[0][0], "stale")
        self.assertEqual(self.rows("SELECT state FROM analysis_runs WHERE item_id=? AND revision_id=?", item_id,
                                   other)[0][0], "queued")

    def test_a_repository_write_after_policy_expiry_queues_nothing(self):
        """The expiry still holds on the repository-triggered path: once the policy has expired, selecting
        another revision stales the old card but queues no new work."""
        self.load(envelope(record(1, text="A different invented revision of note one.")))
        self.run_worker()
        item_id = self.rows("SELECT id FROM items WHERE external_id=?", record(1)["id"])[0][0]
        current = self.rows("SELECT current_revision_id FROM items WHERE id=?", item_id)[0][0]
        other = next(r[0] for r in self.rows("SELECT id FROM item_revisions WHERE item_id=?", item_id) if r[0] != current)
        self.clock.at = T0 + timedelta(days=8)                       # the 7-day policy has expired
        self.repo.select_current_revision("alice", item_id, other, current)
        self.assertEqual(self.rows("SELECT state FROM knowledge_cards WHERE item_id=? AND revision_id=?", item_id,
                                   current)[0][0], "stale")
        self.assertEqual(self.rows("SELECT count(*) FROM analysis_runs WHERE item_id=? AND revision_id=?", item_id,
                                   other)[0][0], 0)
        self.assertIsNone(jobs.usable_policy(self.repo, "alice", self.clock()))


class ErasureAndGuardTests(Small):
    def test_erasure_removes_derived_work_keeps_spend_and_refuses_late_results(self):
        self.run_worker(max_jobs=1)
        claim, revision, request, dispatch = self.begin()
        day_spent = "SELECT sum(spent_micros) FROM learning_budgets WHERE kind='day'"
        held, spent = self.held(), self.rows(day_spent)[0][0]
        account = self.rows("SELECT budget_account FROM owner_learning_state")[0][0]
        self.repo.erase_library("alice", PHRASE)
        for table in ("knowledge_cards", "card_claims", "claim_citations", "analysis_runs", "analysis_attempts",
                      "budget_reservations", "classification_suggestions", "analysis_policies"):
            self.assertEqual(self.rows(f"SELECT count(*) FROM {table}")[0][0], 0, table)
        state = self.rows("SELECT budget_account, deletion_generation FROM owner_learning_state")[0]
        self.assertEqual(tuple(state), (account, 1))
        self.assertEqual(self.held(), 0)
        self.assertEqual(self.rows(day_spent)[0][0], spent + held)      # holds become worst-case spend
        result = providers.fake_provider().dispatch(request)
        self.assertEqual(jobs.finalize(self.repo, "alice", claim, dispatch, result, revision, fake=True,
                                       at=self.clock()), "fence_lost")
        self.assertEqual(self.cov()["targets"], 0)

    def test_published_cards_and_accounting_resist_direct_tampering(self):
        self.run_worker(max_jobs=1)
        conn = self.repo.connection
        card = conn.execute("SELECT * FROM knowledge_cards").fetchone()
        attacks = [
            ("UPDATE knowledge_cards SET title='forged'", ()),
            ("UPDATE card_claims SET text='forged'", ()),
            ("UPDATE claim_citations SET start_cp=0", ()),
            ("DELETE FROM knowledge_cards", ()),
            ("DELETE FROM learning_budgets", ()),
            ("UPDATE analysis_attempts SET spent_micros=0", ()),
            ("UPDATE owner_learning_state SET deletion_generation=0, fence=0", ()),
            ("INSERT OR REPLACE INTO knowledge_cards SELECT * FROM knowledge_cards", ()),
            # Review D1: REPLACE through a secondary unique key (current-card index, run identity).
            ("INSERT OR REPLACE INTO knowledge_cards SELECT owner_id,?,item_id,revision_id,?,contract_version,title,"
             "blocks_json,limitations_json,abstained,outcome,fake,state,created_at FROM knowledge_cards",
             ("y" * 32, "z" * 32)),
            ("INSERT OR REPLACE INTO analysis_runs SELECT owner_id,?,item_id,revision_id,task,config_hash,generation,"
             "policy_id,batch_id,'queued',NULL,0,next_attempt_at,NULL,NULL,fence,deletion_generation,"
             "client_operation_id,created_at,updated_at FROM analysis_runs WHERE id=?", ("w" * 32, card["run_id"])),
            # Review D2: accounting rows cannot be rewritten to reset caps or holds.
            ("UPDATE learning_budgets SET spent_micros=0", ()),
            ("UPDATE learning_budgets SET cap_micros=cap_micros+1", ()),
            ("UPDATE budget_reservations SET state='held', amount_micros=0", ()),
            ("INSERT OR REPLACE INTO budget_reservations SELECT owner_id,run_id,ordinal,kind,budget_account,"
             "period_key,0,'released' FROM budget_reservations", ()),
            ("UPDATE analysis_policies SET price_in_mtok_micros=0", ()),
            ("INSERT OR REPLACE INTO analysis_policies SELECT * FROM analysis_policies", ()),
            ("INSERT OR REPLACE INTO knowledge_cards(rowid,owner_id,id,item_id,revision_id,run_id,contract_version,"
             "title,blocks_json,limitations_json,abstained,outcome,fake,state,created_at) VALUES "
             "(?,?,'x',?,?,?,1,'t','[]','[]',0,'full',1,'current','t')",
             (conn.execute("SELECT rowid FROM knowledge_cards").fetchone()[0], card["owner_id"], card["item_id"],
              card["revision_id"], card["run_id"])),
        ]
        for foreign_keys in ("ON", "OFF"):
            conn.execute(f"PRAGMA foreign_keys={foreign_keys}")
            for sql, args in attacks:
                with self.subTest(sql=sql[:40], fk=foreign_keys), self.assertRaises(sqlite3.DatabaseError):
                    conn.execute("BEGIN")
                    try:
                        conn.execute(sql, args)
                    finally:
                        conn.execute("ROLLBACK")
        conn.execute("PRAGMA foreign_keys=ON")
        self.assertEqual(tuple(conn.execute("SELECT * FROM knowledge_cards").fetchone()), tuple(card))

    def test_owners_are_isolated(self):
        self.load(envelope(record(5)), owner="bob")
        jobs.set_policy(self.repo, "bob", policy(), 0, allowed_providers={"fake"}, at=self.clock())
        jobs.reconcile(self.repo, "bob", at=self.clock())
        alice = [jobs.claim_next(self.repo, "alice", s * 32, at=self.clock()) for s in "abcd"]
        self.assertTrue(all(c is None or c["run"]["owner_id"] == "alice" for c in alice))
        self.assertEqual(self.cov("bob")["targets"], 1)
        bob_item = self.rows("SELECT item_id FROM analysis_runs WHERE owner_id='bob'")[0][0]
        with self.assertRaisesRegex(SafeError, "not_found"):
            jobs.regenerate(self.repo, "alice", bob_item, "cross-owner-1", at=self.clock())
