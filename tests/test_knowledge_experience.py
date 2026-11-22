"""D-82 behavior over disposable SQLite and the real API; invented sources only."""
from tests.test_knowledge_graph import GraphCase
import threading
import unittest
from unittest.mock import Mock, patch
import json
import httpx
from chitragupta.knowledge import briefs, experience
from chitragupta.learn import sarvam
from chitragupta.learning.providers import Secret
from chitragupta.library import LibraryRepository
from tests.test_learn import KEY
from tests.test_learn import Script, answer
from tests.test_research_investigate import InvestigateCase
from tests.test_knowledge_graph import completion
from tests.test_learning_api import LearningDatabaseCase
from chitragupta.organize.runner import Organizer


class ResearchSelectionTests(GraphCase):
    def test_withheld_pair_cannot_consume_only_slot(self):
        client = self.build()
        anchor, withheld, useful = sorted(self.ids)[:3]
        self.feedback(client, "edge", anchor, useful, action="confirmed")
        with LibraryRepository(self.path) as repo, repo.transaction():
            a, b = experience.pair_sources(repo, "alice", anchor, withheld)
            repo._batch([("INSERT INTO knowledge_relations VALUES (?,?,?,?,?,?,?,?)",
                          ("alice", anchor, withheld, a.ref.revision, b.ref.revision,
                           json.dumps(experience.validate({}, a, b)), "controlled", "test"))])
            result = experience.neighborhood(repo, "alice", anchor, limit=1)
        self.assertEqual([r["b"] for r in result["relations"]], [useful])
        self.assertEqual(result["candidates"], [])

    def test_default_neighborhood_starts_with_a_current_owner_connection(self):
        client = self.build()
        # Keep the first-by-ID source isolated: the default should surface a
        # current explainable connection instead of an arbitrary empty anchor.
        a, b = sorted(self.ids)[-2:]
        self.feedback(client, "edge", a, b, action="corrected", relation="related")
        data = client.get("/api/v1/knowledge/neighborhood").json()
        self.assertIn(data["anchor"], (a, b))
        self.assertTrue(any(r["body"]["origin"] == "owner" for r in data["relations"]))

    def test_optional_engine_failure_keeps_existing_owner_graph_context(self):
        from chitragupta.knowledge import context
        from chitragupta.contracts import SafeError
        client=self.build()
        a,b=self.ids[:2]
        self.feedback(client,"edge",a,b,action="confirmed")
        with LibraryRepository(self.path,readonly=True) as repo:
            with patch("chitragupta.knowledge.experience.graph_context",side_effect=SafeError("embeddings_unavailable")):
                _,via=context.graph_expand(repo,"alice",[],[a])
        self.assertIn(b,via)

    def test_removal_during_local_retrieval_prevents_model_dispatch(self):
        client = self.build()
        a,b = sorted(self.ids[:2])
        calls = []
        def model(request):
            calls.append(request)
            return httpx.Response(200,json=completion({"status":"insufficient","relation":"related","sentence":"No link",
                "quote_a":"","quote_b":"","contribution_a":"","contribution_b":""}))
        client.app.state.service.knowledge.provider_factory = lambda: sarvam.SarvamChat(Secret(KEY),transport=httpx.MockTransport(model))
        def changed(*args,**kwargs):
            with LibraryRepository(self.path) as repo: repo.set_removed("alice",b,True)
            return {"context":"synthetic local retrieval completed after removal","records":{}}
        with patch("chitragupta.knowledge.engines.local_context",side_effect=changed):
            result=client.post(f"/api/v1/knowledge/relations/{a}/{b}")
        self.assertIn(result.status_code,(404,409))
        self.assertEqual(calls,[])
        self.assertEqual(self.rows("SELECT count(*) n FROM learn_spend")[0]["n"],0)
        # A source can also disappear between proposal and semantic review. Do not
        # disclose the quotes a second time; retain the first settled charge once.
        with LibraryRepository(self.path) as repo:
            repo.set_removed("alice",b,False)
            sa,sb=experience.pair_sources(repo,"alice",a,b)
        def removed_after_proposal(request):
            calls.append(request)
            with LibraryRepository(self.path) as repo: repo.set_removed("alice",b,True)
            return httpx.Response(200,json=completion({"status":"supported","relation":"related",
                "sentence":"Both sources describe pod health checks.","quote_a":sa.text,"quote_b":sb.text,
                "contribution_a":"One check","contribution_b":"Another check"}))
        client.app.state.service.knowledge.provider_factory=lambda:sarvam.SarvamChat(Secret(KEY),transport=httpx.MockTransport(removed_after_proposal))
        result=client.post(f"/api/v1/knowledge/relations/{a}/{b}")
        self.assertIn(result.status_code,(404,409))
        self.assertEqual(len(calls),1)
        self.assertEqual(self.rows("SELECT count(*) n FROM learn_spend")[0]["n"],1)

    def test_draft_carries_ordered_revisions_without_dispatch_and_rejects_stale_input(self):
        client = self.build()
        sources = []
        for item in self.ids[:2]:
            brief = client.get(f"/api/v1/items/{item}/brief")
            self.assertEqual(brief.status_code, 200, brief.text)
            sources.append({"item_id": item, "revision": brief.json()["revision"]})
        body = {"question": "When should traffic stop before restarting?", "anchor_item_id": self.ids[0],
                "sources": sources, "client_operation_id": "d82-research-draft-01"}
        made = client.post("/api/v1/research", json=body)
        self.assertEqual(made.status_code, 200, made.text)
        data = made.json()
        self.assertEqual([s["item_id"] for s in data["sources"]], self.ids[:2])
        self.assertTrue(all(s["current"] for s in data["sources"]))
        self.assertEqual(data["fetches"], [])
        self.assertIsNone(data["investigation"])
        self.assertEqual(client.post("/api/v1/research", json=body).json()["id"], data["id"])
        altered = body | {"sources": sources[::-1]}
        self.assertEqual(client.post("/api/v1/research", json=altered).status_code, 409)
        stale = body | {"client_operation_id": "d82-research-draft-02",
                        "sources": [sources[0] | {"revision": "0" * 32}]}
        self.assertEqual(client.post("/api/v1/research", json=stale).status_code, 409)
        other = self.client(owner="bob")
        self.assertEqual(other.get(f"/api/v1/items/{self.ids[0]}/brief").status_code, 404)
        from chitragupta.research import sessions
        from chitragupta.contracts import SafeError
        with LibraryRepository(self.path) as repo:
            repo.set_removed("alice", self.ids[1], True)
            self.assertFalse(sessions.source_refs(repo, "alice", data["id"])[1]["current"])
            with self.assertRaises(SafeError) as stopped:
                sessions.selected_context(repo, "alice", data["id"])
            self.assertEqual(stopped.exception.code, "stale_input")

    def test_supported_relation_has_two_quotes_caches_and_rejection_survives_refresh(self):
        client = self.build()
        a, b = sorted(self.ids[:2])
        with LibraryRepository(self.path, readonly=True) as repo:
            sa, sb = experience.pair_sources(repo, "alice", a, b)
        proposed = {"status": "supported", "relation": "related",
                    "sentence": "The two posts distinguish stopping traffic from restarting unhealthy pods.",
                    "quote_a": sa.text, "quote_b": sb.text,
                    "contribution_a": "Describes one health-check behavior.", "contribution_b": "Describes the other behavior."}
        replies = [proposed, {"supports": True}]
        requests = []
        def model(request):
            requests.append(request)
            reply = replies.pop(0)
            if "status" in reply:
                schema = json.loads(request.content)["response_format"]["json_schema"]["schema"]
                # Reproduces the observed live label: valid evidence, but an unconstrained
                # model invents a relation name the application cannot accept.
                constrained = schema["properties"]["relation"].get("enum", [])
                reply = reply | {"relation": "same_idea" if "same_idea" in constrained else "same_mechanism"}
            return httpx.Response(200, json=completion(reply))
        client.app.state.service.knowledge.provider_factory = lambda: sarvam.SarvamChat(
            Secret(KEY), transport=httpx.MockTransport(model))
        url = f"/api/v1/knowledge/relations/{a}/{b}"
        result = client.post(url)
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json()["body"]["status"], "supported")
        self.assertEqual(client.post(url).json(), result.json())
        self.assertEqual(len(requests), 2)
        self.feedback(client,"edge",a,b,action="corrected",relation="uses")
        corrected=client.post(url)
        self.assertEqual(corrected.status_code,200,corrected.text)
        self.assertEqual(corrected.json()["body"]["relation"],"uses")
        self.assertEqual(corrected.json()["body"]["origin"],"owner")
        self.assertEqual(len(requests),2)
        data = client.get(f"/api/v1/knowledge/neighborhood?item_id={a}").json()
        self.assertEqual(len(data["relations"]), 1)
        with LibraryRepository(self.path, readonly=True) as repo:
            via = experience.graph_context(repo, "alice", [a])
        self.assertIn(b, via)  # real GraphRAG retrieved the validated relation's text units
        self.assertEqual(via[b],"uses (owner)")
        followup = Script(answer("These saved sources distinguish traffic gating from process restarts [L1]."))
        client.app.state.service.learn.provider_factory = lambda: sarvam.SarvamChat(
            Secret(KEY), transport=httpx.MockTransport(followup))
        _, events = self.ask(client, "How do the two health checks differ?", item=a)
        self.assertEqual(events[-1]["answer"]["state"], "complete")
        self.assertIn(b, {c["item_id"] for c in events[-1]["answer"]["context"]})
        self.assertIn("<saved_context>", json.loads(followup.requests[0].content)["messages"][0]["content"])
        self.feedback(client, "edge", a, b, action="rejected")
        self.assertEqual(client.get(f"/api/v1/knowledge/neighborhood?item_id={a}").json()["relations"], [])
        self.assertEqual(client.post(url).status_code, 409)
        self.assertEqual(len(requests), 2)

    def test_narrower_claim_must_pass_second_semantic_check(self):
        client = self.build()
        a, b = sorted(self.ids[:2])
        with LibraryRepository(self.path, readonly=True) as repo:
            sa, sb = experience.pair_sources(repo, "alice", a, b)
        proposal = {"status":"supported","relation":"uses","sentence":"One probe causes the other.",
                    "quote_a":sa.text,"quote_b":sb.text,"contribution_a":"Traffic","contribution_b":"Restarts"}
        replies = [proposal, {"supports":False,"complementary":True},
                   proposal | {"relation":"related"}, {"supports":False,"complementary":True}]
        def model(request):
            return httpx.Response(200,json=completion(replies.pop(0)))
        client.app.state.service.knowledge.provider_factory = lambda: sarvam.SarvamChat(Secret(KEY),transport=httpx.MockTransport(model))
        response = client.post(f"/api/v1/knowledge/relations/{a}/{b}")
        self.assertEqual(response.json()["body"]["status"], "insufficient")
        self.assertEqual(replies, [])
        self.assertEqual(self.rows("SELECT count(*) n FROM learn_spend")[0]["n"], 4)

    def test_valid_quotes_do_not_justify_a_misleading_relation(self):
        client = self.build()
        a, b = sorted((self.ids[0], self.ids[4]))
        with LibraryRepository(self.path, readonly=True) as repo:
            sa, sb = experience.pair_sources(repo, "alice", a, b)
        replies = [{"status": "supported", "relation": "uses", "sentence": "Readiness probes use lemon cake.",
                    "quote_a": sa.text, "quote_b": sb.text, "contribution_a": "Probe", "contribution_b": "Cake"},
                   {"supports": False}]
        requests = []
        def model(request):
            requests.append(request)
            return httpx.Response(200, json=completion(replies.pop(0)))
        client.app.state.service.knowledge.provider_factory = lambda: sarvam.SarvamChat(
            Secret(KEY), transport=httpx.MockTransport(model))
        url = f"/api/v1/knowledge/relations/{a}/{b}"
        result = client.post(url)
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json()["body"]["status"], "insufficient")
        self.assertEqual(client.post(url).json(), result.json())
        self.assertEqual(len(requests), 2)
        self.assertEqual(client.get(f"/api/v1/knowledge/neighborhood?item_id={a}").json()["relations"], [])


