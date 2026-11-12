"""D-78 steps 3–6: knowledge graph, feedback, graph-aware Learn, discoveries and the learning path.

Real in-process HTTP over SQLite with invented posts, the fake embedder and scripted Sarvam/Prism transports.
Invariants: every concept mention and shared concept is exact source text; the owner's feedback survives rebuilds
and revisions, and a rejected pair is never shown, used as context or proposed again; only changed sources are
reprocessed and removed items lose their edges; discoveries are few and evidence-backed; progress is set only by
the owner (reading or asking never changes it); suggestions cite saved excerpts and are labelled generated;
erasure removes every graph row; other owners see nothing.
"""
import json
import time

import httpx

from chitragupta.ai import prism
from chitragupta.knowledge import graph
from chitragupta.learn import sarvam
from chitragupta.learning.providers import Secret
from chitragupta.library import PHRASE, LibraryRepository
from tests.helpers import envelope, record
from tests.test_learn import KEY, Script, answer
from tests.test_learn_context import ContextCase, PrismScript

POSTS = [
    "kubex readiness probes keep a broken pod out of the service until the health check passes",
    "kubex liveness probes restart a stuck container, while readiness probes stop traffic first",
    "kubex horizontal autoscaler adds pods when CPU stays above the target utilisation",
    "KEDA is an alternative to the horizontal autoscaler that scales deployments on queue length",
    "A recipe for invented lemon cake with too much sugar",
    "Invented lemon cake needs fresh zest and a sugar syrup",
]
TABLES = ("graph_sources", "graph_concepts", "graph_mentions", "graph_edges", "graph_feedback", "graph_discoveries",
          "concept_progress", "recommendation_feedback", "learning_suggestions", "answer_citation_checks",
          "knowledge_explanations")


def completion(payload):
    return {"choices": [{"index": 0, "finish_reason": "stop", "message": {"content": json.dumps(payload)}}],
            "usage": {"prompt_tokens": 700, "completion_tokens": 200, "completion_tokens_details": {"reasoning_tokens": 0}}}


class GraphCase(ContextCase):
    def setUp(self):
        super().setUp()
        self.raw = json.dumps(envelope(*[record(60 + i, text=t) for i, t in enumerate(POSTS)])).encode()

    def build(self, script=None, judge=None):
        client = self.ready(script or Script(), judge or PrismScript())
        self.wait(client)
        self.ids = [self.item_for(client, t[:30]) for t in POSTS]
        return client

    def wait(self, client, timeout=30):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            overview = client.get("/api/v1/knowledge").json()
            if not overview["pending"] and not self.organizer.running():
                return overview
            time.sleep(0.05)
        self.fail("graph did not catch up")

    def connections(self, client, item):
        return {c["item"]["id"]: c for c in client.get(f"/api/v1/items/{item}/connections").json()["connections"]}

    def concept_id(self, client, label):
        for c in client.get("/api/v1/knowledge").json()["concepts"]:
            if c["label"].casefold() == label:
                return c["id"]
        self.fail(f"concept {label!r} not found")

    def feedback(self, client, target, a, b="", action="confirmed", **extra):
        response = client.post("/api/v1/knowledge/feedback", json={"target": target, "a_id": a, "b_id": b,
                                                                   "action": action, **extra})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def text(self, item):
        return POSTS[self.ids.index(item)]


