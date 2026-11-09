"""D-80 knowledge quality: specific concepts, honest connections, useful recommendations, grounded explanations.

Defects reproduced from the owner's library (copy, D-80): generic words ("code", "budget", "default"), README
boilerplate ("install", "env", "click"), links and sentence-start or SHOUTED capitals became concepts and connected
unrelated items; a repost was proposed as a discovery; "recent" recommendations were ordered by processing time.
Real in-process HTTP over SQLite with invented posts, the fake embedder (marker words set meaning) and scripted
Sarvam replies. No real provider is called.
"""
import json

import httpx

from chitragupta.knowledge import graph
from chitragupta.learn import sarvam
from chitragupta.learning.providers import Secret
from chitragupta.library import PHRASE, LibraryRepository
from tests.helpers import envelope, record
from tests.test_knowledge_graph import GraphCase, completion
from tests.test_learn import KEY, Script


def labels(text):
    return {v["label"].casefold() for v in graph.extract(text).values()}


class ConceptTests(GraphCase):
    def test_boilerplate_links_numbers_and_contractions_are_never_concepts(self):
        found = labels("Install: npm install acme. It’s fast, don’t worry. See https://example.invalid/Guide-Page and "
                       "github.com/zzqtool/repo, run install.sh, set the env URL, click Deploy. Version 0.2 adds "
                       "Kubernetes readiness probes backed by sqlite.")
        for junk in ("install", "it's", "don", "example.invalid", "zzqtool", "install.sh", "env", "url", "click",
                     "0.2", "guide-page", "github.com"):
            self.assertNotIn(junk, found)
        self.assertTrue({"kubernetes", "readiness probes", "sqlite"} <= found, found)

    def test_common_words_count_only_inside_phrases_or_when_written_as_names(self):
        found = labels("Budget matters. The default budget is dead simple, but system design interviews and "
                       "harness design need practice on Linux.")
        self.assertTrue({"system design interviews", "linux"} <= found, found)
        for common in ("budget", "default", "dead", "harness", "system", "design"):
            self.assertNotIn(common, found)
        shouted = labels("IF YOU'RE HUNTING FOR A REMOTE JOB, BOOKMARK THIS THREAD AND FIGURE OUT HOW IT WORKS")
        self.assertIn("remote job", shouted)
        self.assertFalse({"hunting", "bookmark", "figure"} & shouted, shouted)


# The fake model's marker word ("kubex") ends each post after a full stop, so it never forms a phrase.
QUALITY_POSTS = [
    "Note: Readiness probes keep a broken pod out of the service until the health check passes. kubex",
    "Building on readiness probes, liveness probes restart a broken pod that is stuck after the check fails. kubex",
    "Our team cut the service budget and changed the code review process this quarter. kubex",
    "RT: Readiness probes keep a broken pod out of the service until the health check passes. kubex",
    "Invented lemon cake needs fresh zest and a sugar syrup",
]


class QualityCase(GraphCase):
    def setUp(self):
        super().setUp()
        self.raw = json.dumps(envelope(*[record(80 + i, text=t) for i, t in enumerate(QUALITY_POSTS)])).encode()

    def build(self, script=None, judge=None):
        from tests.test_learn_context import PrismScript
        client = self.ready(script or Script(), judge or PrismScript())
        self.wait(client)
        self.ids = [self.item_for(client, t[:40]) for t in QUALITY_POSTS]
        reject_marker(self, client)
        return client


def reject_marker(case, client):
    """"kubex" is the fake model's marker word, a real (specific) concept here: the owner rejects it, as they
    would any junk concept, so only the posts' own words connect them."""
    case.feedback(client, "concept", case.concept_id(client, "kubex"), action="rejected")
    case.wait(client)


