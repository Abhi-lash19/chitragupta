"""Library map: automatic organizing, the owner's corrections, Sarvam decisions within the shared allowance.

Real in-process HTTP over SQLite with invented posts. The embedding model is replaced by a deterministic fake
(each topic gets its own direction; a post marked ``[[Topic]]`` points at it), so the policy, the background
organizer and the storage are exercised exactly; one smoke test loads the real pinned model when it is present.
Sarvam runs through the real adapter over a scripted transport. No socket is opened.
"""
import hashlib
import json
import re
import time
import unittest

import httpx
import numpy as np
from fastapi.testclient import TestClient

from chitragupta.api import create_app
from chitragupta.api.settings import Settings
from chitragupta.learn import sarvam
from chitragupta.library import LibraryRepository
from chitragupta.organize import classifier
from chitragupta.organize.classifier import Node, decide
from chitragupta.organize.embedder import Embedder
from tests.helpers import envelope, record
from tests.test_learn import LearnCase, chunk, sse, usage

# Invented marker words (never keywords) saying which topics a post is "about" for the fake model.
CODES = {"agentsx": "AI Agents", "kubex": "Containers & Kubernetes", "dbx": "Databases", "apix": "Backend & APIs",
         "toolx": "Developer Tools"}
MARK = re.compile(r"\b(" + "|".join(CODES) + r")\b")


def direction(name: str, dim=384):
    seed = int.from_bytes(hashlib.sha256(name.encode()).digest()[:8], "little")
    v = np.random.default_rng(seed).standard_normal(dim).astype(np.float32)
    return v / np.linalg.norm(v)


class FakeEmbedder:
    """Topic prototypes get their own direction; a post's marker words say which ones it is about."""

    def __init__(self):
        self.calls = 0

    def issue(self):
        return None

    def passages(self, texts):
        return np.stack([direction(t.split(". ")[0]) for t in texts])

    def posts(self, texts):
        self.calls += len(texts)
        out = []
        for text in texts:
            names = [CODES[code] for code in MARK.findall(text)]
            v = sum((direction(n) for n in names), np.zeros(384, np.float32)) if names else direction("noise " + text)
            v = v + 0.05 * direction("jitter " + text)
            out.append(v / np.linalg.norm(v))
        return np.stack(out)

    def query(self, text):
        return self.posts([text])[0]


POSTS = [
    "agentsx planning loops that call tools by themselves",                    # clear meaning
    "Ship a container image to a kubex cluster with docker",                   # keyword + meaning
    "dbx apix tradeoffs in one diagram",                                       # close call: review
    "Lunch photos from the weekend trip",                                      # fits nothing
    "agentsx toolx a tiny repo https://github.com/acme/agentkit",              # GitHub + technical
]


class MapCase(LearnCase):
    def setUp(self):
        super().setUp()
        rows = [record(10 + i, text=t) for i, t in enumerate(POSTS)]
        self.raw = json.dumps(envelope(*rows)).encode()

    def map_client(self, script=None, owner="alice"):
        client = self.client(script, owner=owner)
        self.organizer = client.app.state.service.organizer
        self.fake = FakeEmbedder()
        self.organizer.embedder = self.fake
        return client

    def do_import(self, client, raw=None):
        raw = raw or self.raw
        response = client.post("/api/v1/imports?expected_digest=" + hashlib.sha256(raw).hexdigest(),
                               headers={"Content-Type": "application/json"}, content=raw)
        self.assertEqual(response.status_code, 200, response.text)

    def settle(self, client, timeout=20):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            status = client.get("/api/v1/library-map/status").json()
            job = status["job"]
            if job and job["state"] not in ("queued", "running") and not status["running"]:
                return status
            time.sleep(0.05)
        self.fail("organizer did not finish")

    def item_for(self, client, fragment):
        with LibraryRepository(self.path, readonly=True) as repo:
            for item in repo.list_items("alice", limit=50)["items"]:
                if fragment in repo.get_item("alice", item["id"])["text"]:
                    return item["id"]
        self.fail("post not found")

    def node(self, tree, *names):
        level = tree["categories"]
        found = None
        for name in names:
            found = next(n for n in level if n["name"] == name)
            level = found["children"]
        return found


