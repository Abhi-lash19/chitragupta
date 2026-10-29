"""Request-scoped storage; remote operations serialize and stop after uncertainty."""
from pathlib import Path
import sqlite3
import threading

from ..contracts import SafeError
from ..dev_database import open_library
from .errors import ApiError, STATUS
from .security import Sessions

READS = {"list_items", "search_items", "get_item", "list_revisions", "get_revision", "get_provenance",
         "list_imports", "get_import", "preview_erasure", "preview_import"}
# Phase 3 learning: explicit allowlists. Mutations record policy or queue work; none runs a worker or provider.
LEARNING_READS = {"learning_coverage", "get_learning_policy", "list_learning_batches", "get_learning_batch",
                  "list_cards", "get_card"}
LEARNING_WRITES = {"set_learning_policy", "revoke_learning_policy", "reconcile_learning", "create_learning_batch",
                   "control_learning_batch", "regenerate_card"}
# Phase 3 organization: owner-scoped label/topic reads and versioned, membership-only mutations.
ORGANIZATION_READS = {"list_categories", "list_topics", "topic_items", "dashboard", "related_items"}
ORGANIZATION_WRITES = {"create_topic", "rename_topic", "merge_topic", "delete_topic", "set_item_categories"}
ITEM_STATES = {"queued": "queued", "leased": "active", "retry_wait": "retry", "approval_paused": "paused",
               "budget_paused": "paused"}


def allowed_providers(settings):
    """The offline fake, or OpenRouter once a route is pinned; Groq and Sarvam stay disabled."""
    if settings.learning_provider == "openrouter":
        from ..learning.openrouter import PINNED_ROUTE
        return {"openrouter"} if PINNED_ROUTE is not None else set()
    return {"fake"} if settings.learning_provider == "fake" else set()


def item_learning(repository, owner, item_id, revision_id):
    """Latest run for the item's current revision (under the usable policy, if any) plus its current card."""
    from ..learning import jobs
    policy = jobs.usable_policy(repository, owner, jobs.utcnow())
    config = policy["config_hash"] if policy else None
    runs, cards = repository._batch([
        ("SELECT state, reason FROM analysis_runs WHERE owner_id=? AND item_id=? AND revision_id=? "
         "AND (? IS NULL OR config_hash=?) ORDER BY generation DESC, created_at DESC, id DESC LIMIT 1",
         (owner, item_id, revision_id, config, config)),
        ("SELECT id, fake FROM knowledge_cards WHERE owner_id=? AND item_id=? AND revision_id=? AND state='current'",
         (owner, item_id, revision_id))])
    inactive = None if policy else ("policy_required" if jobs.latest_policy(repository, owner) is None
                                    else "policy_inactive")
    if not runs:
        state, reason = ("none", None) if policy else ("not_enabled", inactive)
    else:
        state, reason = ITEM_STATES.get(runs[0]["state"], runs[0]["state"]), runs[0]["reason"]
        if policy is None and state in ("queued", "retry"):
            state, reason = "paused", inactive   # unstarted work cannot run without a usable policy
    return {"state": state, "reason": reason, "card_id": cards[0]["id"] if cards else None,
            "fake": bool(cards[0]["fake"]) if cards else False}


def with_learning(repository, owner, item):
    """Item detail plus its learning summary, effective labels and manual category choice in one snapshot."""
    from .. import organization
    with repository.snapshot():
        override_set, categories = organization.category_override(repository, owner, item["id"])
        return item | {"learning": item_learning(repository, owner, item["id"], item["current_revision_id"]),
                       "labels": organization.effective(repository, owner, item["id"]),
                       "category_override": {"override_set": override_set, "categories": categories}}


def labelled(repository, owner, summary):
    from .. import organization
    return summary | {"labels": organization.effective(repository, owner, summary["id"])}


