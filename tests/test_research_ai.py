"""Real AI research (D-75) through the real API over SQLite: invented posts and pages, a scripted Sarvam endpoint,
injected fetch/extraction fakes and the scripted GitHub API. Real sockets are blocked.

Invariants: nothing is fetched or approved by a suggestion; Sarvam sees only the question and the anchor (while
``disclose_search_query`` is granted) and only extracts whose resource has ``disclose_evidence_to_model``; every
saved citation quotes the examined extract exactly (unmatched quotes never make a finding "supported"); a report
run appends a new version and never changes an earlier one; every call is charged once to the shared allowance;
a run cut short by a restart is reported as interrupted.
"""
import hashlib
import json
import threading
import time
import unittest

import httpx
from fastapi.testclient import TestClient

from chitragupta.api import create_app
from chitragupta.api.settings import Settings
from chitragupta.github import inspect
from chitragupta.learn import sarvam
from chitragupta.library import LibraryRepository
from chitragupta.research import fetch
from chitragupta.research.extract import Extract
from tests.helpers import envelope, record
from tests.test_github_stars import COMMIT, GitHubCase
from tests.test_learn import ORIGIN, LearnCase, Script, answer, cut_at_limit

PAGE_A = "https://docs.example.org/retries"
PAGE_B = "https://blog.example.net/benchmarks"
TEXT_A = ("Retries use exponential backoff with jitter. The client waits 100 ms, then 200 ms, then 400 ms. "
          "After five failed attempts the request is abandoned and an error is returned.")
TEXT_B = "PRIVATE-B-ONLY: an invented benchmark claims 70% faster retries with no methodology."
QUESTION = "How does the retry policy in this post actually behave?"


def reply(payload) -> bytes:
    return answer(json.dumps(payload))


class ResearchAICase(LearnCase):
    def setUp(self):
        super().setUp()
        rows = [record(500, enriched=True, text="Invented post about retry policies with backoff and jitter.",
                       links=[PAGE_A, "https://docs.example.org/limits"])]
        raw = json.dumps(envelope(*rows)).encode()
        with LibraryRepository(self.path) as repo:
            repo.commit_import("alice", raw, hashlib.sha256(raw).hexdigest())
            self.anchor = next(i["id"] for i in repo.list_items("alice", limit=50)["items"]
                               if "retry policies" in (i.get("excerpt") or ""))
        self.fetched = []

    def research_client(self, script=None, owner="alice"):
        app = create_app(settings=Settings(self.path, owner, learn_provider="sarvam", research_fetch=True))
        service = app.state.service
        service.learn.key_path = self.key_file
        self.script = script if script is not None else Script()
        service.research_ai.provider_factory = lambda: sarvam.SarvamChat(
            sarvam.load_secret(self.key_file), transport=httpx.MockTransport(self.script))
        pages = {PAGE_A: TEXT_A, PAGE_B: TEXT_B}

        def fetcher(url):
            self.fetched.append(url)
            return fetch.FetchResult("completed", "ok", 200, "text/plain", pages[url].encode(), "d" * 64, charset="utf-8")
        service.research_fetcher = fetcher
        service.research_extractor = lambda body, kind, charset: Extract(
            "Invented page", body.decode(), False, 0, hashlib.sha256(body).hexdigest())
        client = TestClient(app, base_url=ORIGIN, client=("127.0.0.1", 50123), raise_server_exceptions=False)
        self.addCleanup(client.close)
        self.addCleanup(service.research_ai.join)
        token = client.post("/api/v1/session", headers={"Origin": ORIGIN},
                            json={"launch_token": service.sessions.launch_token}).json()["csrf_token"]
        client.headers.update({"Origin": ORIGIN, "X-CSRF-Token": token})
        return client

    def start(self, client, anchor=None, question=QUESTION):
        operation = "research-ai-" + hashlib.sha256(f"{anchor or self.anchor}:{question}".encode()).hexdigest()[:16]
        response = client.post("/api/v1/research", json={"question": question, "anchor_item_id": anchor or self.anchor,
                                                         "client_operation_id": operation})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def grant(self, client, session, *pairs):
        response = client.put(f"/api/v1/research/{session['id']}/permissions",
                              headers={"If-Match": f'"{session["permission_version"]}"'},
                              json={"grant": [{"action": a, "resource_id": r} for a, r in pairs]})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def wait(self, client, session_id, timeout=15):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            session = client.get(f"/api/v1/research/{session_id}").json()
            if session["runs"] and session["runs"][0]["state"] != "running":
                return session
            time.sleep(0.05)
        self.fail("the research run did not finish")

    def spend(self):
        with LibraryRepository(self.path, readonly=True) as repo:
            return [dict(r) for r in repo.connection.execute(
                "SELECT state, usage_source, spent_micros FROM learn_spend ORDER BY created_at").fetchall()]

    def evidence_session(self, client):
        """A session with two fetched extracts; only page A may be shared with Sarvam."""
        session = self.start(client)
        base = f"/api/v1/research/{session['id']}"
        a = client.post(f"{base}/resources", json={"url": PAGE_A, "item_id": self.anchor}).json()
        b = client.post(f"{base}/resources", json={"url": PAGE_B}).json()
        session = self.grant(client, client.get(base).json(), ("fetch_exact_url", a["id"]), ("save_evidence", a["id"]),
                             ("fetch_exact_url", b["id"]), ("save_evidence", b["id"]))
        self.assertEqual(client.post(f"{base}/fetches", json={"resource_ids": [a["id"], b["id"]]}).status_code, 200)
        session = self.grant(client, client.get(base).json(), ("disclose_evidence_to_model", a["id"]),
                             ("disclose_search_query", None), ("save_report", None))
        return session, base


