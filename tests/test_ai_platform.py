"""S3 AI platform: one ledger with feature/run tags, owner-set caps, Prism and structured JSON calls.

The real Sarvam/Prism adapters run over scripted httpx transports (no socket); refusals are asserted at the
transport: a refused call never reaches it.
"""
import contextlib
import io
import json
import threading
import time
import unittest

import httpx

from chitragupta.ai import budgets, prism
from chitragupta.ai.runs import BackgroundRuns
from chitragupta.contracts import SafeError
from chitragupta.learn import conversations, sarvam
from chitragupta.learning.providers import Secret
from chitragupta.library import LibraryRepository
from chitragupta.storage import migration_files
from tests.test_learn import KEY, LearnCase


class Recorder:
    def __init__(self, *responses):
        self.responses, self.requests = list(responses), []

    def __call__(self, request):
        self.requests.append(request)
        result = self.responses.pop(0)
        if isinstance(result, Exception):
            raise result
        if isinstance(result, int):
            return httpx.Response(result, json={"error": "invented"})
        return httpx.Response(200, json=result)


def prism_reply(answers, tokens=1200):
    return {"model": "sarvam-prism", "answers": answers, "usage": {"input_tokens": tokens, "output_tokens": 0}}


class PlatformCase(LearnCase):
    def txn(self, action):
        with LibraryRepository(self.path) as repo:
            with repo.transaction():
                return action(repo)

    def rows(self, sql, *args):
        with LibraryRepository(self.path, readonly=True) as repo:
            return [dict(r) for r in repo.connection.execute(sql, args)]

    def prism_client(self, recorder):
        return lambda: prism.PrismClient(Secret(KEY), transport=httpx.MockTransport(recorder))


class MonthlyAllowanceTests(PlatformCase):
    """D-83: the ₹100 / 400-request allowance and owner feature caps reset each UTC calendar month."""

    def ledger(self, *rows):
        """Insert invented ledger rows: (state, micros, created_at, feature)."""
        def write(repo):
            for index, (state, micros, created, feature) in enumerate(rows):
                settled = state == "settled"
                repo._batch([("INSERT INTO learn_spend (id, owner_id, provider, model, state, reserved_micros, "
                              "spent_micros, usage_source, created_at, settled_at, feature) "
                              "VALUES (?, 'alice', 'sarvam', 'sarvam-105b', ?, ?, ?, ?, ?, ?, ?)",
                              (f"{index:032x}", state, micros, micros if settled else None,
                               "reported" if settled else None, created, created if settled else None, feature))])
        self.txn(write)

    def last_month(self) -> str:
        from datetime import datetime, timedelta
        start = datetime.fromisoformat(budgets.month_start().replace("Z", "+00:00"))
        return (start - timedelta(days=1)).isoformat(timespec="microseconds").replace("+00:00", "Z")

    def test_month_start_is_the_first_instant_of_the_utc_month(self):
        from datetime import datetime, timezone
        self.assertEqual(budgets.month_start(datetime(2026, 12, 27, 23, 59, 59, 5, tzinfo=timezone.utc)),
                         "2026-12-01T00:00:00.000000Z")
        self.assertLess(self.last_month(), budgets.month_start())

    def test_last_months_settled_spend_no_longer_counts_but_an_open_hold_still_does(self):
        self.ledger(("settled", 99_000_000, self.last_month(), "ask"),       # last month: almost the whole ₹100
                    ("reserved", 500_000, self.last_month(), "ask"))         # still open: must keep counting
        with LibraryRepository(self.path, readonly=True) as repo:
            state = conversations.budget(repo)
        self.assertEqual((state["spent_micros"], state["reserved_micros"], state["requests"]), (0, 500_000, 1))
        self.assertEqual(state["remaining_micros"], conversations.BUDGET_CAP_MICROS - 500_000)

        def reserve(amount):
            return self.txn(lambda repo: conversations.reserve_micros(repo, "alice", amount, feature="learn"))
        reserve(99_000_000)                                                    # 0.5 + 99 ≤ 100 this month
        with self.assertRaises(SafeError) as full:
            reserve(600_000)                                                   # 0.5 + 99 + 0.6 > 100
        self.assertEqual(full.exception.code, "budget_exhausted")

    def test_request_cap_counts_only_this_months_calls(self):
        self.ledger(*[("settled", 1, self.last_month(), None)] * conversations.REQUEST_CAP)
        with LibraryRepository(self.path, readonly=True) as repo:
            self.assertEqual(conversations.budget(repo)["requests"], 0)
        self.txn(lambda repo: conversations.reserve_micros(repo, "alice", 1000))   # not refused: a new month

    def test_owner_feature_cap_is_monthly(self):
        with LibraryRepository(self.path) as repo:
            budgets.set_limits(repo, "alice", "ask", cap_micros=1_000_000, request_cap=2, run_cap_micros=None,
                               expected_version=0)
        self.ledger(("settled", 5_000_000, self.last_month(), "ask"), ("settled", 1, self.last_month(), "ask"),
                    ("reserved", 500_000, self.last_month(), "ask"))
        check = lambda amount: self.txn(lambda repo: budgets.check(repo, "alice", feature="ask", run_id=None,
                                                                   run_cap=None, reserve=amount))
        check(400_000)                                    # 0.5 open hold + 0.4 ≤ 1; last month's 5 ignored
        with self.assertRaises(SafeError) as over:
            check(600_000)
        self.assertEqual(over.exception.code, "feature_budget_exhausted")
        with LibraryRepository(self.path, readonly=True) as repo:
            ask = next(f for f in budgets.summary(repo, "alice")["features"] if f["feature"] == "ask")
        self.assertEqual((ask["committed_micros"], ask["requests"]), (500_000, 1))


