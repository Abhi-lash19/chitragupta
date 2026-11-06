"""D-78 live verification of web search, the knowledge graph, graph-aware Learn/Ask, discoveries and the learning
path (owner-authorized D-79: a separate ₹5 Sarvam 105B + Prism allowance; Tavily free tier only).

    python scripts/d78/live_check.py --dry     # offline stand-ins only: checks the harness, charges nothing
    python scripts/d78/live_check.py           # one live run; results in tmp/d78/live-<stamp>/report.json

What it does, and what it never does:
- builds a fresh scratch library under ignored ``tmp/d78/`` from **invented posts** (no private export, Dev or
  personal database is opened) and drives the real app in-process over its HTTP API, with the real local
  embedding model, real Sarvam 105B/Prism calls, real Tavily and scholarly search and the real SSRF-safe fetcher;
- reads the AI and Tavily key files only through the app's own loaders; never prints, copies or stores a key.
  The Sarvam training opt-out is the owner's recorded confirmation (D-77 O7), supplied in-process exactly as the
  S7 harness did;
- sends Tavily only short public questions written here (never a saved post, note or library content);
- bounds spend with the app's own per-feature caps (set before any call) so the run cannot exceed what is left of
  the D-79 ₹5 allowance, and appends what was actually charged to ``tmp/d78/spend.json`` (its own ledger,
  separate from the S0–S7 one).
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
LEDGER = ROOT / "tmp" / "d78" / "spend.json"
ORIGIN = "http://127.0.0.1:3000"
OWNER = "owner"

# Invented posts with known relationships (R2) and two shared-concept clusters for discoveries.
POSTS = {
    "readiness": "Kubernetes readiness probes keep a pod out of the Service endpoints until it answers its health "
                 "check, so traffic never reaches a pod that is still starting or is broken.",
    "liveness": "Building on readiness probes: a liveness probe restarts a container that is stuck. Use readiness "
                "probes to stop traffic and liveness probes to recover.",
    "startup": "A startup probe gives slow containers time to boot before liveness probes and readiness probes "
               "begin, so a slow start is not mistaken for a stuck container.",
    "no_probes": "Hot take: readiness probes are useless in Kubernetes. Traffic routing does not depend on them "
                 "at all, so you can delete every probe without changing anything.",
    "hpa": "The Horizontal Pod Autoscaler adds pods when average CPU stays above the target utilisation and "
           "removes them when load drops.",
    "keda": "KEDA is an alternative to the CPU-based Horizontal Pod Autoscaler: it scales deployments on queue "
            "length or other event sources, even down to zero.",
    "vpa": "The Vertical Pod Autoscaler changes CPU and memory requests of existing pods instead of adding pods, "
           "so it complements the Horizontal Pod Autoscaler for steady workloads.",
    "asyncio": "Python asyncio runs many coroutines on one event loop; await hands control back so other tasks run "
               "while one waits for the network.",
    "trio": "Trio is an alternative to asyncio for structured concurrency in Python: nurseries make sure child "
            "tasks finish or are cancelled together.",
    "backoff": "Retry with exponential backoff: wait 100 ms, then 200 ms, then 400 ms, doubling each time, and add "
               "random jitter so many clients do not retry in lockstep.",
    "full_jitter": "Extending exponential backoff: full jitter picks a random wait between zero and the backoff "
                   "ceiling, which spreads retries out better than equal jitter.",
    "cake": "Invented lemon cake: three eggs, a cup of sugar, the zest of two lemons, bake at 180 degrees for "
            "forty minutes.",
    "tomatoes": "Tomatoes need six hours of sun, deep watering twice a week and a stake once they flower.",
}
PAIRS = [("readiness", "liveness", "builds_on"), ("readiness", "no_probes", "contradicts"),
         ("hpa", "keda", "alternative_to"), ("asyncio", "trio", "alternative_to"),
         ("backoff", "full_jitter", "builds_on"), ("readiness", "cake", "unrelated"), ("hpa", "tomatoes", "unrelated")]
CAPS = {"learn": 1_000_000, "ask": 600_000, "connections": 300_000, "research": 1_600_000, "organize": 0}
RESEARCH_CAPS = {"searches": 3, "pages": 4, "rounds": 1, "micros": 1_500_000}
RESEARCH_QUESTION = ("How should a client implement retries with exponential backoff and jitter, and why does "
                     "jitter matter?")
TAVILY_PROBES = ["exponential backoff with jitter for API retries", "Kubernetes readiness probe documentation"]
DRY = "--dry" in sys.argv


def ledger() -> dict:
    if LEDGER.is_file():
        return json.loads(LEDGER.read_text(encoding="utf-8"))
    return {"total_micros": TOTAL_MICROS, "authorization": "D-79", "entries": []}


def spent(book: dict) -> int:
    return sum(e["micros"] for e in book["entries"])


def export(posts: dict) -> bytes:
    from tests.helpers import envelope, record
    return json.dumps(envelope(*[record(100 + i, text=text) for i, text in enumerate(posts.values())])).encode()


def main():
    book = ledger()
    remaining = book["total_micros"] - spent(book)
    planned = sum(CAPS.values())
    if not DRY and planned > remaining:
        sys.exit(f"refusing: caps total {planned} micro-INR but only {remaining} micro-INR of D-79 is left")

    from chitragupta.api import create_app
    from chitragupta.api.settings import Settings
    from chitragupta.learn import sarvam
    from chitragupta.library import LibraryRepository

    loader = sarvam._values

    def confirmed(path):                       # D-77 O7: the owner confirmed the training opt-out
        return loader(path) | {sarvam.TRAINING: "opted_out"}
    sarvam._values = confirmed

    folder = ROOT / "tmp" / "d78" / time.strftime(("dry-" if DRY else "live-") + "%Y%m%d-%H%M%S")
    folder.mkdir(parents=True)
    if sys.platform == "win32":                # the app refuses a database others could read
        from chitragupta.windows_security import protect_private_path
        protect_private_path(folder)
    database = folder / "library.sqlite3"
    with LibraryRepository(database) as repo:
        repo.migrate()
    app = create_app(settings=Settings(database, OWNER, learn_provider="sarvam", research_fetch=True))
    if DRY:
        dry_run(app)
    report: dict = {"folder": str(folder.relative_to(ROOT)), "started": time.strftime("%Y-%m-%dT%H:%M:%S"),
                    "dry": DRY}
    try:
        exercise(app, report, export(POSTS), database)
    except Exception as error:                  # record the failure point, then still settle the ledger
        report["aborted"] = f"{type(error).__name__}: {error}"[:400]
    finally:
        record(book, folder, database, report)
        (folder / "report.json").write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary(report), indent=1, ensure_ascii=True))


def exercise(app, report, raw, database):
    from fastapi.testclient import TestClient
    with TestClient(app, base_url=ORIGIN, client=("127.0.0.1", 50123)) as client:
        session = client.post("/api/v1/session", headers={"Origin": ORIGIN},
                              json={"launch_token": app.state.service.sessions.launch_token}).json()
        client.headers.update({"Origin": ORIGIN, "X-CSRF-Token": session["csrf_token"]})
        for feature in client.get("/api/v1/ai/spending").json()["features"]:
            cap = CAPS[feature["feature"]]
            response = client.put(f"/api/v1/ai/spending/{feature['feature']}",
                                  headers={"If-Match": str(feature["version"])},
                                  json={"cap_micros": cap, "request_cap": 0 if cap == 0 else None,
                                        "run_cap_micros": feature["run_cap_micros"]})
            assert response.status_code == 200, response.text
        report["web_search_status"] = client.get("/api/v1/web-search").json()
        report["tavily_probe"] = {"skipped": "dry run"} if DRY else tavily_probe(database)

        response = client.post("/api/v1/imports?expected_digest=" + hashlib.sha256(raw).hexdigest(),
                               headers={"Content-Type": "application/json"}, content=raw)
        assert response.status_code == 200, response.text
        ids = item_ids(database)
        names = {v: k for k, v in ids.items()}
        report["graph"] = wait_for_graph(client, database, len(POSTS), names)
        report["discoveries"] = discoveries(client, names)
        report["feedback"] = feedback(client, ids, names, database)
        report["connections"] = connections(client, ids, names)
        before = progress_rows(database)
        report["learn"] = [learn(client, ids["hpa"], "Besides CPU, what else could scale my deployment, and when "
                                                     "would I pick it?")]
        report["ask"] = [ask(client, "what have i saved about keeping traffic away from broken pods?")]
        report["progress_rows_after_reading_and_asking"] = [before, progress_rows(database)]
        report["learning_path"] = learning_path(client, names)
        report["research"] = {"skipped": "dry run"} if DRY else research(client)
        report["web_search_usage"] = client.get("/api/v1/web-search").json()


def tavily_probe(database) -> dict:
    """Two short public searches through the app's own client and its local usage counter (free tier only)."""
    from chitragupta.contracts import SafeError
    from chitragupta.library import LibraryRepository
    from chitragupta.research import search
    try:
        key = search.load_tavily_key()
    except SafeError as error:
        return {"blocked": error.code}
    client, results = search.Search(tavily=key), []
    try:
        for query in TAVILY_PROBES:
            with LibraryRepository(database) as repo:
                with repo.transaction():
                    allowed = search.reserve_web_search(repo, "tavily")
            if not allowed:
                results.append({"query": query, "error": "web_search_cap_reached"})
                continue
            try:
                hits = client.run("tavily", query, 5)
            except SafeError as error:
                results.append({"query": query, "error": error.code})
                continue
            results.append({"query": query, "results": len(hits), "https_only": all(h.url.startswith("https://")
                                                                                   for h in hits),
                            "hosts": sorted({h.url.split("/")[2] for h in hits}),
                            "snippet_chars_max": max((len(h.snippet or "") for h in hits), default=0)})
    finally:
        client.close()
    return {"searches": results}


