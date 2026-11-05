"""S2 knowledge index: passages with exact spans, background indexing, hybrid search, isolation and erasure.

Real in-process HTTP over SQLite with invented posts; the deterministic fake embedder from the library-map
tests stands in for bge-small (the real model's ranking is measured by scripts/s2/retrieval_eval.py).
"""
import json
import unittest

from chitragupta.knowledge import chunker, index, retrieve
from chitragupta.library import LibraryRepository
from tests.helpers import envelope, record
from tests.test_learn import Script, answer
from tests.test_library_map import MapCase

LONG = "\n\n".join([
    "# Field notes on invented caches",
    "The quillwort cache keeps forty entries and evicts the oldest one first. " * 6,
    "## Tuning",
    "Raising the limit to ninety trades memory for fewer misses; the zephyrine knob controls the decay. " * 8,
    "## Pitfalls",
    "```python\ncache = Quillwort(limit=40)\ncache.put('alpha', 1)\n```",
    "A stale read happens when the marmalite clock skews between two hosts. " * 9,
])


class ChunkerTests(unittest.TestCase):
    def test_passages_are_exact_spans_with_heading_paths_and_bounded_size(self):
        passages = chunker.chunk(LONG)
        self.assertGreater(len(passages), 2)
        for p in passages:
            self.assertEqual(p.text, LONG[p.start:p.end])          # quotes in a passage are quotes in the source
            self.assertLessEqual(len(p.text), chunker.MAX)
            self.assertEqual(p.text, p.text.strip())
        headings = [p.heading for p in passages]
        self.assertIn("Field notes on invented caches > Tuning", headings)
        self.assertIn("Field notes on invented caches > Pitfalls", headings)
        fenced = next(p for p in passages if "Quillwort(limit=40)" in p.text)
        self.assertIn("```python", fenced.text)
        self.assertIn("cache.put('alpha', 1)\n```", fenced.text)          # a code block is never cut in half
        covered = "".join(LONG[p.start:p.end] for p in passages).replace("\n", "").replace(" ", "")
        self.assertEqual(covered, LONG.replace("\n", "").replace(" ", ""))   # nothing is lost between passages

    def test_short_empty_and_unbroken_texts(self):
        self.assertEqual(chunker.chunk(""), [])
        self.assertEqual(chunker.chunk("  \n\n "), [])
        one = chunker.chunk("A short invented post about tea.")
        self.assertEqual([(p.start, p.end, p.heading) for p in one], [(0, 32, None)])
        unbroken = "x" * 5000                                          # no boundary at all: hard cuts, still bounded
        parts = chunker.chunk(unbroken)
        self.assertEqual("".join(p.text for p in parts), unbroken)
        self.assertTrue(all(len(p.text) <= chunker.MAX for p in parts))
        heading = chunker.chunk("# " + "h" * 3000 + "\n\nbody")       # an absurd heading cannot break the row limit
        self.assertTrue(all(len(p.text) <= chunker.MAX for p in heading))

    def test_query_terms_and_fusion(self):
        self.assertEqual(retrieve.terms("How does the quillwort cache evict?"), ["quillwort", "cache", "evict"])
        self.assertIsNone(retrieve.fts_expression("what is it"))
        owners = {"p1": "A", "p2": "B", "p3": "A", "e1": None}
        ranked = retrieve.fuse(["p2", "p1", "e1"], ["p1", "p3"], ["A"], {"A": "p3"}, owners)
        order = [pid for pid, _ in ranked]
        # Item A is found by words, passage meaning and item meaning: both its passages outrank item B's, and
        # its best passage (found by words and meaning) comes first. Research evidence (no item) ranks by itself.
        self.assertEqual(order[:2], ["p1", "p3"])
        self.assertLess(order.index("p3"), order.index("p2"))
        self.assertIn("e1", order)
        self.assertEqual([i for i, _, _ in retrieve.by_item(ranked, owners)], ["A", "B"])


