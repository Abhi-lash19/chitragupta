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
# Phase 3 lessons/tutor: owner-scoped reads; mutations append versions/turns or queue work, never run a provider.
LESSON_READS = {"list_lessons", "get_lesson", "get_lesson_version", "list_tutor_messages"}
LESSON_WRITES = {"create_lesson", "create_lesson_version", "set_lesson_progress", "ask_tutor", "edit_tutor_message",
                 "delete_tutor_message", "clear_lesson_history", "delete_lesson"}
RESEARCH_READS = {"list_research", "get_research", "list_research_fetches", "get_research_evidence",
                  "list_research_assessments", "get_research_report"}
RESEARCH_WRITES = {"create_research", "update_research_question", "close_research", "add_research_resource",
                   "set_research_permissions", "fetch_research_resources", "delete_research_evidence",
                   "assess_research_claim", "save_research_report", "review_research_report", "delete_research",
                   "suggest_research_sources", "write_research_report", "start_investigation",
                   "stop_investigation", "review_investigation"}
PLANNING_READS = {"list_connections", "list_brainstorms", "get_brainstorm", "list_plans", "get_plan",
                  "get_plan_version"}
PLANNING_WRITES = {"dismiss_connection", "create_brainstorm", "add_brainstorm_version", "delete_brainstorm",
                   "create_plan", "update_plan", "set_plan_step", "control_plan", "delete_plan"}
# Model-assisted drafts: queueing records work only; adoption is an explicit, versioned user action.
DRAFT_READS = {"list_drafts"}
DRAFT_WRITES = {"queue_draft", "adopt_draft", "dismiss_draft", "cancel_draft"}
# Learn: real answers streamed by the in-process runner (no worker command); local backend only.
LEARN_READS = {"learn_state", "learn_attach"}
LEARN_WRITES = {"learn_send", "learn_continue", "learn_stop", "learn_clear"}
# Library map (topic-first Home): local embeddings organize in the in-process organizer; Sarvam decides only
# when the owner starts a capped job. Local backend only.
LIBRARY_MAP_READS = {"library_map", "map_node", "map_review", "map_search", "map_status", "item_placements"}
LIBRARY_MAP_WRITES = {"map_organize", "map_decide", "map_cancel", "create_map_node", "update_map_node",
                      "archive_map_node", "set_item_placement"}
# GitHub Stars: read-only sync from GitHub's API in the in-process sync thread; local backend only.
GITHUB_READS = {"github_status", "github_repo"}
GITHUB_WRITES = {"github_sync"}
# Ask My Library and connections (S5): answers stream from the in-process runner; typing and explaining a
# connection are explicit owner actions. Local backend only.
ASK_READS = {"ask_home", "ask_conversation", "ask_attach", "item_connections"}
ASK_WRITES = {"ask_send", "ask_continue", "ask_stop", "ask_delete"}
LINK_ACTIONS = {"classify_connections", "explain_connection"}
# AI platform: the spending view and owner-set limits (local backend only).
AI_READS = {"ai_spending"}
AI_WRITES = {"set_ai_limits"}
MEMORY_READS = {"get_memory_settings", "list_memory"}
MEMORY_WRITES = {"set_memory_settings", "update_memory", "delete_memory", "clear_memory"}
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
    """One list-style summary (same fields as LibraryRepository.list_items) for discovery reads. A starred
    repository has the same shape, with ``source: github`` and its ``repo`` facts."""
    kind = repository._batch([("SELECT namespace FROM items WHERE owner_id=? AND id=?", (owner, item_id))])[0]
    if kind and kind[0][0] == "github":
        from ..github import store as github
        summary = github.summary(repository, owner, item_id)
        if summary is None:
            raise SafeError("not_found")
        return labelled(repository, owner, summary)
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


def lesson_read(repository, owner, operation, **arguments):
    from ..learning import lessons
    with repository.snapshot():
        if operation == "list_lessons":
            return {"lessons": lessons.list_lessons(repository, owner)}
        if operation == "list_tutor_messages":
            return {"messages": lessons.messages(repository, owner, arguments["lesson_id"])}
        return lessons.get_lesson(repository, owner, arguments["lesson_id"], version_id=arguments.get("version_id"))