def record(book, folder, database, report):
    from chitragupta.library import LibraryRepository
    with LibraryRepository(database, readonly=True) as repo:
        rows = [dict(r) for r in repo.connection.execute(
            "SELECT feature, step, model, state, reserved_micros, spent_micros, usage_source FROM learn_spend")]
    open_holds = [r for r in rows if r["state"] != "settled"]
    charged = sum(r["spent_micros"] or 0 for r in rows) + sum(r["reserved_micros"] for r in open_holds)
    by_step: dict = {}
    for r in rows:
        f = by_step.setdefault(f"{r['feature']}/{r['step']}", {"calls": 0, "micros": 0})
        f["calls"] += 1
        f["micros"] += r["spent_micros"] if r["state"] == "settled" else r["reserved_micros"]
    report["spend"] = {"charged_micros": charged, "open_holds": len(open_holds), "by_step": by_step,
                       "usage_sources": sorted({r["usage_source"] for r in rows if r["usage_source"]})}
    if not DRY:
        book["entries"].append({"stage": "D-78 live check " + folder.name, "micros": charged})
        LEDGER.parent.mkdir(parents=True, exist_ok=True)
        LEDGER.write_text(json.dumps(book, indent=1), encoding="utf-8")
    report["cumulative_micros"] = spent(book)
    print("charged this run (micro-INR):", charged, " D-79 cumulative (micro-INR):", spent(book))


