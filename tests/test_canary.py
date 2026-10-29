"""D-69 real-bookmark canary runner: caps, day gate, minimised fields, halts (synthetic only).

Invented posts, an invented key and in-memory HTTPX transports; sockets are patched to fail and
no real export, selection file, key file or ledger in the repository is touched.
"""
from datetime import datetime, timedelta, timezone
import json

import httpx

from chitragupta.contracts import SafeError
from chitragupta.learning import canary, providers
from tests.helpers import OfflineCase, envelope, record
from tests.phase3_cases import completion

DAY = datetime(2026, 10, 29, 9, 0, tzinfo=timezone.utc)
SECRET = providers.Secret("sk-or-synthetic-never-real-0123456789")


def endpoint(route):
    return {"name": f"{route.upstream_name} | synthetic", "model_id": route.model, "context_length": 262144,
            "pricing": {"prompt": "0", "completion": "0", "discount": 0}, "provider_name": route.upstream_name,
            "tag": route.upstream_slug, "status": 0, "max_completion_tokens": 32768,
            "supported_parameters": ["max_tokens", "temperature", "response_format", "reasoning", "seed"]}


class Network:
    def __init__(self, route, *, served=None, cost=0, status=200, catalog=None):
        self.route, self.served, self.cost, self.status = route, served or route.model, cost, status
        self.catalog = catalog or {"data": {"id": route.model, "endpoints": [endpoint(route)]}}
        self.gets, self.posts = [], []

    def __call__(self, request):
        if request.method == "GET":
            self.gets.append(request)
            return httpx.Response(200, json=self.catalog)
        body = json.loads(request.content)
        self.posts.append(body)
        payload = json.loads(body["messages"][1]["content"].split("\n", 1)[1])
        reply = {**completion(json.dumps(providers.fake_output(payload)), model=self.served),
                 "openrouter_metadata": {"endpoints": {"available": [
                     {"provider": self.route.upstream_name, "selected": True}]}}}
        reply["usage"]["cost"] = self.cost
        return httpx.Response(self.status, json=reply)


class CanaryCase(OfflineCase):
    def setUp(self):
        super().setUp()
        self.tmp_dir = self.root / "tmp"
        self.tmp_dir.mkdir()
        rows = [record(n, enriched=True) for n in range(1, 15)]
        rows[2]["text"] = ""                               # one metadata-only post
        (self.tmp_dir / "x_bookmarks.json").write_text(json.dumps(envelope(*rows)), encoding="utf-8")
        self.ids = [r["id"] for r in rows[:12]]
        self.select(self.ids)

    def select(self, ids):
        (self.tmp_dir / "canary-selection.txt").write_text("\n".join(ids) + "\n", encoding="utf-8")

    def paths(self):
        t = self.tmp_dir
        return dict(root=t, export=t / "x_bookmarks.json", selection=t / "canary-selection.txt",
                    ledger=t / "ledger.json", results=t / "results")

    def run_window(self, model, window, network, *, now=DAY):
        return canary.run(model, window, now=now, transport=httpx.MockTransport(network),
                          isolation_check=lambda: None, secret=SECRET, **self.paths())