def planning_read(repository, owner, operation, **arguments):
    from .. import action_plans as plans, connections
    if operation == "list_connections":
        return {"connections": connections.connections(repository, owner)}
    with repository.snapshot():
        if operation == "list_brainstorms":
            return {"brainstorms": plans.list_brainstorms(repository, owner)}
        if operation == "get_brainstorm":
            return plans.get_brainstorm(repository, owner, arguments["brainstorm_id"])
        if operation == "list_plans":
            return {"plans": plans.list_plans(repository, owner)}
        if operation == "get_plan_version":
            return plans.plan_version(repository, owner, arguments["plan_id"], arguments["version_id"])
        return plans.get_plan(repository, owner, arguments["plan_id"])


def planning_write(repository, owner, operation, **arguments):
    from .. import action_plans as plans, connections
    if operation == "dismiss_connection":
        connections.dismiss(repository, owner, arguments["item_a"], arguments["item_b"])
        return None
    if operation == "create_brainstorm":
        return plans.create_brainstorm(repository, owner, question=arguments["question"],
                                       item_ids=arguments["item_ids"], client_operation_id=arguments["client_operation_id"])
    if operation == "add_brainstorm_version":
        return plans.add_brainstorm_version(repository, owner, arguments["brainstorm_id"], body=arguments["body"],
                                            expected_number=arguments["expected_number"])
    if operation == "delete_brainstorm":
        plans.delete_brainstorm(repository, owner, arguments["brainstorm_id"])
        return None
    if operation == "create_plan":
        return plans.create_plan(repository, owner, body=arguments["body"], brainstorm_id=arguments["brainstorm_id"],
                                 client_operation_id=arguments["client_operation_id"])
    if operation == "update_plan":
        return plans.update_plan(repository, owner, arguments["plan_id"], body=arguments["body"],
                                 expected_version=arguments["expected_version"])
    if operation == "set_plan_step":
        return plans.set_step(repository, owner, arguments["plan_id"], arguments["step_id"],
                              status=arguments["status"], expected_version=arguments["expected_version"])
    if operation == "control_plan":
        return plans.control(repository, owner, arguments["plan_id"], action=arguments["action"],
                             expected_version=arguments["expected_version"])
    plans.delete_plan(repository, owner, arguments["plan_id"])
    return None


def draft_call(repository, owner, operation, **arguments):
    from ..learning import assist
    if operation == "list_drafts":
        with repository.snapshot():
            return {"drafts": assist.drafts(repository, owner, arguments["kind"], arguments["parent_id"])}
    if operation == "queue_draft":
        return assist.queue(repository, owner, arguments["kind"], arguments["parent_id"],
                            client_operation_id=arguments["client_operation_id"])
    if operation == "cancel_draft":
        return assist.cancel(repository, owner, arguments["run_id"])
    if operation == "dismiss_draft":
        assist.dismiss(repository, owner, arguments["run_id"])
        return None
    rows = repository._batch([("SELECT kind, parent_id FROM assist_proposals WHERE owner_id=? AND run_id=?",
                               (owner, arguments["run_id"]))])[0]
    if not rows:
        raise SafeError("not_found")
    assist.adopt(repository, owner, arguments["run_id"], expected_version=arguments["expected_version"])
    return {"kind": rows[0]["kind"], "parent_id": rows[0]["parent_id"]}


def research_read(repository, owner, operation, active_runs=frozenset(), active_investigations=frozenset(),
                  **arguments):
    from ..research import assist, reports, sessions
    with repository.snapshot():
        if operation == "list_research_assessments":
            return {"assessments": reports.assessments(repository, owner, arguments["session_id"])}
        if operation == "get_research_report":
            return reports.get_report(repository, owner, arguments["session_id"])
        if operation == "list_research":
            return {"sessions": sessions.list_sessions(repository, owner, anchor_item_id=arguments.get("anchor_item_id"))}
        if operation == "get_research_evidence":
            return sessions.get_evidence(repository, owner, arguments["session_id"], arguments["evidence_id"])
        session = sessions.get_session(repository, owner, arguments["session_id"])
        if operation == "list_research_fetches":
            return {"fetches": session["fetches"]}
        row = sessions._session(repository, owner, arguments["session_id"])
        from ..research import investigate
        return session | assist.session_extras(repository, owner, row, set(active_runs)) | {
            "investigation": investigate.latest(repository, owner, row["id"], set(active_investigations))}


def research_write(service, repository, owner, operation, **arguments):
    """Research writes; a returned session also carries its anchor, Sarvam runs and suggestions."""
    result = _research_write(service, repository, owner, operation, **arguments)
    if isinstance(result, dict) and "permissions" in result and "runs" not in result:
        from ..research import assist, investigate, sessions
        row = sessions._session(repository, owner, result["id"])
        result = result | assist.session_extras(repository, owner, row, service.research_ai.active_runs()) | {
            "investigation": investigate.latest(repository, owner, row["id"], service.investigations.active_runs())}
    return result