class PolicyTests(unittest.TestCase):
    """The measured placement policy on hand-made scores (no model)."""

    def setUp(self):
        self.nodes = {
            "cat": Node("cat", 0, None, "cat", False), "a": Node("a", 1, "cat", "cat", False),
            "b": Node("b", 1, "cat", "cat", False), "c": Node("c", 1, "cat", "cat", False),
            "d": Node("d", 1, "cat", "cat", False), "a1": Node("a1", 2, "a", "cat", False),
            "gh": Node("gh", 0, None, "gh", True), "gh-tools": Node("gh-tools", 1, "gh", "gh", True)}

    def run_policy(self, scores, **kw):
        args = dict(keyword_hits=set(), github_link=False, rejected=set(), confirmed_neighbours=[]) | kw
        return decide(scores, self.nodes, **args)

    def test_thresholds_rejections_and_subtopics(self):
        close = {"a": 0.62, "b": 0.60, "c": 0.59, "d": 0.40, "a1": 0.5, "gh-tools": 0.3}
        review = self.run_policy(close)
        self.assertEqual((review.status, review.accepted), ("review", []))
        self.assertEqual([n for n, _ in review.suggested], ["a", "b", "c"])
        keyed = self.run_policy(close, keyword_hits={"c", "d", "a1"})     # d has a keyword but not the meaning
        self.assertEqual([(n, r) for n, _, r in keyed.accepted], [("c", "keyword_and_meaning")])
        clear = self.run_policy({**close, "a": 0.60 + classifier.MARGIN, "b": 0.60}, keyword_hits={"a1"})
        self.assertEqual([(n, r) for n, _, r in clear.accepted], [("a", "clear_meaning"), ("a1", "keyword")])
        self.assertEqual(self.run_policy({"a": 0.40, "b": 0.30, "c": 0.2, "d": 0.1}).status, "unsorted")
        rejected = self.run_policy({**close, "a": 0.9}, rejected={"a"})
        self.assertNotIn("a", [n for n, *_ in rejected.accepted] + [n for n, _ in rejected.suggested]
                         + [n for n, _ in rejected.candidates])

    def test_github_link_and_confirmed_neighbour(self):
        scores = {"a": 0.62, "b": 0.61, "c": 0.3, "d": 0.2, "a1": 0.1, "gh-tools": 0.4}
        repo = self.run_policy(scores, github_link=True)
        self.assertEqual(([n for n, *_ in repo.accepted], repo.status), (["gh-tools"], "review"))
        like = self.run_policy(scores, confirmed_neighbours=[(classifier.NEAR, ["b"])])
        self.assertEqual([(n, r) for n, _, r in like.accepted], [("b", "like_confirmed")])
        far = self.run_policy(scores, confirmed_neighbours=[(classifier.NEAR - 0.01, ["b"])])
        self.assertEqual(far.status, "review")