class SuggestTests(ResearchAICase):
    def test_saved_links_without_sharing_and_sarvam_web_pages_only_once_shared(self):
        web = {"sources": [{"url": "https://www.rfc-editor.org/rfc/rfc9110", "title": "HTTP Semantics", "reason": "spec"},
                           {"url": "http://insecure.example.com/x", "title": "plain http"},
                           {"url": "https://docs.example.org/retries", "title": "already a saved link"},
                           {"url": "not a url"}]}
        client = self.research_client(Script(reply(web)))
        session = self.start(client)
        base = f"/api/v1/research/{session['id']}"
        # Not shared: only the saved post's own links, and no Sarvam request.
        self.assertEqual(client.post(f"{base}/suggestions").status_code, 200)
        session = self.wait(client, session["id"])
        self.assertEqual((session["runs"][0]["state"], session["runs"][0]["summary"]),
                         ("done", {"saved_links": 2, "github_files": 0, "web": 0, "web_skipped": "not_shared"}))
        self.assertEqual(sorted(s["url"] for s in session["suggestions"]), ["https://docs.example.org/limits", PAGE_A])
        self.assertEqual((len(self.script.requests), self.spend()), (0, []))
        # Shared: Sarvam proposes pages; only valid, new https URLs are kept, labelled as web suggestions.
        session = self.grant(client, session, ("disclose_search_query", None))
        client.post(f"{base}/suggestions")
        session = self.wait(client, session["id"])
        self.assertEqual(session["runs"][0]["summary"], {"saved_links": 0, "github_files": 0, "web": 1, "sarvam_calls": 1,
                                                         "visible_chars": len(json.dumps(web)), "output_tokens": 50,
                                                         "reasoning_tokens": 20})
        self.assertEqual([(s["kind"], s["url"]) for s in session["suggestions"] if s["kind"] == "web"],
                         [("web", "https://www.rfc-editor.org/rfc/rfc9110")])
        body = self.script.body()
        sent = body["messages"][1]["content"]
        # Found live: sarvam-105b's reasoning counts toward max_tokens and used up a 1,500-token budget (the answer
        # was cut off), and the account refuses "none". On a ~8k-token research input "low" reasoning then used
        # 4,095 of Starter's 4,096 tokens, so research asks for a larger per-call limit than Learn's default.
        self.assertEqual(sarvam.call_limit(self.key_file), 4096)
        self.assertEqual((body["reasoning_effort"], body["max_tokens"]), (sarvam.REASONING_EFFORT, 12288))
        self.assertIn(QUESTION, sent)
        self.assertIn("retry policies", sent)
        self.assertNotIn(self.post_text, sent)                           # another saved post is never sent
        self.assertEqual([(s["state"], s["usage_source"]) for s in self.spend()], [("settled", "reported")])
        # A suggestion is only a proposal: nothing was fetched, and adding it creates an unapproved resource.
        self.assertEqual(self.fetched, [])
        added = client.post(f"{base}/resources", json={"url": "https://www.rfc-editor.org/rfc/rfc9110"})
        self.assertEqual(added.status_code, 200, added.text)
        session = client.get(base).json()
        self.assertTrue(next(s for s in session["suggestions"] if s["kind"] == "web")["added"])
        self.assertFalse(any(p["resource_id"] == added.json()["id"] for p in session["permissions"]))


