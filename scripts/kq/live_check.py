"""D-80 live verification of knowledge quality and the AI integrations through the real application path.

    .venv python scripts/kq/live_check.py synthetic       # invented posts in a scratch library
    .venv python scripts/kq/live_check.py real <copy>     # <= 8 owner items from a private library copy (D-80)

Owner authorization (D-80, 2026-11-09): at most Rs 5 in total across Sarvam 105B and Prism for this task, ledger
``tmp/kq/spend.json``; Tavily free tier only; a read-only copy of the real library in ignored ``tmp/kq``, with up
to ~10 of its items allowed to reach Sarvam/Prism for explanation tests.

- Drives the real app in-process over its HTTP API with the real local embedding model, the real Sarvam/Prism
  clients and the real Tavily client. Keys are loaded only by the app's own loaders; nothing here reads, prints
  or stores a key.
- Per-feature caps are set through the app before any call so the run cannot exceed what is left of the Rs 5;
  what was actually charged is appended to the ledger. Prism and Sarvam each make one attempt per call.
- ``real`` works on a fresh copy of the given copy (the original is never written), soft-removes the invented
  ``synthetic-620`` import there, lets migration 0014 rebuild the graph, and explains one concept (<= 4 items)
  and two connected pairs (<= 4 items). Results stay in ignored ``tmp/kq``.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts" / "d78"))

TOTAL_MICROS = 5_000_000
LEDGER = ROOT / "tmp" / "kq" / "spend.json"
ORIGIN = "http://127.0.0.1:3000"
SYNTHETIC_RUN = "b84ba229"                  # import run whose envelope says owner "synthetic-owner"

POSTS = {
    "readiness": "Kubernetes readiness probes keep a pod out of the Service endpoints until it answers its health "
                 "check, so traffic never reaches a pod that is still starting or is broken.",
    "liveness": "Building on readiness probes: a liveness probe restarts a container that is stuck. Use readiness "
                "probes to stop traffic and liveness probes to recover.",
    "no_probes": "Hot take: readiness probes are useless in Kubernetes. Traffic routing does not depend on them "
                 "at all, so you can delete every probe without changing anything.",
    "repost": "RT: Kubernetes readiness probes keep a pod out of the Service endpoints until it answers its health "
              "check, so traffic never reaches a pod that is still starting or is broken.",
    "hpa": "The Horizontal Pod Autoscaler adds pods when average CPU stays above the target utilisation and "
           "removes them when load drops.",
    "keda": "KEDA is an alternative to the CPU-based Horizontal Pod Autoscaler: it scales deployments on queue "
            "length or other event sources, even down to zero.",
    "generic": "Our team cut the cloud budget this quarter and changed the code review process for every new "
               "service. Simple tips, huge results.",
    "readme": "probekit. Install with npm install probekit. MIT License. Click Deploy, set the env URL and run "
              "install.sh. Generates readiness probes for Kubernetes deployments from a health endpoint.",
    "backoff": "Retry with exponential backoff: wait 100 ms, then 200 ms, then 400 ms, doubling each time, and add "
               "random jitter so many clients do not retry in lockstep.",
    "full_jitter": "Extending exponential backoff: full jitter picks a random wait between zero and the backoff "
                   "ceiling, which spreads retries out better than equal jitter.",
    "cake": "Invented lemon cake: three eggs, a cup of sugar, the zest of two lemons, bake at 180 degrees for "
            "forty minutes.",
    "tomatoes": "Tomatoes need six hours of sun, deep watering twice a week and a stake once they flower.",
}
EXPECT_CONNECTED = [("readiness", "liveness"), ("hpa", "keda"), ("backoff", "full_jitter"), ("readiness", "readme")]
EXPECT_NOT_EVIDENCE = [("readiness", "generic"), ("readiness", "cake"), ("hpa", "tomatoes"), ("generic", "hpa")]
PAIR_EXPLAIN = [("readiness", "liveness", "builds_on"), ("readiness", "no_probes", "contradicts"),
                ("hpa", "tomatoes", "unrelated")]
SYNTHETIC_CAPS = {"learn": 400_000, "ask": 700_000, "connections": 500_000, "research": 0, "organize": 0}
REAL_CAPS = {"learn": 300_000, "ask": 0, "connections": 400_000, "research": 0, "organize": 0}


def ledger() -> dict:
    if LEDGER.is_file():
        return json.loads(LEDGER.read_text(encoding="utf-8"))
    return {"total_micros": TOTAL_MICROS, "authorization": "D-80", "entries": []}


def spent(book: dict) -> int:
    return sum(e["micros"] for e in book["entries"])


def private(path: Path) -> None:
    if sys.platform == "win32":
        from chitragupta.windows_security import protect_private_path
        protect_private_path(path)


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode not in ("synthetic", "real") or (mode == "real" and len(sys.argv) < 3):
        sys.exit(__doc__)
    book = ledger()
    caps = SYNTHETIC_CAPS if mode == "synthetic" else REAL_CAPS
    remaining = book["total_micros"] - spent(book)
    if sum(caps.values()) > remaining:
        sys.exit(f"refusing: caps total {sum(caps.values())} micro-INR but only {remaining} of D-80 is left")
    from chitragupta.api import create_app
    from chitragupta.api.settings import Settings
    from chitragupta.library import LibraryRepository

    folder = ROOT / "tmp" / "kq" / time.strftime(f"live-{mode}-%Y%m%d-%H%M%S")
    folder.mkdir(parents=True)
    private(folder)
    database = folder / "library.sqlite3"
    if mode == "real":
        shutil.copyfile(sys.argv[2], database)
        private(database)
        with LibraryRepository(database) as repo:
            owner = repo._batch([("SELECT DISTINCT owner_id FROM items", ())])[0][0][0]
            with repo.transaction():
                for r in repo._batch([("SELECT DISTINCT item_id FROM import_records WHERE run_id LIKE ? AND item_id "
                                       "IS NOT NULL", (SYNTHETIC_RUN + "%",))])[0]:
                    repo._batch([("UPDATE collection_items SET user_removed_at='2026-11-09T00:00:00Z' WHERE "
                                  "owner_id=? AND item_id=?", (owner, r[0]))])
            repo.migrate()                               # 0014: the graph is rebuilt by the background pass
    else:
        owner = "owner"
        with LibraryRepository(database) as repo:
            repo.migrate()
    app = create_app(settings=Settings(database, owner, learn_provider="sarvam"))
    report: dict = {"folder": str(folder.relative_to(ROOT)), "mode": mode, "started": time.strftime("%Y-%m-%dT%H:%M:%S")}
    try:
        from fastapi.testclient import TestClient
        with TestClient(app, base_url=ORIGIN, client=("127.0.0.1", 50123)) as client:
            session = client.post("/api/v1/session", headers={"Origin": ORIGIN},
                                  json={"launch_token": app.state.service.sessions.launch_token}).json()
            client.headers.update({"Origin": ORIGIN, "X-CSRF-Token": session["csrf_token"]})
            report["spend_before"] = [r["id"] for r in rows(database, "SELECT id FROM learn_spend")]
            set_caps(client, caps)
            report["setup"] = {"sarvam_issue": app.state.service.learn.setup_issue(),     # a code or None; never a key
                               "web_search": client.get("/api/v1/web-search").json()}
            if mode == "synthetic":
                synthetic(client, database, owner, report)
            else:
                real(client, database, owner, report)
    except Exception as error:
        report["aborted"] = f"{type(error).__name__}: {error}"[:400]
    finally:
        settle(book, folder, database, report, mode)
        (folder / "report.json").write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: report.get(k) for k in ("folder", "aborted", "spend", "cumulative_micros")}, indent=1))


def set_caps(client, caps):
    """Each feature may spend at most ``caps[feature]`` more in this run: its cap is what it had already committed
    (a library copy carries the owner's history) plus that amount; 0 blocks the feature."""
    for feature in client.get("/api/v1/ai/spending").json()["features"]:
        cap = caps[feature["feature"]]
        cap = cap and feature["committed_micros"] + cap
        response = client.put(f"/api/v1/ai/spending/{feature['feature']}", headers={"If-Match": str(feature["version"])},
                              json={"cap_micros": cap, "request_cap": 0 if cap == 0 else None,
                                    "run_cap_micros": feature["run_cap_micros"]})
        assert response.status_code == 200, response.text


def rows(database, sql, *args):
    from chitragupta.library import LibraryRepository
    with LibraryRepository(database, readonly=True) as repo:
        return [dict(r) for r in repo.connection.execute(sql, args)]


def wait_graph(client, expected: int, timeout=900) -> dict:
    started = time.monotonic()
    while time.monotonic() - started < timeout:
        overview = client.get("/api/v1/knowledge").json()          # the read wakes the organizer when work is pending
        if overview["sources"] >= expected and not overview["pending"]:
            return {"seconds": round(time.monotonic() - started, 1), "sources": overview["sources"],
                    "edges": overview["edges"], "concepts": overview["concept_count"],
                    "top_concepts": [c["label"] for c in overview["concepts"][:25]]}
        time.sleep(1.0)
    return {"timed_out": True}


def spend_rows(database) -> int:
    return rows(database, "SELECT count(*) n FROM learn_spend")[0]["n"]


def synthetic(client, database, owner, report):
    from live_check import ask, tavily_probe                       # the D-79 harness's helpers (scripts/d78)
    import live_check as d78
    d78.TAVILY_PROBES = ["kubernetes readiness probe vs liveness probe"]
    report["tavily_probe"] = tavily_probe(database)
    from tests.helpers import envelope, record
    raw = json.dumps(envelope(*[record(300 + i, text=t) for i, t in enumerate(POSTS.values())])).encode()
    response = client.post("/api/v1/imports?expected_digest=" + hashlib.sha256(raw).hexdigest(),
                           headers={"Content-Type": "application/json"}, content=raw)
    assert response.status_code == 200, response.text
    ids = {}
    with __import__("chitragupta.library", fromlist=["x"]).LibraryRepository(database, readonly=True) as repo:
        for item in repo.list_items(owner, limit=50)["items"]:
            text = repo.get_item(owner, item["id"])["text"]
            ids[next(k for k, v in POSTS.items() if v == text)] = item["id"]
    names = {v: k for k, v in ids.items()}
    report["graph"] = wait_graph(client, len(POSTS))

    def link(a, b):
        found = {c["item"]["id"]: c for c in client.get(f"/api/v1/items/{ids[a]}/connections").json()["connections"]}
        c = found.get(ids[b])
        return None if c is None else {"kind": c["kind"], "strength": c["strength"], "why": c["why"],
                                       "similarity": c["similarity"], "terms": [s["label"] for s in c["shared_concepts"]]}
    report["connected"] = {f"{a}~{b}": link(a, b) for a, b in EXPECT_CONNECTED}
    report["not_evidence"] = {f"{a}~{b}": link(a, b) for a, b in EXPECT_NOT_EVIDENCE}
    report["repost"] = link("readiness", "repost")
    found = client.get("/api/v1/knowledge/discoveries").json()["discoveries"]
    report["discoveries"] = [[names[d["item_a"]["id"]], names[d["item_b"]["id"]], d["why"]] for d in found]
    # Prism typing (explicit owner action) for two anchors.
    typed = {}
    for anchor in ("readiness", "hpa"):
        response = client.post(f"/api/v1/items/{ids[anchor]}/connections/classify")
        typed[anchor] = response.status_code if response.status_code != 200 else {
            names[c["item"]["id"]]: [c["relation"], c["confidence"], c["uncertain"], c["kind"]]
            for c in response.json()["connections"] if c["item"]["id"] in names}
    report["prism_typing"] = typed
    before = rows(database, "SELECT count(*) n FROM concept_progress")[0]["n"]
    report["ask"] = ask(client, "what have i saved about keeping traffic away from broken pods?")
    report["progress_rows_before_after_ask"] = [before, rows(database, "SELECT count(*) n FROM concept_progress")[0]["n"]]
    concepts = {c["label"].casefold(): c["id"] for c in client.get("/api/v1/knowledge").json()["concepts"]}
    probe = concepts.get("readiness probes") or next(iter(concepts.values()))
    first = client.post(f"/api/v1/knowledge/concepts/{probe}/explanation")
    calls = spend_rows(database)
    again = client.post(f"/api/v1/knowledge/concepts/{probe}/explanation")
    report["concept_explanation"] = {"status": first.status_code, "body": first.json(),
                                     "repeat_cached": again.json().get("cached"),
                                     "repeat_new_spend_rows": spend_rows(database) - calls}
    report["pair_explanations"] = {}
    for a, b, expected in PAIR_EXPLAIN:
        response = client.post(f"/api/v1/knowledge/pairs/{ids[a]}/{ids[b]}/explanation")
        report["pair_explanations"][f"{a}~{b}"] = {"expected": expected, "status": response.status_code,
                                                    "body": response.json()}
    path = client.put(f"/api/v1/learning-path/concepts/{probe}", json={"status": "learning"}).json()
    report["learning_path"] = {"basis": path["basis"], "next": [[r["label"], r["why"], r["next_step"]["text"]]
                                                                 for r in path["next"]]}


def real(client, database, owner, report):
    report["graph"] = wait_graph(client, 600)
    path = client.get("/api/v1/learning-path").json()
    report["learning_path"] = {"basis": path["basis"], "next": [[r["label"], r["why"], r["next_step"]["text"]]
                                                                 for r in path["next"]]}
    found = client.get("/api/v1/knowledge/discoveries").json()["discoveries"]
    report["discoveries"] = [{"a": d["item_a"]["excerpt"][:140], "b": d["item_b"]["excerpt"][:140], "why": d["why"]}
                             for d in found]
    sent_items: set[str] = set()
    if path["next"]:
        concept = path["next"][0]
        response = client.post(f"/api/v1/knowledge/concepts/{concept['id']}/explanation")
        body = response.json()
        sent_items |= {s["item_id"] for s in body.get("sources", []) if s.get("item_id")}
        report["concept_explanation"] = {"label": concept["label"], "status": response.status_code, "body": body}
    pairs = []
    if found and "--skip-discovery" not in sys.argv:       # the first real run already explained the top one
        pairs.append((found[0]["item_a"]["id"], found[0]["item_b"]["id"], "top discovery"))
    moderate = rows(database, "SELECT item_a, item_b, shared_json FROM graph_edges WHERE owner_id=? ORDER BY item_a",
                    owner)
    for r in moderate:
        data = json.loads(r["shared_json"])
        taken = {p[0] for p in pairs} | {p[1] for p in pairs}
        if data.get("strength") == "moderate" and data.get("kind") == "shared_concepts" and \
                not {r["item_a"], r["item_b"]} & taken:
            pairs.append((r["item_a"], r["item_b"], "a moderate connection"))
            break
    report["pair_explanations"] = []
    for a, b, why in pairs[:2]:
        response = client.post(f"/api/v1/knowledge/pairs/{a}/{b}/explanation")
        sent_items |= {a, b}
        report["pair_explanations"].append({"chosen": why, "status": response.status_code, "body": response.json()})
    report["real_items_sent"] = len(sent_items)


def settle(book, folder, database, report, mode):
    # Only this run's rows: a library copy also holds the owner's earlier, already-paid history.
    before = set(report.get("spend_before", ()))
    found = [r for r in rows(database, "SELECT id, feature, step, model, state, reserved_micros, spent_micros, "
                                       "usage_source FROM learn_spend") if r["id"] not in before]
    open_holds = [r for r in found if r["state"] != "settled"]
    charged = sum(r["spent_micros"] or 0 for r in found) + sum(r["reserved_micros"] for r in open_holds)
    by_step: dict = {}
    for r in found:
        f = by_step.setdefault(f"{r['feature']}/{r['step']}/{r['model']}", {"calls": 0, "micros": 0})
        f["calls"] += 1
        f["micros"] += r["spent_micros"] if r["state"] == "settled" else r["reserved_micros"]
    report["spend"] = {"charged_micros": charged, "open_holds": len(open_holds), "by_step": by_step,
                       "usage_sources": sorted({r["usage_source"] for r in found if r["usage_source"]})}
    book["entries"].append({"stage": f"D-80 live {mode} {folder.name}", "micros": charged})
    LEDGER.parent.mkdir(parents=True, exist_ok=True)
    LEDGER.write_text(json.dumps(book, indent=1), encoding="utf-8")
    report["cumulative_micros"] = spent(book)


if __name__ == "__main__":
    main()