class OrganizeFlowTests(MapCase):
    def test_import_organizes_in_background_and_home_shows_the_tree(self):
        client = self.map_client()
        # Read directly: a library-map read would itself wake the organizer and race with this check.
        with LibraryRepository(self.path, readonly=True) as repo:
            self.assertEqual(repo.connection.execute("SELECT count(*) FROM taxonomy_nodes").fetchone()[0], 0)
        self.do_import(client)                          # no worker command: the import queues the work
        status = self.settle(client)
        self.assertEqual((status["job"]["trigger"], status["job"]["state"], status["pending_items"]),
                         ("import", "done", 0))
        tree = client.get("/api/v1/library-map").json()
        self.assertTrue(tree["seeded"])
        self.assertEqual(tree["total_items"], len(self.items) + len(POSTS))
        self.assertEqual(self.node(tree, "AI & Machine Learning", "AI Agents")["item_count"], 2)
        self.assertEqual(self.node(tree, "DevOps & Cloud", "Containers & Kubernetes")["item_count"], 1)
        github = self.node(tree, "GitHub")
        self.assertEqual((github["item_count"], self.node(tree, "GitHub", "Developer Tools")["item_count"]), (1, 1))
        review = client.get("/api/v1/library-map/review").json()
        close_call = self.item_for(client, "tradeoffs in one diagram")
        entry = next(e for e in review["items"] if e["item"]["id"] == close_call)
        self.assertEqual({s["path"][-1]["name"] for s in entry["suggestions"][:2]}, {"Databases", "Backend & APIs"})
        unsorted = client.get("/api/v1/library-map/review?status=unsorted").json()
        self.assertIn(self.item_for(client, "Lunch photos"), [e["item"]["id"] for e in unsorted["items"]])
        node = client.get(f"/api/v1/library-map/nodes/{self.node(tree, 'AI & Machine Learning')['id']}"
                          "?sort=best_match").json()
        self.assertEqual(node["total"], 2)
        self.assertEqual(node["path"][0]["name"], "AI & Machine Learning")
        reasons = {p["reason"] for i in node["items"] for p in i["placements"]}
        self.assertLessEqual(reasons, {"clear_meaning", "keyword_and_meaning"})
        # A second import with no new posts does not embed anything again.
        before = self.fake.calls
        client.post("/api/v1/library-map/organize")
        self.settle(client)
        self.assertEqual(self.fake.calls, before)

    def test_existing_posts_are_organized_without_any_action_and_only_once(self):
        client = self.map_client()          # posts already in the library (imported before organizing existed)
        client.get("/api/v1/library-map")   # opening Home is enough: no button, no worker command
        status = self.settle(client)
        self.assertEqual((status["job"]["trigger"], status["job"]["state"], status["pending_items"]),
                         ("import", "done", 0))
        self.assertEqual(status["organized_items"], status["total_items"])
        first, calls = status["job"]["id"], self.fake.calls
        for _ in range(3):                  # unchanged posts are never queued or embedded again
            client.get("/api/v1/library-map")
            self.assertFalse(self.organizer.running())
        self.assertEqual((self.settle(client)["job"]["id"], self.fake.calls), (first, calls))
        # After a restart, an interrupted job resumes as soon as the server starts, before anyone opens Home.
        with LibraryRepository(self.path) as repo:
            repo.connection.execute("UPDATE organize_jobs SET state='running', finished_at=NULL WHERE id=?", (first,))
            repo.connection.execute("DELETE FROM item_organize_state WHERE item_id=?", (self.items[0],))
            repo.connection.commit()
        app = create_app(settings=Settings(self.path, "alice"), start_background=True)
        organizer = app.state.service.organizer
        organizer.embedder = FakeEmbedder()
        app.state.service.github.token_path = self.path.parent / "no-github-token"   # never the real token
        with TestClient(app):
            deadline = time.monotonic() + 20
            while organizer.running() and time.monotonic() < deadline:
                time.sleep(0.05)
        self.assertFalse(organizer.running())
        with LibraryRepository(self.path, readonly=True) as repo:
            job = repo.connection.execute("SELECT id, state FROM organize_jobs WHERE owner_id='alice' "
                                          "ORDER BY created_at DESC").fetchone()
            organized = repo.connection.execute("SELECT 1 FROM item_organize_state WHERE item_id=?", (self.items[0],))
            self.assertEqual((tuple(job), bool(organized.fetchone())), ((first, "done"), True))

    def test_a_failed_automatic_run_waits_before_trying_again(self):
        client = self.map_client()

        def broken(texts):
            raise RuntimeError("model crashed")

        self.fake.posts = broken
        client.get("/api/v1/library-map")
        failed = self.settle(client)["job"]
        self.assertEqual((failed["state"], failed["error"]), ("failed", "internal_error"))
        client.get("/api/v1/library-map")   # no retry loop on every Home read
        self.assertFalse(self.organizer.running())
        self.assertEqual(self.settle(client)["job"]["id"], failed["id"])
        del self.fake.posts                 # repaired; the back-off has passed
        self.organizer.retry_at = 0
        client.get("/api/v1/library-map")
        self.assertEqual(self.settle(client)["pending_items"], 0)

    def test_topic_edits_recheck_waiting_posts_and_posts_sort_alphabetically(self):
        client = self.map_client()
        self.do_import(client)
        self.settle(client)
        tree = client.get("/api/v1/library-map").json()
        close_call = self.item_for(client, "tradeoffs in one diagram")
        self.assertEqual(client.get(f"/api/v1/items/{close_call}/placements").json()["status"], "review")
        databases = self.node(tree, "Software Engineering", "Databases")
        edited = client.put(f"/api/v1/library-map/nodes/{databases['id']}", headers={"If-Match": f'"{databases["version"]}"'},
                            json={"name": "Databases", "description": databases["description"],
                                  "keywords": databases["keywords"] + ["tradeoffs"]})
        self.assertEqual(edited.status_code, 200, edited.text)
        status = self.settle(client)        # the edit alone re-checks posts waiting for review
        self.assertEqual(status["job"]["trigger"], "owner")
        view = client.get(f"/api/v1/items/{close_call}/placements").json()
        self.assertEqual((view["status"], [p["path"][-1]["name"] for p in view["placed"]]), ("placed", ["Databases"]))
        agents = self.node(tree, "AI & Machine Learning")["id"]
        texts = {s: [client.get(f"/api/v1/items/{i['item']['id']}").json()["text"][:20] for i in
                     client.get(f"/api/v1/library-map/nodes/{agents}?sort={s}").json()["items"]] for s in ("a_z", "z_a")}
        self.assertEqual(texts["a_z"], ["agentsx planning loo", "agentsx toolx a tiny"])
        self.assertEqual(texts["z_a"], texts["a_z"][::-1])
        self.error(client.get(f"/api/v1/library-map/nodes/{agents}?sort=title"), 400, "invalid_request")

    def test_owner_corrections_win_and_are_remembered(self):
        client = self.map_client()
        self.do_import(client)
        self.settle(client)
        tree = client.get("/api/v1/library-map").json()
        agents = self.node(tree, "AI & Machine Learning", "AI Agents")
        databases = self.node(tree, "Software Engineering", "Databases")
        clear = self.item_for(client, "planning loops")
        close_call = self.item_for(client, "tradeoffs in one diagram")
        moved = client.post(f"/api/v1/items/{clear}/placements", json={"node_id": agents["id"], "action": "reject"})
        self.assertEqual(moved.status_code, 200, moved.text)
        client.post(f"/api/v1/items/{clear}/placements", json={"node_id": databases["id"], "action": "accept"})
        chosen = client.post(f"/api/v1/items/{close_call}/placements",
                             json={"node_id": databases["id"], "action": "accept"}).json()
        self.assertEqual((chosen["status"], chosen["decided_by"], chosen["suggested"]), ("placed", "owner", []))
        # Re-organizing (an owner run re-checks review items) never undoes the owner's choices.
        client.post("/api/v1/library-map/organize")
        self.settle(client)
        view = client.get(f"/api/v1/items/{clear}/placements").json()
        self.assertEqual([p["path"][-1]["name"] for p in view["placed"]], ["Databases"])
        self.assertEqual([p["path"][-1]["name"] for p in view["rejected"]], ["AI Agents"])
        self.assertEqual(view["placed"][0]["origin"], "manual")
        # Correction learning: a new post almost identical to an owner-placed one follows it.
        twin = json.dumps(envelope(record(40, text="dbx apix tradeoffs in one diagram!"))).encode()
        self.do_import(client, twin)
        self.settle(client)
        new = self.item_for(client, "tradeoffs in one diagram!")
        placed = client.get(f"/api/v1/items/{new}/placements").json()["placed"]
        self.assertEqual([(p["path"][-1]["name"], p["reason"]) for p in placed], [("Databases", "like_confirmed")])

    def test_editing_the_tree_and_archiving(self):
        client = self.map_client()
        self.do_import(client)
        self.settle(client)
        tree = client.get("/api/v1/library-map").json()
        engineering = self.node(tree, "Software Engineering")
        created = client.post("/api/v1/library-map/nodes", json={"parent_id": engineering["id"], "name": "Data Modeling",
                                                                "keywords": ["schema", "Schema"]})
        self.assertEqual(created.status_code, 200, created.text)
        self.assertEqual(created.json()["keywords"], ["schema"])
        self.error(client.post("/api/v1/library-map/nodes", json={"parent_id": engineering["id"], "name": "databases"}),
                   409, "topic_exists")
        node = created.json()
        self.error(client.put(f"/api/v1/library-map/nodes/{node['id']}", headers={"If-Match": '"9"'},
                              json={"name": "Modeling", "description": "", "keywords": []}), 412, "version_mismatch")
        renamed = client.put(f"/api/v1/library-map/nodes/{node['id']}", headers={"If-Match": '"1"'},
                             json={"name": "Data Modeling & Schemas", "description": "Schemas", "keywords": []})
        self.assertEqual((renamed.json()["name"], renamed.json()["version"]), ("Data Modeling & Schemas", 2))
        agents = self.node(tree, "AI & Machine Learning", "AI Agents")
        archived = client.request("DELETE", f"/api/v1/library-map/nodes/{agents['id']}",
                                  headers={"If-Match": f'"{agents["version"]}"'}).json()
        self.assertEqual(archived["affected_items"], 2)
        self.assertEqual(self.settle(client)["job"]["trigger"], "owner")   # archiving re-checks waiting posts
        clear = self.item_for(client, "planning loops")
        view = client.get(f"/api/v1/items/{clear}/placements").json()
        self.assertEqual((view["status"], view["placed"]), ("unsorted", []))   # it was only about AI Agents
        self.assertNotIn("AI Agents", [c["name"] for c in self.node(client.get("/api/v1/library-map").json(),
                                                                   "AI & Machine Learning")["children"]])

    def test_search_fuses_exact_words_and_meaning(self):
        client = self.map_client()
        self.do_import(client)
        self.settle(client)
        found = client.get("/api/v1/library-map/search", params={"q": "docker"}).json()
        self.assertTrue(found["meaning_used"])
        self.assertIn("Containers & Kubernetes", [t["path"][-1] for t in found["topics"]])
        self.assertEqual(found["items"][0]["item"]["id"], self.item_for(client, "container image"))
        self.assertIn("words", found["items"][0]["matched"])
        meaning = client.get("/api/v1/library-map/search", params={"q": "agentsx"}).json()
        self.assertIn(self.item_for(client, "planning loops"),
                      [i["item"]["id"] for i in meaning["items"] if "meaning" in i["matched"]])

    def test_erasure_removes_the_map_and_other_owners_see_nothing(self):
        client = self.map_client()
        self.do_import(client)
        self.settle(client)
        bob = self.map_client(owner="bob")
        clear = self.item_for(client, "planning loops")
        self.error(bob.get(f"/api/v1/items/{clear}/placements"), 404, "not_found")
        bob.get("/api/v1/library-map")
        self.settle(bob)                    # bob's own post is organized automatically, in bob's own map
        self.assertEqual(bob.get("/api/v1/library-map").json()["total_items"], 1)
        response = client.post("/api/v1/erasure", json={"confirmation": "erase my library"})
        self.assertEqual(response.status_code, 200, response.text)
        with LibraryRepository(self.path, readonly=True) as repo:
            for table in ("taxonomy_nodes", "item_placements", "item_organize_state", "item_vectors", "organize_jobs"):
                self.assertEqual(repo.connection.execute(f"SELECT count(*) FROM {table} WHERE owner_id='alice'")
                                 .fetchone()[0], 0, table)