def _research_write(service, repository, owner, operation, **arguments):
    from ..research import reports, sessions
    session_id = arguments.get("session_id")
    if operation == "assess_research_claim":
        return reports.assess(repository, owner, session_id, claim=arguments["claim"], label=arguments["label"],
                              note=arguments["note"], citations=arguments["citations"],
                              claim_key=arguments["claim_key"], expected_version=arguments["expected_version"])
    if operation == "save_research_report":
        return reports.save_report(repository, owner, session_id, body=arguments["body"],
                                   expected_number=arguments["expected_number"])
    if operation == "review_research_report":
        return reports.review_report(repository, owner, session_id, arguments["version_id"],
                                     decision=arguments["decision"], note=arguments["note"])
    if operation == "delete_research":
        sessions.delete_session(repository, owner, session_id)
        return None
    if operation == "create_research":
        return sessions.create_session(repository, owner, question=arguments["question"],
                                       anchor_item_id=arguments["anchor_item_id"],
                                       client_operation_id=arguments["client_operation_id"])
    if operation == "update_research_question":
        return sessions.update_question(repository, owner, session_id, question=arguments["question"],
                                        expected_version=arguments["expected_version"])
    if operation == "close_research":
        return sessions.close_session(repository, owner, session_id)
    if operation == "add_research_resource":
        return sessions.add_resource(repository, owner, session_id, url=arguments["url"], item_id=arguments["item_id"])
    if operation == "set_research_permissions":
        return sessions.set_permissions(repository, owner, session_id, expected_version=arguments["expected_version"],
                                        grant=arguments["grant"], revoke=arguments["revoke"],
                                        purpose=arguments["purpose"])
    if operation in ("suggest_research_sources", "write_research_report"):
        kind = "suggest" if operation == "suggest_research_sources" else "report"
        service.research_ai.start(repository, owner, session_id, kind)
        return research_read(repository, owner, "get_research", active_runs=service.research_ai.active_runs(),
                             active_investigations=service.investigations.active_runs(), session_id=session_id)
    if operation in ("start_investigation", "stop_investigation", "review_investigation"):
        investigations = service.investigations
        if operation == "start_investigation":
            caps = dict(arguments["caps"])
            if caps.get("micros") is None:
                caps.pop("micros", None)
            investigations.start(repository, owner, session_id, caps=caps, review_sources=arguments["review_sources"])
        elif operation == "stop_investigation":
            investigations.stop(repository, owner, session_id, arguments["run_id"])
        else:
            investigations.review(repository, owner, session_id, arguments["run_id"], exclude=arguments["exclude"],
                                  proceed=arguments["proceed"])
        return research_read(repository, owner, "get_research", active_runs=service.research_ai.active_runs(),
                             active_investigations=investigations.active_runs(), session_id=session_id)
    if operation == "fetch_research_resources":
        if not service.settings.research_fetch:
            raise SafeError("research_fetch_disabled")
        # Sequential and bounded (≤ 3 per request); each one rechecks its permission at dispatch and commit.
        return {"fetches": [sessions.run_fetch(repository, owner, session_id, resource_id,
                                               fetcher=service.research_fetcher, extractor=service.research_extractor)
                            for resource_id in arguments["resource_ids"]]}
    sessions.delete_evidence(repository, owner, session_id, arguments["evidence_id"])
    return None


def memory_read(repository, owner, operation, **arguments):
    from ..learning import memory
    with repository.snapshot():
        if operation == "get_memory_settings":
            return memory.settings(repository, owner)
        return {"entries": memory.entries(repository, owner), "inferred_limit": memory.MAX_INFERRED}


def memory_write(repository, owner, operation, **arguments):
    from ..learning import memory
    if operation == "set_memory_settings":
        keys = ("extraction", "storage", "use_in_context", "disclosure")
        return memory.update_settings(repository, owner, {k: arguments[k] for k in keys}, arguments["expected_version"])
    if operation == "update_memory":
        updated = memory.update_entry(repository, owner, arguments["entry_id"], arguments["action"],
                                      arguments["expected_version"], text=arguments.get("text"))
        if updated is None:
            return {"entry": None}     # rejected: deleted and suppressed
        return {"entry": next(e for e in memory.entries(repository, owner) if e["id"] == updated["id"])}
    if operation == "delete_memory":
        memory.delete_entry(repository, owner, arguments["entry_id"])
    else:
        memory.clear(repository, owner, arguments["confirmation"])
    return None


