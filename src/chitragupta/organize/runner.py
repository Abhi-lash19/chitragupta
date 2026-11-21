"""In-process organizer: no worker command, no schedule, no button.

A job row is the unit of work; one background thread runs open jobs one at a time and exits when none is
left. When no job is open, the thread queues one by itself for posts that are new, changed or never organized
(and, after a topic edit, for posts still waiting for review). It starts when the server starts, when an import
commits, when topics change, when the owner lets Sarvam decide, and when a library-map read finds open or
pending work, so organizing resumes after a restart. A failed automatic run waits RETRY_SECONDS before the next.
Every write is a short transaction under the service write lock; embedding happens outside it. Erasure cancels
the thread before deleting rows.

Sarvam decisions share the Learn allowance through the same ledger (reserve worst case → settle once) and are
tagged as organize spend. Live reservations are reported to Learn's recovery so they are never charged early.
"""
from __future__ import annotations

import re
import threading
import time

from ..contracts import SafeError
from . import classifier, decide, store
from .embedder import TAG, Embedder, from_blob, to_blob

BATCH = 16
CALL_SECONDS = 120
RETRY_SECONDS = 600
GITHUB_REPO = re.compile(r"github\.com/[\w.-]+/[\w.-]+", re.I)
KNOWN_ERRORS = {"embeddings_unavailable", "embedding_model_missing", "embedding_model_mismatch", "budget_exhausted",
                "job_budget_reached", "learn_disabled", "learn_key_missing", "learn_retention_unconfirmed",
                "learn_key_file_invalid", "context_too_large"}