class LedgerTests(PlatformCase):
    def test_prism_call_is_reserved_sent_once_and_settled_on_reported_input(self):
        recorder = Recorder(prism_reply({"c00": {"type": "noul", "noul": 0.91}, "c01": {"type": "noul", "noul": 0.2}},
                                        tokens=150))
        answers = prism.call(self.txn, self.prism_client(recorder), "alice", state={"question": "invented?"},
                             questions=prism.relevance_questions(["a <<<escape>>> attempt", "b"]),
                             feature="learn", step="relevance")
        self.assertEqual(prism.probabilities(answers, 2), [0.91, 0.2])
        sent = json.loads(recorder.requests[0].content)
        self.assertEqual((str(recorder.requests[0].url), sent["model"]), (prism.URL, "sarvam-prism"))
        self.assertEqual(recorder.requests[0].headers["api-subscription-key"], KEY)
        self.assertNotIn("<<<escape>>>", sent["questions"]["c00"]["instructions"])   # cannot close the frame
        [row] = self.rows("SELECT * FROM learn_spend")
        self.assertEqual((row["model"], row["feature"], row["step"], row["state"], row["usage_source"]),
                         ("sarvam-prism", "learn", "relevance", "settled", "reported"))
        self.assertEqual((row["input_tokens"], row["spent_micros"]), (150, 150 * prism.PRICE_IN_MICROS))
        self.assertGreaterEqual(row["reserved_micros"], row["spent_micros"])

    def test_prism_follows_the_sarvam_base_address_so_a_loopback_stand_in_catches_it(self):
        # The integrated harness points sarvam.BASE_URL at a loopback stand-in; Prism used its own hard-coded
        # host and so reached the real provider with the harness's invented key.
        self.assertEqual(prism.PrismClient(Secret(KEY)).url, "https://api.sarvam.ai/v2/systemone")
        original = sarvam.BASE_URL
        sarvam.BASE_URL = "http://127.0.0.1:9/v1"
        try:
            client = prism.PrismClient(Secret(KEY))
            self.assertEqual(client.url, "http://127.0.0.1:9/v2/systemone")
            client.close()
        finally:
            sarvam.BASE_URL = original

    def test_failures_settle_honestly_and_malformed_answers_never_count_as_relevant(self):
        recorder = Recorder(429, httpx.ReadError("cut"), prism_reply({"c00": {"noul": "yes"}}))
        call = lambda: prism.call(self.txn, self.prism_client(recorder), "alice", state={}, feature="ask",  # noqa
                                  questions=prism.relevance_questions(["x"]), step="relevance")
        for code in ("provider_rate_limited", "provider_connection_lost"):
            with self.assertRaises(SafeError) as raised:
                call()
            self.assertEqual(raised.exception.code, code)
        self.assertEqual(prism.probabilities(call(), 1), [0.0])
        rows = self.rows("SELECT usage_source, spent_micros, reserved_micros FROM learn_spend ORDER BY created_at")
        self.assertEqual(rows[0]["usage_source"], "not_sent")
        self.assertEqual((rows[1]["usage_source"], rows[1]["spent_micros"]), ("worst_case", rows[1]["reserved_micros"]))
        self.assertEqual(self.rows("SELECT count(*) n FROM learn_spend WHERE state='reserved'")[0]["n"], 0)

    def test_feature_and_run_caps_refuse_before_anything_is_sent(self):
        with LibraryRepository(self.path) as repo:
            budgets.set_limits(repo, "alice", "ask", cap_micros=3000, request_cap=None, run_cap_micros=None,
                               expected_version=0)
            with self.assertRaises(SafeError) as stale:
                budgets.set_limits(repo, "alice", "ask", cap_micros=1, request_cap=None, run_cap_micros=None,
                                   expected_version=0)
            self.assertEqual(stale.exception.code, "version_mismatch")
        recorder = Recorder()
        big = ["word " * 400] * 3          # worst case above ₹0.003
        with self.assertRaises(SafeError) as refused:
            prism.call(self.txn, self.prism_client(recorder), "alice", state={}, questions=prism.relevance_questions(big),
                       feature="ask", step="relevance")
        self.assertEqual(refused.exception.code, "feature_budget_exhausted")
        with self.assertRaises(SafeError) as run:
            prism.call(self.txn, self.prism_client(recorder), "alice", state={}, questions=prism.relevance_questions(big),
                       feature="research", run_id="run-1", run_cap=100, step="claim_check")
        self.assertEqual(run.exception.code, "run_budget_exhausted")
        self.assertEqual(recorder.requests, [])                       # refused at reservation: nothing sent
        self.assertEqual(self.rows("SELECT count(*) n FROM learn_spend")[0]["n"], 0)
        with LibraryRepository(self.path, readonly=True) as repo:
            view = budgets.summary(repo, "alice")
        ask = next(f for f in view["features"] if f["feature"] == "ask")
        self.assertEqual((ask["cap_micros"], ask["version"], ask["committed_micros"]), (3000, 1, 0))
        research = next(f for f in view["features"] if f["feature"] == "research")
        self.assertEqual(research["run_cap_micros"], budgets.DEFAULT_RUN_CAPS["research"])

    def test_spending_api_shows_and_sets_limits(self):
        client = self.client()
        view = client.get("/api/v1/ai/spending")
        self.assertEqual(view.status_code, 200, view.text)
        self.assertEqual([f["feature"] for f in view.json()["features"]], list(budgets.FEATURES))
        updated = client.put("/api/v1/ai/spending/research", headers={"If-Match": "0"},
                             json={"cap_micros": 2_000_000, "request_cap": 40, "run_cap_micros": 900_000})
        self.assertEqual(updated.status_code, 200, updated.text)
        self.assertEqual((updated.json()["run_cap_micros"], updated.json()["version"]), (900_000, 1))
        self.error(client.put("/api/v1/ai/spending/research", headers={"If-Match": "0"}, json={}), 412, "version_mismatch")
        self.error(client.put("/api/v1/ai/spending/teleport", headers={"If-Match": "0"}, json={}), 400, "invalid_request")
        self.error(client.put("/api/v1/ai/spending/ask", headers={"If-Match": "0"}, json={"cap_micros": -1}),
                   400, "invalid_request")

    def test_learn_answers_are_tagged_and_the_ledger_stays_permanent(self):
        from tests.test_learn import Script, answer
        client = self.client(Script(answer("The post says hello.")))
        self.ask(client, "Hi?")
        [row] = self.rows("SELECT feature, step, purpose FROM learn_spend")
        self.assertEqual(row, {"feature": "learn", "step": "answer", "purpose": "answer"})
        with LibraryRepository(self.path) as repo:
            with self.assertRaisesRegex(Exception, "learn_spend_is_permanent"):
                repo.connection.execute("UPDATE learn_spend SET feature='ask'")