def lesson_write(repository, owner, operation, **arguments):
    from ..learning import lessons
    lesson_id = arguments.get("lesson_id")
    if operation == "create_lesson":
        sources = arguments["sources"]
        return lessons.create_lesson(repository, owner, title=arguments["title"], objective=arguments["objective"],
                                     depth=arguments["depth"], item_ids=[s["item_id"] for s in sources],
                                     revision_ids=[s["revision_id"] for s in sources],
                                     client_operation_id=arguments["client_operation_id"])
    if operation == "create_lesson_version":
        if arguments["mode"] == "regenerate":
            return {"mode": "regenerate",
                    "run": lessons.regenerate(repository, owner, lesson_id, arguments["client_operation_id"])}
        return {"mode": "authored", "lesson": lessons.author_version(
            repository, owner, lesson_id, sections=arguments["sections"], expected_version=arguments["expected_version"])}
    if operation == "set_lesson_progress":
        return lessons.set_progress(repository, owner, lesson_id, version_id=arguments["version_id"],
                                    section=arguments["section"], state=arguments["state"],
                                    expected_version=arguments["expected_version"])
    if operation == "ask_tutor":
        return lessons.ask(repository, owner, lesson_id, turn_key=arguments["turn_key"], action=arguments["action"],
                           text=arguments["text"])
    if operation == "edit_tutor_message":
        return lessons.edit_message(repository, owner, arguments["message_id"], lesson_id=lesson_id,
                                    text=arguments["text"], turn_key=arguments["turn_key"])
    if operation == "delete_tutor_message":
        lessons.delete_message(repository, owner, lesson_id, arguments["message_id"])
    elif operation == "clear_lesson_history":
        lessons.clear_history(repository, owner, lesson_id)
    else:
        lessons.delete_lesson(repository, owner, lesson_id)
    return None


def learn_read(service, repository, owner, operation, **arguments):
    from ..learn import conversations
    runner = service.learn
    # Live state is read before the rows and rechecked after, so an answer that settles (or starts) between
    # the two reads is shown as it is, never as an interrupted one.
    if operation == "learn_state":
        before = runner.snapshot_all()
        return conversations.view(repository, owner, arguments["item_id"],
                                  lambda answer_id: before.get(answer_id) or runner.snapshot(answer_id)) | {"setup": runner.setup()}
    earlier = runner.live(arguments["answer_id"])
    with repository.snapshot():
        row = conversations.answer_row(repository, owner, arguments["answer_id"])
        saved = conversations.context_rows(repository, owner, [row["id"]]).get(row["id"], [])
    live = runner.live(row["id"]) or earlier
    return {"answer": conversations.message_view(row, None if live is None else {"content": ""}, None,
                                                 [c.ref() for c in saved]), "live": live}


def learn_write(service, repository, owner, operation, **arguments):
    from ..learn import conversations
    runner = service.learn
    if operation == "learn_send":
        return runner.send(repository, owner, arguments["item_id"], arguments["text"], arguments.get("files"),
                           arguments.get("context"))
    if operation == "learn_continue":
        return runner.continue_answer(repository, owner, arguments["answer_id"])
    if operation == "learn_stop":
        with repository.snapshot():
            conversations.answer_row(repository, owner, arguments["answer_id"])   # owner-scoped existence
        runner.stop(owner, arguments["answer_id"])
        return None
    runner.recover(repository)
    conversations.clear(repository, owner, arguments["item_id"], runner.conversation_active)
    return None


def map_status(service, repository, owner) -> dict:
    from ..learn import conversations
    from ..organize import decide, store, views
    from ..organize.embedder import TAG
    organizer = service.organizer
    with repository.snapshot():
        job = store.open_job(repository, owner) or store.latest_job(repository, owner)
        board = views.tree(repository, owner)
        pending = store.remaining(repository, owner, TAG)
        budget = conversations.budget(repository)
    # Worst case of one full Sarvam request (8 posts of the maximum length, 8 topics each).
    sample = [{"item_id": str(i), "text": "x" * decide.TEXT_CHARS, "links": [], "choices": [f"n{i}{j}" for j in range(8)]}
              for i in range(decide.POSTS_PER_CALL)]
    messages, _, _ = decide.build(sample, {n: "Category > Topic name of typical length" for p in sample for n in p["choices"]})
    call_worst = conversations.worst_case_micros(conversations.estimate_tokens(messages), decide.MAX_OUTPUT_TOKENS)
    return {"job": store.job_view(job), "running": organizer.running(), "pending_items": pending,
            "total_items": board["total_items"], "organized_items": board["organized_items"],
            "review_count": board["review_count"], "unsorted_count": board["unsorted_count"],
            "setup": organizer.setup(), "budget": budget,
            "decide": {"posts_per_call": decide.POSTS_PER_CALL, "call_worst_micros": call_worst}}