class Organizer:
    def __init__(self, service):
        self.service = service
        self.embedder = Embedder()
        self.lock = threading.Lock()
        self.thread: threading.Thread | None = None
        self.cancel = threading.Event()
        self.spends: set[str] = set()
        self.prototypes: dict[tuple[str, int, str], object] = {}
        self.retry_at = 0.0        # monotonic time before which no automatic job is queued (after a failure)
        self.recheck = False       # topics changed: re-check posts waiting for review at the next idle claim
        self.index_retry_at = 0.0  # monotonic time before which a failed index pass is not retried
        # Tests substitute a provider over a mocked transport; production uses Learn's Sarvam client.
        self.provider_factory = lambda: self.service.learn.provider_factory()

    # --- status ----------------------------------------------------------------------------------------
    def setup(self) -> dict:
        issue = self.embedder.issue()
        sarvam_issue = self.service.learn.setup_issue()
        return {"embeddings_ready": issue is None, "embeddings_issue": issue, "embedding_model": TAG,
                "sarvam_ready": sarvam_issue is None, "sarvam_issue": sarvam_issue}

    def active_spends(self) -> set[str]:
        with self.lock:
            return set(self.spends)

    def running(self) -> bool:
        with self.lock:
            return self.thread is not None and self.thread.is_alive()

    def auto_ready(self) -> bool:
        """Automatic organizing can run: the local model is present and no recent automatic run failed."""
        return time.monotonic() >= self.retry_at and self.embedder.issue() is None

    def request_recheck(self):
        """After a topic edit, posts waiting for review are re-checked against the new tree."""
        with self.lock:
            self.recheck = True
        self.wake()

    def wake(self):
        if self.service.settings.backend != "local":
            return
        with self.lock:
            if self.thread is not None and self.thread.is_alive():
                return
            self.cancel = threading.Event()
            self.thread = self._spawn(self.cancel)

    def _spawn(self, cancel):
        thread = threading.Thread(target=self._loop, args=(cancel,), name="organize", daemon=True)
        thread.start()
        return thread

    def stop_all(self):
        """Erasure: the thread stops before its next write (it takes the same write lock)."""
        with self.lock:
            self.cancel.set()

    # --- database helpers ------------------------------------------------------------------------------
    def _write(self, action, cancel=None):
        from ..dev_database import open_library
        with self.service.write_lock:
            if cancel is not None and cancel.is_set():
                raise _Cancelled()
            with open_library(self.service.settings) as repo:
                return action(repo)

    def _read(self, action):
        from ..dev_database import open_library
        with open_library(self.service.settings, readonly=True) as repo:
            with repo.snapshot():
                return action(repo)

    # --- the thread --------------------------------------------------------------------------------------
    def _loop(self, cancel):
        owner = self.service.settings.owner_id
        while not cancel.is_set():
            try:
                job = self._write(lambda repo: self._claim(repo, owner), cancel)
            except _Cancelled:
                return
            except Exception:
                return
            if job is None:
                if self._index(owner, cancel):  # reclaim owner jobs between bounded index batches
                    continue
                return
            try:
                if job["kind"] == "organize":
                    self._organize(owner, job, cancel)
                else:
                    self._decide(owner, job, cancel)
            except _Cancelled:
                return
            except Exception as error:
                code = error.code if isinstance(error, SafeError) and error.code in KNOWN_ERRORS else "internal_error"
                self._finish(job["id"], "failed", code)
                if job["kind"] == "organize":
                    self.retry_at = time.monotonic() + RETRY_SECONDS

    def _index(self, owner, cancel):
        """Passage index for Home search, Learn and Ask, then the knowledge graph and its discoveries (D-78): new,
        changed or vanished sources only. No provider is called."""
        from ..knowledge import graph, index

        def write_txn(action):
            def run(repo):
                with repo.transaction():
                    return action(repo)
            return self._write(run, cancel)
        try:
            index.run_pending(self._read, write_txn, self.embedder, owner, cancel.is_set, model_tag=TAG, max_batches=1)
            if not cancel.is_set():
                graph.run_pending(self._read, write_txn, owner, cancel.is_set,
                                  model=TAG if self.embedder.issue() is None else None, max_batches=1)
            model = TAG if self.embedder.issue() is None else None
            pending = self._read(lambda repo: index.has_pending(repo, owner, model) or graph.has_pending(repo, owner))
            if not pending and not cancel.is_set():
                from ..knowledge import topics
                topics.refresh(self._read, write_txn, owner, cancel.is_set)
            return pending
        except _Cancelled:
            pass
        except Exception:
            with self.lock:
                self.index_retry_at = time.monotonic() + RETRY_SECONDS   # never spin on a failing index pass
        return False

    def index_ready(self) -> bool:
        return time.monotonic() >= self.index_retry_at

    def _finish(self, job_id, state, error=None):
        def finish(repo):
            with repo.transaction():
                store.finish_job(repo, job_id, state, error)
        try:
            self._write(finish)
        except Exception:
            pass

    def _claim(self, repo, owner):
        with repo.transaction():
            job = store.open_job(repo, owner)
            if job is None:
                if not self.auto_ready():
                    return None
                with self.lock:
                    recheck, self.recheck = self.recheck, False
                if not recheck and not store.pending(repo, owner, TAG, limit=1):
                    return None
                store.seed(repo, owner)
                job = store.enqueue(repo, owner, "organize", "owner" if recheck else "import")
            if job["kind"] == "organize":
                store.seed(repo, owner)
                since = job["created_at"] if job["trigger"] == "owner" else None
                total = job["done"] + store.remaining(repo, owner, TAG, since=since)
            else:
                total = min(job["item_limit"], job["done"] + _review_count(repo, owner))
            store.update_job(repo, job["id"], state="running", total=total)
            return dict(job) | {"state": "running", "total": total}

    # --- organizing (local only) ---------------------------------------------------------------------------
    def _node_vectors(self, all_nodes):
        import numpy as np
        wanted = [n for n in all_nodes if n["depth"] >= 1]
        missing = [n for n in wanted if (n["id"], n["version"], TAG) not in self.prototypes]
        if missing:
            texts = [f"{n['name']}. {n['description']}" if n["description"] else n["name"] for n in missing]
            for n, vector in zip(missing, self.embedder.passages(texts)):
                self.prototypes[(n["id"], n["version"], TAG)] = vector
        ids = [n["id"] for n in wanted]
        matrix = np.stack([self.prototypes[(n["id"], n["version"], TAG)] for n in wanted]) if wanted else None
        return ids, matrix

    def _organize(self, owner, job, cancel):
        import numpy as np
        if self.embedder.issue():
            raise SafeError(self.embedder.issue())
        since = job["created_at"] if job["trigger"] == "owner" else None
        all_nodes = self._read(lambda repo: store.nodes(repo, owner))
        nodes = {n["id"]: classifier.Node(n["id"], n["depth"], n["parent_id"], n["category_id"], n["github"])
                 for n in all_nodes}
        keywords = {n["id"]: n["keywords"] for n in all_nodes if n["depth"] >= 1 and not n["github"]}
        node_ids, prototypes = self._node_vectors(all_nodes)
        examples = self._read(lambda repo: store.confirmed_examples(repo, owner, TAG))
        example_matrix = np.stack([from_blob(e[1]) for e in examples]) if examples else None
        counts = {k: job[k] for k in ("done", "placed", "review", "unsorted")}
        for _ in range(100_000):
            if cancel.is_set():
                raise _Cancelled()

            def gather(repo):
                ids = store.pending(repo, owner, TAG, since=since, limit=BATCH)
                inputs = store.item_inputs(repo, owner, ids)
                held = store.placements(repo, owner, list(inputs))
                hits = store.keyword_hits(repo, owner, keywords, list(inputs))
                return inputs, held, hits

            inputs, held, hits = self._read(gather)
            if not inputs:
                self._finish(job["id"], "done")
                return
            fresh = [i for i, v in inputs.items() if not (v["vector"] and v["vector"]["revision_id"] == v["revision"]
                                                          and v["vector"]["model"] == TAG)]
            vectors = {i: from_blob(v["vector"]["vector"]) for i, v in inputs.items() if i not in fresh}
            if fresh:
                for item, vector in zip(fresh, self.embedder.posts([inputs[i]["text"] for i in fresh])):
                    vectors[item] = vector
            results = []
            for item, data in inputs.items():
                rows = held[item]
                owner_decided = any(r["state"] == "accepted" and r["origin"] in ("manual", "sarvam")
                                    and r["node_state"] == "active" for r in rows)
                if owner_decided:
                    results.append((item, data, None))
                    continue
                scores = dict(zip(node_ids, (prototypes @ vectors[item]).tolist())) if prototypes is not None else {}
                neighbours = []
                if example_matrix is not None:
                    sims = example_matrix @ vectors[item]
                    for index in np.argsort(-sims)[:3]:
                        if examples[index][0] != item:
                            neighbours.append((float(sims[index]), examples[index][2]))
                            break
                github = bool(GITHUB_REPO.search(" ".join(data["links"]) + " " + data["text"]))
                rejected = {r["node_id"] for r in rows if r["state"] == "rejected"}
                results.append((item, data, classifier.decide(
                    scores, nodes, keyword_hits=hits[item], github_link=github, rejected=rejected,
                    confirmed_neighbours=neighbours)))

            def save(repo):
                with repo.transaction():
                    for item, data, decision in results:
                        blob = to_blob(vectors[item])
                        if decision is None:
                            store.keep_owner_decision(repo, owner, item, data["revision"], TAG, blob)
                            counts["placed"] += 1
                        else:
                            store.save_decision(repo, owner, item, data["revision"], TAG, blob, decision)
                            counts[decision.status] += 1
                        counts["done"] += 1
                    store.update_job(repo, job["id"], **counts)

            self._write(save, cancel)
        raise SafeError("internal_error")

    # --- Sarvam decisions (owner-started, capped) ---------------------------------------------------------------
    def _decide(self, owner, job, cancel):
        from ..learn import conversations, sarvam
        issue = self.service.learn.setup_issue()
        if issue is not None:
            raise SafeError(issue)
        limit = min(decide.MAX_OUTPUT_TOKENS, sarvam.call_limit(self.service.learn.key_path))
        provider = self.provider_factory()
        tried: set[str] = set()
        counts = {k: job[k] for k in ("done", "placed", "review", "unsorted", "spent_micros", "calls")}
        try:
            while counts["done"] < job["item_limit"]:
                if cancel.is_set():
                    raise _Cancelled()
                take = min(decide.POSTS_PER_CALL, job["item_limit"] - counts["done"])
                posts, names = self._read(lambda repo: _review_batch(repo, owner, take, tried))
                if not posts:
                    self._finish(job["id"], "done")
                    return
                tried.update(p["item_id"] for p in posts)
                messages, topic_by_code, item_by_code = decide.build(posts, names)

                def reserve(repo):
                    self.service.learn.recover(repo)       # orphan holds only; live ones (ours too) are kept
                    with repo.transaction():
                        estimate = conversations.worst_case_micros(conversations.estimate_tokens(messages), limit)
                        if counts["spent_micros"] + estimate > job["max_micros"]:
                            raise SafeError("job_budget_reached")
                        spend_id, reserved = conversations.reserve_call(
                            repo, owner, None, None, messages, limit, register=self._hold, feature="organize",
                            run_id=job["id"], step="decide")
                        repo._batch([("INSERT INTO provider_spend_tags VALUES (?, 'organize_decide', ?, ?)",
                                      (spend_id, job["id"], store.now()))])
                        counts["calls"] += 1
                        store.update_job(repo, job["id"], calls=counts["calls"])
                        return spend_id, reserved

                try:
                    spend_id, reserved = self._write(reserve, cancel)
                except SafeError as error:
                    if error.code in ("job_budget_reached", "budget_exhausted"):
                        self._finish(job["id"], "done", error.code)
                        return
                    raise
                text, usage, failure, executed = self._call(provider, messages, limit, cancel)

                def settle(repo):
                    conversations.settle_call(repo, spend_id, reserved, usage, executed)
                    spent = repo._batch([("SELECT spent_micros FROM learn_spend WHERE id=?", (spend_id,))])[0][0][0]
                    return spent or 0

                try:
                    counts["spent_micros"] += self._write(settle)
                finally:
                    with self.lock:
                        self.spends.discard(spend_id)
                chosen = decide.parse(text, posts, topic_by_code, item_by_code) if failure is None else {}

                def save(repo):
                    with repo.transaction():
                        for post in posts:
                            if post["item_id"] in chosen:
                                status = _apply_sarvam(repo, owner, post, chosen[post["item_id"]])
                                counts[status] += 1
                            counts["done"] += 1
                        store.update_job(repo, job["id"], done=counts["done"], placed=counts["placed"],
                                         unsorted=counts["unsorted"], spent_micros=counts["spent_micros"])

                self._write(save, cancel)
                if failure is not None:
                    self._finish(job["id"], "failed", failure if len(failure) <= 64 else "provider_error")
                    return
            self._finish(job["id"], "done")
        finally:
            provider.close()

    def _hold(self, spend_id):
        with self.lock:
            self.spends.add(spend_id)

    def _call(self, provider, messages, limit, cancel):
        from ..learn import sarvam
        parts, usage, reason, failure, executed = [], None, None, None, True
        stream = None
        try:
            stream = provider.stream(messages, max_tokens=limit, cancel=cancel,
                                     deadline=time.monotonic() + CALL_SECONDS, reasoning_effort=sarvam.REASONING_EFFORT)
            for kind, value in stream:
                if kind == "delta":
                    parts.append(value)
                elif kind == "usage":
                    usage = value
                elif kind == "finish":
                    reason = value
                    if value in ("stopped", "timed_out"):
                        break
        except sarvam.ProviderFailure as error:
            failure, executed = error.code, error.executed
        except Exception:
            failure, executed = "internal_error", None
        finally:
            if stream is not None:
                stream.close()
        trusted = usage if failure is None and reason == "stop" else None
        return "".join(parts), trusted, failure, executed