class SarvamDecisionTests(MapCase):
    def review_items(self, client):
        self.do_import(client)
        self.settle(client)
        return client.get("/api/v1/library-map/review").json()["items"]

    def reply(self, decisions, prompt=900, completion=120):
        return sse(chunk(json.dumps({"decisions": decisions})), chunk(finish="stop"), usage(prompt, completion, 40))

    def test_decisions_place_items_within_the_shared_allowance(self):
        client = self.map_client()
        entries = self.review_items(client)
        close_call = self.item_for(client, "tradeoffs in one diagram")
        databases = self.node(client.get("/api/v1/library-map").json(), "Software Engineering", "Databases")["id"]
        decided = []

        def answer(request):
            body = json.loads(request.content)
            posts = json.loads(body["messages"][1]["content"].split("<posts>\n")[1].split("\n</posts>")[0])
            topics = json.loads(body["messages"][1]["content"].split("<topics>\n")[1].split("\n</topics>")[0])
            code = next(t["code"] for t in topics if t["topic"].endswith("Databases"))
            for post in posts:
                decided.append(post)
            return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=self.reply(
                [{"post": p["post"], "topics": [code] if code in p["choices"] else []} for p in posts]
                + [{"post": posts[0]["post"], "topics": ["t999"]}]))     # a duplicate, invalid answer is ignored

        client.app.state.service.organizer.provider_factory = lambda: sarvam.SarvamChat(
            sarvam.load_secret(self.key_file), transport=httpx.MockTransport(answer))
        response = client.post("/api/v1/library-map/decide", json={"item_limit": 10, "max_micros": 5_000_000})
        self.assertEqual(response.status_code, 200, response.text)
        status = self.settle(client)
        job = status["job"]
        self.assertEqual((job["kind"], job["state"], job["calls"], job["done"]), ("decide", "done", 1, len(entries)))
        self.assertNotIn("Lunch photos", json.dumps(decided))       # unsorted posts are never sent
        view = client.get(f"/api/v1/items/{close_call}/placements").json()
        self.assertEqual((view["status"], view["decided_by"]), ("placed", "sarvam"))
        self.assertEqual([(p["node_id"], p["origin"]) for p in view["placed"]], [(databases, "sarvam")])
        spend = self.spend_rows()
        self.assertEqual([(s["state"], s["usage_source"], s["input_tokens"]) for s in spend], [("settled", "reported", 900)])
        self.assertEqual(job["spent_micros"], spend[0]["spent_micros"])
        self.assertEqual(status["budget"]["spent_micros"], spend[0]["spent_micros"])   # one shared allowance
        with LibraryRepository(self.path, readonly=True) as repo:
            tag = repo.connection.execute("SELECT kind, job_id FROM provider_spend_tags").fetchall()
        self.assertEqual([tuple(t) for t in tag], [("organize_decide", job["id"])])

    def test_caps_are_checked_before_anything_is_sent(self):
        def unreachable(_request):
            raise AssertionError("Sarvam must not be called")

        client = self.map_client()
        self.review_items(client)
        client.app.state.service.organizer.provider_factory = lambda: sarvam.SarvamChat(
            sarvam.load_secret(self.key_file), transport=httpx.MockTransport(unreachable))
        self.error(client.post("/api/v1/library-map/decide", json={"item_limit": 5, "max_micros": 100_000_001}),
                   400, "invalid_request")
        client.post("/api/v1/library-map/decide", json={"item_limit": 5, "max_micros": 1})
        status = self.settle(client)
        self.assertEqual((status["job"]["state"], status["job"]["error"], status["job"]["calls"]),
                         ("done", "job_budget_reached", 0))
        self.assertEqual(self.spend_rows(), [])
        self.key_file.write_text("SARVAM_DATA_RETENTION=none\nSARVAM_TRAINING=opted_out\n")
        self.error(client.post("/api/v1/library-map/decide", json={"item_limit": 5, "max_micros": 1000}),
                   409, "learn_key_missing")


@unittest.skipIf(Embedder().issue(), "pinned embedding model not present in tmp/phase3-models")
class PinnedModelSmokeTest(unittest.TestCase):
    def test_pinned_model_loads_offline_and_ranks_an_invented_post(self):
        embedder = Embedder()
        posts = embedder.posts(["A planner agent that calls tools and retries failed steps on its own",
                                " ".join(["word"] * 900)])
        self.assertEqual(posts.shape, (2, 384))
        self.assertTrue(np.allclose(np.linalg.norm(posts, axis=1), 1, atol=1e-5))
        names = ["AI Agents. Autonomous AI agents that plan, call tools and act.",
                 "Databases. SQL, PostgreSQL, indexing and queries.",
                 "Interviews. Preparing for technical and coding interviews."]
        scores = embedder.passages(names) @ posts[0]
        self.assertEqual(int(np.argmax(scores)), 0)