def connections_view(service, repository, owner, item_id) -> dict:
    from ..knowledge import links
    from ..organize.embedder import TAG
    ready = service.organizer.embedder.issue() is None
    with repository.snapshot():
        found = links.neighbours(repository, owner, item_id, TAG if ready else None)
        summaries = visible_summaries(repository, owner, [e["item_id"] for e in found])
    return {"item_id": item_id, "embeddings_ready": ready,
            "connections": [{k: v for k, v in e.items() if k != "item_id"} | {"item": summaries[e["item_id"]]}
                            for e in found if e["item_id"] in summaries]}


def ask_read(service, repository, owner, operation, **arguments):
    from ..ask import store
    from ..learn import conversations
    runner = service.ask
    if operation == "item_connections":
        return connections_view(service, repository, owner, arguments["item_id"])
    if operation == "ask_home":
        with repository.snapshot():
            return {"conversations": store.conversations_list(repository, owner), "setup": runner.setup(),
                    "budget": conversations.budget(repository)}
    if operation == "ask_conversation":
        before = runner.snapshot_all()
        return store.view(repository, owner, arguments["conversation_id"],
                          lambda answer_id: before.get(answer_id) or runner.snapshot(answer_id))
    earlier = runner.live(arguments["answer_id"])
    with repository.snapshot():
        row = store.answer_row(repository, owner, arguments["answer_id"])
        saved = store.context_rows(repository, owner, [row["id"]]).get(row["id"], [])
    live = runner.live(row["id"]) or earlier
    return {"answer": store.message_view(row, None if live is None else {"content": ""}, None, [c.ref() for c in saved]),
            "live": live, "conversation_id": row["conversation_id"]}


def ask_write(service, repository, owner, operation, **arguments):
    from ..ask import store
    runner = service.ask
    if operation == "ask_send":
        return runner.send(repository, owner, arguments["conversation_id"], arguments["text"], arguments.get("context"),
                           arguments["general"])
    if operation == "ask_continue":
        return runner.continue_answer(repository, owner, arguments["answer_id"])
    if operation == "ask_stop":
        with repository.snapshot():
            store.answer_row(repository, owner, arguments["answer_id"])        # owner-scoped existence
        runner.stop(owner, arguments["answer_id"])
        return None
    runner.recover(repository)
    store.delete(repository, owner, arguments["conversation_id"], runner.conversation_active)
    return None


def knowledge_pending(organizer, repository, owner) -> bool:
    """Sources the passage index has not caught up with (new, changed, vanished, or vectors missing)."""
    from ..knowledge import index
    from ..organize.embedder import TAG
    return index.has_pending(repository, owner, TAG if organizer.embedder.issue() is None else None)


def library_map_read(service, repository, owner, operation, **arguments):
    from ..organize import store, views
    from ..organize.embedder import TAG
    summaries = lambda ids: visible_summaries(repository, owner, ids)  # noqa: E731
    organizer = service.organizer
    if not organizer.running():
        with repository.snapshot():
            # Resumes queued or interrupted work and organizes new, changed or never-organized posts
            # (e.g. after a restart or an import made while the model was missing). Checked before the read,
            # so a status read already reports the run it started.
            if store.open_job(repository, owner) is not None or (
                    organizer.auto_ready() and store.pending(repository, owner, TAG, limit=1)) or (
                    organizer.index_ready() and knowledge_pending(organizer, repository, owner)):
                organizer.wake()
    if operation == "map_status":
        result = map_status(service, repository, owner)
    else:
        with repository.snapshot():
            if operation == "library_map":
                result = views.tree(repository, owner) | {
                    "job": store.job_view(store.open_job(repository, owner))}
            elif operation == "map_node":
                result = views.node_page(repository, owner, arguments["node_id"], sort=arguments["sort"],
                                         cursor=arguments["cursor"], summaries=summaries)
            elif operation == "map_review":
                result = views.review_page(repository, owner, status=arguments["status"], cursor=arguments["cursor"],
                                           summaries=summaries)
            elif operation == "item_placements":
                result = views.item_view(repository, owner, arguments["item_id"])
            else:
                embedder = service.organizer.embedder

                def embed(text):
                    if embedder.issue() is not None:
                        return None
                    try:
                        return embedder.query(text)
                    except Exception:
                        return None     # meaning search is optional; word search still answers
                result = views.search(repository, owner, arguments["q"], embed_query=embed, model=TAG,
                                      summaries=summaries)
    return result


