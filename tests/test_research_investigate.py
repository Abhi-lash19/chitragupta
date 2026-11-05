"""S6 research loop: one approval → plan, search, read, extract, reflect, write, verify — within caps.

Real API over SQLite; scripted Sarvam (non-streamed JSON steps, keyed by schema name), scripted Prism, a mock
arXiv feed, and the injected fetch/extraction fakes of the D-75 tests. Real sockets are blocked.
"""
import json
import threading
import time
import unittest

import httpx

from chitragupta.ai import prism
from chitragupta.learn import sarvam
from chitragupta.learning.providers import Secret
from chitragupta.library import LibraryRepository
from chitragupta.research import fetch, investigate, search
from tests.test_learn import KEY
from tests.test_research_ai import PAGE_A, PAGE_B, TEXT_A, ResearchAICase

ARXIV = "https://arxiv.org/abs/2601.00001"
TEXT_ARXIV = "We measure retry storms: jittered exponential backoff cut synchronized retries by 80 percent in our tests."
FEED = f"""<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom"><entry><id>http://arxiv.org/abs/2601.00001</id>
<title>Invented study of retry storms</title><summary>Jittered backoff and retry storms.</summary>
<published>2026-01-02T00:00:00Z</published></entry></feed>"""


def completion(payload):
    return {"choices": [{"index": 0, "finish_reason": "stop", "message": {"content": json.dumps(payload)}}],
            "usage": {"prompt_tokens": 900, "completion_tokens": 150, "completion_tokens_details": {"reasoning_tokens": 0}}}


class Steps:
    """Scripted Sarvam: answers each JSON step by its schema name; records requests."""

    def __init__(self, **overrides):
        self.requests, self.overrides = [], overrides

    def __call__(self, request):
        body = json.loads(request.content)
        self.requests.append(body)
        step = body["response_format"]["json_schema"]["name"]
        label = "S1"                                   # cite the source whose text holds the quoted words
        content = body["messages"][-1]["content"]
        if "<research_data>" in content:
            data = json.loads(content.split("<research_data>\n", 1)[1].rsplit("\n</research_data>", 1)[0])
            label = next((x["label"] for x in data["sources"] if "waits 100 ms" in x["text"]), "S1")
        payload = self.overrides.get(step) or {
            "plan": {"sub_questions": ["How long are the waits?"], "queries": ["retry backoff jitter"],
                     "urls": [PAGE_B, "https://x.com/someone/status/1"]},
            "extract": {"learnings": [{"text": "Waits double from 100 ms.",
                                       "quotes": [{"source": label, "quote": "waits 100 ms, then 200 ms"}]},
                                      {"text": "Invented quote.", "quotes": [{"source": label, "quote": "not in the page"}]}]},
            "reflect": {"gaps": [], "next_queries": [], "done": True},
            "write": {"summary": "The policy waits longer after each failure and gives up after five tries.",
                      "answer": "Backoff with jitter, five attempts.",
                      "findings": [{"claim": "Waits double from 100 ms.", "assessment": "supported",
                                    "citations": [{"source": label, "quote": "then 200 ms, then 400 ms"}]}],
                      "limitations": ["Only invented pages."], "uncertainties": [], "follow_up": []},
        }[step]
        return httpx.Response(200, json=completion(payload))

    def steps(self):
        return [r["response_format"]["json_schema"]["name"] for r in self.requests]


class Judge:
    def __init__(self, claim="supported"):
        self.claim, self.requests = claim, []

    def __call__(self, request):
        questions = json.loads(request.content)["questions"]
        self.requests.append(questions)
        answers = {k: ({"type": "choice", "choice": self.claim, "confidence": 0.9} if k.startswith("k")
                       else {"type": "noul", "noul": 0.8}) for k in questions}
        return httpx.Response(200, json={"answers": answers, "usage": {"input_tokens": 400, "output_tokens": 0}})


class InvestigateCase(ResearchAICase):
    def setup_run(self, steps=None, judge=None, *, stall=None):
        client = self.research_client()
        service = client.app.state.service
        self.steps, self.judge = steps or Steps(), judge or Judge()
        runner = service.investigations
        # Rank by source priors only (saved links first): deterministic, and no real model is loaded in tests.
        service.organizer.embedder = type("Missing", (), {"issue": lambda self: "embedding_model_missing"})()
        runner.provider_factory = lambda: sarvam.SarvamChat(Secret(KEY), transport=httpx.MockTransport(self.steps))
        runner.prism_factory = lambda: prism.PrismClient(Secret(KEY), transport=httpx.MockTransport(self.judge))
        self.searches = []

        def feed(request):
            self.searches.append(str(request.url))
            if "arxiv" in request.url.host:
                return httpx.Response(200, text=FEED)
            return httpx.Response(200, json={"message": {"items": []}, "results": []})
        runner.search_factory = lambda: search.Search(transport=httpx.MockTransport(feed))
        pages = {PAGE_A: TEXT_A, PAGE_B: "Page B says nothing about waits.", ARXIV: TEXT_ARXIV}

        def fetcher(url):
            if stall is not None:
                stall.wait(10)
            self.fetched.append(url)
            text = pages.get(url, "Generic invented page about something else entirely.")
            return fetch.FetchResult("completed", "ok", 200, "text/plain", text.encode(), "d" * 64, charset="utf-8")
        service.research_fetcher = fetcher
        self.addCleanup(lambda: runner.runs.join(10))
        return client

    def begin(self, client, **body):
        session = self.start(client)
        response = client.post(f"/api/v1/research/{session['id']}/investigations", json=body)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def finish(self, client, session_id, states=("done", "failed", "stopped", "interrupted", "waiting_approval")):
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            session = client.get(f"/api/v1/research/{session_id}").json()
            if session["investigation"]["state"] in states:
                return session
            time.sleep(0.05)
        self.fail("the investigation did not finish")

    def rows(self, sql, *args):
        with LibraryRepository(self.path, readonly=True) as repo:
            return [dict(r) for r in repo.connection.execute(sql, args)]