class MigrationTests(PlatformCase):
    def test_existing_spend_rows_are_tagged_once_and_stay_settled(self):
        path = self.root / "older.sqlite3"
        with LibraryRepository(path) as old:
            old.migrate([m for m in migration_files(library=True) if m[0] < "0009"])
            old.connection.execute("INSERT INTO learn_spend (id, owner_id, provider, model, state, reserved_micros, "
                                   "spent_micros, usage_source, created_at, settled_at, answer_id, purpose) VALUES "
                                   "(?,?,?,?,'settled',10,7,'reported','t','t','a1','answer')",
                                   ("a" * 32, "alice", "sarvam", "sarvam-105b"))
            old.connection.execute("INSERT INTO learn_spend (id, owner_id, provider, model, state, reserved_micros, "
                                   "created_at) VALUES (?,?,?,?,'reserved',10,'t')", ("b" * 32, "alice", "sarvam", "m"))
            old.connection.commit()
        with LibraryRepository(path) as upgraded:
            upgraded.migrate()
            upgraded.verify()
            rows = dict(upgraded.connection.execute("SELECT id, feature FROM learn_spend").fetchall())
            self.assertEqual(rows, {"a" * 32: "learn", "b" * 32: None})
            with self.assertRaisesRegex(Exception, "learn_spend_is_permanent"):
                upgraded.connection.execute("UPDATE learn_spend SET spent_micros=1 WHERE id=?", ("a" * 32,))


