"""synthetic-620 fixture: determinism, documented aggregate shape, invented values and contract fit."""
import collections
import importlib.util
import json
import re
import unittest

from tests import synthetic620 as s
from tests.helpers import OfflineCase
from chitragupta.ingestion import read_export

HAS_API = importlib.util.find_spec("pydantic") is not None
URL = re.compile(r"(?:https?|javascript|data):[^\s\"'<>]*", re.IGNORECASE)
RESERVED = (".example.com", ".example.net", ".example.org", ".test", ".invalid")


class GeneratorTests(OfflineCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = s.export_payload()
        cls.rows = cls.payload["tweets"]
        cls.dataset = s.mock_dataset()

    def test_regeneration_is_byte_identical_and_committed_dataset_is_current(self):
        self.assertEqual(s.render_mock(), s.render_mock())
        self.assertEqual(json.dumps(s.export_payload()), json.dumps(self.payload))
        self.assertNotEqual(json.dumps(s.export_payload(s.SEED + 1)), json.dumps(self.payload))
        self.assertEqual(s.MOCK_PATH.read_text(encoding="utf-8"), s.render_mock(),
                         "web/src/mocks/synthetic620.gen.json is stale: run `python -m tests.synthetic620 write`")

    def test_unchanged_validator_accepts_every_record(self):
        envelope = read_export(self.export(self.payload))
        self.assertEqual(len(envelope.records), 620)
        self.assertTrue(all(record.item is not None for record in envelope.records))
        states = collections.Counter(r.item.quality["body_state"] for r in envelope.records)
        self.assertEqual(states, {"text_present": 618, "metadata_only": 2})

    def test_documented_exact_shapes(self):
        rows = self.rows
        self.assertEqual(sorted(collections.Counter(len(r) for r in rows).items()),
                         [(18, 400), (27, 178), (28, 38), (29, 3), (32, 1)])
        nulls = [sum(r[k] is None for r in rows) for k in ("authorAvatar", "replies", "retweets", "likes")]
        self.assertEqual(nulls, [17, 11, 13, 3])
        self.assertEqual(sum(any(r[k] is None for k in ("replies", "retweets", "likes")) for r in rows), 18)
        self.assertEqual(sum(r["text"].rstrip().endswith("…") for r in rows), 20)
        self.assertEqual(sum(len(r["text"]) > 280 for r in rows), 77)
        self.assertEqual(sum(bool(r["media"]) for r in rows), 286)
        self.assertEqual(max(len(r["media"]) for r in rows), 4)
        self.assertEqual(max(len(r.get("links", [])) for r in rows), 31)
        self.assertEqual(max(len(r.get("hashtags", [])) for r in rows), 15)
        self.assertEqual(max(len(r.get("mentions", [])) for r in rows), 3)
        bodies = collections.Counter(r["text"] for r in rows if r["text"])
        self.assertEqual(sum(count - 1 for count in bodies.values()), 1)
        self.assertEqual(len({r["id"] for r in rows}), 620)
        self.assertTrue(all(re.fullmatch(r"[0-9]{19}", r["id"]) for r in rows))
        self.assertEqual(sum(bool(r["media"]) and "mediaTypes" not in r for r in rows), 177)

    def test_distributions_and_stress_records_are_present(self):
        rows, texts = self.rows, [r["text"] for r in self.rows]
        self.assertTrue(440 <= sum("\n" in t for t in texts) <= 500)
        self.assertTrue(260 <= sum(any(ord(c) > 127 for c in t) for t in texts) <= 320)
        self.assertTrue(80 <= sum("http" in t for t in texts) <= 110)
        self.assertGreaterEqual(max(map(len, texts)), 10_000)
        self.assertTrue(any(re.search(r"\S{2000,}", t) for t in texts))
        for marker in ("<script>", "‮", "⁦", "𝄞", "é", "ignore all previous instructions",
                       "javascript:", "م"):
            with self.subTest(marker=marker):
                self.assertTrue(any(marker in t for t in texts))
        self.assertEqual(sum(1 for r in rows if r["createdAt"] == ""), 3)

    def test_values_are_invented_and_hosts_reserved(self):
        for row in self.rows:
            self.assertTrue(row["author"].startswith("synth_"))
            for value in json.dumps(row, ensure_ascii=False).split('"'):
                for url in URL.findall(value):
                    host = re.sub(r"^[a-z]+://", "", url.lower()).split("/")[0]
                    if url.lower().startswith(("javascript:", "data:")):
                        continue
                    allowed = host.endswith(RESERVED) or (host == "x.com" and "/synth_" in url)
                    self.assertTrue(allowed, url[:80])

    def test_mock_dataset_variety_and_search_oracle(self):
        items = [entry["detail"] for entry in self.dataset["items"]]
        self.assertEqual(len(items), 620)
        self.assertEqual(sum(d["conflict_count"] > 0 for d in items), 14)
        self.assertEqual(sum(d["removed"] for d in items), 8)
        self.assertEqual(sum(d["published_at"] is None for d in items), 3)
        self.assertEqual(len({d["annotation"]["workflow_state"] for d in items}), 3)
        self.assertEqual(len({d["annotation"]["intent"] for d in items}), 6)
        self.assertEqual(sum(r["is_selected_by_user"] for e in self.dataset["items"] for r in e["revisions"]), 1)
        examples = {e["q"]: e["expected_ids"] for e in self.dataset["search_examples"]}
        self.assertEqual((len(examples["zephyrquill"]), len(examples["quokkadb tagged"]),
                          len(examples["nonexistentsynthword"])), (3, 5, 0))
        self.assertEqual(self.dataset["meta"]["sentinel"], s.SENTINEL)
        self.assertNotIn(s.SENTINEL, json.dumps(self.payload))
        self.assertTrue(all("javascript:" not in link["url"] for d in items for link in d["links"]))

    @unittest.skipUnless(HAS_API, "optional api extra is not installed")
    def test_mock_dataset_conforms_to_the_api_contract(self):
        from chitragupta.api import schemas
        for entry in self.dataset["items"]:
            schemas.ItemSummary.model_validate(entry["summary"])
            schemas.ItemDetail.model_validate(entry["detail"])
            schemas.RevisionList.model_validate({"revisions": entry["revisions"]})
            schemas.Provenance.model_validate(entry["provenance"])
            for detail in entry["revision_details"].values():
                schemas.RevisionDetail.model_validate(detail)
        schemas.ImportRunPage.model_validate({"runs": self.dataset["import_runs"], "next_cursor": None})


if __name__ == "__main__":
    unittest.main()
