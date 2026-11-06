"""D-78 step 2: Tavily web search in Research (invented data; mock transports, real sockets blocked).

Invariants: the key is read only from its own file, never rendered, and sent only to api.tavily.com; a missing or
malformed key sends nothing; only a short phrase leaves the machine: the plan's sub-question written from the
owner's question, without its question words, at most 8 words (no answer, raw content or images are requested); search snippets are leads, never evidence; a local day/month cap stops searches before the free tier
is exceeded (no paid fallback); the research-table rebuild keeps every existing row; the report explains in plain
language from read sources only and lists pages that could not be read.
"""
import json
import os
from pathlib import Path
from unittest.mock import patch

import httpx

from chitragupta.contracts import SafeError
from chitragupta.learning.providers import Secret
from chitragupta.library import LibraryRepository
from chitragupta.research import investigate, search
from chitragupta.storage import migration_files
from tests.test_research_ai import PAGE_A
from tests.test_research_investigate import InvestigateCase, Steps, completion

KEY = "tvly-dev-INVENTEDinventedINVENTED01"
WEB = "https://docs.example.org/retries/backoff"
SNIPPET = "SNIPPET-ONLY claim that must never be cited"


class KeyFileTests(InvestigateCase):
    def tavily_file(self, text: str) -> Path:
        path = Path(self.root) / "tavily.env"
        path.write_text(text, encoding="utf-8")
        return path

    def test_loader_accepts_only_the_tavily_line_and_never_renders_the_key(self):
        secret = search.load_tavily_key(self.tavily_file(f"# comment\nTAVILY_API_KEY=\"{KEY}\"\n"))
        self.assertEqual(secret.reveal(), KEY)
        self.assertNotIn(KEY, repr(secret) + str(secret))
        for text, code in (("", "web_search_not_configured"), ("TAVILY_API_KEY=\n", "web_search_not_configured"),
                           ("TAVILY_API_KEY=sk-not-tavily-123456\n", "web_search_key_invalid"),
                           (f"TAVILY_API_KEY={KEY}\nSARVAM_API_KEY=x\n", "web_search_key_invalid"),
                           (f"TAVILY_API_KEY={KEY}\nTAVILY_API_KEY={KEY}\n", "web_search_key_invalid"),
                           ("TAVILY_API_KEY=tvly-has space inside\n", "web_search_key_invalid")):
            with self.subTest(text=text[:20]), self.assertRaises(SafeError) as e:
                search.load_tavily_key(self.tavily_file(text))
            self.assertEqual(e.exception.code, code)
            self.assertNotIn(KEY, str(e.exception))
        with self.assertRaises(SafeError) as e:
            search.load_tavily_key(Path(self.root) / "absent.env")
        self.assertEqual(e.exception.code, "web_search_not_configured")
        self.assertIsNone(search.web_search_issue(self.tavily_file(f"TAVILY_API_KEY={KEY}")))

    def test_status_endpoint_reports_configuration_without_the_key(self):
        client = self.research_client()
        path = self.tavily_file(f"TAVILY_API_KEY={KEY}\n")
        with patch.dict(os.environ, {search.TAVILY_ENV_VARIABLE: str(path)}):
            status = client.get("/api/v1/web-search")
        self.assertEqual(status.status_code, 200, status.text)
        self.assertEqual((status.json()["configured"], status.json()["issue"], status.json()["today"]), (True, None, 0))
        self.assertNotIn(KEY, status.text)
        with patch.dict(os.environ, {search.TAVILY_ENV_VARIABLE: str(Path(self.root) / "absent.env")}):
            self.assertEqual(client.get("/api/v1/web-search").json()["issue"], "web_search_not_configured")