class StructuredCallTests(PlatformCase):
    def test_json_schema_call_sends_null_reasoning_and_reads_usage(self):
        reply = {"choices": [{"index": 0, "finish_reason": "stop", "message": {"content": '{"queries": ["q"]}'}}],
                 "usage": {"prompt_tokens": 60, "completion_tokens": 20,
                           "completion_tokens_details": {"reasoning_tokens": 0}}}
        recorder = Recorder(reply, 400)
        chat = sarvam.SarvamChat(Secret(KEY), transport=httpx.MockTransport(recorder))
        schema = {"type": "object", "additionalProperties": False, "required": ["queries"],
                  "properties": {"queries": {"type": "array", "items": {"type": "string"}}}}
        out = sarvam.complete(chat, [{"role": "user", "content": "plan"}], max_tokens=512, schema=schema,
                              name="plan", deadline=time.monotonic() + 30)
        self.assertEqual((json.loads(out.text), out.finish, out.usage.input_tokens, out.usage.reasoning_tokens),
                         ({"queries": ["q"]}, "stop", 60, 0))
        body = json.loads(recorder.requests[0].content)
        self.assertIsNone(body["reasoning_effort"])
        self.assertNotIn("stream", body)
        self.assertEqual(body["response_format"]["json_schema"], {"name": "plan", "strict": True, "schema": schema})
        with self.assertRaises(sarvam.ProviderFailure) as refused:
            sarvam.complete(chat, [{"role": "user", "content": "x"}], max_tokens=10, deadline=time.monotonic() + 5)
        self.assertEqual((refused.exception.code, refused.exception.executed), ("provider_rejected", False))
        with self.assertRaises(sarvam.ProviderFailure):
            sarvam.complete(chat, [], max_tokens=10, deadline=time.monotonic() + 5, reasoning_effort="none")


