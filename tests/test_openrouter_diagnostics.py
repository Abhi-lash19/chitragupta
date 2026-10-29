"""Opt-in OpenRouter diagnostics and the bounded 2026-10-30 probe runner (offline, in-memory transports only).

Invariants: logging is off unless opted into; nothing free-text (prompt, bookmark text, raw response,
provider message, key) can reach the log or ledger; error text becomes a fixed category; the probe runner
charges a durable ledger before every request, never exceeds 20, never retries, verifies zero price before
any chat, stops inference on uncertainty or a nonzero cost, and runs once per day.
"""
from datetime import datetime, timezone
import json
from pathlib import Path

import httpx

from chitragupta.contracts import SafeError
from chitragupta.learning import diagnostics, openrouter, openrouter_diagnose as diag, providers
from chitragupta.learning.canary import ROUTES
from chitragupta.learning.context import card_request
from tests.helpers import OfflineCase
from tests.phase3_cases import SOURCE

KEY = "sk-or-v1-synthetic-never-real-0123456789abcdef"
PROMPT_MARK = "idempotent retry reuses one request key"
SECRET_ECHO = f"echo of the prompt: {PROMPT_MARK} and {KEY}"
NOW = datetime(2026, 10, 30, 9, 0, tzinfo=timezone.utc)


def endpoint_catalog(route):
    return {"data": {"id": route.model, "endpoints": [{
        "name": "synthetic", "tag": route.upstream_slug, "provider_name": route.upstream_name, "status": 0,
        "context_length": 262144, "max_completion_tokens": 4096,
        "pricing": {"prompt": "0", "completion": "0", "request": "0", "image": "0"},
        "supported_parameters": ["max_tokens", "temperature", "response_format", "reasoning"]}]}}


def success(route, cost=0):
    card = providers.fake_card({"source": {"body_state": "text_present", "text": "Invented note. More."}})
    return 200, {"id": "gen-1", "model": route.model,
                 "choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": json.dumps(card)}}],
                 "usage": {"prompt_tokens": 300, "completion_tokens": 120, "cost": cost},
                 "openrouter_metadata": {"endpoints": {"total": 1, "available": [
                     {"provider": route.upstream_name, "model": route.model, "selected": True}]}}}


def error(status, message, *, headers=None, provider="Phala"):
    return status, {"error": {"code": status, "message": message,
                              "metadata": {"provider_name": provider, "raw": SECRET_ECHO}}}, headers or {}


class Net:
    """Routes by URL; ``chat(model, body)`` scripts each chat answer. Records every request."""

    def __init__(self, chat, account_usage=(0, 0)):
        self.calls, self.chat, self.usage = [], chat, list(account_usage)

    def __call__(self, request):
        self.calls.append(request)
        path = request.url.path
        if path.endswith("/key"):
            usage = self.usage.pop(0) if self.usage else 0
            return httpx.Response(200, json={"data": {"label": KEY[:12] + "...", "usage": usage, "limit": None,
                                                      "is_free_tier": True, "limit_remaining": None,
                                                      "usage_daily": usage}},
                                  headers={"x-ratelimit-limit": "50", "x-ratelimit-remaining": "49"})
        if path.endswith("/endpoints"):
            model = next(r for r in (*ROUTES.values(), diag.CONTROL) if r.model.split("/", 1)[1] in
                         path.replace("%3A", ":"))
            return httpx.Response(200, json=endpoint_catalog(model))
        body = json.loads(request.content)
        answer = self.chat(body["model"], body)
        status, payload = answer[0], answer[1]
        headers = answer[2] if len(answer) > 2 else {}
        return httpx.Response(status, json=payload, headers=headers)

    def transport(self):
        return httpx.MockTransport(self)