class ClientTests(InvestigateCase):
    def test_request_shape_result_parsing_and_fixed_failures(self):
        seen = []

        def tavily(request):
            seen.append(request)
            return httpx.Response(200, json={"results": [
                {"url": WEB, "title": "Backoff docs", "content": "Waits double. " * 80, "score": 0.9},
                {"url": WEB + "?printable=yes", "title": "Backoff  docs", "content": "the same page again"},
                {"url": "https://m.example.org/retries/backoff", "title": "backoff docs", "content": "mobile copy"},
                {"url": "http://insecure.example.org/x", "title": "Not https", "content": "x"},
                {"title": "No url"}], "answer": "ignored"})
        client = search.Search(transport=httpx.MockTransport(tavily), tavily=Secret(KEY))
        results = client.run("tavily", "how should retries back off? with jitter; " + "padding " * 40, 5)
        self.assertEqual([(r.provider, r.url) for r in results], [("tavily", WEB)])
        self.assertLessEqual(len(results[0].snippet), 600)
        [request] = seen
        self.assertEqual((request.method, str(request.url)), ("POST", search.TAVILY_URL))
        self.assertEqual(request.headers["authorization"], "Bearer " + KEY)
        body = json.loads(request.content)
        self.assertEqual((body["include_answer"], body["include_raw_content"], body["include_images"],
                          body["search_depth"]), (False, False, False, "basic"))
        self.assertLessEqual(len(body["query"]), search.WEB_QUERY_CHARS)
        self.assertLessEqual(len(body["query"].split()), search.WEB_QUERY_WORDS)
        for status, code in ((401, "search_refused"), (429, "search_rate_limited"), (432, "web_search_quota_exhausted"),
                             (500, "search_failed")):
            failing = search.Search(transport=httpx.MockTransport(lambda r, s=status: httpx.Response(s)),
                                    tavily=Secret(KEY))
            with self.subTest(status=status), self.assertRaises(SafeError) as e:
                failing.run("tavily", "retry backoff", 5)
            self.assertEqual(e.exception.code, code)
        unconfigured = search.Search(transport=httpx.MockTransport(lambda r: self.fail("nothing may be sent")))
        with self.assertRaises(SafeError) as e:
            unconfigured.run("tavily", "retry backoff", 5)
        self.assertEqual(e.exception.code, "web_search_not_configured")

    def test_local_cap_counts_before_sending_and_stops_at_day_and_month_limits(self):
        with LibraryRepository(self.path) as repo, repo.transaction():
            for _ in range(search.WEB_DAY_CAP):
                self.assertTrue(search.reserve_web_search(repo))
            self.assertFalse(search.reserve_web_search(repo))
            self.assertEqual(search.web_search_usage(repo)["today"], search.WEB_DAY_CAP)
            day = search.datetime.now(search.timezone.utc).strftime("%Y-%m")
            repo._batch([("INSERT INTO web_search_usage VALUES ('tavily', ?, ?)", (day + "-00", search.WEB_MONTH_CAP))])
            tomorrow = search.datetime.now(search.timezone.utc).replace(hour=23)
            self.assertFalse(search.reserve_web_search(repo, at=tomorrow))