def library_map_write(service, repository, owner, operation, **arguments):
    from ..learn import conversations
    from ..organize import store, views
    organizer = service.organizer
    if operation == "map_organize":
        if organizer.embedder.issue():
            raise SafeError(organizer.embedder.issue())
        with repository.transaction():
            store.seed(repository, owner)
            store.enqueue(repository, owner, "organize", "owner")
        organizer.wake()
        return map_status(service, repository, owner)
    if operation == "map_decide":
        issue = service.learn.setup_issue()
        if issue is not None:
            raise SafeError(issue)
        with repository.transaction():
            remaining = conversations.budget(repository)["remaining_micros"]
            if arguments["max_micros"] > remaining:
                raise SafeError("budget_exhausted")
            store.enqueue(repository, owner, "decide", "owner", item_limit=arguments["item_limit"],
                          max_micros=arguments["max_micros"])
        organizer.wake()
        return map_status(service, repository, owner)
    if operation == "map_cancel":
        with repository.transaction():
            rows = repository._batch([("SELECT state FROM organize_jobs WHERE owner_id=? AND id=?",
                                       (owner, arguments["job_id"]))])[0]
            if not rows:
                raise SafeError("not_found")
            store.finish_job(repository, arguments["job_id"], "cancelled")
        organizer.stop_all()          # the thread stops before its next write; other open jobs resume on wake
        return map_status(service, repository, owner)
    if operation in ("create_map_node", "update_map_node", "archive_map_node"):
        if operation == "create_map_node":
            result = store.create_node(repository, owner, arguments["parent_id"], arguments["name"],
                                       arguments["description"], arguments["keywords"])
        elif operation == "update_map_node":
            result = store.update_node(repository, owner, arguments["node_id"], arguments["expected_version"],
                                       name=arguments["name"], description=arguments["description"],
                                       keywords=arguments["keywords"])
        else:
            result = store.archive_node(repository, owner, arguments["node_id"], arguments["expected_version"])
        organizer.request_recheck()   # posts waiting for review are re-checked against the changed tree
        return result
    store.correct(repository, owner, arguments["item_id"], arguments["node_id"], arguments["action"])
    with repository.snapshot():
        return views.item_view(repository, owner, arguments["item_id"])