class GraphTests(GraphCase):
    def test_concepts_and_edges_are_backed_by_exact_source_text(self):
        client = self.build()
        overview = client.get("/api/v1/knowledge").json()
        labels = {c["label"].casefold() for c in overview["concepts"]}
        self.assertTrue({"readiness probes", "invented lemon cake", "horizontal autoscaler"} <= labels, labels)
        sourced = {r["item_id"] for r in self.rows("SELECT item_id FROM graph_sources WHERE kind='post'")}
        self.assertTrue(set(self.ids) <= sourced)                          # every saved post was read
        self.assertEqual(overview["sources"], len(sourced))
        concept = client.get(f"/api/v1/knowledge/concepts/{self.concept_id(client, 'readiness probes')}").json()
        self.assertEqual({m["item"]["id"] for m in concept["mentions"]}, {self.ids[0], self.ids[1]})
        for m in concept["mentions"]:
            self.assertIn(m["quote"], self.text(m["item"]["id"]))              # exact source text
        links = self.connections(client, self.ids[0])
        probe = links[self.ids[1]]
        self.assertIn("concepts", probe["reasons"])
        shared = {s["label"].casefold(): s for s in probe["shared_concepts"]}
        self.assertIn("readiness probes", shared)
        self.assertIn(shared["readiness probes"]["quote_here"], POSTS[0])
        self.assertIn(shared["readiness probes"]["quote_there"], POSTS[1])
        # D-80: a shared phrase alone is not a connection when the two texts disagree in meaning (the fake model
        # puts these two far apart); the concept still links both, with exact quotes.
        cake = client.get(f"/api/v1/knowledge/concepts/{self.concept_id(client, 'invented lemon cake')}").json()
        self.assertEqual({m["item"]["id"] for m in cake["mentions"]}, {self.ids[4], self.ids[5]})
        self.assertNotIn(self.ids[5], {i for i, c in self.connections(client, self.ids[4]).items()
                                       if c["kind"] == "shared_concepts"})
        self.assertNotIn("lemon", labels)                          # covered by the longer phrase
        concepts = client.get(f"/api/v1/items/{self.ids[4]}/concepts").json()["concepts"]
        self.assertTrue(all(c["quote"] in POSTS[4] for c in concepts))

    def test_a_concept_map_line_lists_its_shared_sources_with_exact_quotes(self):
        client = self.build()
        overview = client.get("/api/v1/knowledge").json()
        probe = self.concept_id(client, "readiness probes")
        link = next(l for l in overview["links"] if probe in (l["a"], l["b"]))
        other = link["b"] if link["a"] == probe else link["a"]
        evidence = client.get(f"/api/v1/knowledge/concepts/{probe}/shared/{other}").json()
        self.assertEqual((evidence["a"]["id"], evidence["b"]["id"]), (probe, other))
        self.assertEqual(evidence["shared"], link["weight"])                 # the line's weight, counted the same way
        self.assertEqual(len(evidence["sources"]), link["weight"])
        for s in evidence["sources"]:
            text = self.text(s["item"]["id"])
            self.assertIn(s["quote_a"], text)                                 # exact source text for both concepts
            self.assertIn(s["quote_b"], text)
        rejected = evidence["sources"][0]["item"]["id"]
        self.feedback(client, "mention", other, rejected, "rejected")         # the owner's rejection hides that source
        after = client.get(f"/api/v1/knowledge/concepts/{other}/shared/{probe}").json()
        self.assertNotIn(rejected, [s["item"]["id"] for s in after["sources"]])
        self.assertEqual(client.get(f"/api/v1/knowledge/concepts/{probe}/shared/{probe}").status_code, 404)
        bob = self.map_client(Script(), owner="bob")
        self.assertEqual(bob.get(f"/api/v1/knowledge/concepts/{probe}/shared/{other}").status_code, 404)

    def test_the_map_size_is_a_bounded_owner_choice(self):
        # D-81: the Knowledge page asks for up to 400 concepts (its drawing cap); Home keeps the default 40.
        client = self.build()
        full = client.get("/api/v1/knowledge").json()
        self.assertGreater(len(full["concepts"]), 2)
        small = client.get("/api/v1/knowledge?limit=2").json()
        self.assertEqual([c["id"] for c in small["concepts"]], [c["id"] for c in full["concepts"][:2]])   # same ranking
        self.assertTrue(all(l["a"] in {c["id"] for c in small["concepts"]} for l in small["links"]))
        self.assertEqual(small["concept_count"], full["concept_count"])                # the total is not limited
        self.assertEqual(client.get("/api/v1/knowledge?limit=400").json()["concepts"], full["concepts"])
        for bad in ("0", "401", "x"):
            self.assertIn(client.get(f"/api/v1/knowledge?limit={bad}").status_code, (400, 422), bad)

    def test_feedback_survives_rebuilds_and_rejected_pairs_stay_hidden(self):
        judge = PrismScript()
        client = self.build(judge=judge)
        p0, p1, p2, p3 = self.ids[:4]
        self.feedback(client, "edge", p0, p1, "rejected")
        self.feedback(client, "edge", p3, p2, "corrected", relation="alternative_to")
        self.assertNotIn(p1, self.connections(client, p0))
        self.assertNotIn(p0, self.connections(client, p1))
        corrected = self.connections(client, p2)[p3]
        self.assertEqual((corrected["relation"], corrected["relation_origin"], corrected["feedback"], corrected["uncertain"]),
                         ("alternative_to", "owner", "corrected", False))
        with LibraryRepository(self.path) as repo:                    # the whole graph is rebuilt from scratch
            repo.connection.execute("DELETE FROM graph_edges")
            repo.connection.execute("DELETE FROM graph_sources")
        self.wait(client)
        self.assertNotIn(p1, self.connections(client, p0))
        self.assertEqual(self.connections(client, p2)[p3]["relation"], "alternative_to")
        a, b = sorted((p2, p3))                                        # the owner's pair is always a graph edge
        self.assertEqual(self.rows("SELECT count(*) n FROM graph_edges WHERE item_a=? AND item_b=?", a, b)[0]["n"], 1)
        # Pairs with owner feedback are never sent for typing again.
        client.app.state.service.links.prism_factory = lambda: prism.PrismClient(
            Secret(KEY), transport=httpx.MockTransport(judge))
        before = len(judge.requests)
        self.assertEqual(client.post(f"/api/v1/items/{p2}/connections/classify").status_code, 200)
        typed = [json.loads(r.content) for r in judge.requests[before:]]
        self.assertTrue(all(POSTS[3][:30] not in json.dumps(t) for t in typed))
        self.feedback(client, "edge", p0, p1, None)                    # clearing restores the pair
        self.assertIn(p1, self.connections(client, p0))
        self.feedback(client, "edge", p0, p1, "corrected", relation="related")    # the owner's word always wins
        self.assertEqual(self.connections(client, p0)[p1]["relation"], "related")
        self.assertEqual(self.connections(client, p0)[p1]["relation_origin"], "owner")

    def test_revised_and_removed_items_update_incrementally(self):
        client = self.build()
        p0, p1, _, _, p4, p5 = self.ids
        self.feedback(client, "edge", p0, p1, "confirmed")
        before = {r["source_id"]: r["updated_at"] for r in self.rows("SELECT source_id, updated_at FROM graph_sources")}
        revised = "kubex liveness probes restart stuck containers; readiness probes gate the service endpoints"
        self.do_import(client, json.dumps(envelope(record(61, text=revised, enriched=True))).encode())
        detail = client.get(f"/api/v1/items/{p1}").json()
        if detail["text"] != revised:                                   # make the new observation current
            revisions = client.get(f"/api/v1/items/{p1}/revisions").json()["revisions"]
            newest = next(r["id"] for r in revisions if not r["is_current"])
            response = client.post(f"/api/v1/items/{p1}/current-revision",
                                   json={"revision_id": newest,
                                         "expected_current_revision_id": detail["current_revision_id"]})
            self.assertEqual(response.status_code, 200, response.text)
        self.wait(client)
        after = {r["source_id"]: r["updated_at"] for r in self.rows("SELECT source_id, updated_at FROM graph_sources")}
        self.assertNotEqual(after[p1], before[p1])                      # only the changed source was re-read
        self.assertEqual({k: v for k, v in after.items() if k != p1}, {k: v for k, v in before.items() if k != p1})
        quotes = [r["quote"] for r in self.rows("SELECT quote FROM graph_mentions WHERE item_id=?", p1)]
        self.assertTrue(quotes and all(q in revised for q in quotes))
        link = self.connections(client, p0)[p1]
        self.assertEqual((link["feedback"], link["feedback_outdated"]), ("confirmed", True))
        self.assertEqual(client.post(f"/api/v1/items/{p5}/removal").status_code, 200)
        self.wait(client)
        self.assertNotIn(p5, self.connections(client, p4))
        self.assertEqual(self.rows("SELECT count(*) n FROM graph_edges WHERE item_a=? OR item_b=?", p5, p5)[0]["n"], 0)
        self.assertEqual(self.rows("SELECT count(*) n FROM graph_feedback")[0]["n"], 1)   # feedback is kept

    def test_rejecting_a_concept_or_mention_changes_what_connects(self):
        client = self.build()
        p4, p5 = self.ids[4], self.ids[5]
        cake = self.concept_id(client, "invented lemon cake")
        result = self.feedback(client, "concept", cake, "", "rejected")
        self.assertGreaterEqual(result["updated_items"], 2)
        self.assertNotIn("invented lemon cake", {c["label"].casefold() for c in
                                        client.get(f"/api/v1/items/{p4}/concepts").json()["concepts"]})
        shared = {s["label"].casefold() for s in self.connections(client, p4).get(p5, {}).get("shared_concepts", [])}
        self.assertNotIn("invented lemon cake", shared)
        renamed = self.concept_id(client, "readiness probes")
        self.feedback(client, "concept", renamed, "", "corrected", label="Readiness probe (Kubernetes)")
        self.assertIn("Readiness probe (Kubernetes)", [c["label"] for c in client.get("/api/v1/knowledge").json()["concepts"]])
        mention = self.feedback(client, "mention", self.concept_id(client, "horizontal autoscaler"), self.ids[3], "rejected")
        self.assertGreaterEqual(mention["updated_items"], 1)
        self.assertNotIn("horizontal autoscaler", {c["label"].casefold() for c in
                                                   client.get(f"/api/v1/items/{self.ids[3]}/concepts").json()["concepts"]})

    def test_discoveries_are_few_evidence_backed_and_never_repeat_after_rejection(self):
        client = self.build()
        found = client.get("/api/v1/knowledge/discoveries").json()["discoveries"]
        self.assertTrue(found)
        self.assertLessEqual(len(found), graph.DISCOVERIES_PER_PASS)
        for d in found:
            self.assertTrue(d["shared"])
            for s in d["shared"]:
                self.assertIn(s["quote_a"], self.text(d["item_a"]["id"]))
                self.assertIn(s["quote_b"], self.text(d["item_b"]["id"]))
        first = found[0]
        response = client.post(f"/api/v1/knowledge/discoveries/{first['id']}", json={"state": "not_useful"})
        self.assertEqual(response.json()["state"], "not_useful")
        pair = (first["item_a"]["id"], first["item_b"]["id"])
        self.assertEqual(self.rows("SELECT action FROM graph_feedback WHERE a_id=? AND b_id=?", *pair)[0]["action"],
                         "rejected")
        more = [record(80, text="kubex readiness probes and liveness probes on every new pod"),
                record(81, text="kubex readiness probes again, with a startup probe for slow pods")]
        self.do_import(client, json.dumps(envelope(*more)).encode())
        self.wait(client)
        rows = self.rows("SELECT item_a, item_b, state FROM graph_discoveries")
        self.assertEqual([r for r in rows if (r["item_a"], r["item_b"]) == pair][0]["state"], "not_useful")
        self.assertLessEqual(sum(1 for r in rows if r["state"] == "new"), graph.MAX_OPEN)
        listed = client.get("/api/v1/knowledge/discoveries").json()["discoveries"]
        self.assertNotIn(first["id"], [d["id"] for d in listed])
        if listed:
            useful = client.post(f"/api/v1/knowledge/discoveries/{listed[0]['id']}", json={"state": "useful"}).json()
            self.assertEqual(useful["state"], "useful")
            self.assertEqual(self.rows("SELECT action FROM graph_feedback WHERE a_id=? AND b_id=?",
                                       useful["item_a"]["id"], useful["item_b"]["id"])[0]["action"], "confirmed")

    def test_learn_uses_confirmed_neighbours_and_never_rejected_ones(self):
        script = Script(answer("The autoscaler adds pods [L1]."), answer("Again [L1]."))
        client = self.build(script, PrismScript(marker=""))               # Prism finds every candidate relevant
        p0, p2, p3 = self.ids[0], self.ids[2], self.ids[3]
        self.feedback(client, "edge", p2, p3, "corrected", relation="alternative_to")
        self.feedback(client, "edge", p2, p0, "rejected")
        _, events = self.ask(client, "What else could scale my deployment?", item=p2)
        context = events[-1]["answer"]["context"]
        keda = [c for c in context if c["item_id"] == p3]
        self.assertTrue(keda, context)
        self.assertEqual(keda[0]["via"], "alternative_to (owner)")
        self.assertNotIn(p0, [c["item_id"] for c in context])            # rejected: never context
        system = json.loads(script.requests[0].content)["messages"][0]["content"]
        block = json.loads(system.split("<saved_context>\n", 1)[1].split("\n</saved_context>", 1)[0])
        entry = next(e for e in block if "KEDA" in e["text"])
        self.assertEqual(entry["connection"], {"relation": "alternative to", "said_by": "the owner"})

    def test_ask_keeps_posts_search_found_even_when_their_pair_was_rejected(self):
        """A rejected pair stops the graph from linking the two posts; it never hides a post search found."""
        script = Script(answer("Probes gate traffic [L1]."))
        client = self.build(script, PrismScript(marker=""))
        ask = client.app.state.service.ask
        ask.key_path = self.key_file
        ask.provider_factory = client.app.state.service.learn.provider_factory
        ask.prism_factory = client.app.state.service.learn.prism_factory
        p0, p1 = self.ids[0], self.ids[1]
        self.feedback(client, "edge", p0, p1, "rejected")
        response = client.post("/api/v1/ask/messages", json={"text": "kubex readiness probes and traffic",
                                                             "conversation_id": None, "general": False})
        self.assertEqual(response.status_code, 200, response.text)
        context = [json.loads(line) for line in response.text.splitlines()][-1]["answer"]["context"]
        found = {c["item_id"] for c in context}
        self.assertTrue({p0, p1} <= found, context)