class _Cancelled(Exception):
    pass


def _review_count(repo, owner) -> int:
    live = store.visible(repo, owner)
    return sum(1 for r in repo._batch([("SELECT item_id FROM item_organize_state WHERE owner_id=? AND status='review'",
                                        (owner,))])[0] if r[0] in live)


def _review_batch(repo, owner, take, tried):
    """Review items (most confident first) with their 8 closest topics, minus any the owner rejected."""
    live = store.visible(repo, owner)
    all_nodes = {n["id"]: n for n in store.nodes(repo, owner)}

    def label(node_id):
        parts, node = [], all_nodes.get(node_id)
        while node is not None:
            parts.append(node["name"])
            node = all_nodes.get(node["parent_id"]) if node["parent_id"] else None
        return " > ".join(parts[::-1])

    rows = [r for r in repo._batch([("SELECT item_id, candidates_json FROM item_organize_state WHERE owner_id=? "
                                     "AND status='review' ORDER BY best_score DESC, item_id", (owner,))])[0]
            if r["item_id"] in live and r["item_id"] not in tried]
    posts, names = [], {}
    for row in rows:
        held = store.placements(repo, owner, [row["item_id"]])[row["item_id"]]
        rejected = {p["node_id"] for p in held if p["state"] == "rejected"}
        choices = [n for n, _ in store_candidates(row) if n in all_nodes and n not in rejected]
        if not choices:
            continue
        data = store.item_inputs(repo, owner, [row["item_id"]])[row["item_id"]]
        posts.append({"item_id": row["item_id"], "text": data["text"], "links": data["links"], "choices": choices})
        names.update({n: label(n) for n in choices})
        if len(posts) >= take:
            break
    return posts, names