class SchedulingTests(unittest.TestCase):
    def test_owner_job_is_claimed_between_index_batches(self):
        runner = Organizer.__new__(Organizer)
        runner.service = Mock()
        runner.service.settings.owner_id = "alice"
        runner._write = lambda action, cancel: action(None)
        runner._claim = Mock(side_effect=[None, {"kind": "decide", "id": "j"}, None])
        order = []
        runner._index = Mock(side_effect=lambda *args: order.append("index") or (len(order) == 1))
        runner._decide = Mock(side_effect=lambda *args: order.append("owner job"))
        runner._loop(threading.Event())
        self.assertEqual(order, ["index", "owner job", "index"])


class AssignmentBudgetTests(LearningDatabaseCase):
    def test_shared_eight_rupee_ceiling_counts_other_providers_and_open_holds(self):
        from chitragupta.learn import conversations
        from chitragupta.contracts import SafeError
        from scripts.d82.check import enforce_assignment_cap, accounting
        original = conversations.reserve_micros
        self.addCleanup(setattr, conversations, "reserve_micros", original)
        enforce_assignment_cap()
        with LibraryRepository(self.path) as repo:
            with repo.transaction():
                conversations.reserve_micros(repo, "alice", 7_000_000)
                conversations.reserve_micros(repo, "alice", 1_000_000, provider="other-provider")
                with self.assertRaises(SafeError) as cap:
                    conversations.reserve_micros(repo, "alice", 1)
                self.assertEqual(cap.exception.code, "budget_exhausted")
                self.assertEqual(accounting(repo)["outstanding_micros"], 8_000_000)

    def test_readme_quotes_are_exact_raw_revision_text_and_metadata_is_not_a_readme(self):
        from scripts.d82.check import prepare, OWNER
        from chitragupta.github import store as github
        path, ids = prepare(self.root / "readme")
        original = "# Cache\n\nUse [cache keys](https://example.invalid/keys) to avoid stale answers.\n\n## Usage\nCall `cache.put()` with the document digest."
        with LibraryRepository(path) as repo:
            row = github.repo_row(repo, OWNER, ids["repo"])
            revision = github.revision_row(repo, OWNER, row["current_revision_id"])
            metadata = json.loads(revision["metadata_json"])
            with repo.transaction():
                github.save_revision(repo, OWNER, ids["repo"], metadata,
                    {"state": "present", "path": "README.md", "sha": "a"*40, "text": original, "truncated": False}, pushed=None)
            brief = briefs.read(repo, OWNER, ids["repo"])
            for span in brief["spans"]:
                self.assertEqual(original[span["start"]:span["end"]], span["quote"])
            with repo.transaction():
                github.save_revision(repo, OWNER, ids["repo"], metadata,
                    {"state": "missing", "path": None, "sha": None, "text": "", "truncated": False}, pushed=None)
            self.assertEqual(briefs.read(repo, OWNER, ids["repo"])["state"], "limited_context")

    def test_late_readme_and_bounded_complementary_reassessment(self):
        from scripts.d82.check import prepare, OWNER
        from chitragupta.github import store as github
        from chitragupta.api import create_app
        from chitragupta.api.settings import Settings
        from chitragupta.knowledge import index
        path, ids = prepare(self.root / "late")
        decisive = "If any dependent write fails, the database transaction rolls back every update."
        original = ("## Distribution\n" + "Supported installation formats are listed here. " * 32 + "\n\n") * 6 + "## Usage\n" + decisive
        with LibraryRepository(path) as repo, repo.transaction():
            row = github.repo_row(repo, OWNER, ids["repo"])
            metadata = json.loads(github.revision_row(repo, OWNER, row["current_revision_id"])["metadata_json"])
            github.save_revision(repo, OWNER, ids["repo"], metadata,
                {"state":"present","path":"README.md","sha":"c"*40,"text":original,"truncated":False}, pushed=None)
            src = briefs.source(repo, OWNER, ids["repo"])
            index.write(repo, OWNER, index.read_texts(repo, OWNER, [src.ref]), None, None)
        calls = []
        def model(request):
            messages = json.loads(request.content)["messages"]
            if len(calls) == 2:
                calls.append("judge")
                return httpx.Response(200, json=completion({"supports": True}))
            docs = json.loads(messages[-1]["content"].split("\nReassess")[0])["sources"]
            quotes = []
            for doc in docs:
                if doc["kind"] == "readme":
                    unit = next(u for u in doc["units"] if decisive in u["text"])
                    self.assertGreater(unit["start"], 6000)
                    self.assertEqual(original[unit["start"]:unit["end"]],unit["text"])
                    quotes.append(decisive)
                else:
                    quotes.append(doc["units"][0]["text"])
            calls.append(docs)
            return httpx.Response(200,json=completion({"status":"supported","relation":"alternative_to" if len(calls)==1 else "related",
                "sentence":"The transfer post needs both changes undone together. The README describes rollback for the dependent writes.",
                "quote_a":quotes[0],"quote_b":quotes[1],"contribution_a":quotes[0],"contribution_b":quotes[1]}))
        knowledge = create_app(settings=Settings(path, OWNER)).state.service.knowledge
        result = experience.generate(knowledge.runs, lambda: sarvam.SarvamChat(Secret(KEY),transport=httpx.MockTransport(model)),
                                     OWNER, ids[0], ids["repo"])
        self.assertEqual(result["body"]["relation"], "related")
        self.assertEqual(len(calls), 3)
        self.assertEqual(calls[0], calls[1])
        side = "a" if result["a"] == ids["repo"] else "b"
        self.assertEqual(result["body"]["start_"+side], original.index(decisive))

    def test_concurrent_brief_reuses_job_and_revision_refreshes(self):
        from concurrent.futures import ThreadPoolExecutor
        from scripts.d82.check import prepare, OWNER, controlled
        from chitragupta.github import store as github
        from chitragupta.api import create_app
        from chitragupta.api.settings import Settings
        path, ids = prepare(self.root / "brief")
        knowledge = create_app(settings=Settings(path, OWNER)).state.service.knowledge
        started, release = threading.Event(), threading.Event()
        calls = []
        def model(request):
            calls.append(1)
            started.set()
            self.assertTrue(release.wait(15))
            return controlled(request)
        factory = lambda: sarvam.SarvamChat(Secret(KEY), transport=httpx.MockTransport(model))
        def generate():
            return briefs.generate(knowledge.runs, factory, OWNER, ids["repo"])
        with patch.dict("os.environ", CHITRAGUPTA_SAVE_BRIEFS="enabled"), ThreadPoolExecutor(1) as pool:
            pending = pool.submit(generate)
            try:
                self.assertTrue(started.wait(15))
                self.assertEqual(generate()["enrichment"], "running")
            finally:
                release.set()
            first = pending.result()
            self.assertEqual(generate(), first)
            self.assertEqual(len(calls), 1)
            with LibraryRepository(path) as repo, repo.transaction():
                row = github.repo_row(repo, OWNER, ids["repo"])
                meta = json.loads(github.revision_row(repo, OWNER, row["current_revision_id"])["metadata_json"])
                github.save_revision(repo, OWNER, ids["repo"], meta, {"state":"present","path":"README.md","sha":"d"*40,
                    "text":"The README describes stronger rollback guarantees for dependent writes.","truncated":False}, pushed=None)
            from chitragupta.contracts import SafeError
            with patch("chitragupta.learn.conversations.reserve_call", side_effect=SafeError("budget_exhausted")):
                with self.assertRaises(SafeError) as exhausted:
                    generate()
                self.assertEqual(exhausted.exception.code, "budget_exhausted")
            self.assertEqual(len(calls), 1)
            fresh = generate()
            self.assertEqual(fresh["enrichment"], "ready")
            self.assertNotEqual(first["revision"], fresh["revision"])
            self.assertIn("stronger rollback", fresh["explanation"]["quote"])
            self.assertEqual(len(calls), 2)

    def test_two_different_health_behaviors_do_not_establish_substitutability(self):
        from chitragupta.knowledge.index import SourceRef, SourceText
        sa = SourceText(SourceRef("post","a","r1"),None,"A readiness probe takes an unhealthy replica out of traffic without restarting its process.")
        sb = SourceText(SourceRef("post","b","r2"),None,"A liveness check restarts a stuck process. Stop routing requests to it while it is unhealthy.")
        raw = {"status":"supported","relation":"alternative_to", "sentence":"These are alternative approaches.",
               "quote_a":sa.text,"quote_b":sb.text,"contribution_a":"Gates traffic","contribution_b":"Restarts"}
        self.assertEqual(experience.validate(raw,sa,sb)["status"],"insufficient")