def _is_repo(repository, owner, item_id) -> bool:
    rows = repository._batch([("SELECT namespace FROM items WHERE owner_id=? AND id=?", (owner, item_id))])[0]
    if not rows:
        raise SafeError("not_found")
    return rows[0][0] == "github"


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
        from ..research import extract, fetch
        # Real exact-URL fetch and isolated extraction; tests substitute in-memory fakes.
        self.research_fetcher, self.research_extractor = fetch.fetch, extract.extract
        from ..learn.runner import LearnRunner
        self.learn = LearnRunner(self)   # no I/O until a Learn request arrives
        from ..organize.runner import Organizer
        self.organizer = Organizer(self)   # no I/O (or model load) until library-map work exists
        from ..github.sync import GitHubSync
        self.github = GitHubSync(self)     # no I/O until the server starts or the owner opens GitHub
        from ..research.assist import ResearchAI
        self.research_ai = ResearchAI(self)   # no I/O until the owner starts a Sarvam research step
        from ..ask.runner import AskRunner
        self.ask = AskRunner(self)            # Ask My Library answers (S5); no I/O until asked
        from ..knowledge.links import Links
        self.links = Links(self)              # connection typing/explanations (owner actions only)
        from ..research.investigate import Investigations
        self.investigations = Investigations(self)   # Research-this runs (S6); no I/O until started

    def live_spends(self) -> set[str]:
        """Open ledger holds owned by a live run of any runner (recovery must never charge these early)."""
        spends = set()
        for runner in (self.learn, self.organizer, self.research_ai, getattr(self, "ask", None),
                       getattr(self, "links", None), getattr(self, "investigations", None)):  # all ledger users
            if runner is not None:
                spends |= runner.active_spends()
        return spends

    def start_background(self):
        """Server start: organizing resumes and GitHub Stars sync on its schedule (if a token is configured)."""
        self.organizer.wake()
        self.github.start()
        if self.settings.backend == "local":       # research runs a restart cut short are shown as interrupted
            from ..dev_database import open_library
            from ..research import assist
            try:
                with self.write_lock, open_library(self.settings) as repository, repository.transaction():
                    assist.recover(repository, self.research_ai.active_runs())
                    from ..research import investigate
                    investigate.recover(repository, self.investigations.active_runs())
            except Exception:
                pass                               # reads report them as interrupted anyway

    def _learn_files(self, owner, item_id, text) -> list[str]:
        """Before a question about a starred repository is accepted: read the few public source files it needs
        (outside the write lock; each cache write is short). Any failure means README-only, never a guess."""
        from ..github import inspect
        from ..github.client import GitHubFailure
        if self.settings.backend != "local" or self.learn.setup_issue() is not None or not inspect.wants_code(text):
            return []
        with open_library(self.settings, readonly=True) as repository:
            repository.verify()
            kind = repository._batch([("SELECT namespace FROM items WHERE owner_id=? AND id=?", (owner, item_id))])[0]
        if not kind or kind[0][0] != "github":
            return []

        def write(action):
            with self.write_lock, open_library(self.settings) as repository:
                with repository.transaction():
                    return action(repository)
        client = None
        try:
            client = self.github.learn_client_factory()
            return [read["id"] for read in inspect.inspect(client, write, owner, item_id, text)]
        except (GitHubFailure, SafeError, sqlite3.Error, ValueError):
            return []
        finally:
            if client is not None:
                client.close()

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
            if (operation in LEARN_READS or operation in LEARN_WRITES) and self.settings.backend != "local":
                raise ApiError("learn_disabled")
            if operation in LEARN_READS:
                with open_library(self.settings, readonly=True) as repository:
                    repository.verify()
                    return learn_read(self, repository, owner, operation, **arguments)
            if (operation in LIBRARY_MAP_READS or operation in LIBRARY_MAP_WRITES) and self.settings.backend != "local":
                raise ApiError("library_map_unavailable")
            if operation in LIBRARY_MAP_READS:
                with open_library(self.settings, readonly=True) as repository:
                    repository.verify()
                    return library_map_read(self, repository, owner, operation, **arguments)
            if (operation in GITHUB_READS or operation in GITHUB_WRITES) and self.settings.backend != "local":
                raise ApiError("github_unavailable")
            if operation in GITHUB_READS:
                with open_library(self.settings, readonly=True) as repository:
                    repository.verify()
                    if operation == "github_status":
                        status = self.github.status(repository, owner)
                        self.github.start()        # the schedule runs while the server does (token configured)
                        return status
                    from ..github import store as github
                    with repository.snapshot():
                        detail = github.detail(repository, owner, arguments["item_id"])
                        if detail is None:
                            raise SafeError("not_found")
                        from .. import organization
                        return detail | {"labels": organization.effective(repository, owner, detail["id"])}
            if (operation in ASK_READS or operation in ASK_WRITES or operation in LINK_ACTIONS) \
                    and self.settings.backend != "local":
                raise ApiError("learn_disabled")
            if operation in ASK_READS:
                with open_library(self.settings, readonly=True) as repository:
                    repository.verify()
                    return ask_read(self, repository, owner, operation, **arguments)
            if operation in LINK_ACTIONS:
                # Outside the write lock: one provider call each, with short ledger transactions of its own.
                with open_library(self.settings, readonly=True) as repository:
                    repository.verify()
                    with repository.snapshot():
                        repository.get_item(owner, arguments["item_id"]) if not _is_repo(repository, owner,
                                                                                          arguments["item_id"]) else None
                if operation == "classify_connections":
                    self.links.classify(owner, arguments["item_id"])
                else:
                    self.links.explain(owner, arguments["item_id"], arguments["other_id"])
                with open_library(self.settings, readonly=True) as repository:
                    return connections_view(self, repository, owner, arguments["item_id"])
            if operation == "ask_send" and not arguments["general"]:
                # Saved context (S5): retrieval and one Prism relevance check, before the write lock.
                arguments["context"] = self.ask.saved_context(owner, arguments["conversation_id"], arguments["text"])
            if (operation in AI_READS or operation in AI_WRITES) and self.settings.backend != "local":
                raise ApiError("learn_disabled")
            if operation in AI_READS:
                from ..ai import budgets
                with open_library(self.settings, readonly=True) as repository:
                    repository.verify()
                    with repository.snapshot():
                        return budgets.summary(repository, owner)
            if operation == "learn_send":
                arguments["files"] = self._learn_files(owner, arguments["item_id"], arguments["text"])
                # Saved context (S4): retrieval and one Prism relevance check, before the write lock.
                arguments["context"] = self.learn.saved_context(owner, arguments["item_id"], arguments["text"])
            if operation in READS or operation in LEARNING_READS or operation in ORGANIZATION_READS \
                    or operation in LESSON_READS or operation in MEMORY_READS or operation in RESEARCH_READS \
                    or operation in PLANNING_READS or operation in DRAFT_READS:
                with open_library(self.settings, readonly=True) as repository:
                    repository.verify()
                    if operation in DRAFT_READS:
                        return draft_call(repository, owner, operation, **arguments)
                    if operation in PLANNING_READS:
                        return planning_read(repository, owner, operation, **arguments)
                    if operation in RESEARCH_READS:
                        return research_read(repository, owner, operation,
                                             active_runs=self.research_ai.active_runs(),
                                             active_investigations=self.investigations.active_runs(), **arguments)
                    if operation in MEMORY_READS:
                        return memory_read(repository, owner, operation, **arguments)
                    if operation in LESSON_READS:
                        return lesson_read(repository, owner, operation, **arguments)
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
                    self.learn.stop_all()   # answers in flight stop; their charges still settle
                    self.organizer.stop_all()   # organizing stops before its next write
                    self.github.stop_all()      # syncing stops before its next request or write
                    self.research_ai.stop_all()  # research runs stop; a call in flight still settles
                    self.ask.stop_all()          # Ask answers stop; their charges still settle
                    self.investigations.stop_all()   # investigations stop before their next write
                # Never create a DB from an HTTP request. Only explicit CLI migration may do so.
                if self.settings.backend == "local" and not Path(self.settings.database).is_file():
                    raise ApiError("database_unavailable")
                with open_library(self.settings) as repository:
                    repository.verify()
                    if operation in LEARN_WRITES:
                        return learn_write(self, repository, owner, operation, **arguments)
                    if operation in ASK_WRITES:
                        return ask_write(self, repository, owner, operation, **arguments)
                    if operation in AI_WRITES:
                        from ..ai import budgets
                        budgets.set_limits(repository, owner, arguments["feature"], cap_micros=arguments["cap_micros"],
                                           request_cap=arguments["request_cap"],
                                           run_cap_micros=arguments["run_cap_micros"],
                                           expected_version=arguments["expected_version"])
                        with repository.snapshot():
                            return next(f for f in budgets.summary(repository, owner)["features"]
                                        if f["feature"] == arguments["feature"])
                    if operation in LIBRARY_MAP_WRITES:
                        return library_map_write(self, repository, owner, operation, **arguments)
                    if operation in GITHUB_WRITES:
                        self.github.request(repository, owner)
                        return self.github.status(repository, owner)
                    if operation in LEARNING_WRITES:
                        return learning_write(repository, owner, operation, self.settings, **arguments)
                    if operation in ORGANIZATION_WRITES:
                        return organization_write(repository, owner, operation, **arguments)
                    if operation in LESSON_WRITES:
                        return lesson_write(repository, owner, operation, **arguments)
                    if operation in MEMORY_WRITES:
                        return memory_write(repository, owner, operation, **arguments)
                    if operation in RESEARCH_WRITES:
                        return research_write(self, repository, owner, operation, **arguments)
                    if operation in PLANNING_WRITES:
                        return planning_write(repository, owner, operation, **arguments)
                    if operation in DRAFT_WRITES:
                        return draft_call(repository, owner, operation, **arguments)
                    if operation in ("commit_import", "set_removed"):
                        arguments["collection"] = self.settings.collection
                    if operation not in {"commit_import", "set_removed", "update_annotation", "select_current_revision", "erase_library"}:
                        raise ApiError("internal_error")
                    result = getattr(repository, operation)(owner, **arguments)
                    if operation == "select_current_revision":
                        return with_learning(repository, owner, result)
                    if operation == "commit_import" and result["status"] != "refused" \
                            and self.settings.backend == "local" and self.organizer.embedder.issue() is None:
                        # New and changed posts are organized automatically in the background.
                        from ..organize import store
                        with repository.transaction():
                            store.seed(repository, owner)
                            store.enqueue(repository, owner, "organize", "import")
                        self.organizer.wake()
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
