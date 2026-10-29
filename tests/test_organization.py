"""M2 effective labels: manual authority, current-card suggestions, stable topics (invented data only)."""
from datetime import timedelta
import json
from unittest.mock import patch

from chitragupta.contracts import SafeError
from chitragupta import organization
from chitragupta.ingestion import parse_export_bytes
from chitragupta.learning import jobs, providers
from chitragupta.library import LibraryRepository
from chitragupta.storage import migration_files
from tests.helpers import envelope, record
from tests.test_learning_jobs import LearningCase, T0
from tests.phase3_cases import valid_card
from tests.test_hrana_http import LoopbackCase

SUGGEST = {"intent": "research", "topics": ["Database Reliability", "Idempotency"], "categories": ["technology"]}


def suggesting(categorization=SUGGEST):
    def script(payload):
        card = providers.fake_card(payload)
        card["categorization"] = dict(categorization)
        return 200, {"id": "s", "model": "fake-card-v1", "usage": {"prompt_tokens": 50, "completion_tokens": 50},
                     "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(card)}}]}
    return providers.fake_provider(script)


class Labelled(LearningCase):
    def setUp(self):
        super().setUp()
        self.load(envelope(record(1), record(2)))
        self.activate()
        jobs.reconcile(self.repo, "alice", at=self.clock())
        self.run_worker(suggesting())
        self.item = self.rows("SELECT id FROM items WHERE external_id=?", record(1)["id"])[0][0]

    def effective(self):
        return organization.effective(self.repo, "alice", self.item)

    def search(self, **filters):
        return {i["id"] for i in self.repo.list_items("alice", **filters)["items"]}

    def annotate(self, **changes):
        current = self.repo.annotation("alice", self.item)
        body = {k: current[k] for k in ("user_title", "intent_override_set", "intent", "topics_override_set",
                                        "topics", "workflow_state", "note")}
        body.update(changes)
        return self.repo.update_annotation("alice", self.item, body, current["version"])



class EffectiveLabelTests(Labelled):
    def test_current_card_suggestions_are_effective_and_searchable(self):
        effective = self.effective()
        self.assertEqual(effective["intent"], {"value": "research", "origin": "suggested"})
        self.assertEqual({(t["name"], t["origin"]) for t in effective["topics"]},
                         {("Database Reliability", "suggested"), ("Idempotency", "suggested")})
        self.assertEqual(effective["categories"], [{"id": "technology", "origin": "suggested"}])
        self.assertIn(self.item, self.search(topic="Idempotency"))
        self.assertEqual(self.repo.reindex(check_only=True)["mismatches"], 0)

    def test_p3_05_explicit_manual_choices_survive_successful_and_failed_reruns(self):
        self.annotate(intent_override_set=True, intent=None, topics_override_set=True, topics=[])
        version = self.repo.annotation("alice", self.item)["version"]
        self.repo.set_item_categories("alice", self.item, True, [], version)
        for provider in (suggesting(), providers.fake_provider(lambda _p: (200, {"choices": []}))):
            jobs.regenerate(self.repo, "alice", self.item, f"rerun-{id(provider)}", at=self.clock())
            self.run_worker(provider)
            self.assertEqual(self.effective(), {"intent": None, "topics": [], "categories": []})
            self.assertNotIn(self.item, self.search(topic="Idempotency"))
        with self.assertRaisesRegex(SafeError, "version_mismatch"):
            self.repo.set_item_categories("alice", self.item, True, ["science"], version)

    def test_stale_card_suggestions_stop_being_effective(self):
        self.load(envelope(record(1, text="A different invented revision of note one.")))
        current = self.rows("SELECT current_revision_id FROM items WHERE id=?", self.item)[0][0]
        other = self.rows("SELECT id FROM item_revisions WHERE item_id=? AND id<>?", self.item, current)[0][0]
        before = self.effective()
        self.repo.select_current_revision("alice", self.item, other, current)
        self.assertEqual(self.effective(), {"intent": None, "topics": [], "categories": []})
        self.assertNotEqual(before["topics"], [])
        self.assertNotIn(self.item, self.search(topic="Idempotency"))
        self.assertEqual(self.repo.reindex(check_only=True)["mismatches"], 0)

    def test_rename_merge_and_delete_keep_source_and_annotation_bytes(self):
        self.annotate(topics_override_set=True, topics=["Idempotency", "retries"])
        stored = self.rows("SELECT topics_json FROM item_annotations WHERE item_id=?", self.item)[0][0]
        reindex = lambda ids: self.repo._sync_library("alice", set(ids))
        topics = {t["name"]: t for t in organization.list_topics(self.repo, "alice")["topics"]}
        renamed = organization.rename_topic(self.repo, "alice", topics["retries"]["id"], "Retry Semantics",
                                            topics["retries"]["version"], reindex=reindex)
        with self.assertRaisesRegex(SafeError, "version_mismatch"):
            organization.rename_topic(self.repo, "alice", renamed["id"], "Again", 1, reindex=reindex)
        self.assertEqual(self.rows("SELECT topics_json FROM item_annotations WHERE item_id=?", self.item)[0][0], stored)
        self.assertIn(self.item, self.search(topic="Retry Semantics"))
        self.assertNotIn(self.item, self.search(topic="retries"))
        preview = organization.merge_topic(self.repo, "alice", renamed["id"], topics["Idempotency"]["id"],
                                           renamed["version"], reindex=reindex, preview=True)
        self.assertEqual(preview, {"affected_items": 1})
        organization.merge_topic(self.repo, "alice", renamed["id"], topics["Idempotency"]["id"], renamed["version"],
                                 reindex=reindex)
        self.assertEqual([t["name"] for t in self.effective()["topics"]], ["Idempotency"])
        idem = organization.list_topics(self.repo, "alice")["topics"]
        target = next(t for t in idem if t["name"] == "Idempotency")
        organization.delete_topic(self.repo, "alice", target["id"], target["version"], reindex=reindex)
        other = self.rows("SELECT id FROM items WHERE external_id=?", record(2)["id"])[0][0]
        jobs.regenerate(self.repo, "alice", other, "after-delete-1", at=self.clock())
        self.run_worker(suggesting())                           # suggestions may not recreate a deleted topic
        names = {t["name"] for t in organization.effective(self.repo, "alice", other)["topics"]}
        self.assertEqual(names, {"Database Reliability"})
        self.assertEqual(json.loads(self.rows("SELECT topics_json FROM item_annotations WHERE item_id=?",
                                              self.item)[0][0]), [])
        self.assertEqual(self.repo.reindex(check_only=True)["mismatches"], 0)

    def test_projection_failure_rolls_back_the_card_publish(self):
        jobs.regenerate(self.repo, "alice", self.item, "rollback-key", at=self.clock())
        cards_before = self.rows("SELECT count(*) FROM knowledge_cards")[0][0]
        with patch.object(LibraryRepository, "_sync_library", side_effect=RuntimeError("synthetic failure")):
            with self.assertRaises(RuntimeError):
                self.run_worker(suggesting())
        self.assertEqual(self.rows("SELECT count(*) FROM knowledge_cards")[0][0], cards_before)
        self.assertEqual(self.rows("SELECT state FROM analysis_runs WHERE client_operation_id='rollback-key'")[0][0],
                         "leased")                                  # no commit: the lease simply expires


class RetrievalAndFilterTests(Labelled):
    def test_related_items_name_exact_reasons_and_exclude_removed_or_foreign_items(self):
        from chitragupta import retrieval
        other = self.rows("SELECT id FROM items WHERE external_id=?", record(2)["id"])[0][0]
        related = retrieval.related(self.repo, "alice", self.item)
        self.assertEqual(related[0]["item_id"], other)
        self.assertEqual({r["kind"] for r in related[0]["reasons"]}, {"shared_topic", "same_author"})
        self.assertIn({"kind": "shared_topic", "topic": "Idempotency"}, related[0]["reasons"])
        self.load(envelope(record(3)), owner="bob")                       # same author, other owner
        self.repo.set_removed("alice", other, True)
        self.assertEqual(retrieval.related(self.repo, "alice", self.item), [])
        shelves = {s["kind"] for s in retrieval.dashboard(self.repo, "alice")["shelves"]}
        self.assertEqual(shelves, {"recent", "categories", "topics"})    # no in-progress items: no resume shelf

    def test_topic_filter_is_exact_membership_not_a_phrase_match(self):
        # Review finding: the FTS topics column matched phrases, so "Idempotency" found "Idempotency Keys"
        # and "Database Reliability" found an item tagged "Database" and "Reliability" separately.
        other = self.rows("SELECT id FROM items WHERE external_id=?", record(2)["id"])[0][0]
        self.annotate(topics_override_set=True, topics=["Idempotency Keys"])
        current = self.repo.annotation("alice", other)
        body = {k: current[k] for k in ("user_title", "intent_override_set", "intent", "topics_override_set",
                                        "topics", "workflow_state", "note")}
        self.repo.update_annotation("alice", other, body | {"topics_override_set": True,
                                                           "topics": ["Database", "Reliability"]}, current["version"])
        self.assertEqual(self.search(topic="Idempotency"), set())
        self.assertEqual(self.search(topic="Database Reliability"), set())
        self.assertEqual(self.search(topic="idempotency keys"), {self.item})     # exact, case-insensitive
        self.assertEqual(self.search(topic="Reliability"), {other})
        self.assertEqual(self.search(q="invented", topic="Database"), {other})   # combines with text search

    def test_filters_use_effective_labels_and_origin(self):
        other = self.rows("SELECT id FROM items WHERE external_id=?", record(2)["id"])[0][0]
        self.annotate(intent_override_set=True, intent="learn")
        self.assertEqual(self.search(intent="research"), {other})          # suggestion still effective there
        self.assertEqual(self.search(intent="learn", label_origin="manual"), {self.item})
        self.assertEqual(self.search(category="technology", label_origin="suggested"), {self.item, other})
        self.assertEqual(self.search(category="science"), set())
        with self.assertRaisesRegex(SafeError, "invalid_request"):
            self.repo.list_items("alice", category="astrology")


class LabelParityTests(LoopbackCase):
    def test_local_and_loopback_hrana_agree_on_labels_search_and_projection(self):
        from chitragupta.dev_database import TursoLibraryRepository
        from tests.test_learning_jobs import Clock, policy
        server, config = self.server(), self.config()
        backends = {"local": lambda: LibraryRepository(self.root / "labels.sqlite3"),
                    "remote": lambda: TursoLibraryRepository(
                        config, connector=lambda *_a, **_k: self.transport(server, config))}
        seen = {}
        for name, open_repo in backends.items():
            clock = Clock()
            with open_repo() as repo:
                repo.migrate()
                repo.commit_export(parse_export_bytes(json.dumps(envelope(record(1), record(2))).encode()),
                                   owner_id="alice")
                jobs.set_policy(repo, "alice", policy(), 0, allowed_providers={"fake"}, at=clock())
                jobs.reconcile(repo, "alice", at=clock())
            with open_repo() as repo:
                from chitragupta.learning import worker
                worker.run(repo, "alice", suggesting(), max_jobs=2, max_seconds=60, clock=clock)
            with open_repo() as repo:
                items = repo._batch([("SELECT id, external_id FROM items ORDER BY external_id", ())])[0]
                first = items[0]["id"]
                body = dict(user_title=None, intent_override_set=True, intent=None, topics_override_set=False,
                            topics=[], workflow_state="inbox", note="")
                repo.update_annotation("alice", first, body, 0)
            with open_repo() as repo:
                labels = {r["external_id"]: organization.effective(repo, "alice", r["id"]) for r in items}
                for label in labels.values():
                    for topic in label["topics"]:
                        topic.pop("id")
                found = sorted(i["id"] for i in repo.list_items("alice", topic="Idempotency")["items"])
                seen[name] = (labels, None,
                              len(found), repo.reindex(check_only=True)["mismatches"])
        self.assertEqual(seen["local"], seen["remote"])
        self.assertIsNone(seen["local"][0][record(1)["id"]]["intent"])          # explicit null won on both
        self.assertEqual(seen["local"][2], 2)


class LegacyTopicTests(LearningCase):
    """Review D4: Phase 2 accepted any 1-40 character topic; Phase 3 must neither block the 0003a upgrade
    nor reject the same annotation body, and must never rewrite its bytes."""
    LEGACY = [" ", "dev 👩‍💻", "co­op"]

    def test_legacy_topic_strings_upgrade_and_still_round_trip(self):
        import chitragupta.storage as storage
        path = self.root / "legacy.sqlite3"
        phase2 = lambda *, library=False: [m for m in migration_files(library=library) if not m[0].startswith("0003")]
        with patch.object(storage, "migration_files", phase2), LibraryRepository(path) as old:
            old.migrate()
            old.commit_export(parse_export_bytes(json.dumps(envelope(record(1))).encode()), owner_id="alice")
            item = old.connection.execute("SELECT id FROM items").fetchone()[0]
            old.connection.execute("INSERT INTO item_annotations VALUES (?,?,NULL,0,NULL,1,?,'inbox','',1,?)",
                                   ("alice", item, json.dumps(self.LEGACY), "2026-10-01T00:00:00Z"))
            before = old.connection.execute("SELECT * FROM item_annotations").fetchall()
        with LibraryRepository(path) as upgraded:
            upgraded.migrate()
            upgraded.verify()
            self.assertEqual(upgraded.connection.execute("SELECT * FROM item_annotations").fetchall(), before)
            names = {t["name"] for t in organization.effective(upgraded, "alice", item)["topics"]}
            self.assertEqual(names, {"dev 👩‍💻", "co­op"})        # blank name: no identity, bytes kept
            body = dict(user_title=None, intent_override_set=False, intent=None, topics_override_set=True,
                        topics=self.LEGACY, workflow_state="inbox", note="x")
            self.assertEqual(upgraded.update_annotation("alice", item, body, 1)["topics"], self.LEGACY)
            self.assertEqual(upgraded.reindex(check_only=True)["mismatches"], 0)


class BackfillTests(LearningCase):
    def test_pre_phase3_manual_topics_become_identities_without_changing_annotation_bytes(self):
        path = self.root / "old.sqlite3"
        import chitragupta.storage as storage
        phase2 = lambda *, library=False: [m for m in migration_files(library=library) if not m[0].startswith("0003")]
        with patch.object(storage, "migration_files", phase2), LibraryRepository(path) as old:
            old.migrate()
            old.commit_export(parse_export_bytes(json.dumps(envelope(record(1))).encode()), owner_id="alice")
            item = old.connection.execute("SELECT id FROM items").fetchone()[0]
            # A Phase 2 annotation row as stored before Phase 3 (written directly: full verify needs 0003*).
            old.connection.execute("INSERT INTO item_annotations VALUES (?,?,NULL,0,NULL,1,?,'inbox','',1,?)",
                                   ("alice", item, json.dumps(["Legacy   Topic"]), "2026-10-01T00:00:00Z"))
            before = old.connection.execute("SELECT * FROM item_annotations").fetchall()
        with LibraryRepository(path) as upgraded:
            upgraded.migrate()
            upgraded.verify()
            self.assertEqual(upgraded.connection.execute("SELECT * FROM item_annotations").fetchall(), before)
            self.assertEqual([t["name"] for t in organization.effective(upgraded, "alice", item)["topics"]],
                             ["Legacy Topic"])
            self.assertEqual(upgraded.reindex(check_only=True)["mismatches"], 0)
            self.assertEqual({i["id"] for i in upgraded.list_items("alice", topic="Legacy Topic")["items"]}, {item})
