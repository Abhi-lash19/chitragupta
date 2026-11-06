"""S4 Learn with saved context: retrieval → Prism relevance gate → labelled excerpts, cited as chips.

Real in-process HTTP over SQLite with invented posts, the fake embedder, the real Sarvam and Prism adapters over
scripted transports. Disclosure is asserted on the bytes sent to Sarvam.
"""
import json
import time

import httpx

from chitragupta.ai import prism
from chitragupta.learning.providers import Secret
from chitragupta.library import LibraryRepository
from tests.helpers import envelope, record
from tests.test_learn import KEY, Script, answer, cut_at_limit
from tests.test_library_map import MapCase

POSTS = [
    "kubex rollout notes: canary the new image to five percent of pods first",          # anchor
    "kubex readiness probes keep a broken pod out of the service until it answers",     # relevant
    "kubex the horizontal autoscaler adds pods when CPU stays above the target",        # relevant
    "A recipe for invented lemon cake with too much sugar",                              # unrelated
]


class PrismScript:
    """Judges each candidate from the request: relevant when its text contains ``marker``."""

    def __init__(self, marker="kubex", status=200):
        self.marker, self.status, self.requests = marker, status, []

    def __call__(self, request):
        self.requests.append(request)
        if self.status != 200:
            return httpx.Response(self.status, json={"error": "invented"})
        questions = json.loads(request.content)["questions"]
        answers = {k: ({"type": "choice", "choice": "supported", "confidence": 0.9} if q["type"] == "choice" else
                       {"type": "noul", "noul": 0.93 if self.marker in q["instructions"] else 0.04})
                   for k, q in questions.items()}
        return httpx.Response(200, json={"answers": answers, "usage": {"input_tokens": 300, "output_tokens": 0}})

    def relevance(self) -> int:
        """Relevance checks only (citation support checks, D-78, ask "choice" questions keyed k00…)."""
        return sum(1 for r in self.requests if all(k.startswith("c") for k in json.loads(r.content)["questions"]))

    def citation_checks(self) -> int:
        return sum(1 for r in self.requests if all(k.startswith("k") for k in json.loads(r.content)["questions"]))


class ContextCase(MapCase):
    def setUp(self):
        super().setUp()
        self.raw = json.dumps(envelope(*[record(40 + i, text=t) for i, t in enumerate(POSTS)])).encode()

    def ready(self, script, prism_script):
        client = self.map_client(script)
        learn = client.app.state.service.learn
        learn.prism_factory = lambda: prism.PrismClient(Secret(KEY), transport=httpx.MockTransport(prism_script))
        self.do_import(client)
        self.settle(client)
        return client

    def idle(self, client):
        client.get("/api/v1/library-map")
        deadline = time.monotonic() + 20
        while self.organizer.running() and time.monotonic() < deadline:
            time.sleep(0.05)

    def rows(self, sql, *args):
        with LibraryRepository(self.path, readonly=True) as repo:
            return [dict(r) for r in repo.connection.execute(sql, args)]

    def note(self, client, item, text):
        version = client.get(f"/api/v1/items/{item}").json()["annotation"]["version"]
        response = client.put(f"/api/v1/items/{item}/annotation", headers={"If-Match": str(version)},
                              json={"note": text, "user_title": "Private typed title", "workflow_state": "in_progress"})
        self.assertEqual(response.status_code, 200, response.text)