class ReportTests(ResearchAICase):
    def test_report_cites_only_shared_evidence_and_unmatched_quotes_are_never_supported(self):
        output = {"answer": "Retries back off exponentially and stop after five attempts.",
                  "findings": [
                      {"claim": "Waits double from 100 ms.", "assessment": "supported",
                       "citations": [{"source": "S1", "quote": "The client waits 100 ms, then 200 ms, then 400 ms."}]},
                      {"claim": "Retries are 70% faster.", "assessment": "supported",
                       "citations": [{"source": "S1", "quote": "retries are seventy percent faster"}]},
                      {"claim": "Uses a circuit breaker.", "assessment": "qualified",
                       "citations": [{"source": "S2", "quote": "PRIVATE-B-ONLY"}]}],
                  "limitations": ["Only one documentation page was examined."],
                  "uncertainties": ["Behaviour under load is not described."],
                  "follow_up": ["Read the client's source for the exact backoff cap."]}
        client = self.research_client(Script(reply(output), reply(output)))
        session, base = self.evidence_session(client)
        self.assertEqual(client.post(f"{base}/report/sarvam").status_code, 200)
        session = self.wait(client, session["id"])
        run = session["runs"][0]
        self.assertEqual((run["state"], run["summary"]["report_number"], run["summary"]["sources"],
                          run["summary"]["supported"], run["summary"]["insufficient"], run["summary"]["dropped_citations"]),
                         ("done", 1, 1, 1, 2, 2))
        sent = self.script.body()["messages"][1]["content"]
        self.assertIn("exponential backoff with jitter", sent)
        self.assertNotIn("PRIVATE-B-ONLY", sent)                         # page B was not approved for sharing
        assessments = client.get(f"{base}/assessments").json()["assessments"]
        by_claim = {a["claim"]: a for a in assessments}
        good = by_claim["Waits double from 100 ms."]
        self.assertEqual((good["label"], good["author"], good["fake"], len(good["citations"])),
                         ("supported", "model", False, 1))
        start, end = good["citations"][0]["start"], good["citations"][0]["end"]
        self.assertEqual(TEXT_A[start:end], "The client waits 100 ms, then 200 ms, then 400 ms.")
        self.assertEqual((by_claim["Retries are 70% faster."]["label"], by_claim["Retries are 70% faster."]["citations"]),
                         ("insufficient", []))
        self.assertIn("none of its quotes matched", by_claim["Retries are 70% faster."]["note"])
        self.assertEqual(by_claim["Uses a circuit breaker."]["label"], "insufficient")
        report = client.get(f"{base}/report").json()
        first = report["versions"][0]
        self.assertEqual((first["author"], first["fake"], first["review"]), ("model", False, None))
        body = first["body"]
        # Structured Markdown rendered in the app: sections, one heading per finding, its label and the exact quote.
        for heading in ("## Answer", "## Findings", "### 1. Waits double from 100 ms.", "## Limitations",
                        "## Uncertainties", "## Follow-up questions", "## Sources examined"):
            self.assertIn(f"\n{heading}\n" if not heading.startswith("## Answer") else heading, body)
        self.assertIn("**Supported** · Sources: S1\n\n> “The client waits 100 ms, then 200 ms, then 400 ms.”\n> — S1,", body)
        self.assertIn("**Insufficient evidence** · No matching quote", body)
        self.assertIn("- **S1** Invented page — " + PAGE_A, body)
        self.assertIn(PAGE_A, first["body"])
        self.assertNotIn(PAGE_B, first["body"])
        self.assertIn("2 citation(s) that did not match were removed", first["body"])
        # A second run appends version 2; version 1 is unchanged.
        client.post(f"{base}/report/sarvam")
        self.wait(client, session["id"])
        report = client.get(f"{base}/report").json()
        self.assertEqual([v["number"] for v in report["versions"]], [1, 2])
        self.assertEqual(report["versions"][0]["body"], first["body"])
        self.assertEqual([s["usage_source"] for s in self.spend()], ["reported", "reported"])

    def test_refusals_happen_before_anything_is_sent(self):
        client = self.research_client(Script())
        session = self.start(client)
        base = f"/api/v1/research/{session['id']}"
        self.error(client.post(f"{base}/report/sarvam"), 403, "permission_required")
        session = self.grant(client, session, ("disclose_search_query", None), ("save_report", None))
        self.error(client.post(f"{base}/report/sarvam"), 409, "no_shareable_evidence")
        self.key_file.write_text(f"SARVAM_API_KEY={'x' * 20}\n")              # retention not confirmed
        self.error(client.post(f"{base}/suggestions"), 409, "learn_retention_unconfirmed")
        self.assertEqual((self.script.requests, self.spend()), ([], []))
        self.key_file.write_text(f"SARVAM_API_KEY={'x' * 20}\nSARVAM_DATA_RETENTION=none\nSARVAM_TRAINING=opted_out\n")
        self.error(self.research_client(owner="bob").post(f"{base}/suggestions"), 404, "not_found")

    def test_failures_and_cut_off_answers_save_nothing_and_settle_honestly(self):
        # A cut that produced no visible text (the call's whole budget went to reasoning) is not repeated.
        client = self.research_client(Script(500, cut_at_limit("")))
        session, base = self.evidence_session(client)
        client.post(f"{base}/report/sarvam")
        session = self.wait(client, session["id"])
        self.assertEqual((session["runs"][0]["state"], session["runs"][0]["error"]), ("failed", "provider_error"))
        client.post(f"{base}/report/sarvam")
        session = self.wait(client, session["id"])
        run = session["runs"][0]
        self.assertEqual((run["state"], run["error"]), ("failed", "answer_cut_off"))
        self.assertEqual((run["summary"]["sarvam_calls"], run["summary"]["visible_chars"],
                          run["summary"]["output_tokens"], run["summary"]["reasoning_tokens"]), (1, 0, 4096, 300))
        self.assertEqual(client.get(f"{base}/report").json()["versions"], [])
        self.assertEqual(client.get(f"{base}/assessments").json()["assessments"], [])
        # Settled honestly: the 500 at the worst case; the cut-off call on the usage reported after its finish.
        self.assertEqual([(s["state"], s["usage_source"]) for s in self.spend()],
                         [("settled", "worst_case"), ("settled", "reported")])

    def test_a_reply_cut_off_at_the_output_limit_is_continued_into_one_report(self):
        output = json.dumps({"answer": "Retries back off exponentially.",
                             "findings": [{"claim": "Waits double from 100 ms.", "assessment": "supported",
                                           "citations": [{"source": "S1",
                                                          "quote": "The client waits 100 ms, then 200 ms, then 400 ms."}]}],
                             "limitations": [], "uncertainties": [], "follow_up": []})
        cut = 70
        client = self.research_client(Script(cut_at_limit(output[:cut]), answer(output[cut:])))
        session, base = self.evidence_session(client)
        client.post(f"{base}/report/sarvam")
        run = self.wait(client, session["id"])["runs"][0]
        self.assertEqual((run["state"], run["summary"]["sarvam_calls"], run["summary"]["supported"]), ("done", 2, 1))
        follow = self.script.body(1)["messages"]
        self.assertEqual((follow[-2]["role"], follow[-2]["content"]), ("assistant", output[:cut]))
        self.assertIn("cut off", follow[-1]["content"])                 # Learn's continuation instruction
        self.assertEqual([v["number"] for v in client.get(f"{base}/report").json()["versions"]], [1])
        self.assertEqual([s["usage_source"] for s in self.spend()], ["reported", "reported"])

    def test_one_step_per_session_and_a_restart_marks_it_interrupted(self):
        gate = threading.Event()

        def slow(request):
            gate.wait(10)
            return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=reply({"sources": []}))
        client = self.research_client(slow)
        session = self.grant(client, self.start(client), ("disclose_search_query", None))
        base = f"/api/v1/research/{session['id']}"
        self.assertEqual(client.post(f"{base}/suggestions").status_code, 200)
        self.error(client.post(f"{base}/suggestions"), 409, "run_in_progress")
        gate.set()
        self.assertEqual(self.wait(client, session["id"])["runs"][0]["state"], "done")
        # A run left "running" by a crash: no thread owns it, so it reads (and is recovered) as interrupted.
        with LibraryRepository(self.path) as repo:
            repo.connection.execute("INSERT INTO research_runs (owner_id, id, session_id, kind, state, created_at) "
                                    "VALUES ('alice', ?, ?, 'report', 'running', '2026-11-03T00:00:00.000000Z')",
                                    ("f" * 32, session["id"]))
        restarted = self.research_client()
        run = next(r for r in restarted.get(base).json()["runs"] if r["id"] == "f" * 32)
        self.assertEqual((run["state"], run["error"]), ("interrupted", "app_restarted"))
        from chitragupta.research import assist
        service = restarted.app.state.service                            # what start_background does at startup
        with service.write_lock, LibraryRepository(self.path) as repo, repo.transaction():
            assist.recover(repo, service.research_ai.active_runs())
        with LibraryRepository(self.path, readonly=True) as repo:
            self.assertEqual(repo.connection.execute("SELECT state FROM research_runs WHERE id=?", ("f" * 32,)).fetchone()[0],
                             "interrupted")

    def test_a_stop_signal_ends_only_the_runs_in_flight_never_later_ones(self):
        gate, entered = threading.Event(), threading.Event()

        def answer_when_released(request):
            entered.set()
            gate.wait(10)
            return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=reply({"sources": []}))
        client = self.research_client(answer_when_released)
        first = self.grant(client, self.start(client), ("disclose_search_query", None))
        self.assertEqual(client.post(f"/api/v1/research/{first['id']}/suggestions").status_code, 200)
        self.assertTrue(entered.wait(10))
        client.app.state.service.research_ai.stop_all()            # shutdown/erasure signal while one call is open
        second = self.start(client, question="A second, later question?")
        self.assertEqual(client.post(f"/api/v1/research/{second['id']}/suggestions").status_code, 200)
        gate.set()
        self.assertEqual(self.wait(client, second["id"])["runs"][0]["state"], "done")
        client.app.state.service.research_ai.join()
        # The stopped call was charged; its step reads as interrupted (never as a Sarvam error).
        run = client.get(f"/api/v1/research/{first['id']}").json()["runs"][0]
        self.assertEqual((run["state"], run["error"]), ("interrupted", "app_restarted"))
        self.assertTrue(all(s["state"] == "settled" for s in self.spend()))

    def test_sessions_survive_a_new_app_and_erasure_removes_runs_and_suggestions(self):
        client = self.research_client(Script())
        session = self.start(client)
        client.post(f"/api/v1/research/{session['id']}/suggestions")
        self.wait(client, session["id"])
        again = self.research_client()
        listed = again.get("/api/v1/research", params={"anchor_item_id": self.anchor})
        self.assertEqual(listed.status_code, 200, listed.text)
        listed = listed.json()["sessions"]
        self.assertEqual([(s["id"], s["anchor_item_id"]) for s in listed], [(session["id"], self.anchor)])
        view = again.get(f"/api/v1/research/{session['id']}").json()
        self.assertEqual((view["anchor"]["source"], len(view["suggestions"])), ("x", 2))
        erased = again.post("/api/v1/erasure", json={"confirmation": "erase my library"})
        self.assertEqual(erased.status_code, 200, erased.text)
        with LibraryRepository(self.path, readonly=True) as repo:
            for table in ("research_runs", "research_suggestions", "research_sessions"):
                self.assertEqual(repo.connection.execute(f"SELECT count(*) FROM {table}").fetchone()[0], 0, table)