class TopicRecoveryTests(LearningDatabaseCase):
    def test_actual_fit_failed_refresh_restart_and_erasure_preserve_sources(self):
        import hashlib
        import numpy as np
        from chitragupta.knowledge import topics
        from chitragupta.organize import store
        from chitragupta.organize.embedder import TAG, to_blob
        from scripts.d82.fixtures import POSTS
        from tests.helpers import envelope, record
        raw = json.dumps(envelope(*[record(88200+i, text=t) for i,t in enumerate(POSTS)])).encode()
        with LibraryRepository(self.path) as repo:
            repo.commit_import("alice", raw, hashlib.sha256(raw).hexdigest())
            with repo.transaction():
                for n, (item, revision) in enumerate(store.visible(repo, "alice").items()):
                    v = np.zeros(384, dtype=np.float32); v[n % 2] = 1; v[2] = n * 0.001
                    repo._batch([("INSERT INTO item_vectors VALUES (?,?,?,?,?,?,?)",
                                  ("alice", item, revision, TAG, 384, to_blob(v), "2026-11-21T00:00:00Z"))])
        def read(fn):
            with LibraryRepository(self.path, readonly=True) as repo:
                with repo.snapshot(): return fn(repo)
        def write(fn):
            with LibraryRepository(self.path) as repo:
                with repo.transaction(): return fn(repo)
        self.assertTrue(topics.refresh(read, write, "alice", lambda: False))
        before = read(lambda repo: topics.published(repo, "alice"))
        self.assertTrue(before["topics"])
        # A routine addition uses actual BERTopic.transform against published centroids.
        addition = json.dumps(envelope(record(88999, text="New saved note about health probes and traffic"))).encode()
        with LibraryRepository(self.path) as repo:
            repo.commit_import("alice", addition, hashlib.sha256(addition).hexdigest())
            live = store.visible(repo, "alice")
            item = repo._batch([("SELECT id FROM items WHERE owner_id=? AND namespace='x' AND external_id=?",
                                 ("alice", str(1000000000000088999)))])[0][0][0]
            v = np.zeros(384, dtype=np.float32); v[0] = 1
            with repo.transaction():
                repo._batch([("INSERT INTO item_vectors VALUES (?,?,?,?,?,?,?)",
                              ("alice", item, live[item], TAG, 384, to_blob(v), "2026-11-21T00:00:00Z"))])
        self.assertTrue(topics.refresh(read, write, "alice", lambda: False))
        after = read(lambda repo: topics.published(repo, "alice"))
        self.assertEqual([t["id"] for t in before["topics"]], [t["id"] for t in after["topics"]])
        self.assertTrue(any(item in {m["item_id"] for m in t["members"]} for t in after["topics"]))
        before = after
        original_sources = read(lambda repo: len(store.visible(repo, "alice")))
        # A new configuration can fail in the separate worker. The old generation remains published
        # after opening a fresh repository, just as after an interrupted service restart.
        with patch.dict(topics.CONFIG, {"min_samples": 3}), patch.object(topics, "fit", side_effect=RuntimeError("synthetic interruption")):
            with self.assertRaises(RuntimeError): topics.refresh(read, write, "alice", lambda: False)
        self.assertEqual(read(lambda repo: topics.published(repo, "alice"))["id"], before["id"])
        self.assertEqual(read(lambda repo: len(store.visible(repo, "alice"))), original_sources)
        # Cross-owner isolation, atomic pointer rollback and complete derivative erasure.
        self.assertIsNone(read(lambda repo: topics.published(repo, "bob")))
        with LibraryRepository(self.path) as repo:
            with self.assertRaises(RuntimeError):
                with repo.transaction():
                    repo._batch([("DELETE FROM knowledge_publication WHERE owner_id=?", ("alice",))])
                    raise RuntimeError("synthetic crash before commit")
            self.assertEqual(topics.published(repo, "alice")["id"], before["id"])
            from chitragupta.library import PHRASE
            repo.erase_library("alice", PHRASE)
            self.assertIsNone(topics.published(repo, "alice"))
            self.assertTrue(store.visible(repo, "bob"))