def item_summary(repository, owner, item_id):
    """One list-style summary (same fields as LibraryRepository.list_items) for discovery reads."""
    d = repository.get_item(owner, item_id)
    text = " ".join(d["text"].split())
    return labelled(repository, owner, dict(
        id=d["id"], author_label=d["author_label"], author_handle=d["author_handle"], published_at=d["published_at"],
        imported_at=d["imported_at"], excerpt=text if len(text) <= 280 else text[:279].rstrip() + "…",
        body_state=d["quality"]["body_state"], possible_truncation=d["quality"]["possible_truncation"],
        conflict_count=d["conflict_count"], intent=d["annotation"]["intent"],
        workflow_state=d["annotation"]["workflow_state"], user_title=d["annotation"]["user_title"],
        topics=d["annotation"]["topics"], removed=d["removed"], link_count=len(d["links"]),
        media_count=len(d["media"]), media=d["media"][:4]))


def visible_summaries(repository, owner, item_ids):
    """Summaries in order; ids outside the configured collection are omitted rather than failing the read."""
    found = {}
    for item_id in dict.fromkeys(item_ids):
        try:
            found[item_id] = item_summary(repository, owner, item_id)
        except SafeError as error:
            if error.code != "not_found":
                raise
    return found


def topic_page(repository, owner, topic_id, cursor, limit):
    """Exact topic membership (not a text match), newest import first, with a filter-bound cursor."""
    from .. import organization
    from ..library import ID, cursor_key, decode_cursor, encode_cursor
    key = cursor_key(owner, "topic_items", {"topic": topic_id, "collection_key": repository.collection, "limit": limit})
    after = decode_cursor(cursor, key)
    if after is not None and (len(after) != 2 or not all(isinstance(v, str) for v in after) or not ID.fullmatch(after[1])):
        raise SafeError("invalid_request")
    topic = organization._topic_dict(organization._topic(repository, owner, topic_id))
    base = ("FROM item_topic_memberships m JOIN items i ON i.owner_id=m.owner_id AND i.id=m.item_id "
            "JOIN library_entries e ON e.owner_id=i.owner_id AND e.item_id=i.id AND e.revision_id=i.current_revision_id "
            "JOIN collection_items c ON c.owner_id=m.owner_id AND c.item_id=m.item_id AND c.collection_id=? "
            "AND c.user_removed_at IS NULL WHERE m.owner_id=? AND m.topic_id=?")
    args = [repository._collection_id(owner), owner, topic_id]
    page = "SELECT m.item_id id, coalesce(c.first_seen_at,'') k " + base
    page_args = list(args)
    if after is not None:
        page += " AND (coalesce(c.first_seen_at,'')<? OR (coalesce(c.first_seen_at,'')=? AND m.item_id>?))"
        page_args += [after[0], after[0], after[1]]
    total, rows = repository._batch([("SELECT count(*) " + base, args),
                                     (page + " ORDER BY k DESC, id LIMIT ?", [*page_args, limit + 1])])
    visible = rows[:limit]
    found = visible_summaries(repository, owner, [r["id"] for r in visible])
    return {"topic": topic, "items": [found[r["id"]] for r in visible if r["id"] in found], "total": total[0][0],
            "next_cursor": encode_cursor(key, [visible[-1]["k"], visible[-1]["id"]]) if len(rows) > limit else None}


def organization_read(repository, owner, operation, **arguments):
    from .. import organization, retrieval
    with repository.snapshot():
        if operation == "list_categories":
            return {"categories": organization.list_categories(repository, owner)}
        if operation == "list_topics":
            return organization.list_topics(repository, owner, limit=arguments["limit"], after=arguments["after"])
        if operation == "topic_items":
            return topic_page(repository, owner, arguments["topic_id"], arguments["cursor"], arguments["limit"])
        if operation == "dashboard":
            board = retrieval.dashboard(repository, owner)
            ids = [i for shelf in board["shelves"] for i in shelf.get("item_ids", ())]
            found = visible_summaries(repository, owner, ids)
            shelves = []
            for shelf in board["shelves"]:
                if "item_ids" in shelf:
                    shelf = shelf | {"item_ids": [i for i in shelf["item_ids"] if i in found]}
                    if not shelf["item_ids"]:
                        continue   # never pad or show an empty shelf
                shelves.append(shelf)
            return {"shelves": shelves, "items": list(found.values())}
        repository.get_item(owner, arguments["item_id"])   # owner/collection-scoped existence first
        related = retrieval.related(repository, owner, arguments["item_id"])
        found = visible_summaries(repository, owner, [r["item_id"] for r in related])
        return {"related": [{"item": found[r["item_id"]], "reasons": r["reasons"]}
                            for r in related if r["item_id"] in found]}