class SavedContextTests(ContextCase):
    def test_relevant_saved_posts_are_sent_labelled_and_shown_as_chips(self):
        script, judge = Script(answer("Readiness probes gate traffic [L1].")), PrismScript()
        client = self.ready(script, judge)
        anchor = self.item_for(client, "canary the new image")
        probes = self.item_for(client, "readiness probes")
        self.note(client, probes, "my own note: try this on staging")
        self.idle(client)
        _, events = self.ask(client, "How do I avoid sending traffic to a broken pod?", item=anchor)
        done = events[-1]["answer"]
        self.assertEqual(done["state"], "complete")
        labels = {c["label"]: c for c in done["context"]}
        self.assertIn(probes, [c["item_id"] for c in labels.values()])
        self.assertTrue(all(c["kind"] == "post" for c in labels.values()))
        self.assertNotIn(self.item_for(client, "lemon cake"), [c["item_id"] for c in labels.values()])
        self.assertNotIn(anchor, [c["item_id"] for c in labels.values()])        # the post itself is not "other"
        # Exactly one Prism call judged the candidates, tagged as Learn relevance spend; one more (D-78) checked
        # that the cited excerpt supports the sentence citing it.
        self.assertEqual((judge.relevance(), judge.citation_checks()), (1, 1))
        checks = client.get(f"/api/v1/answers/learn/{done['id']}/citation-checks").json()
        self.assertEqual([(c["label"], c["verdict"]) for c in checks["checks"]], [("L1", "supported")])
        self.assertEqual(checks["checks"][0]["sentence"], "Readiness probes gate traffic.")
        spend = self.rows("SELECT model, feature, step, usage_source FROM learn_spend ORDER BY created_at")
        self.assertEqual(spend[0], {"model": "sarvam-prism", "feature": "learn", "step": "relevance",
                                    "usage_source": "reported"})
        # Disclosure: the saved context block carries excerpts, labels and the owner's note; never typed
        # titles, triage or other owners' data; the rejected candidate's text is not sent at all.
        system = json.loads(script.requests[0].content)["messages"][0]["content"]
        block = json.loads(system.split("<saved_context>\n", 1)[1].split("\n</saved_context>", 1)[0])
        self.assertEqual({e["label"] for e in block}, set(labels))
        sent = next(e for e in block if "readiness probes" in e["text"])
        self.assertEqual(set(sent) - {"connection"}, {"label", "kind", "title", "text", "owner_note"})
        for entry in block:                       # D-78: a graph link is described, never more than this
            if "connection" in entry:
                self.assertEqual(set(entry["connection"]), {"relation", "said_by"})
        self.assertEqual(sent["owner_note"], "my own note: try this on staging")
        self.assertNotIn("Private typed title", system)
        self.assertNotIn("in_progress", system)
        self.assertNotIn("lemon cake", system)
        # The answer's chips survive a reload.
        state = self.state(client, anchor)
        self.assertEqual(state["messages"][-1]["context"], done["context"])

    def test_labels_the_answer_was_never_given_are_removed(self):
        """Live S7 finding: the model cited "[L0]" for the post itself. Only labels that were sent may remain."""
        script, judge = Script(answer("The post [L0] says canary first; probes gate traffic [L1]. See [L7].")), PrismScript()
        client = self.ready(script, judge)
        anchor = self.item_for(client, "canary the new image")
        self.idle(client)
        _, events = self.ask(client, "How do I avoid sending traffic to a broken pod?", item=anchor)
        done = events[-1]["answer"]
        self.assertTrue(done["context"])
        self.assertEqual(done["content"], "The post says canary first; probes gate traffic [L1]. See.")
        self.assertEqual(self.state(client, anchor)["messages"][-1]["content"], done["content"])   # stored cleaned

    def test_nothing_relevant_means_no_context_and_failures_never_block_the_answer(self):
        script = Script(answer("The post says canary first."), answer("Still answered."))
        client = self.ready(script, PrismScript(marker="nothing-matches"))
        anchor = self.item_for(client, "canary the new image")
        _, events = self.ask(client, "What does canarying mean?", item=anchor)
        self.assertEqual(events[-1]["answer"]["context"], [])
        self.assertNotIn("<saved_context>\n", json.loads(script.requests[0].content)["messages"][0]["content"])
        failing = PrismScript(status=500)
        client.app.state.service.learn.prism_factory = lambda: prism.PrismClient(
            Secret(KEY), transport=httpx.MockTransport(failing))
        _, events = self.ask(client, "And the autoscaler?", item=anchor)
        self.assertEqual((events[-1]["answer"]["state"], events[-1]["answer"]["context"]), ("complete", []))
        self.assertEqual(self.rows("SELECT usage_source FROM learn_spend WHERE model='sarvam-prism' "
                                   "ORDER BY created_at")[-1]["usage_source"], "worst_case")   # 500: outcome unknown
        self.assertEqual(self.rows("SELECT count(*) n FROM learn_spend WHERE state='reserved'")[0]["n"], 0)

    def test_continuation_reuses_the_same_context_and_clearing_deletes_it(self):
        script = Script(cut_at_limit("Readiness probes [L1] keep"), answer(" broken pods out."))
        judge = PrismScript()
        client = self.ready(script, judge)
        anchor = self.item_for(client, "canary the new image")
        self.idle(client)
        _, events = self.ask(client, "How do probes and autoscaling fit together?", item=anchor)
        final = events[-1]["answer"]
        self.assertEqual(final["calls"], 2)
        first, second = (json.loads(r.content)["messages"][0]["content"] for r in script.requests)
        self.assertEqual(first, second)                      # identical grounding, saved context included
        self.assertEqual(judge.relevance(), 1)               # the continuation made no new relevance check
        _, again = self.ask(client, "continue", item=anchor)
        self.assertEqual(judge.relevance(), 1)               # "continue" never triggers a relevance check
        self.assertTrue(self.rows("SELECT count(*) n FROM learn_message_context")[0]["n"])
        self.assertEqual(client.delete(f"/api/v1/items/{anchor}/learn").status_code, 204)
        self.assertEqual(self.rows("SELECT count(*) n FROM learn_message_context")[0]["n"], 0)