class RunTests(CanaryCase):
    def test_window_sends_only_minimised_fields_on_the_exact_pinned_routes(self):
        for model, zdr in (("xing", True), ("nemotron", False)):
            net = Network(canary.ROUTES[model])
            result = self.run_window(model, 1, net)
            self.assertEqual((result["status"], result["requests"], len(net.gets), len(net.posts)),
                             ("completed", 12, 1, 12))
            self.assertEqual(result["outcomes"], {"completed": 12})
            body = net.posts[0]
            self.assertEqual(body["provider"], {
                "order": [canary.ROUTES[model].upstream_slug], "only": [canary.ROUTES[model].upstream_slug],
                "allow_fallbacks": False, "require_parameters": True, "data_collection": "deny", "zdr": zdr,
                "max_price": {"prompt": 0, "completion": 0, "request": 0, "image": 0}})
            self.assertEqual(body["reasoning"], {"enabled": False})
            self.assertEqual(body["model"], canary.ROUTES[model].model)
            for sent in net.posts:
                source = json.loads(sent["messages"][1]["content"].split("\n", 1)[1])["source"]
                self.assertEqual(set(source), {"text", "body_state", "truncated", "language", "author_handle",
                                               "title"})
                self.assertIsNone(source["author_handle"])
                self.assertIsNone(source["title"])
                raw = json.dumps(sent)
                for leaked in ("synth_author", "Synthetic Example", "x.com", *self.ids):
                    self.assertNotIn(leaked, raw)

    def test_caps_windows_and_day_are_enforced_by_the_durable_ledger(self):
        net = Network(canary.ROUTES["xing"])
        with self.assertRaises(SafeError) as e:
            self.run_window("xing", 1, net, now=DAY + timedelta(hours=16))   # 2026-10-30
        self.assertEqual(e.exception.code, "canary_not_today")
        self.run_window("xing", 1, net)
        for window, now, code in ((1, DAY + timedelta(hours=2), "canary_window_unavailable"),
                                  (2, DAY + timedelta(minutes=59), "canary_window_too_early")):
            with self.assertRaises(SafeError) as e:
                self.run_window("xing", window, net, now=now)
            self.assertEqual(e.exception.code, code)
        self.run_window("xing", 2, net, now=DAY + timedelta(hours=1))
        with self.assertRaises(SafeError):
            self.run_window("xing", 2, net, now=DAY + timedelta(hours=3))
        self.assertEqual((len(net.gets), len(net.posts)), (2, 24))
        ledger = json.loads(self.paths()["ledger"].read_text())["models"]["xing"]
        self.assertEqual((ledger["checks"], ledger["inference"]), (2, 24))
        with self.assertRaises(SafeError):               # only windows 1 and 2 exist
            self.run_window("nemotron", 3, net)

    def test_selection_and_export_problems_send_and_charge_nothing(self):
        net = Network(canary.ROUTES["xing"])
        for ids, code in ((self.ids + ["1000000000000000013"], "selection_invalid"),
                          ([self.ids[0], self.ids[0]], "selection_invalid"),
                          (["12345"], "selection_not_found"),
                          (["not-a-number"], "selection_invalid")):
            self.select(ids)
            with self.assertRaises(SafeError) as e:
                self.run_window("xing", 1, net)
            self.assertEqual(e.exception.code, code)
        (self.tmp_dir / "canary-selection.txt").unlink()
        with self.assertRaises(SafeError) as e:
            self.run_window("xing", 1, net)
        self.assertEqual(e.exception.code, "private_path_unavailable")
        with self.assertRaises(SafeError) as e:
            canary.private_path(self.root / "outside.json", root=self.tmp_dir)
        self.assertEqual(e.exception.code, "private_path_outside_tmp")
        with self.assertRaises(SafeError) as e:
            canary.private_path(self.tmp_dir / ".." / "tmp" / "x_bookmarks.json", root=self.tmp_dir)
        self.assertEqual(e.exception.code, "private_path_unsafe")
        self.assertEqual((net.gets, net.posts), ([], []))
        self.assertFalse(self.paths()["ledger"].exists())

    def test_uncertainty_or_cost_halts_the_model_and_rate_limit_ends_only_the_window(self):
        for model, net, status in (
                ("xing", Network(canary.ROUTES["xing"], cost=0.0001), "halted:uncertain:nonzero_cost"),
                ("nemotron", Network(canary.ROUTES["nemotron"], served="other/model:free"),
                 "halted:uncertain:route_mismatch")):
            result = self.run_window(model, 1, net)
            self.assertEqual((result["status"], result["requests"]), (status, 1))
            with self.assertRaises(SafeError) as e:
                self.run_window(model, 2, net, now=DAY + timedelta(hours=2))
            self.assertEqual(e.exception.code, "canary_window_unavailable")
            self.assertEqual((len(net.gets), len(net.posts)), (1, 1))

    def test_rate_limit_ends_window_and_priced_endpoint_halts_before_inference(self):
        net = Network(canary.ROUTES["xing"], status=429)
        result = self.run_window("xing", 1, net)
        self.assertEqual((result["status"], result["requests"]), ("ended:rate_limited", 1))
        net.status = 200
        self.assertEqual(self.run_window("xing", 2, net, now=DAY + timedelta(hours=1))["requests"], 12)
        priced = Network(canary.ROUTES["nemotron"])
        priced.catalog["data"]["endpoints"][0]["pricing"]["completion"] = "0.0000004"
        result = self.run_window("nemotron", 1, priced)
        self.assertEqual((result["status"], result["requests"], len(priced.posts)),
                         ("activation:route_not_zero_price", 0, 0))

    def test_dated_served_alias_is_the_same_model_and_oversized_posts_are_not_sent(self):
        rows = json.loads((self.tmp_dir / "x_bookmarks.json").read_text())
        rows["tweets"][0]["text"] = "word " * 1000
        (self.tmp_dir / "x_bookmarks.json").write_text(json.dumps(rows), encoding="utf-8")
        net = Network(canary.ROUTES["nemotron"], served="nvidia/nemotron-3.5-super-vl-20261015")
        result = self.run_window("nemotron", 1, net)
        self.assertEqual((result["status"], result["requests"]), ("completed", 11))
        self.assertEqual(result["outcomes"], {"completed": 11, "not_sent": 1})

    def test_summary_is_aggregate_only_and_review_page_is_written_locally(self):
        self.run_window("xing", 1, Network(canary.ROUTES["xing"]))
        report = canary.summary(self.paths()["results"])
        self.assertEqual((report["xing"]["requests"], report["xing"]["valid"], report["xing"]["abstained"]),
                         (12, 12, 1))
        self.assertEqual(report["nemotron"]["requests"], 0)
        raw = json.dumps(report)
        for leaked in ("invented learning note", "synth_author", *self.ids):
            self.assertNotIn(leaked, raw)
        page = canary.review_page(**{k: v for k, v in self.paths().items() if k != "ledger"})
        self.assertIn("invented learning note", page.read_text(encoding="utf-8"))
        self.assertEqual(page.parent, self.paths()["results"])