class FileChoiceTests(unittest.TestCase):
    """Found live (D-75): the repository's own name in the question matched half its paths (test helpers were
    proposed), and "batching" did not match batch.py, so the batching code was missed."""

    def test_the_repository_name_is_not_a_topic_word_and_tests_rank_after_code(self):
        paths = [(p, 1000) for p in ("README.md", "tests/tiny_llm_base.py", "tests_refsol/tiny_llm_base.py",
                                     "src/tiny_llm/batch.py", "src/tiny_llm/kv_cache.py", "src/tiny_llm/attention.py",
                                     "book/src/week3-01-continuous-batching.md", "tests/test_kv_cache.py")]
        chosen = inspect.research_choice(paths, "How does tiny-llm implement the KV cache and continuous batching?",
                                         "skyzh/tiny-llm", 4)
        self.assertEqual(chosen[:3], ["book/src/week3-01-continuous-batching.md", "src/tiny_llm/batch.py",
                                      "src/tiny_llm/kv_cache.py"])
        self.assertEqual(chosen[3:], ["tests/test_kv_cache.py"])     # a relevant test, after the code it tests
        self.assertNotIn("tests/tiny_llm_base.py", chosen)


class ReportFormatTests(unittest.TestCase):
    def test_model_text_cannot_add_its_own_structure_and_numbers_survive(self):
        from chitragupta.research import assist
        source = {"id": "e" * 32, "label": "S1", "title": "## Page", "url": "https://x.example/p",
                  "retrieved_at": "2026-11-03T00:00:00Z", "partial": True, "text": "2026 results were measured twice."}
        result = assist.validate_report(json.dumps({
            "answer": "> injected quote\n## injected heading",
            "findings": [{"claim": "## Fake heading\nsecond line", "assessment": "supported",
                          "citations": [{"source": "S1", "quote": "results were\nmeasured thrice"}]},
                         {"claim": "2026 results were measured twice.", "assessment": "supported",
                          "citations": [{"source": "S1", "quote": "2026 results were measured"}]}],
            "limitations": ["- nested bullet"]}), [source])
        body = assist.compose_body(result, [source], "sarvam-105b")
        lines = body.splitlines()
        self.assertEqual([l for l in lines if l.startswith("#")],
                         ["## Answer", "## Findings", "### 1. Fake heading second line",
                          "### 2. 2026 results were measured twice.", "## Limitations", "## Uncertainties",
                          "## Follow-up questions", "## Sources examined"])
        self.assertIn("injected quote ## injected heading", body)          # one plain line, no structure
        self.assertIn("- nested bullet", body)
        self.assertIn("**Insufficient evidence** · No matching quote", body)   # one word differs from the source
        self.assertIn("> “2026 results were measured”", body)
        self.assertIn("only the first part was given to Sarvam", body)

    def test_a_quote_matches_its_source_regardless_of_line_breaks_and_indentation_only(self):
        # Found live (D-75): every quote from code and Markdown sources was dropped, because a quoted span crossing
        # lines or indentation comes back with single spaces. The citation still records the exact source span.
        from chitragupta.research import assist
        code = "class Cache:\n    def update_and_fetch(\n        self,\n        key: mx.array,\n    ) -> tuple:\n        pass\n"
        source = {"id": "e" * 32, "label": "S1", "title": None, "url": "https://raw.example/kv_cache.py",
                  "retrieved_at": "2026-11-03T00:00:00Z", "partial": False, "text": code}
        cites = [{"source": "S1", "quote": "def update_and_fetch( self, key: mx.array, ) -> tuple:"},
                 {"source": "S1", "quote": "def update_and_fetch(self, key: mx.array)"},       # changed: dropped
                 {"source": "S1", "quote": "  \n  \t  "}]                                       # blank: dropped
        result = assist.validate_report(json.dumps({"answer": "a", "findings": [
            {"claim": "The cache exposes update_and_fetch.", "assessment": "supported", "citations": cites}]}), [source])
        [citation] = result["findings"][0]["citations"]
        self.assertEqual(code[citation["start"]:citation["end"]], citation["quote"])
        self.assertEqual(citation["quote"], "def update_and_fetch(\n        self,\n        key: mx.array,\n    ) -> tuple:")
        self.assertEqual((result["findings"][0]["label"], result["dropped"]), ("supported", 2))
        body = assist.compose_body(result, [source], "sarvam-105b")
        self.assertIn("> “def update_and_fetch( self, key: mx.array, ) -> tuple:”", body)
        self.assertIn("- **S1** kv_cache.py — https://raw.example/kv_cache.py", body)   # untitled file: its name