class LearningPathTests(GraphCase):
    def test_progress_is_explicit_and_recommendations_explain_themselves(self):
        script = Script(answer("Probes keep pods out."), answer("Probes again."))
        client = self.build(script)
        path = client.get("/api/v1/learning-path").json()
        self.assertEqual((path["basis"], path["progress"]), ("library", []))   # D-80: not "recent" (unknown)
        self.ask(client, "What is a readiness probe?", item=self.ids[0])  # reading and asking set nothing
        client.get(f"/api/v1/items/{self.ids[0]}")
        self.assertEqual(self.rows("SELECT count(*) n FROM concept_progress")[0]["n"], 0)
        probe = self.concept_id(client, "readiness probes")
        path = client.put(f"/api/v1/learning-path/concepts/{probe}", json={"status": "learning"}).json()
        self.assertEqual(path["basis"], "progress")
        self.assertEqual([(p["id"], p["status"]) for p in path["progress"]], [(probe, "learning")])
        self.assertTrue(path["next"])
        top = path["next"][0]
        self.assertIn(probe, [b["id"] for b in top["because"]])
        self.assertTrue(all(e["quote"] in self.text(e["item"]["id"]) for e in top["items"]))
        self.assertNotIn(probe, [n["id"] for n in path["next"]])
        corrected = client.post(f"/api/v1/learning-path/concepts/{top['id']}/correction",
                                json={"action": "not_relevant"}).json()
        self.assertNotIn(top["id"], [n["id"] for n in corrected["next"]])
        undone = client.post(f"/api/v1/learning-path/concepts/{top['id']}/correction", json={"action": None}).json()
        self.assertIn(top["id"], [n["id"] for n in undone["next"]])
        # Learn now hears what the owner marked (for concepts this post mentions), never anything inferred.
        self.ask(client, "Tell me more", item=self.ids[0])
        system = json.loads(script.requests[-1].content)["messages"][0]["content"]
        self.assertIn('"owner_progress": {"learning": ["readiness probes"]}', system)
        self.assertEqual(client.put(f"/api/v1/learning-path/concepts/{probe}", json={"status": "mastered"}).status_code, 400)
        cleared = client.put(f"/api/v1/learning-path/concepts/{probe}", json={"status": None}).json()
        self.assertEqual(cleared["progress"], [])

    def test_suggestions_are_grounded_labelled_and_charged(self):
        client = self.build()
        probe = self.concept_id(client, "readiness probes")
        requests = []

        def sarvam_reply(request):
            requests.append(json.loads(request.content))
            return httpx.Response(200, json=completion({
                "experiments": [{"title": "Break a probe on purpose", "steps": ["Point it at a 500 page", "Watch traffic"],
                                 "why": "See the pod leave the service.", "sources": ["S1"]},
                                {"title": "Invented source", "steps": ["x"], "why": "y", "sources": ["S9"]}],
                "applications": [{"title": "Safer deploys", "description": "Gate traffic on health.", "sources": ["S2"]},
                                 {"title": "Uncited", "description": "z", "sources": []}]}))
        client.app.state.service.knowledge.provider_factory = lambda: sarvam.SarvamChat(
            Secret(KEY), transport=httpx.MockTransport(sarvam_reply))
        made = client.post(f"/api/v1/learning-path/concepts/{probe}/suggestions")
        self.assertEqual(made.status_code, 200, made.text)
        body = made.json()
        self.assertTrue(body["generated"])
        self.assertEqual([e["title"] for e in body["experiments"]], ["Break a probe on purpose"])
        self.assertEqual([a["title"] for a in body["applications"]], ["Safer deploys"])
        self.assertEqual({s["label"] for s in body["sources"]}, {"S1", "S2"})
        sent = requests[0]["messages"][-1]["content"]
        self.assertIn("<learning_request>", sent)
        self.assertNotIn("lemon cake", sent)                            # only excerpts that mention the concept
        listed = client.get(f"/api/v1/learning-path/concepts/{probe}/suggestions").json()["suggestions"]
        self.assertEqual([s["id"] for s in listed], [body["id"]])
        spend = self.rows("SELECT feature, step FROM learn_spend WHERE step='suggest'")
        self.assertEqual(spend, [{"feature": "learn", "step": "suggest"}])
        self.assertEqual(self.rows("SELECT count(*) n FROM learn_spend WHERE state='reserved'")[0]["n"], 0)