def item_ids(database) -> dict:
    from chitragupta.library import LibraryRepository
    found = {}
    with LibraryRepository(database, readonly=True) as repo:
        for item in repo.list_items(OWNER, limit=50)["items"]:
            text = repo.get_item(OWNER, item["id"])["text"]
            found[next(k for k, v in POSTS.items() if v == text)] = item["id"]
    return found


def rows(database, sql, *args):
    from chitragupta.library import LibraryRepository
    with LibraryRepository(database, readonly=True) as repo:
        return [dict(r) for r in repo.connection.execute(sql, args)]


def progress_rows(database) -> int:
    return rows(database, "SELECT count(*) n FROM concept_progress")[0]["n"]


def wait_for_graph(client, database, expected, names, timeout=600) -> dict:
    started = time.monotonic()
    while time.monotonic() - started < timeout:
        overview = client.get("/api/v1/knowledge").json()      # the read wakes the organizer when work is pending
        if overview["sources"] >= expected and not overview["pending"]:
            break
        time.sleep(1.0)
    else:
        return {"timed_out": True}
    mentions = rows(database, "SELECT m.item_id, m.quote FROM graph_mentions m WHERE m.kind='post'")
    texts = {i: POSTS[n] for i, n in names.items()}
    edges = rows(database, "SELECT item_a, item_b, similarity, shared_json FROM graph_edges")
    return {"seconds": round(time.monotonic() - started, 1), "sources": overview["sources"],
            "concepts": [c["label"] for c in overview["concepts"]], "edges": len(edges),
            "mentions": len(mentions), "mentions_exact": sum(m["quote"] in texts.get(m["item_id"], "") for m in mentions),
            "edge_pairs": sorted("~".join(sorted((names[e["item_a"]], names[e["item_b"]]))) for e in edges)}


