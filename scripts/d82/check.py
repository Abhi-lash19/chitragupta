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
    if '"A":' in user:
        p = json.loads(user)
        a, b = p["A"], p["B"]
        positive = "accounts" in a+b and "README" in a+b
        out = {"status": "supported" if positive else "insufficient", "relation": "same_idea",
               "sentence": "The account-transfer post motivates the all-or-nothing behavior described in the README.",
               "quote_a": a[:min(len(a), 350)], "quote_b": b[:min(len(b), 350)],
               "contribution_a": "One source describes the need for dependent changes to succeed together.",
               "contribution_b": "The other describes the transaction mechanism and rollback usage."}
    else:
        out = {"supports": True}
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
    root = Path("tmp/d82-live" if opts.live else "tmp/d82-demo").resolve()
    path, ids = prepare(root)
    app = create_app(settings=Settings(path, OWNER, port=8123, frontend_port=3210, learn_provider="sarvam"))
    svc = app.state.service
    # The real shared ledger is capped across every provider and feature before any dispatch.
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
        # Same frozen corpus, same anchors and existing local bge vectors; no fixture tuning.
        pairs = [(f"positive_{a}_{b}", (ids[a], ids[b])) for a,b in golden] + [
            ("negative_atlas", (ids[1], ids[2])), ("negative_repost", (ids[3], ids[5])),
            ("negative_cake_repo", (ids[6], ids["repo"]))]
        baseline = []
        for a,b in golden:
            for x,y in ((a,b),(b,a)):
                ranked = read(lambda repo: links.neighbours(repo, OWNER, ids[x], TAG))[:3]
                baseline.append({"anchor": str(x), "expected": str(y), "found": ids[y] in [e["item_id"] for e in ranked]})
        results["baseline"] = baseline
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
    if opts.evaluate:
        newer = []
        for a,b in golden:
            for x,y in ((a,b),(b,a)):
                neighborhood = read(lambda repo: experience.neighborhood(repo, OWNER, ids[x], limit=12))
                neighbors = [r["b"] if r["a"] == ids[x] else r["a"] for r in neighborhood["relations"]][:3]
                newer.append({"anchor": str(x), "expected": str(y), "found": ids[y] in neighbors})
        results["new"] = newer
        results["evaluation"] = {"evaluator": "Codex self-review of invented examples; not owner judgement",
            "baseline_useful_top_three": sum(r["found"] for r in baseline),
            "new_useful_top_three": sum(r["found"] for r in newer), "directed_known_links": len(newer),
            "unsupported_control_assertions": sum(results.get(n,{}).get("body",{}).get("status") == "supported"
                for n in ("negative_atlas","negative_repost","negative_cake_repo"))}
        print(json.dumps(results["evaluation"]))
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