class MultiSourceInvestigationTests(InvestigateCase):
    def test_selected_revisions_reach_planner_and_writer_but_report_cites_examined_evidence(self):
        client = self.setup_run()
        selected = [self.anchor, self.items[0]]
        refs = [{"item_id": i, "revision": client.get(f"/api/v1/items/{i}/brief").json()["revision"]} for i in selected]
        response = client.post("/api/v1/research", json={"question": "How does retry backoff work?",
            "anchor_item_id": selected[0], "sources": refs, "client_operation_id": "d82-multi-investigation"})
        self.assertEqual(response.status_code, 200, response.text)
        session = response.json()
        self.assertEqual(self.steps.requests, [])
        self.assertEqual(self.fetched, [])
        result = client.post(f"/api/v1/research/{session['id']}/investigations",
                             json={"caps": {"searches": 0, "pages": 2, "rounds": 1}})
        self.assertEqual(result.status_code, 200, result.text)
        done = self.finish(client, session["id"])
        self.assertEqual(done["investigation"]["state"], "done")
        for request in self.steps.requests:
            if request["response_format"]["json_schema"]["name"] in ("plan", "write"):
                text = request["messages"][-1]["content"]
                self.assertIn("selected_library_sources", text)
                for ref in refs: self.assertIn(ref["revision"], text)
                self.assertIn("not external verification", text)
        assessments = client.get(f"/api/v1/research/{session['id']}/assessments").json()["assessments"]
        self.assertTrue(assessments)
        for assessment in assessments:
            for cite in assessment["citations"]:
                evidence = client.get(f"/api/v1/research/{session['id']}/evidence/{cite['evidence_id']}").json()
                import hashlib
                quoted = evidence["text"][cite["start"]:cite["end"]]
                self.assertEqual(hashlib.sha256(quoted.encode()).hexdigest(), cite["quote_digest"])