def discoveries(client, names) -> dict:
    found = client.get("/api/v1/knowledge/discoveries").json()["discoveries"]
    return {"count": len(found), "pairs": [[names[d["item_a"]["id"]], names[d["item_b"]["id"]],
                                            [s["label"] for s in d["shared"]]] for d in found],
            "quotes_exact": all(s["quote_a"] in POSTS[names[d["item_a"]["id"]]] and
                                s["quote_b"] in POSTS[names[d["item_b"]["id"]]] for d in found for s in d["shared"])}


def feedback(client, ids, names, database) -> dict:
    """Owner corrections persist and steer what is shown; a not-useful discovery becomes a rejection."""
    out = {}
    out["correct_hpa_keda"] = client.post("/api/v1/knowledge/feedback", json={
        "target": "edge", "a_id": ids["hpa"], "b_id": ids["keda"], "action": "corrected",
        "relation": "alternative_to"}).status_code
    out["reject_readiness_no_probes"] = client.post("/api/v1/knowledge/feedback", json={
        "target": "edge", "a_id": ids["readiness"], "b_id": ids["no_probes"], "action": "rejected"}).status_code
    found = client.get("/api/v1/knowledge/discoveries").json()["discoveries"]
    if found:
        d = found[-1]
        out["discovery_not_useful"] = [names[d["item_a"]["id"]], names[d["item_b"]["id"]],
                                       client.post(f"/api/v1/knowledge/discoveries/{d['id']}",
                                                   json={"state": "not_useful"}).json().get("state")]
    shown = {names[c["item"]["id"]]: c for c in
             client.get(f"/api/v1/items/{ids['hpa']}/connections").json()["connections"]}
    readiness = [names[c["item"]["id"]] for c in
                 client.get(f"/api/v1/items/{ids['readiness']}/connections").json()["connections"]]
    keda = shown.get("keda", {})
    out["after_reload"] = {"hpa_keda": [keda.get("relation"), keda.get("relation_origin"), keda.get("feedback")],
                           "no_probes_hidden": "no_probes" not in readiness,
                           "rows": rows(database, "SELECT target, action, relation FROM graph_feedback")}
    return out