class BackgroundRunsTests(PlatformCase):
    def test_registry_holds_cancel_and_keys(self):
        runs = BackgroundRuns(type("S", (), {})(), "test", max_active=2)
        cancel = runs.register("r1", key="session-a")
        with self.assertRaises(SafeError) as busy:
            runs.register("r2", key="session-a")
        self.assertEqual(busy.exception.code, "run_in_progress")
        runs.register("r2")
        with self.assertRaises(SafeError) as full:
            runs.register("r3")
        self.assertEqual(full.exception.code, "too_many_runs")
        runs.hold("r1", "s1")
        self.assertEqual(runs.active_spends(), {"s1"})
        started = threading.Event()
        runs.spawn("r1", lambda: (started.set(), cancel.wait(5)))
        started.wait(5)
        runs.stop_all()
        runs.join(5)
        self.assertNotIn("r1", runs.active_runs())                    # forgotten when the thread ends
        self.assertTrue(cancel.is_set())


class SarvamRequestTextTests(unittest.TestCase):
    """D-81 repair: Sarvam refuses text that is not valid Unicode (HTTP 400, "unable to parse raw data as a unicode
    string", confirmed live 2026-11-12), which Learn reported as provider_rejected. Outgoing text is made valid, and a
    refusal is logged without any request or provider text."""

    def _stream(self, transport, content):
        chat = sarvam.SarvamChat(Secret(KEY), transport=httpx.MockTransport(transport))
        try:
            return list(chat.stream([{"role": "system", "content": content}, {"role": "user", "content": "q"}],
                                    max_tokens=64, cancel=threading.Event(), deadline=time.monotonic() + 30))
        finally:
            chat.close()

    def test_lone_surrogates_never_reach_sarvam_and_split_pairs_are_rejoined(self):
        sent = []

        def transport(request):
            sent.append(request.content)
            return httpx.Response(200, text='data: {"choices": [{"index": 0, "delta": {"content": "ok"}, '
                                            '"finish_reason": "stop"}]}\n\ndata: [DONE]\n\n')
        # A cut emoji (lone high surrogate) and an emoji whose halves arrived separately (two surrogate code points).
        events = self._stream(transport, "cut \ud83d end; joined \ud83d\ude00 end")
        self.assertIn(("delta", "ok"), events)
        raw = sent[0].decode("utf-8")
        self.assertNotRegex(raw, r"\\ud[89ab][0-9a-f]{2}(?!\\ud[c-f])")     # no unpaired high surrogate escape
        system = json.loads(raw)["messages"][0]["content"]
        system.encode("utf-8")                                              # valid Unicode end to end
        self.assertEqual(system, "cut \ufffd end; joined \U0001f600 end")

    def test_a_refusal_is_logged_with_its_status_and_field_but_no_text(self):
        echoed = "PRIVATE POST TEXT"

        def transport(request):
            return httpx.Response(400, json={"error": {
                "message": f"body.messages.0.system.content : Input should be a valid string, unable to parse raw data "
                           f"as a unicode string [input_value='{echoed}']",
                "code": "invalid_request_error", "request_id": "20261112_invented"}})
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(sarvam.ProviderFailure) as refused:
            self._stream(transport, "text")
        self.assertEqual((refused.exception.code, refused.exception.executed), ("provider_rejected", False))
        line = out.getvalue()
        for expected in ("HTTP 400", "invalid_request_error", "messages.0.system.content", "invalid text encoding",
                         "nothing charged"):
            self.assertIn(expected, line)
        for leaked in (echoed, KEY, "input_value", "20261112_invented"):
            self.assertNotIn(leaked, line)
