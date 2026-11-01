"""Post-3A OpenRouter setup (plan 10.4–10.5): key file, exact zero-price route, activation gates.

Synthetic only: an invented route, invented key and in-memory HTTPX transports. Sockets are
patched to fail (OfflineCase); no request leaves the process and no real key file is read.
"""
from datetime import timedelta
import json
import os
from pathlib import Path
from unittest.mock import patch

import httpx

from chitragupta.contracts import SafeError
from chitragupta.learning import jobs, openrouter, providers
from chitragupta.learning.isolation import IsolationUnavailable
from tests.helpers import OfflineCase, envelope, record
from tests.phase3_cases import SOURCE, completion
from tests.test_learning_jobs import LearningCase, T0, policy

KEY = "sk-or-synthetic-never-real-0123456789"
ROUTE = openrouter.Route(model="synthvendor/synth-model:free", upstream_slug="synth-upstream",
                         upstream_name="SynthUpstream")


def endpoint(**changes):
    value = {"name": "SynthUpstream | synth-model", "model_id": "synthvendor/synth-model", "context_length": 32768,
             "pricing": {"prompt": "0", "completion": "0", "request": "0", "image": "0"},
             "provider_name": "SynthUpstream", "tag": "synth-upstream", "status": 0, "max_completion_tokens": 4096,
             "supported_parameters": ["max_tokens", "temperature", "response_format", "seed"],
             "uptime_last_30m": 99.5, "latency_last_30m": {"p50": 1, "p75": 2, "p90": 3, "p99": 4}}
    value.update(changes)
    return value


def catalog(*endpoints, model=ROUTE.model):
    return {"data": {"id": model, "name": "Synth", "created": 0, "description": "", "architecture": {},
                     "endpoints": list(endpoints) if endpoints else [endpoint()]}}


def metadata(*available, attempts=None):
    value = {"endpoints": {"total": len(available), "available": list(available)}}
    if attempts is not None:
        value["attempts"] = attempts
    return value


SELECTED = {"provider": "SynthUpstream", "model": ROUTE.model, "selected": True}


class Network:
    """One in-memory transport for catalog and chat; records every request it sees."""

    def __init__(self, catalog_body=None, chat=None, catalog_status=200):
        self.calls, self.catalog_body, self.chat, self.catalog_status = [], catalog_body, chat, catalog_status

    def __call__(self, request):
        self.calls.append(request)
        if request.method == "GET":
            return httpx.Response(self.catalog_status, json=self.catalog_body or catalog())
        payload = json.loads(json.loads(request.content)["messages"][1]["content"].split("\n", 1)[1])
        return self.chat(payload)

    def transport(self):
        return httpx.MockTransport(self)


def chat_reply(extra=None, model=ROUTE.model, status=200):
    def reply(payload):
        body = {**completion(json.dumps(providers.fake_output(payload)), model=model),
                "openrouter_metadata": metadata(SELECTED)}
        body.update(extra or {})
        return httpx.Response(status, json=body)
    return reply