def connections(client, ids, names) -> dict:
    predicted = {}
    for anchor in sorted({a for a, _, _ in PAIRS}):
        response = client.post(f"/api/v1/items/{ids[anchor]}/connections/classify")
        result = response.json()
        if response.status_code != 200:
            predicted[anchor] = {"status": response.status_code, "body": result}
            continue
        predicted[anchor] = {names[c["item"]["id"]]: [c["relation"], c.get("confidence"), c["relation_origin"],
                                                      c["uncertain"], [s["label"] for s in c["shared_concepts"]]]
                             for c in result["connections"]}
    scored = []
    for anchor, other, expected in PAIRS:
        got = predicted.get(anchor, {}).get(other) if isinstance(predicted.get(anchor), dict) else None
        scored.append({"pair": [anchor, other], "expected": expected,
                       "predicted": got[0] if isinstance(got, list) else None,
                       "origin": got[2] if isinstance(got, list) else None,
                       "uncertain": got[3] if isinstance(got, list) else None})
    model = [s for s in scored if s["origin"] == "model" and s["expected"] != "unrelated"]
    return {"by_anchor": predicted, "pairs": scored,
            "model_typing_accuracy": (sum(s["predicted"] == s["expected"] for s in model) / len(model)) if model else None,
            "unrelated_pairs_shown": sum(1 for s in scored if s["expected"] == "unrelated" and s["predicted"])}


def stream(response) -> dict:
    events = [json.loads(line) for line in response.text.splitlines()]
    return events[-1] | {"events": len(events), "first": events[0]}


def answer_view(client, feature, done: dict) -> dict:
    a = done.get("answer") or {}
    view = {"state": a.get("state"), "mode": a.get("mode"), "cost_micros": a.get("cost_micros"),
            "calls": a.get("calls"), "unknown_citations": a.get("unknown_citations"), "content": a.get("content"),
            "context": [(c["label"], c["kind"], c.get("title"), c.get("via")) for c in a.get("context", [])],
            "error": done.get("error")}
    if a.get("id"):
        view["citation_checks"] = client.get(f"/api/v1/answers/{feature}/{a['id']}/citation-checks").json()
    return view


def learn(client, item, text) -> dict:
    response = client.post(f"/api/v1/items/{item}/learn/messages", json={"text": text})
    if response.status_code != 200:
        return {"status": response.status_code, "body": response.json()}
    return {"question": text} | answer_view(client, "learn", stream(response))


def ask(client, text) -> dict:
    response = client.post("/api/v1/ask/messages", json={"text": text, "conversation_id": None, "general": False})
    if response.status_code != 200:
        return {"status": response.status_code, "body": response.json()}
    return {"question": text} | answer_view(client, "ask", stream(response))


def learning_path(client, names) -> dict:
    out = {"before": client.get("/api/v1/learning-path").json()["basis"]}
    concepts = client.get("/api/v1/knowledge").json()["concepts"]
    probe = next((c for c in concepts if "readiness" in c["label"].casefold()), concepts[0] if concepts else None)
    if probe is None:
        return out | {"error": "no concepts"}
    path = client.put(f"/api/v1/learning-path/concepts/{probe['id']}", json={"status": "learning"}).json()
    out |= {"marked": probe["label"], "basis": path["basis"],
            "next": [{"label": n["label"], "because": [b["label"] for b in n["because"]],
                      "evidence": [names.get(e["item"]["id"]) for e in n["items"]]} for n in path["next"][:5]]}
    made = client.post(f"/api/v1/learning-path/concepts/{probe['id']}/suggestions")
    body = made.json()
    out["suggestion"] = {"status": made.status_code} | ({"generated": body.get("generated"),
                                                          "experiments": body.get("experiments"),
                                                          "applications": body.get("applications"),
                                                          "sources": [(s["label"], names.get(s.get("item_id")))
                                                                      for s in body.get("sources", [])]}
                                                         if made.status_code == 200 else {"body": body})
    return out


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
    body = (report.get("versions") or [{}])[-1].get("body", "")
    return {"run": {k: run.get(k) for k in ("state", "stage", "round", "error", "caps", "progress", "plan",
                                              "spent_micros")} if run else None,
            "queries": run["queries"] if run else [],
            "sources": [{k: s[k] for k in ("url", "origin", "status", "reason", "primary_source", "score")}
                        for s in (run["sources"] if run else [])],
            "assessments": [{"claim": a.get("claim"), "label": a.get("label"), "author": a.get("author"),
                             "citations": len(a.get("citations", []))} for a in assessments.get("assessments", [])],
            "citations_exact": [citations_ok, citations],
            "report_sections": [line for line in body.splitlines() if line.startswith("## ")],
            "report": body}


