"""Reproducible D-82 synthetic local/live check. Never reads an existing personal library.

Run from repository root with the project .venv interpreter. --live uses only the configured
Sarvam provider and persists all charges/holds in tmp/d82-live/library.sqlite3. It never resets
that ledger. --serve serves a separate synthetic demo with a controlled model transport.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import time

import httpx
from chitragupta.api import create_app
from chitragupta.api.settings import Settings
from chitragupta.contracts import SafeError
from chitragupta.github import store as github
from chitragupta.knowledge import briefs, engines, experience, graph, index, links, topics
from chitragupta.learn import conversations, sarvam
from chitragupta.learning.providers import Secret
from chitragupta.library import LibraryRepository
from chitragupta.organize.embedder import Embedder, TAG, to_blob
from tests.helpers import envelope, record
from tests.test_github_stars import repo as invented_repo
from scripts.d82.fixtures import POSTS, README

CAP = 8_000_000
REQUEST_CAP = 40
OWNER = "d82-synthetic"


def accounting(repo):
    row = repo._batch([("SELECT coalesce(sum(CASE WHEN state='settled' THEN spent_micros ELSE 0 END),0), "
                       "coalesce(sum(CASE WHEN state='reserved' THEN reserved_micros ELSE 0 END),0),count(*) "
                       "FROM learn_spend", ())])[0][0]
    return {"spent_micros": row[0], "outstanding_micros": row[1], "calls": row[2], "cap_micros": CAP}


def enforce_assignment_cap():
    reserve = conversations.reserve_micros
    deadline = time.monotonic() + 600
    def capped(repo, owner, amount, **kwargs):
        state = accounting(repo)
        if time.monotonic() >= deadline or state["calls"] >= REQUEST_CAP or state["spent_micros"] + state["outstanding_micros"] + amount > CAP:
            raise SafeError("budget_exhausted")
        return reserve(repo, owner, amount, **kwargs)
    conversations.reserve_micros = capped


def prepare(root):
    root.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        from chitragupta.windows_security import protect_private_path
        protect_private_path(root)
    else:
        root.chmod(0o700)
    path = root / "library.sqlite3"
    raw = json.dumps(envelope(*[record(820000+i, text=t) for i, t in enumerate(POSTS)])).encode()
    with LibraryRepository(path) as repo:
        repo.migrate()
        repo.commit_import(OWNER, raw, hashlib.sha256(raw).hexdigest())
        with repo.transaction():
            run = github.enqueue_run(repo, OWNER, "manual")
            data = invented_repo(82, "ledgerunit", description="Invented atomic database transaction helper")
            _, rid, _ = github.upsert_listing(repo, OWNER, run["id"], {"repo": data, "starred_at": "2026-11-21T00:00:00Z"})
            github.save_revision(repo, OWNER, rid, github.stable_metadata(data),
                {"state": "present", "path": "README.md", "sha": hashlib.sha1(README.encode()).hexdigest(),
                 "text": README, "truncated": False}, pushed=data["pushed_at"], checked=True)
            github.finish_run(repo, run["id"], "done", requests=0)
        ids = {int(r["external_id"])-1000000000000820000: r["id"] for r in repo._batch([
            ("SELECT id,external_id FROM items WHERE owner_id=? AND namespace='x'", (OWNER,))])[0]}
        ids["repo"] = rid
    return path, ids


def controlled(request):
    body = json.loads(request.content)
    user = body["messages"][-1]["content"]
    if isinstance(json.loads(user.split("\nReassess")[0]), list):
        spans = json.loads(user)
        repo = "README" in body["messages"][0]["content"]
        out = {"idea": "The README describes a transaction that groups dependent writes." if repo else
                      "A debit and a credit need one success or failure outcome.",
               "evidence": "The usage example rolls back on an exception." if repo else
                           "The author says to undo both changes if either fails.",
               "application": "Wrap the two account updates in one transaction." if repo else
                              "Test a failed credit and check that the debit is undone.",
               "quote": spans[0]["quote"][:180]}
    elif "sources" in json.loads(user.split("\nReassess")[0]):
        docs = json.loads(user.split("\nReassess")[0])["sources"]
        texts = [" ".join(u["text"] for u in d["units"]) for d in docs]
        combined = " ".join(texts)
        # Controlled semantic examples for mechanical checks only. Never score real model quality with these.
        cases = [("debit", "roll back", "The transfer needs atomicity. The README describes how transactions roll back dependent writes."),
                 ("readiness", "liveness", "Readiness gates traffic while liveness determines whether to restart a process."),
                 ("needs zest", "fold in zest", "The first recipe lists ingredients and the second explains how to combine them."),
                 ("payment request", "saved receipt", "Recording a request identity and receipt prevents a repeated transfer from charging twice."),
                 ("document revision", "digest of the exact source", "A source digest provides a revision-specific key for derived answers.")]
        case = next((c for c in cases if all(w in combined for w in c[:2]) and
                     not any(t.startswith("RT:") for t in texts)), None)
        quotes = []
        for doc in docs:
            units = doc["units"]
            u = next((u for u in units if case and any(w in u["text"] for w in case[:2])), units[0] if units else {"text":""})
            quotes.append(u["text"][:350])
        out = {"status": "supported" if case else "insufficient", "relation": "related",
               "sentence": case[2] if case else "Insufficient evidence.", "quote_a": quotes[0], "quote_b": quotes[1],
               "contribution_a": quotes[0], "contribution_b": quotes[1]}
    else:
        out = {"supports": True, "complementary": False}
    return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(out)}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 300, "completion_tokens": 120}})


def main():
    args = argparse.ArgumentParser()
    args.add_argument("--live", action="store_true")
    args.add_argument("--serve", action="store_true")
    args.add_argument("--held-out", action="store_true")
    args.add_argument("--evaluate", action="store_true")
    opts = args.parse_args()
    if opts.live and opts.serve:
        raise SystemExit("Use separate local demo and live verification scopes")
    root = Path("tmp/d82-live" if opts.live else "tmp/d82-repair-eval" if opts.evaluate else "tmp/d82-repair-demo").resolve()
    if opts.evaluate and not opts.live:
        import tempfile
        root.mkdir(parents=True, exist_ok=True)
        root = Path(tempfile.mkdtemp(prefix="cold-", dir=root))
        print(f"Controlled ranking artifacts: {root}")
    if opts.live and opts.evaluate and (root / "library.sqlite3").exists():
        # A warm live ledger cannot be reset or replaced for a cold benchmark.
        with LibraryRepository(root / "library.sqlite3", readonly=True) as repo:
            if accounting(repo)["calls"] + 2 > REQUEST_CAP or repo._batch([("SELECT 1 FROM knowledge_relations LIMIT 1", ())])[0]:
                raise SystemExit("Cold live evaluation unavailable on the existing ledger. Use --evaluate for controlled verification.")
    path, ids = prepare(root)
    app = create_app(settings=Settings(path, OWNER, port=8123, frontend_port=3210, learn_provider="sarvam"))
    svc = app.state.service
    # The real shared ledger is capped across every provider and feature before any dispatch.
    if opts.live:
        enforce_assignment_cap()
    if not opts.live:
        svc.learn.setup_issue = lambda: None
        svc.knowledge.provider_factory = lambda: sarvam.SarvamChat(Secret("sk_test_d82_invented_key_12345"), transport=httpx.MockTransport(controlled))
    else:
        setup = svc.learn.setup_issue()
        if setup:
            print(json.dumps({"live_setup": setup, "budget": svc.knowledge.runs.read(accounting)}))
            return
    def read(fn):
        with LibraryRepository(path, readonly=True) as repo:
            with repo.snapshot():
                return fn(repo)
    def write(fn):
        with LibraryRepository(path) as repo:
            with repo.transaction():
                return fn(repo)
    embedder = Embedder()
    issue = embedder.issue()
    if issue is None:
        from chitragupta.organize import store
        def vectors(repo):
            inputs = store.item_inputs(repo, OWNER, list(ids.values()))
            return inputs
        inputs = read(vectors)
        values = embedder.posts([inputs[i]["text"] for i in inputs])
        def save_vectors(repo):
            for i, v in zip(inputs, values):
                repo._batch([("INSERT INTO item_vectors VALUES (?,?,?,?,?,?,?) ON CONFLICT(owner_id,item_id) "
                              "DO UPDATE SET revision_id=excluded.revision_id,model=excluded.model,dim=excluded.dim, "
                              "vector=excluded.vector,created_at=excluded.created_at",
                               (OWNER, i, inputs[i]["revision"], TAG, len(v), to_blob(v), "2026-11-21T00:00:00Z"))])
        write(save_vectors)
    index.run_pending(read, write, embedder, OWNER, lambda: False, model_tag=TAG)
    graph.run_pending(read, write, OWNER, lambda: False, model=TAG if issue is None else None)
    try:
        topics.refresh(read, write, OWNER, lambda: False)
    except SafeError:
        pass
    results = {"embedding_issue": issue, "accounting_kind": "actual" if opts.live else "synthetic reported usage"}
    proposals = []
    validator = experience.validate
    def observed(raw, sa, sb):
        proposals.append(raw)
        return validator(raw, sa, sb)
    experience.validate = observed
    pairs = (("idempotency_held_out", (ids[8], ids[9])), ("cache_held_out", (ids[10], ids[11]))) if opts.held_out else (
        ("evidence_connection", (ids[0], ids["repo"])), ("misleading_atlas", (ids[1], ids[2])))
    golden = [(0, "repo"), (3, 4), (6, 7), (8, 9), (10, 11)]
    if opts.evaluate:
        # Freeze both rankings before generating any relationships. The scorer alone sees
        # the expected partner. Only candidates actually returned by either path can be checked.
        assert not read(lambda r: r._batch([("SELECT 1 FROM knowledge_relations WHERE owner_id=? LIMIT 1", (OWNER,))])[0]), "use a fresh synthetic evaluation directory"
        rankings = []
        for left, right in golden:
            for origin, expected in ((left, right), (right, left)):
                anchor = ids[origin]
                old = read(lambda r: [e["item_id"] for e in links.neighbours(r, OWNER, anchor, TAG)])
                new = read(lambda r: experience.neighborhood(r, OWNER, anchor, limit=12)["candidates"])
                rankings.append((origin, expected, old, new))
        pairs_to_check = dict.fromkeys(tuple(sorted((ids[origin], other))) for origin, _, old, new in rankings for other in old[:3]+new[:3])
        checks = {pair: svc.knowledge.call("check_knowledge_relation", OWNER, a_id=pair[0], b_id=pair[1]) for pair in pairs_to_check}
        report = []
        for origin, expected, old, new in rankings:
            pair = tuple(sorted((ids[origin], ids[expected])))
            body = checks.get(pair, {}).get("body", {})
            def score(order):
                top = ids[expected] in order[:3]
                return {"discovered": ids[expected] in order, "top_three": top,
                        "controlled_explanation": top and body.get("status") == "supported"}
            report.append({"anchor": str(origin), "partner": str(expected), "held_out": origin in (8,9,10,11),
                           "old": score(old), "new": score(new)})
        results["checked_pairs"] = list(checks.values())
        (root / "cold-ranking.json").write_text(json.dumps(report, indent=2))
        pairs = []  # Discovery has finished. Never seed the scored run with the answers.
    for name, pair in pairs:
        try:
            result = experience.generate(svc.knowledge.runs, svc.knowledge.provider_factory, OWNER, *pair)
            results[name] = result
        except SafeError as e:
            results[name] = {"error": e.code}
            if opts.live:
                break
    results["synthetic_model_proposals"] = proposals
    results["budget"] = read(accounting)
    results["topics"] = read(lambda repo: topics.view(repo, OWNER))
    name = "evaluation-results.json" if opts.evaluate else "held-out-results.json" if opts.held_out else "results.json"
    (root / name).write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in results.items() if k in ("embedding_issue", "accounting_kind", "budget")}))
    print(json.dumps({k: v.get("body", {}).get("status", v.get("error")) for k, v in results.items()
                     if k in ("evidence_connection", "misleading_atlas", "idempotency_held_out", "cache_held_out")}))
    if opts.serve:
        # Application-owned, ignored private automation handoff. Never print the launch token.
        (root / "browser-session.json").write_text(json.dumps({"launch_token": svc.sessions.launch_token,
             "ids": {str(k): v for k, v in ids.items()}}), encoding="utf-8")
        import uvicorn
        uvicorn.run(app, host="127.0.0.1", port=8123, access_log=False)


if __name__ == "__main__":
    main()
