"""S0: offline G2 baselines for R3 source ranking on the same excerpts Prism saw (no provider calls)."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).parent))
import sarvam_checks as checks          # noqa: E402  (reuses the exact excerpt builder)
from score_prism import ndcg, mean      # noqa: E402

GAIN = {"primary": 3, "secondary": 2, "weak": 1, "off_topic": 0}


def main():
    pages = checks.excerpts()           # before the embedder switches Hugging Face to offline mode
    from chitragupta.organize.embedder import Embedder
    from fastembed.rerank.cross_encoder import TextCrossEncoder
    r3 = json.loads((ROOT / "tests/eval/r3_research.json").read_text(encoding="utf-8"))["questions"]
    embedder = Embedder()
    reranker = TextCrossEncoder(model_name="Xenova/ms-marco-MiniLM-L-6-v2",
                                cache_dir=str(ROOT / "tmp" / "s0" / "models"), threads=2)
    live = json.loads((ROOT / "tmp/s0/live/prism-r3.json").read_text(encoding="utf-8"))
    out = {"bge": [], "rerank": [], "prism": []}
    for q in r3:
        texts = [s["url"] + " " + pages.get(s["url"], "") for s in q["sources"]]
        grades = {k: GAIN[s["quality"]] for k, s in enumerate(q["sources"])}
        sims = embedder.passages(texts) @ embedder.query(q["question"])
        scores = list(reranker.rerank(q["question"], texts))
        prism = [live[q["id"]]["response"]["answers"][f"s{k}_use"]["score"] for k in range(len(texts))]
        for name, values in (("bge", sims), ("rerank", scores), ("prism", prism)):
            out[name].append(ndcg(sorted(grades, key=lambda k: -values[k]), grades, 3))
    print({name: mean(values) for name, values in out.items()})


if __name__ == "__main__":
    main()