class KeyFileTests(OfflineCase):
    def write(self, text):
        path = self.root / ".env.chitragupta-ai-local"
        path.write_text(text, encoding="utf-8")
        return path

    def test_only_the_openrouter_key_is_read_and_it_never_renders(self):
        path = self.write(f"# local only\nGROQ_API_KEY=gsk-other-synthetic-0123\nOPENROUTER_API_KEY=\"{KEY}\"\n"
                          "SARVAM_API_KEY=\nSARVAM_DATA_RETENTION=none\n")   # Learn's lines share the file
        secret = openrouter.load_secret(path)
        self.assertEqual(secret.reveal(), KEY)
        self.assertNotIn(KEY, repr(secret) + str(secret))

    def test_unsafe_or_unexpected_files_fail_closed_without_echoing_values(self):
        cases = {"provider_credentials_unavailable": ["GROQ_API_KEY=gsk-synthetic-0123\n", "OPENROUTER_API_KEY=\n"],
                 "invalid_provider_credentials": [f"OPENROUTER_API_KEY={KEY}\nCHITRAGUPTA_TURSO_AUTH_TOKEN=t0ken\n",
                                                  f"OPENROUTER_API_KEY={KEY}\nOPENROUTER_API_KEY={KEY}\n",
                                                  f"export OPENROUTER_API_KEY {KEY}\n",
                                                  f"OPENROUTER_API_KEY={KEY}\n#" + "x" * 5000],
                 "invalid_credential": ["OPENROUTER_API_KEY=has space inside\n"]}
        for code, texts in cases.items():
            for text in texts:
                with self.subTest(code=code, text=text[:40]), self.assertRaises(SafeError) as raised:
                    openrouter.load_secret(self.write(text))
                self.assertEqual(raised.exception.code, code)
                self.assertNotIn(KEY, str(raised.exception))
        with self.assertRaisesRegex(SafeError, "provider_credentials_unavailable"):
            openrouter.load_secret(self.root / "missing")
        with patch.dict(os.environ, {"OPENROUTER_API_KEY": KEY}), \
                self.assertRaisesRegex(SafeError, "provider_credentials_unavailable"):
            openrouter.load_secret(self.root / "missing")      # the shell environment is never consulted
        from chitragupta.dev_database import DEV_ENV
        self.assertEqual(openrouter.AI_ENV, Path(__file__).resolve().parents[1] / ".env.chitragupta-ai-local")
        self.assertEqual(openrouter.AI_ENV.parent, DEV_ENV.parent)
        self.assertNotEqual(openrouter.AI_ENV, DEV_ENV)       # never the Dev database credential file


class RoutePinTests(OfflineCase):
    def test_route_pins_one_upstream_with_no_fallback_zero_price_and_privacy_flags(self):
        profile = ROUTE.profile()
        self.assertEqual(dict(profile.extra_body)["provider"], {
            "order": ["synth-upstream"], "only": ["synth-upstream"], "allow_fallbacks": False,
            "require_parameters": True, "data_collection": "deny", "zdr": True,
            "max_price": {"prompt": 0, "completion": 0, "request": 0, "image": 0}})
        self.assertEqual((profile.provider, profile.base_url, profile.expected_upstream),
                         ("openrouter", "https://openrouter.ai/api/v1", "SynthUpstream"))
        self.assertNotEqual(profile.identity, openrouter.Route(**{**ROUTE.__dict__, "zdr": False}).profile().identity)
        for model in ("openrouter/auto", "openrouter/free", "OpenRouter/auto", "no-slash", "a/b c"):
            with self.subTest(model=model), self.assertRaisesRegex(SafeError, "invalid_configuration"):
                openrouter.Route(model=model, upstream_slug="u", upstream_name="U")
        for key in ("models", "route", "plugins"):           # fallback model lists and routers are refused
            with self.subTest(key=key), self.assertRaisesRegex(SafeError, "invalid_configuration"):
                providers.ProviderProfile(provider="openrouter", base_url=openrouter.BASE_URL, model="a/b",
                                          served_model="a/b", extra_body={key: ["x/y"]})
        self.assertIsNone(openrouter.PINNED_ROUTE)            # nothing is pinned before consent/verification

    def test_endpoint_evidence_requires_exact_zero_price_route_and_capabilities(self):
        evidence = openrouter.verify_endpoints(ROUTE, catalog(), at=T0)
        self.assertEqual((evidence.upstream, evidence.valid_until), ("SynthUpstream", T0 + timedelta(hours=24)))
        same = openrouter.verify_endpoints(ROUTE, catalog(endpoint(uptime_last_30m=12.0)), at=T0)
        self.assertEqual(evidence.digest, same.digest)        # live measurements are not the price snapshot
        refused = {
            "route_not_zero_price": [catalog(endpoint(pricing={"prompt": "0.0000001", "completion": "0"})),
                                     catalog(endpoint(pricing={"prompt": "0", "completion": "0", "request": "0.01"})),
                                     catalog(endpoint(pricing={"prompt": "0", "completion": "0",
                                                               "overrides": [{"prompt": "1"}]})),
                                     catalog(endpoint(pricing={"prompt": "0"})),
                                     catalog(endpoint(pricing={"prompt": "free", "completion": "0"}))],
            "route_upstream_unavailable": [catalog(endpoint(tag="other", provider_name="Other")),
                                           catalog(endpoint(), endpoint()), {"data": {**catalog()["data"],
                                                                                      "endpoints": []}}],
            "route_model_mismatch": [catalog(model="synthvendor/synth-model")],
            "route_capability_mismatch": [catalog(endpoint(supported_parameters=["max_tokens", "temperature"])),
                                          catalog(endpoint(context_length=1024)), catalog(endpoint(status=-1)),
                                          catalog(endpoint(max_completion_tokens=100))],
            "route_evidence_invalid": [[], {"data": None}, {"data": {"id": ROUTE.model}}],
        }
        for code, payloads in refused.items():
            for payload in payloads:
                with self.subTest(code=code), self.assertRaisesRegex(SafeError, code):
                    openrouter.verify_endpoints(ROUTE, payload, at=T0)
        mixed = catalog(endpoint(), endpoint(tag="paid", provider_name="Paid",
                                             pricing={"prompt": "0.000001", "completion": "0"}),
                        endpoint(tag="weak", provider_name="Weak", supported_parameters=["max_tokens"]))
        self.assertEqual(openrouter.zero_price_upstreams(mixed), [("synth-upstream", "SynthUpstream")])

    def test_catalog_lookup_is_one_unredirected_bounded_request(self):
        net = Network()
        body = openrouter.fetch_endpoints(ROUTE, providers.Secret(KEY), transport=net.transport())
        self.assertEqual(body["data"]["id"], ROUTE.model)
        (sent,) = net.calls
        self.assertEqual(str(sent.url), "https://openrouter.ai/api/v1/models/synthvendor/synth-model:free/endpoints")
        self.assertEqual(sent.headers["accept-encoding"], "identity")
        failing = [lambda r: httpx.Response(500, json={}), lambda r: httpx.Response(302, headers={"location": "/x"}),
                   lambda r: httpx.Response(200, content=b"\x1f\x8b", headers={"content-encoding": "gzip"}),
                   lambda r: httpx.Response(200, content=b"[" * (openrouter.MAX_CATALOG_BYTES + 1)),
                   lambda r: httpx.Response(200, content=b"{not json")]
        for handler in failing:
            calls = []
            transport = httpx.MockTransport(lambda r, h=handler: calls.append(r) or h(r))
            with self.subTest(), self.assertRaisesRegex(SafeError, "route_lookup_failed"):
                openrouter.fetch_endpoints(ROUTE, providers.Secret(KEY), transport=transport)
            self.assertEqual(len(calls), 1)                      # no retry, redirect or second host