class IndexFlowTests(MapCase):
    def setUp(self):
        super().setUp()
        rows = [record(30, text=LONG), record(31, text="dbx a short invented note about sea salt")]
        self.raw = json.dumps(envelope(*rows)).encode()

    def rows(self, sql, *args):
        with LibraryRepository(self.path, readonly=True) as repo:
            return [tuple(r) for r in repo.connection.execute(sql, args)]

    def idle(self, client, timeout=20):
        """Wait for the background thread (organizing, then indexing) without needing an organize job."""
        import time
        client.get("/api/v1/library-map")
        deadline = time.monotonic() + timeout
        while self.organizer.running() and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertFalse(self.organizer.running())

    def search(self, client, q):
        response = client.get("/api/v1/library-map/search", params={"q": q})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_import_indexes_passages_and_search_finds_the_paragraph_inside_a_long_post(self):
        client = self.map_client()
        self.do_import(client)
        self.settle(client)
        with LibraryRepository(self.path, readonly=True) as repo:
            visible = len(index.current_sources(repo, "alice"))
            self.assertFalse(index.has_pending(repo, "alice", "bge-small-en-v1.5@aa8f8b06"))
        sources = self.rows("SELECT count(*), sum(model IS NOT NULL) FROM knowledge_sources WHERE owner_id='alice'")[0]
        self.assertEqual(sources, (visible, visible))                 # every visible post, all with vectors
        long_item = self.item_for(client, "Field notes on invented caches")
        self.assertGreater(self.rows("SELECT count(*) FROM knowledge_passages WHERE item_id=?", long_item)[0][0], 2)
        # A natural question longer than 8 words still works (any-word passage search, no exact-words refusal).
        found = self.search(client, "what happens when the marmalite clock skews between hosts in this cache")
        top = found["items"][0]
        self.assertEqual(top["item"]["id"], long_item)
        self.assertIn("words", top["matched"])
        self.assertIn("marmalite", top["passage"]["excerpt"])
        self.assertEqual(top["passage"]["heading"], "Field notes on invented caches > Pitfalls")
        self.assertEqual(top["passage"]["kind"], "post")

    def test_a_completed_learn_answer_becomes_searchable_and_clearing_forgets_it(self):
        script = Script(answer("The post says the vellichor ratio doubles each epoch."))
        client = self.map_client(script)
        self.do_import(client)
        self.settle(client)
        item = self.item_for(client, "sea salt")
        response = client.post(f"/api/v1/items/{item}/learn/messages", json={"text": "What ratio grows?"})
        self.assertEqual(response.status_code, 200, response.text)
        client.get("/api/v1/library-map")                              # a Home read starts the index catch-up
        self.settle(client)
        hit = next(i for i in self.search(client, "vellichor ratio")["items"] if i["item"]["id"] == item)
        self.assertEqual(hit["passage"]["kind"], "learn_answer")
        self.assertEqual(self.rows("SELECT count(*) FROM knowledge_sources WHERE kind='learn_answer'")[0][0], 1)
        self.assertEqual(client.delete(f"/api/v1/items/{item}/learn").status_code, 204)
        # Forgotten in the same transaction as the conversation, before any background pass.
        self.assertEqual(self.rows("SELECT count(*) FROM knowledge_passages WHERE kind='learn_answer'")[0][0], 0)
        self.assertEqual(self.rows("SELECT count(*) FROM knowledge_fts WHERE knowledge_fts MATCH 'vellichor'")[0][0], 0)

    def test_notes_removed_items_and_other_owners_never_appear(self):
        client = self.map_client()
        self.do_import(client)
        self.settle(client)
        item = self.item_for(client, "sea salt")
        detail = client.get(f"/api/v1/items/{item}").json()
        response = client.put(f"/api/v1/items/{item}/annotation", headers={"If-Match": str(detail["annotation"]["version"])},
                              json={"note": "private ostrakon note"})
        self.assertEqual(response.status_code, 200, response.text)
        client.get("/api/v1/library-map")
        self.settle(client)
        self.assertEqual(self.search(client, "ostrakon")["items"], [])
        self.assertEqual(self.rows("SELECT count(*) FROM knowledge_fts WHERE knowledge_fts MATCH 'ostrakon'")[0][0], 0)
        bob = self.map_client(owner="bob")
        bob.get("/api/v1/library-map")
        self.settle(bob)
        self.assertNotIn(item, [i["item"]["id"] for i in self.search(bob, "marmalite clock sea salt")["items"]])
        removed = client.post(f"/api/v1/items/{item}/removal")
        self.assertEqual(removed.status_code, 200, removed.text)
        client.get("/api/v1/library-map")
        self.settle(client)
        self.assertNotIn(item, [i["item"]["id"] for i in self.search(client, "sea salt")["items"]])
        self.assertEqual(self.rows("SELECT count(*) FROM knowledge_sources WHERE source_id=?", item)[0][0], 0)

    def test_words_first_then_vectors_and_changed_revisions_reindex(self):
        client = self.map_client()
        self.organizer.embedder = type("Missing", (), {"issue": lambda self: "embedding_model_missing"})()
        self.do_import(client)
        self.idle(client)
        self.assertEqual(self.rows("SELECT count(*) FROM passage_vectors")[0][0], 0)    # words-only index
        self.assertGreater(self.rows("SELECT count(*) FROM knowledge_passages")[0][0], 0)
        self.assertTrue(self.search(client, "zephyrine knob")["items"])
        self.organizer.embedder = self.fake                             # the model arrives: vectors are added
        self.idle(client)
        self.settle(client)
        self.assertEqual(self.rows("SELECT count(*) FROM knowledge_sources WHERE model IS NULL AND passages>0")[0][0], 0)
        self.assertGreater(self.rows("SELECT count(*) FROM passage_vectors")[0][0], 0)
        with LibraryRepository(self.path) as repo:                      # a source whose revision moved on
            repo.connection.execute("UPDATE knowledge_sources SET revision='stale' WHERE kind='post'")
            repo.connection.commit()
        self.idle(client)
        self.assertEqual(self.rows("SELECT count(*) FROM knowledge_sources WHERE revision='stale'")[0][0], 0)

    def test_erasure_leaves_no_passage_text_in_the_database_file(self):
        client = self.map_client()
        self.do_import(client)
        self.settle(client)
        self.assertGreater(self.rows("SELECT count(*) FROM knowledge_fts WHERE knowledge_fts MATCH 'zephyrine'")[0][0], 0)
        response = client.post("/api/v1/erasure", json={"confirmation": "erase my library"})
        self.assertEqual(response.status_code, 200, response.text)
        for table in ("knowledge_sources", "knowledge_passages", "passage_vectors", "knowledge_fts"):
            self.assertEqual(self.rows(f"SELECT count(*) FROM {table} WHERE owner_id='alice'")[0][0], 0, table)
        data = b"".join(p.read_bytes() for p in self.path.parent.glob(self.path.name + "*"))
        for word in (b"zephyrine", b"marmalite", b"quillwort"):
            self.assertNotIn(word, data)
