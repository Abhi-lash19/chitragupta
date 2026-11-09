"""S5 Ask My Library and connections: cited answers across the library, honest "nothing saved", owner-only spend.

Real in-process HTTP over SQLite with invented posts, the fake embedder, and the real Sarvam/Prism adapters over
scripted transports. Each test checks what a person sees or relies on.
"""
import json
import threading

import httpx

from chitragupta.ai import prism
from chitragupta.ask import store as ask_store
from chitragupta.learn import sarvam
from chitragupta.learning.providers import Secret
from chitragupta.library import LibraryRepository
from tests.test_learn import KEY, Script, answer, chunk, sse, usage
from tests.test_learn_context import ContextCase, PrismScript


class AskCase(ContextCase):
    def ask_client(self, script, judge):
        client = self.ready(script, judge)
        ask = client.app.state.service.ask
        ask.key_path = self.key_file
        ask.provider_factory = client.app.state.service.learn.provider_factory
        ask.prism_factory = client.app.state.service.learn.prism_factory
        self.idle(client)
        return client

    def send(self, client, text, conversation_id=None, general=False):
        response = client.post("/api/v1/ask/messages", json={"text": text, "conversation_id": conversation_id,
                                                             "general": general})
        if response.status_code != 200:
            return response, None
        return response, [json.loads(line) for line in response.text.splitlines()]