class ActivationTests(OfflineCase):
    def activate(self, net, **kw):
        kw.setdefault("isolation_check", lambda: None)
        return openrouter.activate(ROUTE, at=T0, secret=providers.Secret(KEY), transport=net.transport(), **kw)

    def test_unpinned_or_unisolated_activation_reads_no_key_and_sends_nothing(self):
        net = Network()
        with patch.object(openrouter, "load_secret", side_effect=AssertionError("key read")), \
                self.assertRaisesRegex(SafeError, "provider_not_verified"):
            openrouter.activate(at=T0, transport=net.transport(), isolation_check=lambda: None)

        def unavailable():
            raise IsolationUnavailable("preflight")
        with patch.object(openrouter, "load_secret", side_effect=AssertionError("key read")), \
                self.assertRaisesRegex(SafeError, "isolation_unavailable"):
            openrouter.activate(ROUTE, at=T0, transport=net.transport(), isolation_check=unavailable)
        self.assertEqual(net.calls, [])

    def test_policy_failures_at_activation_dispatch_nothing(self):
        cases = {"route_not_zero_price": catalog(endpoint(pricing={"prompt": "0.000001", "completion": "0"})),
                 "route_upstream_unavailable": catalog(endpoint(tag="removed", provider_name="Removed"))}
        for code, body in cases.items():
            net = Network(catalog_body=body, chat=chat_reply())
            with self.subTest(code=code), self.assertRaisesRegex(SafeError, code):
                self.activate(net)
            self.assertEqual([c.method for c in net.calls], ["GET"])     # zero chat dispatches
        net = Network(catalog_status=429)
        with self.assertRaisesRegex(SafeError, "route_lookup_failed"):
            self.activate(net)

    def test_dispatch_pins_route_and_verifies_the_served_upstream(self):
        cases = [({}, "completed", "ok"),
                 ({"openrouter_metadata": metadata({**SELECTED, "provider": "OtherUpstream"})}, "uncertain",
                  "route_mismatch"),
                 ({"openrouter_metadata": metadata(SELECTED, attempts=[{}, {}])}, "uncertain", "route_mismatch"),
                 ({"openrouter_metadata": metadata(SELECTED, {**SELECTED, "provider": "Other"})}, "uncertain",
                  "route_mismatch"),
                 ({"openrouter_metadata": None}, "uncertain", "route_mismatch"),
                 ({"model": "synthvendor/other-model"}, "uncertain", "route_mismatch")]
        for extra, outcome, reason in cases:
            net = Network(chat=chat_reply(extra))
            adapter, evidence = self.activate(net)
            self.addCleanup(adapter.close)
            result = adapter.dispatch(providers.ProviderRequest("card", "INSTRUCTIONS", SOURCE))
            with self.subTest(reason=reason, extra=list(extra)):
                self.assertEqual((result.outcome, result.reason), (outcome, reason))
                get, post = net.calls
                body = json.loads(post.content)
                self.assertEqual((get.method, post.method, body["model"]), ("GET", "POST", ROUTE.model))
                self.assertEqual(body["provider"], ROUTE.preferences())
                self.assertEqual(post.headers["x-openrouter-metadata"], "enabled")
                self.assertEqual(post.headers["authorization"], "Bearer " + KEY)
                self.assertFalse({"models", "route", "plugins", "tools"} & set(body))
                self.assertNotIn(KEY, repr(result) + repr(evidence))
        net = Network(chat=lambda _p: httpx.Response(429, json={"error": "rate"}))
        adapter, _ = self.activate(net)
        self.addCleanup(adapter.close)
        result = adapter.dispatch(providers.ProviderRequest("card", "I", SOURCE))
        self.assertEqual((result.outcome, len(net.calls)), ("rate_limited", 2))   # held; no retry or other provider

    def test_failure_diagnostics_keep_only_status_numeric_code_and_upstream_slug(self):
        secretish = "SECRET-PROMPT-ECHO " + KEY
        cases = [
            (502, {"error": {"code": 502, "message": secretish, "metadata": {"provider_name": "SynthUpstream",
                                                                          "raw": secretish}}},
             {"status": 502, "code": 502, "upstream": "SynthUpstream"}),
            (429, {"error": {"code": "rate " + secretish, "metadata": {"provider_name": secretish}}},
             {"status": 429, "code": None, "upstream": "other"}),                    # free text never kept
            (400, b"not json " + secretish.encode(), {"status": 400, "code": None, "upstream": None}),
            (503, b"x" * 9000, {"status": 503, "code": None, "upstream": None}),          # oversized body: unread
        ]
        for status, body, expected in cases:
            content = body if isinstance(body, bytes) else json.dumps(body).encode()
            net = Network(chat=lambda _p, s=status, c=content: httpx.Response(s, content=c))
            adapter, _ = self.activate(net)
            self.addCleanup(adapter.close)
            result = adapter.dispatch(providers.ProviderRequest("card", "I", SOURCE))
            with self.subTest(status=status):
                self.assertEqual(result.diagnostic, expected)
                self.assertNotIn("SECRET", repr(result))
                self.assertNotIn(KEY, repr(result))
        ok = Network(chat=chat_reply())
        adapter, _ = self.activate(ok)
        self.addCleanup(adapter.close)
        self.assertIsNone(adapter.dispatch(providers.ProviderRequest("card", "I", SOURCE)).diagnostic)


