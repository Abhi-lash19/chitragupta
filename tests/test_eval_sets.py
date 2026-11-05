"""Integrity of the S0 evaluation sets (tests/eval). Offline; checks structure and labels, not model quality.

R1/R2 are invented (reserved example domains, synth_ authors). R3 lists real public URLs and is used only by
networked evaluation scripts; here it is only checked for internal consistency.
"""
import json
from pathlib import Path
import re
import unittest

EVAL = Path(__file__).with_name("eval")
TYPES = {"builds_on", "alternative_to", "contradicts", "same_idea", "uses", "unrelated"}
RESERVED = re.compile(r"^https://([a-z0-9-]+\.)*example\.(com|org|net)(/|$)")


def load(name):
    return json.loads((EVAL / name).read_text(encoding="utf-8"))


class EvalSetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.items = {i["id"]: i for i in load("r1_library.json")["items"]}
        cls.questions = load("r1_questions.json")["questions"]
        cls.pairs = load("r2_pairs.json")["pairs"]
        cls.r3 = load("r3_research.json")["questions"]

    def test_library_is_invented_and_complete(self):
        self.assertEqual(len(self.items), 300)
        for item in self.items.values():
            self.assertIn(item["kind"], ("post", "readme"))
            self.assertTrue(item["author"].startswith("synth_"), item["id"])
            for link in item["links"]:
                self.assertRegex(link, RESERVED, item["id"])
        self.assertEqual(sum(1 for i in self.items.values() if not i["text"]), 9)   # metadata-only bookmarks

    def test_questions_reference_real_items_and_paragraphs(self):
        self.assertEqual(len(self.questions), 40)
        self.assertEqual(sum(not q["answerable"] for q in self.questions), 6)
        for q in self.questions:
            self.assertEqual(q["answerable"], bool(q["relevant"]), q["id"])
            self.assertEqual(q["mode"] == "learn", q["anchor"] is not None, q["id"])
            if q["relevant"]:
                self.assertTrue(any(r["grade"] == 2 for r in q["relevant"]), q["id"])
            for r in q["relevant"]:
                item = self.items[r["item"]]
                self.assertNotEqual(r["item"], q["anchor"], q["id"])
                self.assertTrue(item["text"], q["id"])
                if item["kind"] == "readme":
                    self.assertIsNotNone(r["paragraph"], q["id"])
                if r["paragraph"] is not None:
                    self.assertLess(r["paragraph"], len(item["text"].split("\n\n")), q["id"])

    def test_pairs_cover_every_relationship_type(self):
        self.assertEqual(len(self.pairs), 30)
        self.assertEqual({p["type"] for p in self.pairs}, TYPES)
        for p in self.pairs:
            self.assertIn(p["a"], self.items)
            self.assertIn(p["b"], self.items)

    def test_research_set_is_consistent(self):
        self.assertEqual(len(self.r3), 12)
        for q in self.r3:
            urls = {s["url"] for s in q["sources"]}
            self.assertEqual(len(q["sources"]), 6, q["id"])
            self.assertEqual(sum(s["quality"] == "primary" for s in q["sources"]), 3, q["id"])
            for claim in q["claims"]:
                self.assertIn(claim["source"], urls, q["id"])
                self.assertIn(claim["verdict"], ("supported", "contradicted", "insufficient"))
                self.assertTrue(8 <= len(claim["quote"]) <= 160, q["id"])


if __name__ == "__main__":
    unittest.main()
