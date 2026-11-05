"""S7: the S4/S5 acceptance measurements through the production code (owner-authorized S1–S7, ₹5 total).

    python scripts/s7/eval_check.py [--answers N]     # results in tmp/s7/eval-<stamp>/report.json

- **R1 (context, abstention):** the invented 300-item R1 library is imported into a scratch library under ignored
  ``tmp/s7/`` and indexed by the real local model. Each of the 40 R1 questions goes through the app's own
  ``saved_context`` (passage hybrid search → one real Prism relevance request → selection): context
  precision@5 and recall against the labelled items, and how often an unanswerable question keeps nothing.
- **Ask citations:** ``N`` answerable Ask questions (default 8) are answered by Sarvam 105B through the HTTP
  API; an answer passes when it cites at least one labelled-relevant item.
- **R2 (relationship types):** the 30 labelled pairs are typed by the production Prism relation questions.

Invented content only; the key is read only by the app's loader (training opt-out: D-77 O7, as in
``live_check.py``). The app's per-feature caps bound spend; the cumulative ledger is ``tmp/s7/spend.json``.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).parent))

import live_check  # noqa: E402  (ledger, constants)

EVAL = ROOT / "tests" / "eval"
OWNER = live_check.OWNER
CAPS = {"learn": 250_000, "ask": 900_000, "connections": 100_000, "research": 0, "organize": 0}
ANSWERS = int(sys.argv[sys.argv.index("--answers") + 1]) if "--answers" in sys.argv else 8


def main():
    book = live_check.ledger()
    if sum(CAPS.values()) > book["total_micros"] - live_check.spent(book):
        sys.exit("refusing: the caps exceed what is left of the allowance")
    from fastapi.testclient import TestClient
    from chitragupta.api import create_app
    from chitragupta.api.settings import Settings
    from chitragupta.learn import sarvam
    from chitragupta.library import LibraryRepository
    from tests.helpers import envelope, record

    loader = sarvam._values
    sarvam._values = lambda path: loader(path) | {sarvam.TRAINING: "opted_out"}     # D-77 O7

    library = json.loads((EVAL / "r1_library.json").read_text(encoding="utf-8"))["items"]
    questions = json.loads((EVAL / "r1_questions.json").read_text(encoding="utf-8"))["questions"]
    pairs = json.loads((EVAL / "r2_pairs.json").read_text(encoding="utf-8"))["pairs"]
    folder = ROOT / "tmp" / "s7" / time.strftime("eval-%Y%m%d-%H%M%S")
    folder.mkdir(parents=True)
    if sys.platform == "win32":
        from chitragupta.windows_security import protect_private_path
        protect_private_path(folder)
    database = folder / "library.sqlite3"
    raw = json.dumps(envelope(*[record(500 + n, text=i["text"], author=i["author"])
                                for n, i in enumerate(library)])).encode()
    with LibraryRepository(database) as repo:
        repo.migrate()
    app = create_app(settings=Settings(database, OWNER, learn_provider="sarvam"))
    report = {"folder": str(folder.relative_to(ROOT)), "answers_requested": ANSWERS}
    try:
        with TestClient(app, base_url=live_check.ORIGIN, client=("127.0.0.1", 50123)) as client:
            session = client.post("/api/v1/session", headers={"Origin": live_check.ORIGIN},
                                  json={"launch_token": app.state.service.sessions.launch_token}).json()
            client.headers.update({"Origin": live_check.ORIGIN, "X-CSRF-Token": session["csrf_token"]})
            for feature in client.get("/api/v1/ai/spending").json()["features"]:
                cap = CAPS[feature["feature"]]
                assert client.put(f"/api/v1/ai/spending/{feature['feature']}",
                                  headers={"If-Match": str(feature["version"])},
                                  json={"cap_micros": cap, "request_cap": 0 if cap == 0 else None,
                                        "run_cap_micros": feature["run_cap_micros"]}).status_code == 200
            assert client.post("/api/v1/imports?expected_digest=" + hashlib.sha256(raw).hexdigest(),
                               headers={"Content-Type": "application/json"}, content=raw).status_code == 200
            ids = item_map(database, library)
            report["index"] = live_check.wait_for_index(client, database, len(library), timeout=1200)
            report["r1"] = r1(app.state.service, questions, ids)
            report["ask_citations"] = ask_citations(client, questions, ids)
            report["r2"] = r2(app.state.service, pairs, {i["id"]: i["text"] for i in library})
    finally:
        live_check.record(book, folder, database, report)
        (folder / "report.json").write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k not in ("r1",)} |
                     {"r1": {k: v for k, v in report["r1"].items() if k != "per_question"}}, indent=1))


def item_map(database, library) -> dict:
    """Eval id → app item id, by exact text."""
    from chitragupta.library import LibraryRepository
    by_text = {i["text"]: i["id"] for i in library}
    found = {}
    with LibraryRepository(database, readonly=True) as repo:
        cursor = None
        while True:
            page = repo.list_items(OWNER, limit=50, cursor=cursor)
            for item in page["items"]:
                found[by_text[repo.get_item(OWNER, item["id"])["text"]]] = item["id"]
            cursor = page.get("next_cursor")
            if not cursor:
                return found


def r1(service, questions, ids) -> dict:
    back = {v: k for k, v in ids.items()}
    rows, precisions, recalls, abstained, answerable = [], [], [], 0, 0
    for q in questions:
        if q["mode"] == "learn" and q.get("anchor"):
            selected = service.learn.saved_context(OWNER, ids[q["anchor"]], q["question"])
        else:
            selected = service.ask.saved_context(OWNER, None, q["question"], max_selected=10)
        if selected is None:
            selected = []
        items = []
        for c in selected:
            if c.item_id and back.get(c.item_id) not in items:
                items.append(back.get(c.item_id))
        relevant = {r["item"] for r in q["relevant"] if r["grade"] >= 1}
        top = items[:5]
        row = {"id": q["id"], "mode": q["mode"], "answerable": q["answerable"], "selected": items,
               "relevant": sorted(relevant)}
        if q["answerable"]:
            answerable += 1
            precision = sum(i in relevant for i in top) / len(top) if top else 0.0
            recall = len(relevant & set(items)) / len(relevant) if relevant else 0.0
            precisions.append(precision)
            recalls.append(recall)
            row |= {"precision@5": round(precision, 3), "recall": round(recall, 3)}
        else:
            abstained += int(not items)
        rows.append(row)
    unanswerable = len(questions) - answerable
    return {"context_precision@5": round(sum(precisions) / len(precisions), 3),
            "context_recall": round(sum(recalls) / len(recalls), 3),
            "answerable_with_no_context": sum(1 for r in rows if r["answerable"] and not r["selected"]),
            "unanswerable_kept_nothing": [abstained, unanswerable], "per_question": rows}


def ask_citations(client, questions, ids) -> dict:
    back = {v: k for k, v in ids.items()}
    chosen = [q for q in questions if q["mode"] == "ask" and q["answerable"]][:ANSWERS]
    chosen += [q for q in questions if q["mode"] == "ask" and not q["answerable"]][:2]
    results = []
    for q in chosen:
        response = client.post("/api/v1/ask/messages", json={"text": q["question"], "general": False})
        if response.status_code != 200:
            results.append({"id": q["id"], "status": response.status_code, "body": response.json()})
            continue
        done = [json.loads(line) for line in response.text.splitlines()][-1].get("answer") or {}
        cited = set(re.findall(r"\[(L\d+)\]", done.get("content") or ""))
        by_label = {c["label"]: back.get(c["item_id"]) for c in done.get("context", [])}
        relevant = {r["item"] for r in q["relevant"] if r["grade"] >= 1}
        results.append({"id": q["id"], "answerable": q["answerable"], "state": done.get("state"),
                        "cost_micros": done.get("cost_micros"), "cited": sorted(cited),
                        "cited_relevant": sorted({by_label.get(l) for l in cited} & relevant),
                        "said_nothing_saved": not done.get("context"), "unknown_citations": done.get("unknown_citations"),
                        "chars": len(done.get("content") or "")})
    answerable = [r for r in results if r.get("answerable")]
    unanswerable = [r for r in results if r.get("answerable") is False]
    return {"answerable_citing_relevant": [sum(1 for r in answerable if r["cited_relevant"]), len(answerable)],
            "unanswerable_said_so": [sum(1 for r in unanswerable if r["said_nothing_saved"]), len(unanswerable)],
            "results": results}


def r2(service, pairs, texts) -> dict:
    from chitragupta.ai import prism
    links = service.links
    predicted = []
    for start in range(0, len(pairs), 8):
        group = pairs[start:start + 8]
        answers = prism.call(links.runs.txn, links.prism_factory, OWNER,
                             state={"task": "relationship between saved items"},
                             questions=prism.relation_questions([(texts[p["a"]], texts[p["b"]]) for p in group]),
                             feature="connections", step="relation", hold=links._hold, release=links._release)
        predicted += prism.choices(answers, len(group), "r", prism.RELATIONS)
    rows = [{"a": p["a"], "b": p["b"], "expected": p["type"], "predicted": got, "confidence": round(conf, 3)}
            for p, (got, conf) in zip(pairs, predicted)]
    said_unrelated = [r for r in rows if r["predicted"] == "unrelated"]
    return {"accuracy": round(sum(r["expected"] == r["predicted"] for r in rows) / len(rows), 3),
            "unrelated_precision": round(sum(r["expected"] == "unrelated" for r in said_unrelated) / len(said_unrelated), 3)
            if said_unrelated else None,
            "unrelated_recall": [sum(1 for r in said_unrelated if r["expected"] == "unrelated"),
                                 sum(1 for r in rows if r["expected"] == "unrelated")],
            "strong_relation_for_unrelated": sum(1 for r in rows if r["expected"] == "unrelated"
                                                 and r["predicted"] not in (None, "unrelated")),
            "pairs": rows}


if __name__ == "__main__":
    main()