class AskTests(AskCase):
    def test_library_question_gets_a_cited_answer_with_chips_and_unknown_labels_removed(self):
        script, judge = Script(answer("Probes keep broken pods out [L1]; the autoscaler adds pods [L9].")), PrismScript()
        client = self.ask_client(script, judge)
        _, events = self.send(client, "how do i keep traffic away from broken pods and scale up?")
        done = events[-1]["answer"]
        self.assertEqual((done["state"], done["mode"], done["unknown_citations"]), ("complete", "library", 1))
        self.assertIn("[L1]", done["content"])
        self.assertNotIn("[L9]", done["content"])                     # never cites something it was not given
        self.assertTrue(done["context"])
        self.assertTrue(all(c["kind"] == "post" for c in done["context"]))
        conversation = events[0]["conversation_id"]
        sent = json.loads(script.requests[0].content)
        self.assertIn("<saved_context>\n", sent["messages"][0]["content"])
        self.assertNotIn("lemon cake", sent["messages"][0]["content"])
        spend = self.rows("SELECT model, feature, step, run_id FROM learn_spend ORDER BY created_at")
        self.assertEqual([(r["model"], r["feature"], r["step"]) for r in spend],
                         [("sarvam-prism", "ask", "relevance"), ("sarvam-105b", "ask", "answer"),
                          ("sarvam-prism", "ask", "cite_check")])            # D-78: the [L1] sentence is checked
        checks = client.get(f"/api/v1/answers/ask/{done['id']}/citation-checks").json()
        self.assertEqual([c["label"] for c in checks["checks"]], ["L1"])
        self.assertEqual(spend[1]["run_id"], done["id"])              # the per-answer cap applies to this answer
        home = client.get("/api/v1/ask").json()
        self.assertEqual([c["id"] for c in home["conversations"]], [conversation])
        view = client.get(f"/api/v1/ask/conversations/{conversation}").json()
        self.assertEqual([m["role"] for m in view["messages"]], ["user", "assistant"])
        self.assertEqual(view["messages"][1]["context"], done["context"])

    def test_nothing_relevant_is_said_without_a_model_call_and_a_general_answer_is_labelled(self):
        script, judge = Script(answer("In general, sourdough needs time.")), PrismScript(marker="nothing")
        client = self.ask_client(script, judge)
        _, events = self.send(client, "how long should sourdough proof?")
        done = events[-1]["answer"]
        self.assertEqual((done["content"], done["context"], done["cost_micros"]), (ask_store.NO_MATCH, [], 0))
        self.assertEqual(script.requests, [])                          # no Sarvam call for "nothing saved"
        conversation = events[0]["conversation_id"]
        _, general = self.send(client, "how long should sourdough proof?", conversation, general=True)
        final = general[-1]["answer"]
        self.assertEqual((final["mode"], final["context"]), ("general", []))
        system = json.loads(script.requests[0].content)["messages"][0]["content"]
        self.assertTrue(system.startswith("You are \"Ask My Library\" in Chitragupta. Nothing in this person's"))
        self.assertNotIn("<saved_context>\n", system)

    def test_a_failed_relevance_check_refuses_instead_of_claiming_nothing_is_saved(self):
        script = Script()
        client = self.ask_client(script, PrismScript(status=500))
        response, _ = self.send(client, "how do probes work?")
        self.error(response, 409, "search_unavailable")
        self.assertEqual(script.requests, [])
        self.assertEqual(client.get("/api/v1/ask").json()["conversations"], [])

    def test_restart_mid_answer_is_interrupted_charged_and_can_continue(self):
        script = Script(answer(" pods out."))
        client = self.ask_client(script, PrismScript())
        ask = client.app.state.service.ask
        gate = threading.Event()

        def stalled():                                                # a provider that never finishes
            class Stalled:
                name, model = sarvam.NAME, sarvam.MODEL

                def stream(self, *a, **k):
                    yield "delta", "Probes keep broken"
                    gate.wait(10)
                    raise sarvam.ProviderFailure("provider_connection_lost", None)

                def close(self):
                    pass
            return Stalled()
        ask.provider_factory = stalled
        thread = threading.Thread(target=lambda: self.send(client, "how do probes help?"))
        thread.start()
        for _ in range(200):
            rows = self.rows("SELECT id, state FROM library_messages WHERE role='assistant'")
            if rows:
                break
            threading.Event().wait(0.05)
        answer_id = rows[0]["id"]
        with LibraryRepository(self.path) as repo:                     # the periodic checkpoint saved the text
            ask_store.checkpoint(repo, "alice", answer_id, "Probes keep broken")
        with ask.lock:                                                # the process "restarts": nothing is live
            ask.active.clear()
        with LibraryRepository(self.path) as repo:
            ask_store.recover(repo, set(), set())
        gate.set()
        thread.join(10)
        row = self.rows("SELECT state, reason, content FROM library_messages WHERE id=?", answer_id)[0]
        self.assertEqual((row["state"], row["reason"], row["content"]), ("interrupted", "app_restarted",
                                                                         "Probes keep broken"))
        self.assertEqual(self.rows("SELECT count(*) n FROM learn_spend WHERE state='reserved'")[0]["n"], 0)
        ask.provider_factory = client.app.state.service.learn.provider_factory
        response = client.post(f"/api/v1/ask/messages/{answer_id}/continue")
        self.assertEqual(response.status_code, 200, response.text)
        final = json.loads(response.text.splitlines()[-1])["answer"]
        self.assertEqual((final["state"], final["content"]), ("complete", "Probes keep broken pods out."))

    def test_other_owners_cannot_see_conversations_and_erasure_removes_them(self):
        client = self.ask_client(Script(answer("Probes [L1].")), PrismScript())
        _, events = self.send(client, "probes?")
        conversation, answer_id = events[0]["conversation_id"], events[-1]["answer"]["id"]
        bob = self.map_client(owner="bob")
        self.error(bob.get(f"/api/v1/ask/conversations/{conversation}"), 404, "not_found")
        self.error(bob.get(f"/api/v1/ask/messages/{answer_id}/stream"), 404, "not_found")
        self.error(bob.delete(f"/api/v1/ask/conversations/{conversation}"), 404, "not_found")
        self.assertEqual(bob.get("/api/v1/ask").json()["conversations"], [])
        self.assertEqual(client.post("/api/v1/erasure", json={"confirmation": "erase my library"}).status_code, 200)
        for table in ("library_conversations", "library_messages", "library_message_context"):
            self.assertEqual(self.rows(f"SELECT count(*) n FROM {table}")[0]["n"], 0, table)


def completion(text, prompt=200, completion_tokens=40):
    return {"choices": [{"index": 0, "finish_reason": "stop", "message": {"content": text}}],
            "usage": {"prompt_tokens": prompt, "completion_tokens": completion_tokens}}