def organization_write(repository, owner, operation, **arguments):
    from .. import organization
    # Search projection follows topic changes inside the same transaction as the label change.
    reindex = lambda ids: repository._sync_library(owner, set(ids))  # noqa: E731
    if operation == "create_topic":
        return organization.create_topic(repository, owner, arguments["name"])
    if operation == "rename_topic":
        return organization.rename_topic(repository, owner, arguments["topic_id"], arguments["name"],
                                         arguments["expected_version"], reindex=reindex)
    if operation == "merge_topic":
        result = organization.merge_topic(repository, owner, arguments["topic_id"], arguments["target_id"],
                                          arguments["expected_version"], reindex=reindex, preview=arguments["preview"])
        return {"affected_items": result["affected_items"], "target": result.get("target")}
    if operation == "delete_topic":
        return organization.delete_topic(repository, owner, arguments["topic_id"], arguments["expected_version"],
                                         reindex=reindex, preview=arguments["preview"])
    annotation = repository.set_item_categories(owner, arguments["item_id"], arguments["override_set"],
                                                arguments["categories"], arguments["expected_version"])
    with repository.snapshot():
        override_set, categories = organization.category_override(repository, owner, arguments["item_id"])
        return {"category_override": {"override_set": override_set, "categories": categories},
                "version": annotation["version"],
                "labels": organization.effective(repository, owner, arguments["item_id"])}


def learning_read(repository, owner, operation, settings, **arguments):
    from ..learning import cards, jobs
    if operation == "learning_coverage":
        return jobs.coverage(repository, owner)
    if operation == "get_learning_policy":
        return {"policy": jobs.get_policy(repository, owner), "allowed_providers": sorted(allowed_providers(settings))}
    if operation == "list_learning_batches":
        return {"batches": jobs.list_batches(repository, owner)}
    if operation == "get_learning_batch":
        return jobs.batch_status(repository, owner, arguments["batch_id"])
    with repository.snapshot():
        # Owner-scoped existence first: another owner's item and an unknown item are indistinguishable.
        if not repository._batch([("SELECT 1 FROM items WHERE owner_id=? AND id=?", (owner, arguments["item_id"]))])[0]:
            raise SafeError("not_found")
        found = cards.read_cards(repository, owner, arguments["item_id"], card_id=arguments.get("card_id"))
    if operation == "list_cards":
        return {"cards": found}
    if not found:
        raise SafeError("not_found")
    return found[0]


def learning_write(repository, owner, operation, settings, **arguments):
    from ..learning import jobs
    if operation == "set_learning_policy":
        return jobs.set_policy(repository, owner, arguments["body"], arguments["expected_version"],
                               allowed_providers=allowed_providers(settings))
    if operation == "revoke_learning_policy":
        return jobs.revoke_policy(repository, owner, arguments["expected_version"])
    if operation == "reconcile_learning":
        return jobs.reconcile(repository, owner, limit=arguments["limit"])
    if operation == "create_learning_batch":
        return jobs.create_batch(repository, owner, limit=arguments["limit"],
                                 client_operation_id=arguments["client_operation_id"], item_ids=arguments["item_ids"])
    if operation == "control_learning_batch":
        return jobs.control_batch(repository, owner, arguments["batch_id"], arguments["action"])
    return jobs.regenerate(repository, owner, arguments["item_id"], arguments["client_operation_id"])


def safe_failure(error):
    if isinstance(error, SafeError):
        if error.code.startswith(("remote_", "libsql_")) or error.code == "foreign_keys_unavailable":
            return ApiError("database_unavailable")
        if error.code in STATUS:
            return ApiError(error.code)
        if error.code in {"invalid_database_schema", "unknown_schema_version", "migration_checksum_mismatch", "migration_history_gap",
                          "database_not_private", "unsafe_database_path", "library_repository_required"}:
            return ApiError("database_unavailable")
        if error.code in {"duplicate_json_key", "nonfinite_number", "input_too_deep"}:
            return ApiError("invalid_json")
    if isinstance(error, sqlite3.Error):
        return ApiError("database_unavailable")
    return ApiError("internal_error")


