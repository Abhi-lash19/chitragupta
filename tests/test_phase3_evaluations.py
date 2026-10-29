"""E2 harness (M8): the frozen query set, label rules and the deterministic synthetic-620 lexical baseline.

The recorded numbers are the bar any later embedding candidate must clear (conceptual nDCG@5 gain >= 0.05
with no exact top-1 regression); changing them requires a recorded re-evaluation, not a silent edit.
"""
import importlib.util
from pathlib import Path
from unittest.mock import patch

from tests.helpers import OfflineCase

SPEC = importlib.util.spec_from_file_location(
    "phase3_evaluate", Path(__file__).resolve().parent.parent / "scripts" / "phase3_evaluate.py")
e2 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(e2)


class E2Tests(OfflineCase):
    def test_query_set_is_frozen_ten_per_group_and_labels_follow_the_rules(self):
        groups = [g for g, _, _ in e2.QUERIES]
        self.assertEqual({g: groups.count(g) for g in set(groups)}, {"exact": 10, "conceptual": 10, "sparse": 10})
        for group, query, gold in e2.QUERIES:
            if group == "conceptual":          # a paraphrase shares no content word with its gold topic
                self.assertFalse({w.casefold() for w in query.split() if len(w) > 3}
                                 & {w.casefold() for w in gold.split()}, query)
        self.assertEqual(e2.label("Notes on SQLite full-text search.", "SQLite full-text search"), 2)
        self.assertEqual(e2.label("Measuring retrieval evaluation.", "SQLite full-text search"), 1)
        self.assertEqual(e2.label("Rust async runtimes.", "SQLite full-text search"), 0)

    def test_ndcg_uses_graded_gains_and_the_corpus_ideal(self):
        self.assertEqual(e2.ndcg_at([2, 0], [2, 0, 0]), 1.0)
        self.assertEqual(e2.ndcg_at([], [2]), 0.0)
        self.assertEqual(e2.ndcg_at([0, 0], [0, 0]), 0.0)
        self.assertAlmostEqual(e2.ndcg_at([0, 2], [2, 0]), 3 / 1.5849625 / 3)

    def test_synthetic_620_lexical_baseline_is_reproducible(self):
        with patch("tempfile.TemporaryDirectory", lambda: _Temp(self.root)):
            result = e2.evaluate(620, repeats=1)
        self.assertEqual((result["items"], result["queries"]), (620, 30))
        quality = {m: {k: v for k, v in r.items() if k != "p95_ms"} for m, r in result["methods"].items()}
        self.assertEqual(quality, {
            "fts_and": {"exact_top1": 0.8, "ndcg5_conceptual": 0.0, "ndcg5_exact": 0.9322, "ndcg5_sparse": 0.8509},
            "fts_any": {"exact_top1": 0.8, "ndcg5_conceptual": 0.1558, "ndcg5_exact": 0.9322, "ndcg5_sparse": 0.949}})
        self.assertEqual(result["pairs"], {"related": 15, "unrelated": 15, "related_found": 0,
                                           "unrelated_false_suggestions": 0})


class _Temp:
    def __init__(self, root):
        self.root = root

    def __enter__(self):
        return str(self.root)

    def __exit__(self, *_):
        return False