class ConnectionQualityTests(QualityCase):
    def test_specific_evidence_connects_while_shared_common_words_and_reposts_are_named_for_what_they_are(self):
        client = self.build()
        probe, liveness, budget, repost, cake = self.ids
        links = self.connections(client, probe)
        related = links[liveness]
        self.assertEqual((related["kind"], related["strength"]), ("shared_concepts", "strong"))
        self.assertIn('"readiness probes"', related["why"])
        # Same fake "meaning" but only everyday words in common: at most a weak, clearly labelled similarity.
        if budget in links:
            self.assertEqual((links[budget]["kind"], links[budget]["strength"]), ("similar", "weak"))
            self.assertEqual(links[budget]["shared_concepts"], [])
        self.assertEqual(links[repost]["kind"], "duplicate")
        self.assertIn("almost the same text", links[repost]["why"])
        if cake in links:                     # every fixture post has one invented author: said so, nothing more
            self.assertEqual((links[cake]["kind"], links[cake]["strength"]), ("same_author", "weak"))
        discoveries = client.get("/api/v1/knowledge/discoveries").json()["discoveries"]
        pairs = [{d["item_a"]["id"], d["item_b"]["id"]} for d in discoveries]
        self.assertNotIn({probe, repost}, pairs)                          # a repost is not a discovery
        self.assertTrue(all(budget not in p for p in pairs))
        self.assertTrue(all(d["why"] and d["terms"] for d in discoveries))
        # Learn/Ask context only takes evidence-backed or owner/model-typed neighbours, never similar wording.
        with LibraryRepository(self.path, readonly=True) as repo:
            context = graph.graph_context(repo, "alice", [probe], limit=5)
        self.assertNotIn(budget, context)

    def test_a_discovery_that_stops_qualifying_is_no_longer_shown(self):
        client = self.build()
        found = client.get("/api/v1/knowledge/discoveries").json()["discoveries"]
        self.assertTrue(found)
        first = found[0]
        with LibraryRepository(self.path) as repo:
            with repo.transaction():
                a, b = sorted((first["item_a"]["id"], first["item_b"]["id"]))
                repo._batch([("DELETE FROM graph_edges WHERE owner_id='alice' AND item_a=? AND item_b=?", (a, b))])
        shown = client.get("/api/v1/knowledge/discoveries").json()["discoveries"]
        self.assertNotIn(first["id"], [d["id"] for d in shown])
        self.assertEqual(self.rows("SELECT state FROM graph_discoveries WHERE id=?", first["id"]),
                         [{"state": "new"}])                              # hidden, not deleted or answered


PATH_POSTS = [
    "Use readiness probes and liveness probes to keep pod health honest. kubex",
    "Pair readiness probes with liveness probes on every deployment to keep pod health visible. kubex",
    "Use liveness probes and startup probes to protect slow containers. kubex",
    "Startup probes give slow containers time before liveness probes start. kubex",
]


class RecommendationTests(GraphCase):
    def setUp(self):
        super().setUp()
        self.raw = json.dumps(envelope(*[record(90 + i, text=t) for i, t in enumerate(PATH_POSTS)])).encode()

    def test_recommendations_explain_themselves_follow_marks_and_respect_not_interested(self):
        from tests.test_learn_context import PrismScript
        client = self.ready(Script(), PrismScript())
        self.wait(client)
        reject_marker(self, client)
        start = client.get("/api/v1/learning-path").json()
        self.assertEqual(start["basis"], "library")
        for rec in start["next"]:
            self.assertTrue(rec["why"].startswith("You saved several things about"))
            self.assertGreaterEqual(rec["evidence"]["items"], 2)
            self.assertIn(rec["next_step"]["item_id"], [e["item"]["id"] for e in rec["items"]])
        liveness = self.concept_id(client, "liveness probes")
        path = client.put(f"/api/v1/learning-path/concepts/{liveness}", json={"status": "learning"}).json()
        names = {r["label"].casefold(): r for r in path["next"]}
        # "startup probes" and "slow containers" come from the same two posts: one recommendation, not two.
        startup = {"startup probes", "slow containers"} & set(names)
        self.assertEqual(len(startup), 1, list(names))
        self.assertIn('"liveness probes" (you are learning)', names[startup.pop()]["why"])
        self.assertFalse([n for n in names if "liveness probes" in n])      # never a restatement of a mark
        self.assertEqual(self.rows("SELECT count(*) n FROM concept_progress")[0]["n"], 1)   # nothing inferred
        health = names.get("pod health")
        readiness = self.concept_id(client, "readiness probes")
        after = client.put(f"/api/v1/learning-path/concepts/{readiness}", json={"status": "not_interested"}).json()
        after_names = {r["label"].casefold(): r for r in after["next"]}
        self.assertTrue({"startup probes", "slow containers"} & set(after_names))
        if health is not None:                       # only appears next to readiness probes: pushed out with it
            self.assertNotIn("pod health", after_names)