class InvestigationTests(InvestigateCase):
    def web_run(self, steps=None, usage=0, unreadable=()):
        client = self.setup_run(steps)
        runner = client.app.state.service.investigations
        if unreadable:
            from chitragupta.research import fetch
            service, reader = client.app.state.service, client.app.state.service.research_fetcher

            def failing(url):
                if url in unreadable:
                    self.fetched.append(url)
                    return fetch.FetchResult("failed", "connect_failed")
                return reader(url)
            service.research_fetcher = failing
        sent = []

        def feed(request):
            sent.append(request)
            if request.url.host == "api.tavily.com":
                return httpx.Response(200, json={"results": [{"url": WEB, "title": "Backoff docs", "content": SNIPPET}]})
            return httpx.Response(200, json={"message": {"items": []}, "results": []})
        runner.search_factory = lambda: search.Search(transport=httpx.MockTransport(feed), tavily=Secret(KEY))
        if usage:
            with LibraryRepository(self.path) as repo, repo.transaction():
                repo._batch([("INSERT INTO web_search_usage VALUES ('tavily', ?, ?)",
                              (search.datetime.now(search.timezone.utc).strftime("%Y-%m-%d"), usage))])
        run = self.begin(client, caps={"searches": 3, "pages": 4, "rounds": 1})
        return client, run, sent

    def test_web_results_are_leads_read_by_the_app_and_snippets_never_become_evidence(self):
        client, run, sent = self.web_run()
        session = self.finish(client, run["id"])
        investigation = session["investigation"]
        self.assertEqual(investigation["state"], "done", investigation)
        self.assertEqual(investigation["queries"][0]["provider"], "tavily")       # web first when configured
        tavily = [r for r in sent if r.url.host == "api.tavily.com"]
        self.assertTrue(tavily)
        # Web search gets the plan's whole sub-question; the scholarly APIs keep the keyword query.
        self.assertEqual(json.loads(tavily[0].content)["query"], "long are the waits")
        self.assertEqual(investigation["queries"][0]["query"], "long are the waits")
        self.assertEqual({q["query"] for q in investigation["queries"][1:]}, {"retry backoff jitter"})
        self.assertTrue(all("authorization" not in r.headers for r in sent if r.url.host != "api.tavily.com"))
        source = next(s for s in investigation["sources"] if s["url"] == WEB)
        self.assertEqual(source["origin"], "tavily")
        self.assertIn(WEB, self.fetched)                                          # read by the app's own fetcher
        writes = [r for r in self.steps.requests if r["response_format"]["json_schema"]["name"] == "write"]
        sent_to_writer = writes[0]["messages"][-1]["content"]
        self.assertNotIn("SNIPPET-ONLY", sent_to_writer)                           # the snippet is never evidence
        report = client.get(f"/api/v1/research/{session['id']}/report").json()
        self.assertNotIn("SNIPPET-ONLY", json.dumps(report))

    def test_cap_reached_sends_no_web_request_and_says_so(self):
        client, run, sent = self.web_run(usage=search.WEB_DAY_CAP)
        session = self.finish(client, run["id"])
        self.assertFalse([r for r in sent if r.url.host == "api.tavily.com"])
        outcomes = {(q["provider"], q["outcome"]) for q in session["investigation"]["queries"]}
        self.assertIn(("tavily", "web_search_cap_reached"), outcomes)

    def test_report_explains_from_read_sources_and_lists_unreadable_pages(self):
        steps = Steps(write={"summary": "Waits grow after each failure.",
                             "explanation": "Backoff spreads retries out [S1]. A made-up source [S9] is dropped.\n"
                                            "Jitter avoids lockstep.",
                             "answer": "Backoff with jitter.",
                             "findings": [{"claim": "Waits double from 100 ms.", "assessment": "supported",
                                           "citations": [{"source": "S1", "quote": "then 200 ms, then 400 ms"}]}],
                             "limitations": [], "uncertainties": [], "follow_up": []})
        client, run, sent = self.web_run(steps, unreadable=(WEB,))
        session = self.finish(client, run["id"])
        self.assertEqual(session["investigation"]["state"], "done", session["investigation"])
        body = client.get(f"/api/v1/research/{session['id']}/report").json()["versions"][-1]["body"]
        self.assertIn("## Explained", body)
        self.assertIn("Backoff spreads retries out [S1]", body)
        self.assertNotIn("[S9]", body)                                   # names no source that was not read
        self.assertIn("Sarvam's explanation, written only from the sources below", body)
        missing = body.split("## Pages that could not be read", 1)[1]
        self.assertIn(WEB, missing)
        self.assertIn("nothing in this report relies on them", missing)