def dry_run(app):
    """Replace every paid or networked dependency with invented offline stand-ins (harness check only)."""
    import httpx
    from chitragupta.ai import prism
    from chitragupta.learn import sarvam
    from chitragupta.learning.providers import Secret
    from tests.test_learn import KEY, answer, Script
    from tests.test_learn_context import PrismScript

    class Endless(Script):
        def __call__(self, request):
            content = json.loads(request.content)["messages"][-1]["content"]
            if "<learning_request>" in content:                 # a non-streamed JSON reply
                self.requests.append(request)
                return httpx.Response(200, json={
                    "choices": [{"index": 0, "finish_reason": "stop", "message": {"content": json.dumps({
                        "experiments": [{"title": "Try it", "steps": ["one"], "why": "see", "sources": ["S1"]}],
                        "applications": []})}}],
                    "usage": {"prompt_tokens": 400, "completion_tokens": 100,
                              "completion_tokens_details": {"reasoning_tokens": 0}}})
            self.responses.append(answer("An invented answer that cites the first saved excerpt [L1]."))
            return super().__call__(request)

    class Judge(PrismScript):
        def __call__(self, request):
            questions = json.loads(request.content)["questions"]
            answers = {k: ({"type": "choice", "choice": list(q["criteria"])[0], "confidence": 0.8} if q["type"] == "choice"
                           else {"type": "noul", "noul": 0.9}) for k, q in questions.items()}
            return httpx.Response(200, json={"answers": answers, "usage": {"input_tokens": 300, "output_tokens": 0}})
    service = app.state.service
    chat = lambda: sarvam.SarvamChat(Secret(KEY), transport=httpx.MockTransport(Endless()))
    judge = lambda: prism.PrismClient(Secret(KEY), transport=httpx.MockTransport(Judge()))
    for runner in (service.learn, service.ask):
        runner.provider_factory, runner.prism_factory = chat, judge
    service.links.prism_factory = judge
    service.knowledge.provider_factory = chat
    service.investigations.tavily_key_loader = lambda: None      # no web search in a dry run


def summary(report: dict) -> dict:
    out = {k: report.get(k) for k in ("aborted", "web_search_status", "tavily_probe", "graph", "discoveries",
                                       "feedback", "progress_rows_after_reading_and_asking", "web_search_usage",
                                       "cumulative_micros", "spend")}
    for name in ("learn", "ask"):
        out[name] = [{k: a.get(k) for k in ("state", "mode", "cost_micros", "context", "unknown_citations", "status")}
                     | {"chars": len(a.get("content") or ""),
                        "checks": (a.get("citation_checks") or {}).get("summary")} for a in report.get(name, [])]
    c = report.get("connections") or {}
    out["connections"] = {k: c.get(k) for k in ("model_typing_accuracy", "unrelated_pairs_shown", "pairs")}
    lp = report.get("learning_path") or {}
    out["learning_path"] = {k: lp.get(k) for k in ("before", "marked", "basis", "next")} | {
        "suggestion": {k: (lp.get("suggestion") or {}).get(k) for k in ("status", "generated", "sources", "body")}}
    r = report.get("research") or {}
    out["research"] = {k: r.get(k) for k in ("run", "citations_exact", "report_sections", "status", "body",
                                             "skipped")} | {
        "queries": [(q.get("provider"), q.get("status"), q.get("results")) for q in r.get("queries", [])],
        "sources": [(s["origin"], s["status"], s["reason"]) for s in r.get("sources", [])]}
    return out


if __name__ == "__main__":
    main()