def reply(payload, prompt=900, completion_tokens=250):
    body = completion(payload)
    body["usage"] = {"prompt_tokens": prompt, "completion_tokens": completion_tokens,
                     "completion_tokens_details": {"reasoning_tokens": 0}}
    return body


class ExplanationTests(QualityCase):
    def script(self, client, payloads):
        sent = []

        def answer(request):
            sent.append(json.loads(request.content))
            return httpx.Response(200, json=reply(payloads[min(len(sent), len(payloads)) - 1]))
        client.app.state.service.knowledge.provider_factory = lambda: sarvam.SarvamChat(
            Secret(KEY), transport=httpx.MockTransport(answer))
        return sent

    def spend(self, step):
        return self.rows("SELECT state FROM learn_spend WHERE step=?", step)

    def test_concept_explanation_is_grounded_cached_and_refreshed_only_when_its_sources_change(self):
        client = self.build()
        self.note(client, self.ids[0], "my private note about staging")
        concept = self.concept_id(client, "readiness probes")
        self.assertIsNone(client.get(f"/api/v1/knowledge/concepts/{concept}/explanation").json()["explanation"])
        sent = self.script(client, [{
            "meaning": "A readiness probe tells Kubernetes when a pod may receive traffic.",
            "in_your_library": [{"point": "Your saved post says a broken pod stays out of the service.", "sources": ["S1"]},
                                {"point": "Invented claim", "sources": ["S9"]}, {"point": "Uncited", "sources": []}],
            "why_it_matters": "It prevents traffic reaching pods that are not ready.",
            "next_step": "Break a probe on purpose in a test cluster."}])
        made = client.post(f"/api/v1/knowledge/concepts/{concept}/explanation")
        self.assertEqual(made.status_code, 200, made.text)
        body = made.json()
        self.assertEqual((body["generated"], body["cached"], body["outdated"]), (True, False, False))
        self.assertEqual([p["sources"] for p in body["in_your_library"]], [["S1"]])     # uncited points dropped
        self.assertTrue(body["meaning"] and body["next_step"])
        shown = sent[0]["messages"][-1]["content"]
        self.assertIn("<explain_request>", shown)
        self.assertIn("broken pod", shown)
        self.assertNotIn("private note", shown)                          # notes are never sent
        self.assertNotIn("lemon cake", shown)
        again = client.post(f"/api/v1/knowledge/concepts/{concept}/explanation").json()
        self.assertEqual((again["cached"], len(sent)), (True, 1))         # nothing changed: no second call
        self.assertEqual(self.spend("explain_concept"), [{"state": "settled"}])
        self.assertEqual(client.get(f"/api/v1/knowledge/concepts/{concept}/explanation").json()["explanation"]
                         ["in_your_library"], body["in_your_library"])
        path = client.get("/api/v1/learning-path").json()
        self.assertTrue(all(r["explained"] == (r["id"] == concept) for r in path["next"]))
        # A source changes: the stored explanation is shown as outdated and a new request makes one new call.
        revised = "Note: Readiness probes now also gate the canary service before the health check passes. kubex"
        self.do_import(client, json.dumps(envelope(record(80, text=revised, enriched=True))).encode())
        detail = client.get(f"/api/v1/items/{self.ids[0]}").json()
        if detail["text"] != revised:
            newest = next(r["id"] for r in client.get(f"/api/v1/items/{self.ids[0]}/revisions").json()["revisions"]
                          if not r["is_current"])
            client.post(f"/api/v1/items/{self.ids[0]}/current-revision",
                        json={"revision_id": newest, "expected_current_revision_id": detail["current_revision_id"]})
        self.wait(client)
        self.assertTrue(client.get(f"/api/v1/knowledge/concepts/{concept}/explanation").json()["explanation"]["outdated"])
        fresh = client.post(f"/api/v1/knowledge/concepts/{concept}/explanation").json()
        self.assertEqual((fresh["cached"], fresh["outdated"], len(sent)), (False, False, 2))

    def test_an_ungrounded_explanation_is_refused_and_its_charge_settles(self):
        client = self.build()
        concept = self.concept_id(client, "readiness probes")
        self.script(client, [{"meaning": "x", "in_your_library": [{"point": "Made up", "sources": ["S7"]}],
                              "why_it_matters": "y", "next_step": "z"}])
        response = client.post(f"/api/v1/knowledge/concepts/{concept}/explanation")
        self.assertEqual((response.status_code, response.json()["error"]["code"]), (502, "ai_provider_failed"))
        self.assertEqual(self.spend("explain_concept"), [{"state": "settled"}])
        self.assertEqual(self.rows("SELECT count(*) n FROM knowledge_explanations")[0]["n"], 0)

    def test_pair_explanation_cites_both_items_fills_the_short_explanation_and_respects_feedback_and_owners(self):
        client = self.build()
        probe, liveness, _budget, _repost, cake = self.ids
        sent = self.script(client, [{
            "relationship": "builds_on", "summary": "The second post extends readiness probes with liveness probes.",
            "points": [{"point": "A keeps broken pods out of the service.", "sources": ["A"]},
                       {"point": "B adds restarts for stuck containers.", "sources": ["B"]}],
            "why_it_matters": "Together they cover traffic and recovery.", "explore_next": "Compare both probe types."}])
        made = client.post(f"/api/v1/knowledge/pairs/{liveness}/{probe}/explanation")
        self.assertEqual(made.status_code, 200, made.text)
        self.assertEqual(made.json()["relationship"], "builds_on")
        self.assertEqual({r["item_id"] for r in made.json()["sources"]}, {probe, liveness})
        self.assertIn("readiness probes", json.dumps(sent[0]["messages"][-1]["content"]))
        reverse = client.get(f"/api/v1/knowledge/pairs/{probe}/{liveness}/explanation").json()["explanation"]
        self.assertEqual((reverse["cached"], reverse["summary"]), (True, made.json()["summary"]))
        self.assertEqual(self.connections(client, probe)[liveness]["explanation"], made.json()["summary"])
        self.assertEqual(self.rows("SELECT feature, step, state FROM learn_spend WHERE step='explain_pair'"),
                         [{"feature": "connections", "step": "explain_pair", "state": "settled"}])
        self.feedback(client, "edge", probe, cake, "rejected")
        self.assertEqual(client.post(f"/api/v1/knowledge/pairs/{probe}/{cake}/explanation").status_code, 404)
        self.assertEqual(len(sent), 1)                                    # a rejected pair is never sent
        bob = self.map_client(Script(), owner="bob")
        self.assertEqual(bob.get(f"/api/v1/knowledge/pairs/{probe}/{liveness}/explanation").status_code, 404)
        with LibraryRepository(self.path) as repo:
            repo.erase_library("alice", PHRASE)
            self.assertEqual(repo.connection.execute("SELECT count(*) FROM knowledge_explanations").fetchone()[0], 0)