class LocalService:
    def __init__(self, settings, *, sessions=None):
        self.settings = settings
        self.sessions = sessions or Sessions(settings)
        self.write_lock = threading.RLock()
        self.import_lock = threading.Lock()
        self.epoch = 0
        self.remote_stopped = False

    def bind(self, request):
        return BoundService(self, request)

    def call(self, request, operation, **arguments):
        if self.settings.backend == "turso":
            # A later request must not reconnect after an uncertain mutation.
            with self.write_lock:
                return self._call(request, operation, **arguments)
        return self._call(request, operation, **arguments)

    def _call(self, request, operation, **arguments):
        if operation in ("create_session", "get_session", "delete_session"):
            raise ApiError("internal_error")  # Cookie handling stays in the thin HTTP routes.
        try:
            if self.remote_stopped:
                raise ApiError("database_unavailable")
            if operation == "health":
                with open_library(self.settings, readonly=True) as repository:
                    try:
                        repository.verify()
                    except SafeError as error:
                        if error.code == "migration_required":
                            return {"status": "migration_required"}
                        raise
                return {"status": "ok"}
            owner = request.state.session.owner
            if owner != self.settings.owner_id:
                raise ApiError("unauthenticated")
            if operation in READS or operation in LEARNING_READS or operation in ORGANIZATION_READS:
                with open_library(self.settings, readonly=True) as repository:
                    repository.verify()
                    if operation in LEARNING_READS:
                        return learning_read(repository, owner, operation, self.settings, **arguments)
                    if operation in ORGANIZATION_READS:
                        return organization_read(repository, owner, operation, **arguments)
                    if operation == "get_item":
                        with repository.snapshot():   # one snapshot for the item, its learning summary and labels
                            return with_learning(repository, owner, repository.get_item(owner, **arguments))
                    if operation in ("list_items", "search_items"):
                        with repository.snapshot():   # one snapshot for the page and its effective labels
                            page = repository.list_items(owner, **arguments)
                            return page | {"items": [labelled(repository, owner, i) for i in page["items"]]}
                    return getattr(repository, operation)(owner, **arguments)
            with self.write_lock:
                if operation == "commit_import" and request.state.epoch != self.epoch:
                    raise ApiError("import_in_progress")
                if operation == "erase_library":
                    # Invalidate already-received uploads even if erasure later fails closed.
                    self.epoch += 1
                # Never create a DB from an HTTP request. Only explicit CLI migration may do so.
                if self.settings.backend == "local" and not Path(self.settings.database).is_file():
                    raise ApiError("database_unavailable")
                with open_library(self.settings) as repository:
                    repository.verify()
                    if operation in LEARNING_WRITES:
                        return learning_write(repository, owner, operation, self.settings, **arguments)
                    if operation in ORGANIZATION_WRITES:
                        return organization_write(repository, owner, operation, **arguments)
                    if operation in ("commit_import", "set_removed"):
                        arguments["collection"] = self.settings.collection
                    if operation not in {"commit_import", "set_removed", "update_annotation", "select_current_revision", "erase_library"}:
                        raise ApiError("internal_error")
                    result = getattr(repository, operation)(owner, **arguments)
                    if operation == "select_current_revision":
                        return with_learning(repository, owner, result)
                    return result
        except (SafeError, sqlite3.Error) as error:
            if self.settings.backend == "turso" and isinstance(error, SafeError) and error.code in {
                "remote_commit_unknown", "remote_rollback_unknown", "remote_transaction_unknown"}:
                self.remote_stopped = True
            raise safe_failure(error) from None


class BoundService:
    def __init__(self, service, request):
        self.service, self.request = service, request

    def call(self, operation, **arguments):
        body = arguments.pop("body", None)
        if body is not None:
            if operation in ("update_annotation", "set_learning_policy"):
                arguments["body"] = body.model_dump()
            else:
                arguments.update(body.model_dump())
        return self.service.call(self.request, operation, **arguments)
