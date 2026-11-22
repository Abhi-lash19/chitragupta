"""Dispatch for the D-78 knowledge operations (graph, discoveries, learning path, citation checks, web search).

Reads use a read-only snapshot; owner writes run under the service write lock in one transaction; the one provider
call (suggestions) runs outside the lock with short ledger transactions, like connection typing.
"""
from __future__ import annotations

from pathlib import Path

from ..contracts import SafeError
from ..dev_database import open_library
from .errors import ApiError

READS = {"knowledge_overview", "knowledge_concept", "item_concepts", "list_discoveries", "learning_path",
         "list_suggestions", "citation_checks", "web_search_status", "concept_explanation", "pair_explanation",
         "concept_pair_evidence", "item_brief", "knowledge_neighborhood"}
WRITES = {"graph_feedback", "update_discovery", "set_concept_progress", "correct_recommendation"}
ACTIONS = {"generate_item_brief", "generate_suggestions", "explain_concept", "explain_pair", "check_knowledge_relation"}
OPERATIONS = READS | WRITES | ACTIONS


class Knowledge:
    def __init__(self, service):
        from ..ai.runs import BackgroundRuns
        self.service = service
        self.runs = BackgroundRuns(service, "knowledge")
        self.provider_factory = lambda: self.service.learn.provider_factory()

    def active_spends(self) -> set[str]:
        return self.runs.active_spends()

    def call(self, operation: str, owner: str, **arguments):
        settings = self.service.settings
        if settings.backend != "local":
            raise ApiError("learn_disabled")
        if operation in READS:
            with open_library(settings, readonly=True) as repo:
                repo.verify()
                with repo.snapshot():
                    return self._read(repo, owner, operation, **arguments)
        if operation in ACTIONS:
            issue = self.service.learn.setup_issue()
            if issue is not None:
                raise SafeError(issue)
            if operation == "generate_item_brief":
                from ..knowledge import briefs
                return briefs.generate(self.runs, self.provider_factory, owner, arguments["item_id"])
            if operation == "check_knowledge_relation":
                from ..knowledge import experience
                return experience.generate(self.runs, self.provider_factory, owner, arguments["a_id"], arguments["b_id"])
            if operation == "explain_concept":
                from ..knowledge import explain
                return explain.generate(self.runs, self.provider_factory, owner, "concept", arguments["concept_id"])
            if operation == "explain_pair":
                from ..knowledge import explain
                return explain.generate(self.runs, self.provider_factory, owner, "pair", arguments["a_id"],
                                        arguments["b_id"])
            from ..knowledge import learning_path
            result = learning_path.generate(self.runs, self.provider_factory, owner, arguments["concept_id"])
            return result | {"created_at": None}
        with self.service.write_lock:
            if not Path(settings.database).is_file():
                raise ApiError("database_unavailable")
            with open_library(settings) as repo:
                repo.verify()
                with repo.transaction():
                    result = self._write(repo, owner, operation, **arguments)
                with repo.snapshot():
                    if operation in ("set_concept_progress", "correct_recommendation"):
                        from ..knowledge import learning_path
                        return self._path(repo, owner, learning_path.recommendations(repo, owner))
                    if operation == "update_discovery":
                        return self._discovery(repo, owner, arguments["discovery_id"])
                    return result

    # --- reads -------------------------------------------------------------------------------------------------
    def _summaries(self, repo, owner, ids):
        from .service import visible_summaries
        return visible_summaries(repo, owner, ids)

    def _read(self, repo, owner, operation, **arguments):
        from ..knowledge import citations, graph, learning_path
        if operation == "knowledge_neighborhood":
            from ..knowledge import experience
            return experience.neighborhood(repo, owner, arguments.get("item_id"), limit=arguments.get("limit", 5))
        if operation == "item_brief":
            from ..knowledge import briefs
            result = briefs.read(repo, owner, arguments["item_id"])
            key = f"brief:{owner}:{arguments['item_id']}:{result['revision']}"
            if result["enrichment"] == "running" and not self.runs.busy(key):
                result["enrichment"] = "unavailable"
            return result
        if operation == "knowledge_overview":
            from .service import knowledge_pending
            pending = knowledge_pending(self.service.organizer, repo, owner)
            if pending and self.service.organizer.index_ready() and not self.service.organizer.running():
                self.service.organizer.wake()                  # the background pass catches up (no provider)
            open_count = repo._batch([("SELECT count(*) FROM graph_discoveries WHERE owner_id=? AND state='new'",
                                       (owner,))])[0][0][0]
            return graph.overview(repo, owner, limit=arguments.get("limit", 40)) | {"pending": pending, "discoveries": open_count}
        if operation == "knowledge_concept":
            info = graph.concept(repo, owner, arguments["concept_id"])
            summaries = self._summaries(repo, owner, [m["item_id"] for m in info["mentions"] if m["item_id"]])
            info["mentions"] = [{"kind": m["kind"], "item": summaries.get(m["item_id"]) if m["item_id"] else None,
                                 "session_id": m["session_id"], "quote": m["quote"]}
                                for m in info["mentions"] if not m["item_id"] or m["item_id"] in summaries]
            return info
        if operation == "concept_pair_evidence":
            info = graph.shared_sources(repo, owner, arguments["a_id"], arguments["b_id"])
            summaries = self._summaries(repo, owner, [s["item_id"] for s in info["sources"] if s["item_id"]])
            info["sources"] = [{"kind": s["kind"], "item": summaries.get(s["item_id"]) if s["item_id"] else None,
                                "session_id": s["session_id"], "quote_a": s["quote_a"], "quote_b": s["quote_b"]}
                               for s in info["sources"] if not s["item_id"] or s["item_id"] in summaries]
            return info
        if operation == "item_concepts":
            from ..organize import store
            if arguments["item_id"] not in store.visible(repo, owner):
                raise SafeError("not_found")
            return {"item_id": arguments["item_id"], "concepts": graph.item_concepts(repo, owner, arguments["item_id"])}
        if operation == "list_discoveries":
            rows = repo._batch([("SELECT id FROM graph_discoveries WHERE owner_id=? AND state='new' "
                                 "ORDER BY score DESC, created_at DESC LIMIT 10", (owner,))])[0]
            from ..knowledge import graph
            found = [d for d in (self._discovery(repo, owner, r[0], missing_ok=True) for r in rows)
                     if d and graph.still_qualifies(repo, owner, d["item_a"]["id"], d["item_b"]["id"])]
            return {"discoveries": found, "open": len(found)}
        if operation == "learning_path":
            return self._path(repo, owner, learning_path.recommendations(repo, owner))
        if operation == "list_suggestions":
            graph.concept(repo, owner, arguments["concept_id"])            # owner-scoped existence
            return {"concept_id": arguments["concept_id"],
                    "suggestions": learning_path.suggestions(repo, owner, arguments["concept_id"])}
        if operation == "citation_checks":
            table = "learn_messages" if arguments["feature"] == "learn" else "library_messages"
            if not repo._batch([(f"SELECT 1 FROM {table} WHERE owner_id=? AND id=? AND role='assistant'",
                                 (owner, arguments["message_id"]))])[0]:
                raise SafeError("not_found")
            return citations.checks(repo, owner, arguments["feature"], arguments["message_id"])
        if operation == "concept_explanation":
            from ..knowledge import explain
            graph.concept(repo, owner, arguments["concept_id"])            # owner-scoped existence
            return {"explanation": explain.read(repo, owner, "concept", arguments["concept_id"])}
        if operation == "pair_explanation":
            from ..knowledge import explain
            return {"explanation": explain.read(repo, owner, "pair", arguments["a_id"], arguments["b_id"])}
        if operation == "web_search_status":
            from ..research import search
            issue = search.web_search_issue()
            return {"configured": issue is None, "issue": issue} | search.web_search_usage(repo)
        raise ApiError("internal_error")

    def _discovery(self, repo, owner, discovery_id, missing_ok=False):
        import json
        from ..library import identifier
        rows = repo._batch([("SELECT * FROM graph_discoveries WHERE owner_id=? AND id=?",
                             (owner, identifier(discovery_id)))])[0]
        if not rows:
            if missing_ok:
                return None
            raise SafeError("not_found")
        r = rows[0]
        summaries = self._summaries(repo, owner, [r["item_a"], r["item_b"]])
        if r["item_a"] not in summaries or r["item_b"] not in summaries:
            if missing_ok:
                return None                           # an item was removed since: not shown
            raise SafeError("not_found")
        data = json.loads(r["evidence_json"])
        from ..knowledge import graph
        terms = data.get("terms") or [s["label"] for s in data.get("shared", [])]
        why = graph.why_connected(data.get("kind") or "shared_concepts", terms, data.get("similarity"),
                                  rare=data.get("rarest"))
        return {"id": r["id"], "state": r["state"], "score": r["score"], "similarity": data.get("similarity"),
                "why": why, "terms": terms[:6],
                "item_a": summaries[r["item_a"]], "item_b": summaries[r["item_b"]], "trigger_item_id": r["trigger_item"],
                "shared": data.get("shared", []), "created_at": r["created_at"]}

    def _path(self, repo, owner, path: dict) -> dict:
        ids = [e["item_id"] for rec in path["next"] for e in rec["items"]]
        summaries = self._summaries(repo, owner, ids)
        explained = {r[0] for r in repo._batch([("SELECT a_id FROM knowledge_explanations WHERE owner_id=? AND "
                                                 "target='concept'", (owner,))])[0]}
        for rec in path["next"]:
            rec["explained"] = rec["id"] in explained
            rec["items"] = [{"item": summaries[e["item_id"]], "quote": e["quote"]} for e in rec["items"]
                            if e["item_id"] in summaries]
        return path

    # --- writes ------------------------------------------------------------------------------------------------
    def _write(self, repo, owner, operation, **arguments):
        from ..knowledge import graph, learning_path
        from ..organize.embedder import TAG
        if operation == "graph_feedback":
            target, a_id, b_id, action = (arguments["target"], arguments["a_id"], arguments.get("b_id") or "",
                                          arguments.get("action"))
            graph.set_feedback(repo, owner, target, a_id, b_id, action,
                               relation=arguments.get("relation"), label=arguments.get("label"))
            updated = 0
            model = TAG if self.service.organizer.embedder.issue() is None else None
            if target == "edge" and action in ("confirmed", "corrected"):
                graph.compute_edges(repo, owner, [a_id, b_id], model)       # kept as an edge from now on
                updated = 2
            if target in ("concept", "mention"):
                # What counts as a shared concept changed: recompute the connections of the items it touches.
                items = [r[0] for r in repo._batch([("SELECT DISTINCT item_id FROM graph_mentions WHERE owner_id=? "
                                                     "AND concept_id=? AND item_id IS NOT NULL", (owner, a_id))])[0]]
                graph.compute_edges(repo, owner, items, model)
                updated = len(items)
            return {"target": target, "a_id": a_id, "b_id": b_id, "action": action, "updated_items": updated}
        if operation == "update_discovery":
            from ..library import identifier
            rows = repo._batch([("SELECT * FROM graph_discoveries WHERE owner_id=? AND id=?",
                                 (owner, identifier(arguments["discovery_id"])))])[0]
            if not rows:
                raise SafeError("not_found")
            r, state = rows[0], arguments["state"]
            if state in ("useful", "not_useful"):
                graph.set_feedback(repo, owner, "edge", r["item_a"], r["item_b"],
                                   "confirmed" if state == "useful" else "rejected")
            from ..storage import now
            repo._batch([("UPDATE graph_discoveries SET state=?, updated_at=? WHERE owner_id=? AND id=?",
                          (state, now(), owner, r["id"]))])
            return None
        if operation == "set_concept_progress":
            learning_path.set_progress(repo, owner, arguments["concept_id"], arguments.get("status"))
            return None
        if operation == "correct_recommendation":
            learning_path.correct(repo, owner, arguments["concept_id"], arguments.get("action"))
            return None
        raise ApiError("internal_error")