class SafetyTests(GraphCase):
    def test_other_owners_see_nothing_and_erasure_removes_every_graph_row(self):
        client = self.build()
        probe = self.concept_id(client, "readiness probes")
        self.feedback(client, "edge", self.ids[0], self.ids[1], "confirmed")
        client.put(f"/api/v1/learning-path/concepts/{probe}", json={"status": "known"})
        bob = self.map_client(Script(), owner="bob")
        self.assertEqual(bob.get(f"/api/v1/knowledge/concepts/{probe}").status_code, 404)
        self.assertEqual(bob.get("/api/v1/knowledge/discoveries").json()["discoveries"], [])
        self.assertEqual(bob.post("/api/v1/knowledge/feedback", json={
            "target": "edge", "a_id": self.ids[0], "b_id": self.ids[1], "action": "rejected"}).status_code, 404)
        self.assertEqual(bob.get("/api/v1/learning-path").json()["progress"], [])
        bare = self.map_client(Script())
        del bare.headers["X-CSRF-Token"]
        self.assertEqual(bare.post("/api/v1/knowledge/feedback", json={
            "target": "edge", "a_id": self.ids[0], "b_id": self.ids[1], "action": "rejected"}).status_code, 403)
        with LibraryRepository(self.path) as repo:
            repo.erase_library("alice", PHRASE)
            for table in TABLES:
                self.assertEqual(repo.connection.execute(f"SELECT count(*) FROM {table} WHERE owner_id='alice'")
                                 .fetchone()[0], 0, table)