class DiagnosticLogTests(OfflineCase):
    def test_only_allowlisted_tokens_reach_the_log_and_errors_never_raise(self):
        log = diagnostics.DiagnosticLog(self.root / "d.jsonl")
        log.emit("request.end", seq=1, outcome="rejected", latency_ms=12.5, status=404, cost_zero=True,
                 reason="a sentence with spaces", category=KEY, model="nvidia/nemotron-3.5-super-vl:free",
                 prompt=PROMPT_MARK, content="raw", authorization="Bearer x", code=float("nan"))
        [line] = [json.loads(x) for x in (self.root / "d.jsonl").read_text().splitlines()]
        self.assertEqual({k: line[k] for k in ("event", "seq", "outcome", "latency_ms", "status", "cost_zero", "model",
                                               "dropped")},
                         {"event": "request.end", "seq": 1, "outcome": "rejected", "latency_ms": 12.5, "status": 404,
                          "cost_zero": True, "model": "nvidia/nemotron-3.5-super-vl:free", "dropped": 6})
        self.assertNotIn("reason", line)
        text = (self.root / "d.jsonl").read_text()
        for secret in (KEY, PROMPT_MARK, "Bearer", "raw"):
            self.assertNotIn(secret, text)
        broken = diagnostics.DiagnosticLog(self.root / "missing-dir" / "d.jsonl")
        broken.emit("request.end", seq=1)                             # unwritable: silently skipped
        diagnostics.emit(None, "request.end", seq=1)                   # not opted in: nothing at all

    def test_error_text_becomes_a_fixed_category(self):
        cases = {
            "Rate limit exceeded: free-models-per-day. Add 10 credits to unlock 1000": "free_models_per_day",
            "Rate limit exceeded: free-models-per-min.": "free_models_per_min",
            "xing is temporarily rate-limited upstream. Please retry shortly": "upstream_rate_limited",
            "No endpoints found matching your data policy (Free model training). Configure: settings/privacy":
                "data_policy_training",
            "No endpoints found matching your data policy (Zero data retention)": "data_policy_zdr",
            "No endpoints found that can handle the requested parameters.": "no_endpoints_parameters",
            "No endpoints found for nvidia/x.": "no_endpoints",
            "nvidia/x is not a valid model ID": "model_not_found",
            "something new": "unknown"}
        for text, category in cases.items():
            with self.subTest(text=text):
                self.assertEqual(diagnostics.error_category(text), category)
        self.assertEqual(diagnostics.error_category(None), "none")
        self.assertEqual(diagnostics.ratelimit_fields({"x-ratelimit-limit": "50", "x-ratelimit-remaining": "0",
                                                       "x-ratelimit-reset": "1793318400000", "retry-after": "soon"}),
                         {"ratelimit_limit": 50, "ratelimit_remaining": 0, "ratelimit_reset_ms": 1793318400000})

    def test_log_must_live_in_ignored_tmp(self):
        tmp = self.root / "tmp"
        tmp.mkdir()
        self.assertIsInstance(diagnostics.log_under_tmp(tmp / "a.jsonl", root=tmp), diagnostics.DiagnosticLog)
        for bad in (self.root / "a.jsonl", tmp / "a.txt", tmp / "sub" / "a.jsonl"):
            with self.subTest(path=bad), self.assertRaisesRegex(SafeError, "diagnostic_log_outside_tmp"):
                diagnostics.log_under_tmp(bad, root=tmp)