class SelectionTests(CanaryCase):
    def test_automatic_selection_is_deterministic_bounded_and_never_overwrites(self):
        rows = [record(n, enriched=True, text=f"invented learning note {n} " + "x" * n) for n in range(1, 61)]
        rows[4]["text"] = rows[7]["text"] = ""                 # two metadata-only posts: at most one is chosen
        rows[9]["text"] = "word " * 1000                       # over the input bound: never chosen
        export = self.tmp_dir / "x_bookmarks.json"
        export.write_text(json.dumps(envelope(*rows)), encoding="utf-8")
        chosen = canary.select_representative(export, root=self.tmp_dir)
        self.assertEqual(chosen, canary.select_representative(export, root=self.tmp_dir))
        first40 = [r["id"] for r in rows[:40]]
        self.assertEqual(len(chosen), 12)
        self.assertEqual(chosen, sorted(chosen, key=first40.index))       # export order, first 40 only
        self.assertIn(rows[4]["id"], chosen)
        self.assertNotIn(rows[7]["id"], chosen)
        self.assertNotIn(rows[9]["id"], chosen)
        self.assertIn(rows[0]["id"], chosen)                             # shortest and longest text posts
        self.assertIn(rows[39]["id"], chosen)
        selection = self.tmp_dir / "canary-selection.txt"
        selection.unlink()
        self.assertEqual(canary.write_selection(selection, export, root=self.tmp_dir), 12)
        self.assertEqual(canary.read_selection(selection, root=self.tmp_dir), chosen)
        with self.assertRaises(FileExistsError):
            canary.write_selection(selection, export, root=self.tmp_dir)
        with self.assertRaises(SafeError):
            canary.write_selection(self.root / "elsewhere.txt", export, root=self.tmp_dir)


class AdapterGuardTests(OfflineCase):
    def test_reported_nonzero_or_malformed_cost_is_never_success(self):
        route = canary.ROUTES["xing"]
        for cost, expected in ((0, "completed"), (0.0, "completed"), (0.002, "uncertain"),
                               ("0", "uncertain"), (True, "uncertain")):
            net = Network(route, cost=cost)
            adapter = providers.OpenAICompatibleAdapter(route.profile(), SECRET, transport=httpx.MockTransport(net))
            from chitragupta.learning.context import SourceRevision, card_request
            request = card_request(SourceRevision("r", "A synthetic sentence. Another.", "text_present"))
            self.assertEqual(adapter.dispatch(request).outcome, expected, cost)
            adapter.close()

    def test_route_options_change_the_work_identity_and_reject_bad_aliases(self):
        route = canary.ROUTES["xing"]
        base = canary.openrouter.Route(route.model, route.upstream_slug, route.upstream_name)
        self.assertNotEqual(base.profile().identity, route.profile().identity)
        for alias in ("openrouter/free", "", "no-slash"):
            with self.assertRaises(SafeError):
                canary.openrouter.Route(route.model, "phala", "Phala", served_aliases=(alias,))
