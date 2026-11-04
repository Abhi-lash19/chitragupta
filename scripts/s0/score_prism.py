"""S0: score the Prism canaries against the labels (offline; reads tmp/s0/live/*.json written by sarvam_checks.py)."""
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
S0 = ROOT / "tmp" / "s0"


def ndcg(order, grades, k=5):
    dcg = sum((2 ** grades.get(i, 0) - 1) / math.log2(r + 2) for r, i in enumerate(order[:k]))
    ideal = sum((2 ** g - 1) / math.log2(r + 2) for r, g in enumerate(sorted(grades.values(), reverse=True)[:k]))
    return dcg / ideal if ideal else 0.0


def dedupe(seq):
    seen, out = set(), []
    for x in seq:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out


def mean(xs):
    return round(sum(xs) / len(xs), 3)


def r1():
    cands = {c["id"]: c for c in json.loads((S0 / "r1-candidates.json").read_text(encoding="utf-8"))}
    labels = {q["id"]: q for q in json.loads((ROOT / "tests/eval/r1_questions.json").read_text(encoding="utf-8"))["questions"]}
    live = json.loads((S0 / "live" / "prism-r1.json").read_text(encoding="utf-8"))
    base, prism = {"p5": [], "ndcg5": []}, {"p5": [], "ndcg5": []}
    gate = {t: {"kept": 0, "kept_rel": 0, "rel_in_pool": 0, "unans_kept": 0, "unans_empty": 0} for t in (0.3, 0.5, 0.7)}
    for qid, result in live.items():
        q, c = labels[qid], cands[qid]["rerank_top15"]
        answers = result["response"]["answers"]
        p = [answers[f"c{k:02d}"]["noul"] for k in range(len(c))]
        grades = {r["item"]: r["grade"] for r in q["relevant"]}
        base_order = dedupe([x["item"] for x in c])
        prism_order = dedupe([c[k]["item"] for k in sorted(range(len(c)), key=lambda k: -p[k])])
        if q["answerable"]:
            for order, bucket in ((base_order, base), (prism_order, prism)):
                bucket["p5"].append(sum(i in grades for i in order[:5]) / min(5, len(grades)))
                bucket["ndcg5"].append(ndcg(order, grades))
        for t, g in gate.items():
            kept = dedupe([c[k]["item"] for k in range(len(c)) if p[k] >= t])
            if q["answerable"]:
                g["kept"] += len(kept)
                g["kept_rel"] += sum(i in grades for i in kept)
                g["rel_in_pool"] += len({x["item"] for x in c} & set(grades))
            else:
                g["unans_kept"] += len(kept)
                g["unans_empty"] += not kept
    print("R1 (34 answerable, 6 unanswerable; same 15-candidate pool per question)")
    print("  reranker order: precision@5 (capped)", mean(base["p5"]), "nDCG@5", mean(base["ndcg5"]))
    print("  Prism order:    precision@5 (capped)", mean(prism["p5"]), "nDCG@5", mean(prism["ndcg5"]))
    for t, g in gate.items():
        print(f"  gate P>={t}: kept-set precision {g['kept_rel'] / max(1, g['kept']):.3f}, recall of relevant-in-pool "
              f"{g['kept_rel'] / max(1, g['rel_in_pool']):.3f}, unanswerable questions with nothing kept "
              f"{g['unans_empty']}/6 (items kept for them: {g['unans_kept']})")


def r3():
    r3q = {q["id"]: q for q in json.loads((ROOT / "tests/eval/r3_research.json").read_text(encoding="utf-8"))["questions"]}
    live = json.loads((S0 / "live" / "prism-r3.json").read_text(encoding="utf-8"))
    gain = {"primary": 3, "secondary": 2, "weak": 1, "off_topic": 0}
    nd_prism, nd_listed = [], []
    tp = fp = fn = tn = correct = total = 0
    confusion = {}
    for qid, result in live.items():
        q, a = r3q[qid], result["response"]["answers"]
        grades = {k: gain[s["quality"]] for k, s in enumerate(q["sources"])}
        scores = [a[f"s{k}_use"]["score"] for k in range(len(q["sources"]))]
        nd_prism.append(ndcg(sorted(grades, key=lambda k: -scores[k]), grades, 3))
        nd_listed.append(ndcg(list(reversed(list(grades))), grades, 3))   # reversed listing: a naive baseline
        for k, s in enumerate(q["sources"]):
            yes = a[f"s{k}_primary"]["noul"] >= 0.5
            primary = s["quality"] == "primary"
            tp += yes and primary
            fp += yes and not primary
            fn += (not yes) and primary
            tn += (not yes) and not primary
        for k, c in enumerate(q["claims"]):
            got = a[f"k{k}"]["choice"]
            total += 1
            correct += got == c["verdict"]
            confusion[f"{c['verdict']}->{got}"] = confusion.get(f"{c['verdict']}->{got}", 0) + 1
    print("R3 (12 questions, 72 sources, 36 claims)")
    print("  Prism source-usefulness nDCG@3:", mean(nd_prism), "(naive reversed listing:", mean(nd_listed), ")")
    print(f"  Prism 'primary source' at P>=0.5: precision {tp / max(1, tp + fp):.3f}, recall {tp / max(1, tp + fn):.3f} "
          f"(tp {tp}, fp {fp}, fn {fn}, tn {tn})")
    print(f"  claim-support agreement: {correct}/{total} = {correct / total:.3f}")
    print("  confusion (label->Prism):", dict(sorted(confusion.items())))


if __name__ == "__main__":
    {"r1": r1, "r3": r3}[sys.argv[1]]()