class MigrationTests(GraphCase):
    def test_0014_rebuilds_the_graph_and_keeps_every_owner_decision(self):
        """Derived rows are cleared and rebuilt; concept ids, feedback, progress and corrections survive."""
        client = self.build()
        probe = self.concept_id(client, "readiness probes")
        self.feedback(client, "edge", self.ids[0], self.ids[1], "confirmed")
        client.put(f"/api/v1/learning-path/concepts/{probe}", json={"status": "learning"})
        with LibraryRepository(self.path) as repo:
            from chitragupta.storage import migration_files, statements
            sql = next(s for n, s in migration_files(library=True) if n == "0014_knowledge_quality")
            with repo.transaction():                          # its data steps, on a library that already has 0014
                for statement in statements(sql):
                    if "CREATE TABLE" not in statement:
                        repo.connection.execute(statement)
            counts = {t: repo.connection.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
                      for t in ("graph_edges", "graph_mentions", "graph_sources", "graph_feedback", "concept_progress")}
        self.assertEqual((counts["graph_edges"], counts["graph_mentions"], counts["graph_sources"]), (0, 0, 0))
        self.assertEqual((counts["graph_feedback"], counts["concept_progress"]), (1, 1))
        client.app.state.service.organizer.wake()
        self.wait(client)
        self.assertEqual(self.concept_id(client, "readiness probes"), probe)         # same id after the rebuild
        self.assertEqual(self.connections(client, self.ids[0])[self.ids[1]]["feedback"], "confirmed")
        self.assertEqual(client.get("/api/v1/learning-path").json()["progress"][0]["id"], probe)