class AdapterLoggingTests(OfflineCase):
    def adapter(self, answer, route=ROUTES["nemotron"]):
        log = diagnostics.DiagnosticLog(self.root / "a.jsonl")
        net = Net(lambda model, body: answer)
        return openrouter.OpenAICompatibleAdapter(route.profile(), providers.Secret(KEY), transport=net.transport(),
                                                  log=log), net

    def events(self):
        return [json.loads(x) for x in (self.root / "a.jsonl").read_text().splitlines()]

    def test_failures_log_status_category_and_limits_but_never_text(self):
        adapter, _ = self.adapter(error(429, "Rate limit exceeded: free-models-per-day", provider=SECRET_ECHO,
                                        headers={"x-ratelimit-limit": "50", "x-ratelimit-remaining": "0",
                                                 "x-ratelimit-reset": "1793318400000"}))
        result = adapter.dispatch(card_request(diag.SYNTHETIC))
        self.assertEqual((result.outcome, result.diagnostic["category"]), ("rate_limited", "free_models_per_day"))
        start, failure, end = self.events()
        self.assertEqual((start["event"], start["operation"], start["model"]),
                         ("request.start", "card", "nvidia/nemotron-3.5-super-vl:free"))
        self.assertEqual({k: failure[k] for k in ("status", "code", "category", "upstream", "ratelimit_limit",
                                                  "ratelimit_remaining", "ratelimit_reset_ms")},
                         {"status": 429, "code": 429, "category": "free_models_per_day", "upstream": "other",
                          "ratelimit_limit": 50, "ratelimit_remaining": 0, "ratelimit_reset_ms": 1793318400000})
        self.assertEqual((end["outcome"], end["reason"], end["status"]), ("rate_limited", "rate_limited", 429))
        self.assertGreaterEqual(end["latency_ms"], 0)
        text = (self.root / "a.jsonl").read_text()
        for secret in (KEY, PROMPT_MARK, "Invented note", "free-models-per-day", "echo"):
            self.assertNotIn(secret, text)

    def test_success_logs_route_and_cost_checks_and_off_means_silent(self):
        route = ROUTES["nemotron"]
        adapter, _ = self.adapter(success(route))
        self.assertEqual(adapter.dispatch(card_request(diag.SYNTHETIC)).outcome, "completed")
        end = self.events()[-1]
        self.assertEqual({k: end[k] for k in ("outcome", "status", "served_model_match", "upstream_match", "cost_zero",
                                              "input_tokens", "output_tokens")},
                         {"outcome": "completed", "status": 200, "served_model_match": True, "upstream_match": True,
                          "cost_zero": True, "input_tokens": 300, "output_tokens": 120})
        quiet = openrouter.OpenAICompatibleAdapter(route.profile(), providers.Secret(KEY),
                                                   transport=Net(lambda m, b: success(route)).transport())
        self.assertEqual(quiet.dispatch(card_request(diag.SYNTHETIC)).outcome, "completed")
        self.assertEqual(len(self.events()), 2)                        # the unlogged adapter wrote nothing

    def test_activation_and_worker_validation_events(self):
        from chitragupta.learning import worker
        route = ROUTES["xing"]
        log = diagnostics.DiagnosticLog(self.root / "a.jsonl")
        net = Net(lambda m, b: success(route))
        adapter, _ = openrouter.activate(route, at=NOW, secret=providers.Secret(KEY), transport=net.transport(),
                                         isolation_check=lambda: None, log=log)
        adapter.close()
        names = [e["event"] for e in self.events()]
        self.assertEqual(names, ["route.selected", "catalog.response", "catalog.end", "route.verified"])
        selected = self.events()[0]
        self.assertEqual({k: selected[k] for k in ("zdr", "data_collection", "fallbacks", "max_price_zero")},
                         {"zdr": True, "data_collection": "deny", "fallbacks": False, "max_price_zero": True})
        worker._validated(adapter, "card", "completed")
        self.assertEqual(self.events()[-1]["event"], "validation")
        self.assertNotIn(KEY, (self.root / "a.jsonl").read_text())