class PolicyAndBudgetTests(LearningCase):
    def zero(self, **changes):
        return policy(**{"provider": "openrouter", "price_in_mtok_micros": 0, "price_out_mtok_micros": 0,
                         "margin_percent": 0, "day_cap_micros": 0, "batch_cap_micros": 0, "session_cap_micros": 0,
                         **changes})

    def test_groq_sarvam_and_unpinned_openrouter_cannot_hold_a_policy(self):
        from chitragupta.api.service import allowed_providers
        from chitragupta.api.settings import Settings
        db = self.root / "db.sqlite3"
        self.assertEqual(allowed_providers(Settings(database=db, learning_provider="openrouter")), set())
        with patch.object(openrouter, "PINNED_ROUTE", ROUTE):
            self.assertEqual(allowed_providers(Settings(database=db, learning_provider="openrouter")), {"openrouter"})
        for value in ("groq", "sarvam"):
            with self.subTest(value=value), self.assertRaisesRegex(SafeError, "invalid_configuration"):
                Settings(database=db, learning_provider=value)
        for name in ("openrouter", "groq", "sarvam"):
            with self.subTest(name=name), self.assertRaisesRegex(SafeError, "provider_not_verified"):
                jobs.set_policy(self.repo, "alice", self.zero(provider=name), 0, allowed_providers={name},
                                at=self.clock())

    def test_openrouter_policy_must_be_zero_money_and_its_route_is_the_work_identity(self):
        with patch.object(openrouter, "PINNED_ROUTE", ROUTE):
            for change in ({"price_in_mtok_micros": 1}, {"price_out_mtok_micros": 1}, {"day_cap_micros": 1},
                           {"batch_cap_micros": 1}, {"session_cap_micros": 1}, {"currency": "INR"}):
                with self.subTest(change=change), self.assertRaisesRegex(SafeError, "invalid_request"):
                    jobs.set_policy(self.repo, "alice", self.zero(**change), 0, allowed_providers={"openrouter"},
                                    at=self.clock())
            saved = jobs.set_policy(self.repo, "alice", self.zero(), 0, allowed_providers={"openrouter"},
                                    at=self.clock())
            self.assertFalse(saved["fake"])
            self.assertNotEqual(saved["config_hash"], jobs.config_hash("fake", 8000, 1500))
            other = openrouter.Route(**{**ROUTE.__dict__, "upstream_slug": "other", "upstream_name": "Other"})
            with patch.object(openrouter, "PINNED_ROUTE", other):
                self.assertNotEqual(saved["config_hash"], jobs.config_hash("openrouter", 8000, 1500))

    def test_zero_price_worker_run_spends_nothing_and_stops_at_the_request_cap(self):
        from chitragupta.learning import worker
        self.load(envelope(record(1), record(2), record(3)))
        with patch.object(openrouter, "PINNED_ROUTE", ROUTE):
            jobs.set_policy(self.repo, "alice", self.zero(day_request_cap=2), 0, allowed_providers={"openrouter"},
                            at=self.clock())
            jobs.reconcile(self.repo, "alice", at=self.clock())
            net = Network(chat=chat_reply())
            adapter, _ = openrouter.activate(ROUTE, at=T0, secret=providers.Secret(KEY), transport=net.transport(),
                                             isolation_check=lambda: None)
            self.addCleanup(adapter.close)
            summary = worker.run(self.repo, "alice", adapter, max_jobs=10, max_seconds=60, clock=self.clock)
        self.assertEqual((summary["dispatched"], summary["stopped"]), (2, "budget_exhausted"), summary)
        self.assertEqual([c.method for c in net.calls], ["GET", "POST", "POST"])
        day = self.rows("SELECT reserved_micros, spent_micros, used_requests FROM learning_budgets WHERE kind='day'")
        self.assertEqual(tuple(day[0]), (0, 0, 2))
        self.assertEqual(self.rows("SELECT count(*) FROM knowledge_cards WHERE state='current' AND fake=0")[0][0], 2)


class CliTests(OfflineCase):
    def test_learning_run_refuses_openrouter_before_any_key_or_network_while_unpinned(self):
        from chitragupta import cli
        from chitragupta.library import LibraryRepository
        db = self.root / "db.sqlite3"
        with LibraryRepository(db) as repo:
            repo.migrate()
        with patch.object(openrouter, "load_secret", side_effect=AssertionError("key read")), \
                patch.object(openrouter, "activate", side_effect=AssertionError("activated")), \
                patch("sys.stderr") as stderr:
            code = cli.main(["learning-run", "--database", str(db), "--provider", "openrouter", "--max-jobs", "1",
                             "--max-seconds", "5"])
        self.assertEqual(code, 2)
        self.assertIn("provider_not_verified", "".join(c.args[0] for c in stderr.write.call_args_list))
        for name in ("groq", "sarvam"):
            with patch("sys.stderr"):
                self.assertEqual(cli.main(["learning-run", "--database", str(db), "--provider", name,
                                           "--max-jobs", "1", "--max-seconds", "5"]), 2)