class SearchPlanTests(unittest.TestCase):
    def test_searches_rotate_across_providers_so_each_is_used_within_the_cap(self):
        """Live S7 finding: with as many queries as searches, every search went to arXiv. Each query now starts
        on a different provider, so a standard run reaches all three scholarly sources."""
        plan = investigate.search_plan(["q1", "q2", "q3", "q4", "q5", "q6"], 6)
        self.assertEqual(len(plan), 6)
        self.assertEqual({p for p, _ in plan}, {"arxiv", "crossref", "openalex"})
        self.assertEqual(plan[0], ("arxiv", "q1"))
        self.assertEqual(len(set(plan)), 6)                               # no search is repeated
        # Spare searches go to other providers for the same queries, never beyond the cap.
        self.assertEqual(investigate.search_plan(["q1"], 3),
                         [("arxiv", "q1"), ("crossref", "q1"), ("openalex", "q1")])
        self.assertEqual(investigate.search_plan(["q1", "q2"], 0), [])


class LoopTests(InvestigateCase):
    def test_one_approval_runs_the_whole_loop_within_caps_and_writes_a_verified_report(self):
        client = self.setup_run()
        started = self.begin(client, caps={"searches": 1, "pages": 3, "rounds": 2})
        run = started["investigation"]
        self.assertEqual((run["state"], run["caps"]["pages"]), ("running", 3))
        session = self.finish(client, started["id"])
        run = session["investigation"]
        self.assertEqual((run["state"], run["stage"], run["error"]), ("done", "done", None))
        self.assertEqual(self.steps.steps(), ["plan", "extract", "reflect", "write"])
        # Caps: one search, at most three pages; a social-media URL Sarvam proposed is never a candidate.
        self.assertEqual(len(run["queries"]), 1)
        self.assertEqual(run["queries"][0]["provider"], "arxiv")
        self.assertLessEqual(len(self.fetched), 3)
        origins = {s["url"]: s["origin"] for s in run["sources"]}
        self.assertEqual(origins[PAGE_A], "saved_link")
        self.assertEqual(origins[PAGE_B], "sarvam")
        self.assertEqual(origins[ARXIV], "arxiv")
        self.assertNotIn("https://x.com/someone/status/1", origins)
        self.assertEqual(next(s for s in run["sources"] if s["url"] == PAGE_A)["status"], "read")
        # Only verified learnings are kept; the invented quote was dropped.
        self.assertEqual(run["learnings"], 1)
        # The report: plain summary first, a finding quoting the saved page exactly, labels from both checks.
        report = client.get(f"/api/v1/research/{started['id']}/report").json()
        body = report["versions"][-1]["body"]
        self.assertTrue(body.startswith("## In short\n\nThe policy waits longer"))
        self.assertIn("then 200 ms, then 400 ms", body)
        assessments = client.get(f"/api/v1/research/{started['id']}/assessments").json()["assessments"]
        self.assertEqual([a["label"] for a in assessments], ["supported"])
        cite = assessments[0]["citations"][0]                          # an exact span of the immutable evidence
        evidence = client.get(f"/api/v1/research/{started['id']}/evidence/{cite['evidence_id']}").json()
        self.assertEqual(evidence["text"][cite["start"]:cite["end"]], "then 200 ms, then 400 ms")
        # Every call on the shared ledger, tagged with this run; Prism made one verify request.
        spend = self.rows("SELECT model, feature, step, run_id FROM learn_spend ORDER BY created_at")
        self.assertEqual({(r["feature"], r["run_id"]) for r in spend}, {("research", run["id"])})
        self.assertEqual([r["step"] for r in spend], ["plan", "extract", "reflect", "write", "verify"])
        self.assertEqual(len(self.judge.requests), 1)
        self.assertTrue(all(s["primary_source"] == 0.8 for s in run["sources"] if s["status"] == "read"))
        self.assertGreater(run["spent_micros"], 0)
        # Permissions were granted for exactly the pages it read, with the investigation purpose.
        purposes = {r["purpose"] for r in self.rows("SELECT purpose FROM research_permissions")}
        self.assertEqual(purposes, {"investigation"})

    def test_prism_disagreement_lowers_the_label_and_says_why(self):
        client = self.setup_run(judge=Judge(claim="insufficient"))
        started = self.begin(client, caps={"searches": 0, "pages": 2, "rounds": 1})
        self.assertEqual(self.finish(client, started["id"])["investigation"]["state"], "done")
        assessment = client.get(f"/api/v1/research/{started['id']}/assessments").json()["assessments"][0]
        self.assertEqual(assessment["label"], "qualified")
        self.assertIn("Prism's independent check", assessment["note"])

    def test_review_pause_lets_the_owner_exclude_a_source_before_writing(self):
        client = self.setup_run()
        started = self.begin(client, caps={"searches": 0, "pages": 3, "rounds": 1}, review_sources=True)
        run = self.finish(client, started["id"])["investigation"]
        self.assertEqual((run["state"], run["stage"]), ("waiting_approval", "review"))
        self.assertNotIn("write", self.steps.steps())
        excluded = [s for s in run["sources"] if s["status"] == "read" and s["url"] != PAGE_A]
        self.assertIn(PAGE_B, [s["url"] for s in excluded])
        response = client.post(f"/api/v1/research/{started['id']}/investigations/{run['id']}/review",
                               json={"exclude": [s["id"] for s in excluded], "proceed": True})
        self.assertEqual(response.status_code, 200, response.text)
        run = self.finish(client, started["id"], states=("done", "failed"))["investigation"]
        self.assertEqual(run["state"], "done")
        write = next(r for r in self.steps.requests if r["response_format"]["json_schema"]["name"] == "write")
        self.assertNotIn("Page B says nothing", json.dumps(write))
        self.assertNotIn("Generic invented page", json.dumps(write))
        self.assertIn("waits 100 ms", json.dumps(write))
        self.assertEqual(next(s for s in run["sources"] if s["url"] == PAGE_B)["status"], "excluded")

    def test_caps_refuse_before_anything_is_sent(self):
        client = self.setup_run()
        started = self.begin(client, caps={"searches": 1, "pages": 1, "rounds": 1, "micros": 50_000})
        run = self.finish(client, started["id"])["investigation"]
        self.assertEqual((run["state"], run["error"]), ("failed", "run_budget_exhausted"))
        self.assertEqual((self.steps.requests, self.fetched, self.searches), ([], [], []))
        self.assertEqual(self.rows("SELECT count(*) n FROM learn_spend")[0]["n"], 0)
        session = client.get(f"/api/v1/research/{started['id']}").json()
        self.error(client.post(f"/api/v1/research/{session['id']}/investigations",
                               json={"caps": {"pages": 99}}), 400, "invalid_request")

    def test_restart_interrupts_without_replay_and_a_new_run_reuses_saved_evidence(self):
        gate = threading.Event()
        client = self.setup_run(stall=gate)
        started = self.begin(client, caps={"searches": 0, "pages": 1, "rounds": 1})
        service = client.app.state.service
        deadline = time.monotonic() + 10
        while not self.rows("SELECT 1 FROM research_fetches") and time.monotonic() < deadline:
            time.sleep(0.05)
        with LibraryRepository(self.path) as repo:                      # the process restarts: no thread owns it
            with repo.transaction():
                investigate.recover(repo, set())
        gate.set()
        service.investigations.runs.join(10)
        run = client.get(f"/api/v1/research/{started['id']}").json()["investigation"]
        self.assertEqual((run["state"], run["error"]), ("interrupted", "app_restarted"))
        calls_before = len(self.steps.requests)
        fetched_before = list(self.fetched)
        second = client.post(f"/api/v1/research/{started['id']}/investigations",
                             json={"caps": {"searches": 0, "pages": 1, "rounds": 1}})
        self.assertEqual(second.status_code, 200, second.text)
        run = self.finish(client, started["id"], states=("done", "failed"))["investigation"]
        self.assertEqual(run["state"], "done")
        reused = [s for s in run["sources"] if s["reason"] == "reused"]
        self.assertTrue(reused)                                         # saved evidence reused, not fetched again
        self.assertEqual([u for u in self.fetched[len(fetched_before):] if u in {s["url"] for s in reused}], [])
        self.assertEqual(self.steps.steps()[calls_before:][0], "plan")  # a new run, never a replay of the old one

    def test_deleting_the_session_and_erasure_remove_every_investigation_row(self):
        client = self.setup_run()
        started = self.begin(client, caps={"searches": 1, "pages": 1, "rounds": 1})
        self.finish(client, started["id"])
        self.assertEqual(client.delete(f"/api/v1/research/{started['id']}").status_code, 204)
        for table in investigate.erase_tables():
            self.assertEqual(self.rows(f"SELECT count(*) n FROM {table}")[0]["n"], 0, table)
        again = self.begin(client, caps={"searches": 1, "pages": 1, "rounds": 1})
        self.finish(client, again["id"])
        self.assertEqual(client.post("/api/v1/erasure", json={"confirmation": "erase my library"}).status_code, 200)
        for table in investigate.erase_tables():
            self.assertEqual(self.rows(f"SELECT count(*) n FROM {table}")[0]["n"], 0, table)