class ProbeRunnerTests(OfflineCase):
    def run_probes(self, chat, **kw):
        net = Net(chat, **{k: kw.pop(k) for k in list(kw) if k == "account_usage"})
        result = diag.run(now=NOW, secret=providers.Secret(KEY), transport=net.transport(),
                          isolation_check=lambda: None, ledger=self.root / "ledger.json",
                          log_path=self.root / "diag.jsonl", **kw)
        return result, net

    def ledger(self):
        return json.loads((self.root / "ledger.json").read_text())

    def test_d69_like_failures_are_classified_and_the_data_policy_variant_runs_once(self):
        def chat(model, body):
            if model.startswith("xingchen"):
                return error(429, "xing is temporarily rate-limited upstream. Please retry shortly")
            if body["provider"]["data_collection"] == "deny":
                return error(404, "No endpoints found matching your data policy (Free model training).",
                             provider="Nvidia")
            return success(ROUTES["nemotron"])
        result, net = self.run_probes(chat)
        self.assertEqual(result["routes"]["xing"]["baseline"]["category"], "upstream_rate_limited")
        self.assertEqual(result["routes"]["nemotron"]["baseline"]["category"], "data_policy_training")
        allow = result["routes"]["nemotron"]["data_collection_allow"]
        self.assertEqual((allow["outcome"], allow["contract"]), ("completed", "valid"))
        self.assertNotIn("control", result["routes"])                 # one route answered: no control needed
        chats = [json.loads(c.content) for c in net.calls if c.method == "POST"]
        self.assertTrue(all(c["provider"]["allow_fallbacks"] is False and c["provider"]["only"] == c["provider"]["order"]
                            and set(c["provider"]["max_price"].values()) == {0} for c in chats))
        self.assertEqual(result["requests"], len(net.calls))
        self.assertEqual(self.ledger()["requests"], len(net.calls))
        self.assertLessEqual(len(net.calls), diag.MAX_REQUESTS)
        self.assertEqual(self.ledger()["stopped"], "completed")
        everything = (self.root / "diag.jsonl").read_text() + json.dumps(self.ledger()) + json.dumps(result)
        for secret in (KEY, PROMPT_MARK, "Invented note", "rate-limited upstream", "data policy", "echo"):
            self.assertNotIn(secret, everything)
        with self.assertRaisesRegex(SafeError, "diagnostic_already_run"):
            self.run_probes(chat)
        self.assertEqual(self.ledger()["requests"], result["requests"])

    def test_both_failing_adds_one_verified_control_and_parameter_variant(self):
        def chat(model, body):
            if model.startswith("google"):
                return success(diag.CONTROL)
            return error(404, "No endpoints found that can handle the requested parameters.")
        result, net = self.run_probes(chat)
        self.assertIn("reasoning_param_removed", result["routes"]["xing"])
        self.assertNotIn("reasoning", json.loads([c for c in net.calls if c.method == "POST"][1].content))
        self.assertEqual(result["routes"]["control"]["baseline"]["outcome"], "completed")
        self.assertEqual(result["requests"], 10)

    def test_nonzero_cost_or_usage_change_stops_inference(self):
        result, net = self.run_probes(lambda model, body: success(ROUTES["xing"], cost=0.0001))
        self.assertEqual(result["stopped"], "uncertain:nonzero_cost")
        self.assertEqual(len([c for c in net.calls if c.method == "POST"]), 1)       # nothing after the charge
        self.assertTrue(net.calls[-1].url.path.endswith("/key"))                     # final read-only check only
        self.root.joinpath("ledger.json").unlink()
        result, _ = self.run_probes(lambda model, body: success(ROUTES[
            "xing" if model.startswith("xing") else "nemotron"]), account_usage=(0, 0.5))
        self.assertEqual(result["stopped"], "account_usage_changed")

    def test_wrong_day_budget_and_unverified_route_send_nothing_extra(self):
        with self.assertRaisesRegex(SafeError, "diagnostic_not_today"):
            diag.run(now=datetime(2026, 10, 31, tzinfo=timezone.utc), secret=providers.Secret(KEY),
                     transport=Net(None).transport(), isolation_check=lambda: None, ledger=self.root / "l.json",
                     log_path=self.root / "d.jsonl")
        budget = diag.Budget(self.root / "b.json", limit=2)
        budget.charge("a")
        budget.charge("b")
        with self.assertRaisesRegex(SafeError, "diagnostic_budget_exhausted"):
            budget.charge("c")
        self.assertEqual(diag.Budget(self.root / "b.json", limit=2).value["requests"], 2)   # durable

    def test_cli_rejects_other_arguments(self):
        self.assertEqual(diag.main(["now"]), 2)