def store_candidates(row):
    import json
    return [(n, s) for n, s in json.loads(row["candidates_json"])]


def _apply_sarvam(repo, owner, post, chosen) -> str:
    """Sarvam's choice for one review item; never overrides the owner's own placements or rejections."""
    at = store.now()
    revision = store.visible(repo, owner).get(post["item_id"])
    if revision is None:
        return "review"
    steps = []
    for node in chosen:
        steps.append(("INSERT INTO item_placements VALUES (?,?,?, 'sarvam','accepted', NULL, 'sarvam', ?, ?) "
                      "ON CONFLICT(owner_id,item_id,node_id) DO UPDATE SET origin='sarvam', state='accepted', "
                      "reason='sarvam', updated_at=excluded.updated_at WHERE item_placements.origin<>'manual'",
                      (owner, post["item_id"], node, revision, at)))
    steps.append(("DELETE FROM item_placements WHERE owner_id=? AND item_id=? AND state='suggested'",
                  (owner, post["item_id"])))
    status = "placed" if chosen else "unsorted"
    steps.append(("UPDATE item_organize_state SET status=?, decided_by='sarvam', updated_at=? WHERE owner_id=? "
                  "AND item_id=?", (status, at, owner, post["item_id"])))
    repo._batch(steps)
    return status
