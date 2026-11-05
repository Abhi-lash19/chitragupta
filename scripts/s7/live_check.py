"""S7 live verification of Learn, Ask My Library, connections and Research-this (owner-authorized S1–S7, ₹5 total).

    python scripts/s7/live_check.py            # one full run; results in tmp/s7/live-<stamp>/report.json

What it does, and what it never does:
- builds a fresh scratch library under ignored ``tmp/s7/`` from **invented posts** (no private export, Dev or
  personal database is opened) and drives the real app in-process over its HTTP API, with the real local
  embedding model, real Sarvam 105B/Prism calls and the real SSRF-safe fetcher and sandboxed extractor;
- reads the owner's ignored AI key file only through the app's own loader; never prints, copies or stores the
  key. The training opt-out is the owner's recorded confirmation (D-77, O7): the harness supplies that one
  confirmation in-process because the key file does not carry the ``SARVAM_TRAINING`` line yet; the app itself
  still refuses without it;
- bounds spend with the app's own per-feature caps (set before any call) so the run cannot exceed what is left of
  the ₹5 S0–S7 allowance, and appends what was actually charged to ``tmp/s7/spend.json`` (cumulative ledger,
  starting from S0's ₹0.5872).
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys
import time
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

TOTAL_MICROS = 5_000_000
S0_MICROS = 587_200
LEDGER = ROOT / "tmp" / "s7" / "spend.json"
ORIGIN = "http://127.0.0.1:3000"
OWNER = "owner"

# Invented posts. Pairs are written with a known relationship so relation typing can be scored (R2).
POSTS = {
    "canary": "Rolling out a new container image: canary it to five percent of pods first, watch error rates for "
              "ten minutes, then continue the rollout or roll back.",
    "readiness": "Kubernetes readiness probes keep a pod out of the Service endpoints until it answers its health "
                 "check, so traffic never reaches a pod that is still starting or is broken.",
    "liveness": "Building on readiness probes: a liveness probe restarts a container that is stuck. Use readiness "
                "to stop traffic and liveness to recover; never point both at the same slow endpoint.",
    "no_probes": "Hot take: readiness probes are useless in Kubernetes. Traffic routing does not depend on them "
                 "at all, so you can delete every probe without changing anything.",
    "hpa": "The Horizontal Pod Autoscaler adds pods when average CPU stays above the target utilisation and "
           "removes them when load drops.",
    "keda": "KEDA is an alternative to the CPU-based Horizontal Pod Autoscaler: it scales deployments on queue "
            "length or other event sources, even down to zero.",
    "asyncio": "Python asyncio runs many coroutines on one event loop; await hands control back so other tasks run "
               "while one waits for the network.",
    "trio": "Trio is an alternative to asyncio for structured concurrency in Python: nurseries make sure child "
            "tasks finish or are cancelled together.",
    "anyio": "AnyIO is a library that runs on top of asyncio or trio, so one codebase can use either backend.",
    "lru": "An LRU cache keeps the most recently used entries and evicts the least recently used one when full.",
    "lru_cache": "functools.lru_cache in Python is an LRU cache decorator: it memoises a function's results and "
                 "evicts the least recently used results when maxsize is reached.",
    "backoff": "Retry with exponential backoff: wait 100 ms, then 200 ms, then 400 ms, doubling each time, and add "
               "random jitter so many clients do not retry in lockstep.",
    "full_jitter": "Extending exponential backoff: full jitter picks a random wait between zero and the backoff "
                   "ceiling, which spreads retries out better than equal jitter.",
    "cake": "Invented lemon cake: three eggs, a cup of sugar, the zest of two lemons, bake at 180 degrees for "
            "forty minutes.",
    "marathon": "A beginner marathon plan builds weekly mileage slowly and keeps one long slow run each weekend.",
    "tomatoes": "Tomatoes need six hours of sun, deep watering twice a week and a stake once they flower.",
}
# (item, other, expected relation) for R2; "unrelated" pairs score precision of the unrelated label.
PAIRS = [("readiness", "liveness", "builds_on"), ("readiness", "no_probes", "contradicts"),
         ("hpa", "keda", "alternative_to"), ("asyncio", "trio", "alternative_to"), ("anyio", "asyncio", "uses"),
         ("lru", "lru_cache", "same_idea"), ("backoff", "full_jitter", "builds_on"),
         ("readiness", "cake", "unrelated"), ("hpa", "tomatoes", "unrelated"), ("asyncio", "marathon", "unrelated"),
         ("lru", "cake", "unrelated"), ("backoff", "tomatoes", "unrelated")]
CAPS = {"learn": 700_000, "ask": 800_000, "connections": 300_000, "research": 1_500_000, "organize": 0}
RESEARCH_CAPS = {"searches": 3, "pages": 4, "rounds": 1, "micros": 1_400_000}
DRY = "--dry" in sys.argv          # offline stand-ins for Sarvam, Prism, search and pages: checks the harness only
RESEARCH_QUESTION = ("How should a client implement retries with exponential backoff and jitter, and why does "
                     "jitter matter?")


def ledger() -> dict:
    if LEDGER.is_file():
        return json.loads(LEDGER.read_text(encoding="utf-8"))
    return {"total_micros": TOTAL_MICROS, "entries": [{"stage": "S0", "micros": S0_MICROS}]}


def spent(book: dict) -> int:
    return sum(e["micros"] for e in book["entries"])


def export(posts: dict) -> bytes:
    from tests.helpers import envelope, record
    return json.dumps(envelope(*[record(100 + i, text=text) for i, text in enumerate(posts.values())])).encode()


def main():
    book = ledger()
    remaining = book["total_micros"] - spent(book)
    planned = sum(CAPS.values())
    if planned > remaining:
        sys.exit(f"refusing: caps total {planned} µ₹ but only {remaining} µ₹ of the allowance is left")

    from chitragupta.api import create_app
    from chitragupta.api.settings import Settings
    from chitragupta.learn import sarvam
    from chitragupta.library import LibraryRepository

    loader = sarvam._values

    def confirmed(path):                       # D-77 O7: the owner confirmed the training opt-out
        return loader(path) | {sarvam.TRAINING: "opted_out"}
    sarvam._values = confirmed

    folder = ROOT / "tmp" / "s7" / time.strftime("live-%Y%m%d-%H%M%S")
    folder.mkdir(parents=True)
    if sys.platform == "win32":                # the app refuses a database others could read
        from chitragupta.windows_security import protect_private_path
        protect_private_path(folder)
    database = folder / "library.sqlite3"
    raw = export(POSTS)
    with LibraryRepository(database) as repo:
        repo.migrate()
    app = create_app(settings=Settings(database, OWNER, learn_provider="sarvam", research_fetch=True))
    if DRY:
        dry_run(app)
    report: dict = {"folder": str(folder.relative_to(ROOT)), "started": time.strftime("%Y-%m-%dT%H:%M:%S"),
                    "dry": DRY}
    try:
        exercise(app, report, raw, database)
    finally:                                    # whatever happened, record what was actually charged
        record(book, folder, database, report)
        (folder / "report.json").write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary(report), indent=1, ensure_ascii=True))


def exercise(app, report, raw, database):
    from fastapi.testclient import TestClient
    with TestClient(app, base_url=ORIGIN, client=("127.0.0.1", 50123)) as client:
        session = client.post("/api/v1/session", headers={"Origin": ORIGIN},
                              json={"launch_token": app.state.service.sessions.launch_token}).json()
        client.headers.update({"Origin": ORIGIN, "X-CSRF-Token": session["csrf_token"]})
        spending = client.get("/api/v1/ai/spending").json()
        for feature in spending["features"]:
            cap = CAPS[feature["feature"]]
            response = client.put(f"/api/v1/ai/spending/{feature['feature']}",
                                  headers={"If-Match": str(feature["version"])},
                                  json={"cap_micros": cap, "request_cap": 0 if cap == 0 else None,
                                        "run_cap_micros": feature["run_cap_micros"]})
            assert response.status_code == 200, response.text
        response = client.post("/api/v1/imports?expected_digest=" + hashlib.sha256(raw).hexdigest(),
                               headers={"Content-Type": "application/json"}, content=raw)
        assert response.status_code == 200, response.text
        ids = item_ids(database)
        report["index"] = wait_for_index(client, database, len(POSTS))
        names = {v: k for k, v in ids.items()}
        report["index"]["top_hits"] = [names.get(i, i) for i in report["index"].get("top_hits", [])]

        # Learn: an anchored question whose answer needs other saved posts; then a typo-laden follow-up.
        report["learn"] = [learn(client, ids["canary"], "During the canary, how do I make sure traffic never "
                                                       "reaches a broken pod, and what restarts a stuck one?"),
                           learn(client, ids["canary"], "can u show that as a smal table pls")]
        # Ask My Library: a cross-library question, a question nothing saved answers, then a general answer.
        first = ask(client, "what have i saved about scaling deployments up and down?")
        nothing = ask(client, "how long should sourdough bread proof?")
        general = ask(client, "how long should sourdough bread proof?", nothing["conversation_id"], general=True)
        report["ask"] = [first, nothing, general]
        # Connections: relation typing (Prism) for the R2 pairs, and one explanation (Sarvam).
        report["connections"] = connections(client, ids)
        # Research this: one bounded investigation with real scholarly search and real public pages.
        report["research"] = {"skipped": "dry run"} if DRY else research(client)


def record(book, folder, database, report):
    from chitragupta.library import LibraryRepository
    with LibraryRepository(database, readonly=True) as repo:
        rows = [dict(r) for r in repo.connection.execute(
            "SELECT feature, step, model, state, reserved_micros, spent_micros, usage_source FROM learn_spend")]
    open_holds = [r for r in rows if r["state"] != "settled"]
    charged = sum(r["spent_micros"] or 0 for r in rows) + sum(r["reserved_micros"] for r in open_holds)
    by_feature: dict = {}
    for r in rows:
        f = by_feature.setdefault(r["feature"] or "untagged", {"calls": 0, "micros": 0})
        f["calls"] += 1
        f["micros"] += r["spent_micros"] if r["state"] == "settled" else r["reserved_micros"]
    report["spend"] = {"charged_micros": charged, "open_holds": len(open_holds), "by_feature": by_feature,
                       "usage_sources": sorted({r["usage_source"] for r in rows if r["usage_source"]})}
    if not DRY:
        book["entries"].append({"stage": "S7 live check " + folder.name, "micros": charged})
        LEDGER.parent.mkdir(parents=True, exist_ok=True)
        LEDGER.write_text(json.dumps(book, indent=1), encoding="utf-8")
    report["cumulative_micros"] = spent(book)
    print("charged this run (micro-INR):", charged, " cumulative (micro-INR):", spent(book))


def item_ids(database) -> dict:
    from chitragupta.library import LibraryRepository
    found = {}
    with LibraryRepository(database, readonly=True) as repo:
        for item in repo.list_items(OWNER, limit=50)["items"]:
            text = repo.get_item(OWNER, item["id"])["text"]
            found[next(k for k, v in POSTS.items() if v == text)] = item["id"]
    return found


def wait_for_index(client, database, expected, timeout=600) -> dict:
    from chitragupta.library import LibraryRepository
    started = time.monotonic()
    while time.monotonic() - started < timeout:
        client.get("/api/v1/library-map")                 # Home reads wake the organizer's index pass
        with LibraryRepository(database, readonly=True) as repo:
            sources, vectors = repo.connection.execute(
                "SELECT (SELECT count(*) FROM knowledge_sources WHERE owner_id=?), "
                "(SELECT count(*) FROM passage_vectors)", (OWNER,)).fetchone()
        if sources >= expected and vectors >= expected:
            search = client.get("/api/v1/library-map/search", params={"q": "stop traffic to a broken pod"}).json()
            return {"seconds": round(time.monotonic() - started, 1), "sources": sources, "vectors": vectors,
                    "meaning_used": search["meaning_used"],
                    "top_hits": [i["item"]["id"] for i in search["items"][:3]]}
        time.sleep(1.0)
    return {"timed_out": True}


def stream(response) -> dict:
    events = [json.loads(line) for line in response.text.splitlines()]
    return events[-1] | {"events": len(events), "first": events[0]}


def answer_view(done: dict) -> dict:
    a = done.get("answer") or {}
    return {"state": a.get("state"), "mode": a.get("mode"), "cost_micros": a.get("cost_micros"),
            "calls": a.get("calls"), "context": [(c["label"], c["kind"], c.get("title")) for c in a.get("context", [])],
            "unknown_citations": a.get("unknown_citations"), "content": a.get("content"), "error": done.get("error")}


def learn(client, item, text) -> dict:
    response = client.post(f"/api/v1/items/{item}/learn/messages", json={"text": text})
    if response.status_code != 200:
        return {"status": response.status_code, "body": response.json()}
    return {"question": text} | answer_view(stream(response))


def ask(client, text, conversation=None, general=False) -> dict:
    response = client.post("/api/v1/ask/messages", json={"text": text, "conversation_id": conversation,
                                                         "general": general})
    if response.status_code != 200:
        return {"status": response.status_code, "body": response.json()}
    done = stream(response)
    return {"question": text, "general": general, "conversation_id": done["first"].get("conversation_id")} | \
        answer_view(done)


def connections(client, ids) -> dict:
    names = {v: k for k, v in ids.items()}
    predicted, explained = {}, None
    for anchor in sorted({a for a, _, _ in PAIRS}):
        before = client.get(f"/api/v1/items/{ids[anchor]}/connections").json()
        response = client.post(f"/api/v1/items/{ids[anchor]}/connections/classify")
        result = response.json()
        if response.status_code != 200:
            predicted[anchor] = {"status": response.status_code, "body": result}
            continue
        predicted[anchor] = {"neighbours_before": [names[c["item"]["id"]] for c in before["connections"]],
                             "typed": {names[c["item"]["id"]]: (c["relation"], c["confidence"])
                                       for c in result["connections"] if c["relation"]}}
    pair = client.post(f"/api/v1/items/{ids['readiness']}/connections/{ids['liveness']}/explain")
    if pair.status_code == 200:
        explained = next((c["explanation"] for c in pair.json()["connections"] if c["item"]["id"] == ids["liveness"]),
                         None)
    else:
        explained = {"status": pair.status_code, "body": pair.json()}
    scored = []
    for anchor, other, expected in PAIRS:
        typed = predicted.get(anchor, {}).get("typed", {})
        got = typed.get(other, (None, None))[0]
        scored.append({"pair": [anchor, other], "expected": expected, "predicted": got})
    related = [s for s in scored if s["expected"] != "unrelated" and s["predicted"] is not None]
    unrelated_calls = [s for s in scored if s["predicted"] == "unrelated"]
    return {"by_anchor": predicted, "pairs": scored, "explanation": explained,
            "typing_accuracy": (sum(s["predicted"] == s["expected"] for s in related) / len(related)) if related else None,
            "typed_related_pairs": len(related),
            "unrelated_precision": (sum(s["expected"] == "unrelated" for s in unrelated_calls) / len(unrelated_calls))
            if unrelated_calls else None,
            "unrelated_pairs_shown_as_neighbours": sum(1 for s in scored if s["expected"] == "unrelated"
                                                       and s["predicted"] is not None)}


def research(client) -> dict:
    created = client.post("/api/v1/research", json={"question": RESEARCH_QUESTION,
                                                     "client_operation_id": uuid4().hex})
    if created.status_code != 200:
        return {"status": created.status_code, "body": created.json()}
    session_id = created.json()["id"]
    started = client.post(f"/api/v1/research/{session_id}/investigations",
                          json={"caps": RESEARCH_CAPS, "review_sources": False})
    if started.status_code != 200:
        return {"status": started.status_code, "body": started.json()}
    deadline, run = time.monotonic() + 900, None
    while time.monotonic() < deadline:
        run = client.get(f"/api/v1/research/{session_id}").json()["investigation"]
        if run and run["state"] != "running":
            break
        time.sleep(3)
    report = client.get(f"/api/v1/research/{session_id}/report").json()
    assessments = client.get(f"/api/v1/research/{session_id}/assessments").json()
    citations_ok, citations = 0, 0
    for a in assessments.get("assessments", []):
        for c in a.get("citations", []):
            citations += 1
            evidence = client.get(f"/api/v1/research/{session_id}/evidence/{c['evidence_id']}").json()
            text = evidence.get("text", "")
            citations_ok += int(0 <= c["start"] < c["end"] <= len(text)
                                and hashlib.sha256(text[c["start"]:c["end"]].encode()).hexdigest() == c["quote_digest"])
    return {"run": {k: run.get(k) for k in ("state", "stage", "round", "error", "caps", "progress", "plan",
                                              "spent_micros", "learnings")} if run else None,
            "queries": run["queries"] if run else [],
            "sources": [{k: s[k] for k in ("url", "origin", "status", "reason", "primary_source", "score")}
                        for s in (run["sources"] if run else [])],
            "assessments": [{"claim": a.get("claim"), "label": a.get("label"), "author": a.get("author"),
                             "citations": len(a.get("citations", []))} for a in assessments.get("assessments", [])],
            "citations_exact": [citations_ok, citations], "report": report}


def dry_run(app):
    """Replace every paid or networked dependency with invented offline stand-ins (harness check only)."""
    import httpx
    from chitragupta.ai import prism
    from chitragupta.learn import sarvam
    from chitragupta.learning.providers import Secret
    from chitragupta.research import fetch
    from tests.test_learn import KEY, answer, Script
    from tests.test_learn_context import PrismScript

    class Endless(Script):
        def __call__(self, request):
            self.responses.append(answer("An invented answer [L1]."))
            return super().__call__(request)

    class Judge(PrismScript):
        def __call__(self, request):
            questions = json.loads(request.content)["questions"]
            answers = {k: ({"type": "choice", "choice": "builds_on", "confidence": 0.8} if q["type"] == "choice" else
                           {"type": "noul", "noul": 0.9 if "probe" in q["instructions"] else 0.1})
                       for k, q in questions.items()}
            return httpx.Response(200, json={"answers": answers, "usage": {"input_tokens": 300, "output_tokens": 0}})
    service = app.state.service
    chat = lambda: sarvam.SarvamChat(Secret(KEY), transport=httpx.MockTransport(Endless()))
    judge = lambda: prism.PrismClient(Secret(KEY), transport=httpx.MockTransport(Judge()))
    for runner in (service.learn, service.ask):
        runner.provider_factory, runner.prism_factory = chat, judge
    service.research_fetcher = lambda url, **_: fetch.FetchResult("refused", "dry_run")


def summary(report: dict) -> dict:
    out = {"index": report["index"], "cumulative_micros": report["cumulative_micros"], "spend": report["spend"]}
    out["learn"] = [{k: a.get(k) for k in ("state", "cost_micros", "calls", "context", "error", "status")} |
                    {"chars": len(a.get("content") or "")} for a in report["learn"]]
    out["ask"] = [{k: a.get(k) for k in ("state", "mode", "cost_micros", "context", "unknown_citations", "status")} |
                  {"chars": len(a.get("content") or "")} for a in report["ask"]]
    c = report["connections"]
    out["connections"] = {k: c[k] for k in ("typing_accuracy", "typed_related_pairs", "unrelated_precision",
                                            "unrelated_pairs_shown_as_neighbours", "pairs")}
    r = report["research"]
    out["research"] = {k: r.get(k) for k in ("run", "citations_exact", "assessments", "status", "body")} | {
        "sources": [(s["origin"], s["status"], s["reason"]) for s in r.get("sources", [])]}
    return out


if __name__ == "__main__":
    main()