class ConnectionTests(AskCase):
    def test_reading_is_free_typing_and_explaining_are_owner_actions(self):
        calls = []

        def judge(request):
            calls.append(request)
            questions = json.loads(request.content)["questions"]
            return httpx.Response(200, json={"answers": {k: {"type": "choice", "choice": "builds_on", "confidence": 0.8}
                                                         for k in questions},
                                             "usage": {"input_tokens": 500, "output_tokens": 0}})
        client = self.ask_client(Script(), PrismScript())
        service = client.app.state.service
        service.learn.prism_factory = lambda: prism.PrismClient(Secret(KEY), transport=httpx.MockTransport(judge))
        explained = []
        service.learn.provider_factory = lambda: sarvam.SarvamChat(Secret(KEY), transport=httpx.MockTransport(
            lambda request: (explained.append(request), httpx.Response(200, json=completion(
                "Both are about keeping a rollout safe.")))[1]))
        anchor = self.item_for(client, "readiness probes")
        view = client.get(f"/api/v1/items/{anchor}/connections").json()
        others = [c["item"]["id"] for c in view["connections"]]
        self.assertIn(self.item_for(client, "horizontal autoscaler"), others)
        cake = next((c for c in view["connections"] if c["item"]["id"] == self.item_for(client, "lemon cake")), None)
        self.assertTrue(cake is None or "meaning" not in cake["reasons"])     # only the exact same-author reason
        self.assertTrue(all(c["relation"] is None for c in view["connections"]))
        self.assertEqual((calls, self.rows("SELECT count(*) n FROM learn_spend")[0]["n"]), ([], 0))   # reading is free
        typed = client.post(f"/api/v1/items/{anchor}/connections/classify")
        self.assertEqual(typed.status_code, 200, typed.text)
        self.assertEqual(len(calls), 1)
        for c in typed.json()["connections"]:      # D-80: author/topic-only neighbours are not sent (nothing to judge)
            self.assertEqual(c["relation"], None if c["kind"] in ("same_author", "shared_topic") else "builds_on")
        self.assertTrue(any(c["relation"] == "builds_on" for c in typed.json()["connections"]))
        other = others[0]
        response = client.post(f"/api/v1/items/{anchor}/connections/{other}/explain")
        self.assertEqual(response.status_code, 200, response.text)
        entry = next(c for c in response.json()["connections"] if c["item"]["id"] == other)
        self.assertEqual(entry["explanation"], "Both are about keeping a rollout safe.")
        body = json.loads(explained[0].content)
        self.assertIsNone(body["reasoning_effort"])
        self.assertIn("<saved_items>", body["messages"][1]["content"])
        features = self.rows("SELECT feature, step, usage_source FROM learn_spend ORDER BY created_at")
        self.assertEqual([(f["feature"], f["step"]) for f in features],
                         [("connections", "relation"), ("connections", "explain")])
        self.assertTrue(all(f["usage_source"] == "reported" for f in features))
        self.error(client.post(f"/api/v1/items/{anchor}/connections/{anchor}/explain"), 404, "not_found")

    def test_a_provider_failure_is_a_named_error_and_its_charge_settles(self):
        """A Sarvam or Prism failure during an owner action says so (not a bare 500); the hold settles."""
        client = self.ask_client(Script(), PrismScript(status=500))
        service = client.app.state.service
        service.learn.provider_factory = lambda: sarvam.SarvamChat(Secret(KEY), transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json={"choices": []})))          # malformed reply
        anchor = self.item_for(client, "readiness probes")
        other = client.get(f"/api/v1/items/{anchor}/connections").json()["connections"][0]["item"]["id"]
        self.error(client.post(f"/api/v1/items/{anchor}/connections/classify"), 502, "ai_provider_failed")
        self.error(client.post(f"/api/v1/items/{anchor}/connections/{other}/explain"), 502, "ai_provider_failed")
        self.assertEqual(self.rows("SELECT count(*) n FROM learn_spend WHERE state != 'settled'")[0]["n"], 0)
        self.assertEqual(self.rows("SELECT count(*) n FROM learn_spend")[0]["n"], 2)