class UnitTests(InvestigateCase):
    def test_source_quality_and_one_site_cannot_crowd_out_the_rest(self):
        self.assertGreater(investigate.quality("https://docs.python.org/3/library/asyncio.html"), 0)
        self.assertGreater(investigate.quality("https://arxiv.org/abs/2601.00001"), 0)
        self.assertLess(investigate.quality("https://www.youtube.com/watch?v=x"), 0)
        self.assertEqual(investigate.quality("https://blog.example.com/post"), 0)
        rows = [{"url": f"https://a.example.com/{n}"} for n in range(4)] + [{"url": "https://b.example.com/1"}]
        order = [r["url"] for r in investigate.diverse(rows)]
        self.assertEqual(order[:3], ["https://a.example.com/0", "https://a.example.com/1", "https://b.example.com/1"])
        self.assertEqual(len(order), 5)                                  # nothing dropped, only reordered
        self.assertEqual(investigate.search_plan(["q1", "q2"], 3, investigate.WEB_ORDER),
                         [("tavily", "q1"), ("arxiv", "q2"), ("arxiv", "q1")])

    def test_web_phrase_is_short_and_drops_question_words(self):
        self.assertEqual(search.web_phrase("What is the standard algorithm for implementing retries with exponential "
                                           "backoff and jitter in client code?"),
                         "standard algorithm for implementing retries with exponential backoff")
        self.assertEqual(search.web_phrase("How should a client implement retries with jitter?"),
                         "client implement retries with jitter")
        self.assertEqual(search.web_phrase("retries with exponential backoff and jitter"),
                         "retries with exponential backoff and jitter")
        self.assertEqual(search.web_phrase("What is KEDA?"), "What is KEDA")      # too short to cut

    def test_explanation_keeps_only_labels_of_sources_read(self):
        text = investigate.explanation_text("## Not a heading [S1]\n\n- jitter [S2] and [S7].", {"S1", "S2"})
        self.assertEqual(text, "Not a heading [S1]\n\njitter [S2] and.")


class MigrationTests(InvestigateCase):
    def test_rebuild_keeps_research_rows_and_accepts_tavily(self):
        earlier = [m for m in migration_files(library=True) if m[0] < "0013"]
        old = LibraryRepository(Path(self.root) / "upgrade.sqlite3")
        self.addCleanup(old.close)
        with patch("chitragupta.storage.migration_files", lambda library=False: earlier):
            old.migrate(earlier)
            with old.transaction():
                at = "2026-11-01T00:00:00Z"
                old._batch([
                    ("INSERT INTO research_sessions (owner_id, id, question, question_version, permission_version, "
                     "state, expires_at, client_operation_id, created_at, updated_at) VALUES ('alice', ?, 'q?', 1, 0, "
                     "'open', ?, 'op-00000001', ?, ?)", ("a" * 32, at, at, at)),
                    ("INSERT INTO research_investigations (owner_id, id, session_id, state, stage, round, review_sources, "
                     "caps_json, created_at, updated_at, finished_at) VALUES ('alice', ?, ?, 'done', 'done', 1, 0, '{}', "
                     "?, ?, ?)", ("b" * 32, "a" * 32, at, at, at)),
                    ("INSERT INTO research_queries VALUES ('alice', ?, ?, 1, 'arxiv', 'retry backoff', 'ok', 2, ?)",
                     ("c" * 32, "b" * 32, at)),
                    ("INSERT INTO research_candidates (owner_id, id, run_id, session_id, url, origin, round, score, "
                     "status, created_at) VALUES ('alice', ?, ?, ?, 'https://arxiv.org/abs/1', 'arxiv', 1, 0.5, 'read', ?)",
                     ("d" * 32, "b" * 32, "a" * 32, at))])
        before = [tuple(old.connection.execute(f"SELECT * FROM {t}").fetchone())
                  for t in ("research_queries", "research_candidates")]
        old.migrate()
        old.verify()
        after = [tuple(old.connection.execute(f"SELECT * FROM {t}").fetchone())
                 for t in ("research_queries", "research_candidates")]
        self.assertEqual(before, after)                                   # every column and value kept
        self.assertEqual(old.connection.execute("PRAGMA foreign_key_check").fetchall(), [])
        with old.transaction():
            old._batch([("INSERT INTO research_queries VALUES ('alice', ?, ?, 1, 'tavily', 'q', 'ok', 0, 'x')",
                         ("e" * 32, "b" * 32))])
            with self.assertRaises(Exception):
                old._batch([("INSERT INTO research_queries VALUES ('alice', ?, ?, 1, 'bing', 'q', 'ok', 0, 'x')",
                             ("f" * 32, "b" * 32))])