class RepositoryResearchTests(GitHubCase):
    def test_a_saved_repository_anchors_research_and_files_are_proposed_at_one_commit(self):
        client = self.github_client()
        self.sync_now(client)
        service = client.app.state.service
        service.research_ai.github_client_factory = service.github.learn_client_factory
        found = client.get("/api/v1/library-map/search", params={"q": "agentkit"}).json()
        repo_id = next(i["item"]["id"] for i in found["items"] if i["item"]["source"] == "github")
        session = client.post("/api/v1/research", json={"question": "How does the planner split a goal?",
                                                        "anchor_item_id": repo_id,
                                                        "client_operation_id": "research-repo-0001"})
        self.assertEqual(session.status_code, 200, session.text)
        session = session.json()
        before = len(self.gh.requests)
        self.assertEqual(client.post(f"/api/v1/research/{session['id']}/suggestions").status_code, 200)
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            view = client.get(f"/api/v1/research/{session['id']}").json()
            if view["runs"] and view["runs"][0]["state"] != "running":
                break
            time.sleep(0.05)
        self.assertEqual((view["anchor"]["source"], view["runs"][0]["state"]), ("github", "done"), view["runs"])
        files = [s for s in view["suggestions"] if s["kind"] == "github_file"]
        self.assertTrue(files, view["runs"][0])
        self.assertTrue(all(s["url"].startswith(f"https://raw.githubusercontent.com/octo/agentkit/{COMMIT}/")
                            for s in files))
        self.assertIn(f"https://raw.githubusercontent.com/octo/agentkit/{COMMIT}/src/planner.py",
                      [s["url"] for s in files])
        self.assertLessEqual(len(self.gh.requests) - before, 2)          # the commit and the file list only
        self.assertFalse(any("/contents/" in p for p in self.gh.paths()[before:]))   # nothing read
