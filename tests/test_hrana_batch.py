"""Fail-stop Hrana batching (D-40) against synthetic loopback servers.

Each write transaction stays one interactive transaction (BEGIN IMMEDIATE ...
COMMIT as separate requests) whose statements travel as a few bounded,
conditional batches. Sockets reach 127.0.0.1 only; all content is invented.
"""
import json
import sqlite3
from unittest.mock import patch

from chitragupta.contracts import SafeError, canonical, sql_command
from chitragupta.hrana_http import MAX_BATCH_STEPS, MAX_REQUEST_BYTES, HranaTransportError
from chitragupta.ingestion import read_export
from chitragupta.storage import CAPTURE_WINDOW_BYTES, Repository, migration_files
from tests.helpers import OfflineCase, envelope, record
from tests.test_hrana_http import OWNERS, LoopbackCase, logical_dump

OWNER = OWNERS[0]
GUARD = {"type": "not", "cond": {"type": "is_autocommit"}}
# Each remote BEGIN sets and reads foreign_keys on the transaction's own stream.
BEGIN_BATCH = ["PRAGMA foreign_keys = ON", "BEGIN IMMEDIATE", "PRAGMA foreign_keys"]


def bulky(count, repeat):
    """Invented records whose UTF-8 bodies force several bounded batches."""
    return envelope(*(record(n, text=f"Invented note {n}: " + "नमस्ते 𝄞 synthetic " * repeat)
                      for n in range(1, count + 1)))


def transactions(requests):
    """Requests from each BEGIN through its COMMIT/ROLLBACK, inclusive."""
    found, current = [], None
    for entry in requests:
        first = entry["sql"][0] if entry["sql"] else ""
        if entry["sql"] == BEGIN_BATCH:
            current = [entry]
        elif current is not None:
            current.append(entry)
            if first.startswith(("COMMIT", "ROLLBACK")):
                found.append(current)
                current = None
    return found


def counts(path):
    connection = sqlite3.connect(path)
    try:
        return {table: connection.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                for table in ("import_runs", "import_records", "items", "item_revisions")}
    finally:
        connection.close()


def expire_streams(server):
    """Server-side expiry of abandoned streams rolls their transactions back."""
    with server.lock:
        for connection in server.streams.values():
            connection.close()
        server.streams.clear()


class BatchedRepositoryTests(LoopbackCase):
    def test_large_import_uses_few_bounded_guarded_batches_and_matches_native(self):
        server = self.server()
        source = read_export(self.export(bulky(300, 100)))  # Several write batches and capture windows.
        stored = sum(len(canonical(r.raw).encode()) + len(canonical(r.item.to_dict()).encode())
                     for r in source.records)
        self.assertGreater(stored, 2 * CAPTURE_WINDOW_BYTES)
        steps = (lambda r: r.migrate(),
                 lambda r: r.commit_export(source, owner_id=OWNER).to_dict(),
                 lambda r: r.commit_export(source, owner_id=OWNER).to_dict())
        expected, actual = [], []
        for step in steps:
            with Repository(self.root / "local.db") as local:
                expected.append(step(local))
            with self.remote(server) as remote:
                actual.append(step(remote))
        self.assertEqual(actual, expected)
        self.assertEqual([actual[1]["status"], actual[2]["status"]], ["completed", "replayed"])
        self.assertEqual(logical_dump(self.root / "remote.db"), logical_dump(self.root / "local.db"))

        statements = sum(len(entry["sql"]) for entry in server.requests)
        self.assertLess(len(server.requests) * 20, statements)  # Far fewer round trips than statements.
        self.assertTrue(all(entry["bytes"] <= MAX_REQUEST_BYTES for entry in server.requests))
        self.assertTrue(all(len(entry["conditions"]) <= MAX_BATCH_STEPS for entry in server.requests))
        written = transactions(server.requests)
        self.assertTrue(written)
        for transaction in written:
            for entry in transaction[1:]:  # After the fixed BEGIN batch.
                for index, condition in enumerate(entry["conditions"]):
                    # Every step needs its predecessor's success and the open transaction.
                    parts = condition["conds"] if index else [condition]
                    self.assertIn(GUARD, parts)
                    if index:
                        self.assertIn({"type": "ok", "step": index - 1}, parts)
        longest = max(len(transaction) for transaction in written)
        self.assertLessEqual(longest, 16)
        print(f"\n[batch] {len(source.records)} records: {len(server.requests)} requests for "
              f"{statements} statements; longest transaction {longest} requests")

    def test_reimport_of_large_bodies_reads_state_in_bounded_groups_and_matches_native(self):
        # Self-review D1: one state batch for all identities exceeded the 4 MiB
        # response cap, so this re-import could never finalize remotely.
        def note(n):
            return record(n, text=f"Invented long note {n}: " + "x" * 200_000)

        first = read_export(self.export(envelope(*(note(n) for n in range(1, 11))), "first.json"))
        later = read_export(self.export(envelope(*(note(n) for n in range(1, 12))), "later.json"))
        server = self.server()
        steps = (lambda r: r.migrate(),
                 lambda r: r.commit_export(first, owner_id=OWNER).to_dict(),
                 lambda r: r.preview(later, owner_id=OWNER).to_dict(),
                 lambda r: r.commit_export(later, owner_id=OWNER).to_dict())
        expected, actual = [], []
        for step in steps:
            with Repository(self.root / "local.db") as local:
                expected.append(step(local))
            with self.remote(server) as remote:
                actual.append(step(remote))
        self.assertEqual(actual, expected)
        self.assertEqual((actual[2]["effects"]["unchanged"], actual[3]["status"]), (10, "completed"))
        self.assertEqual(logical_dump(self.root / "remote.db"), logical_dump(self.root / "local.db"))

    def test_failed_step_stops_its_batch_and_the_whole_finalization_rolls_back(self):
        source = read_export(self.export(envelope(record(), record(2), record(3, text=""))))
        original = Repository._record_writes

        def refused_mid_batch(repository, owner_id, collection_id, run_id, action, *rest):
            writes = original(repository, owner_id, collection_id, run_id, action, *rest)
            if action.source.ordinal == 0:  # After real writes, an immutable-revision guard refusal.
                writes.append(("UPDATE item_revisions SET quality_json=quality_json WHERE owner_id=?", (owner_id,)))
            return writes

        server = self.server()
        with Repository(self.root / "local.db") as local, self.remote(server) as remote:
            for repository, error, code in ((local, sqlite3.IntegrityError, "^immutable_revision$"),
                                            (remote, SafeError, "^remote_operation_failed$")):
                repository.migrate()
                with self.subTest(type(repository).__name__), \
                        patch.object(Repository, "_record_writes", refused_mid_batch), \
                        self.assertRaisesRegex(error, code):
                    repository.commit_export(source, owner_id=OWNER)
                status = repository.connection.execute("SELECT status FROM import_runs").fetchone()[0]
                visible = repository.connection.execute("SELECT count(*) FROM items").fetchone()[0]
                self.assertEqual((status, visible), ("staged", 0))
                self.assertEqual(repository.commit_export(source, owner_id=OWNER).status, "completed")
            sent = [sql for entry in server.requests for sql in entry["sql"]]
            self.assertIn("ROLLBACK", sent)  # A certain rollback on the still-valid stream.
        self.assertEqual(logical_dump(self.root / "remote.db"), logical_dump(self.root / "local.db"))

    def test_uncertain_batches_inside_transactions_are_terminal_and_never_partly_persist(self):
        source = read_export(self.export(bulky(120, 400)))  # Staging needs several write batches.
        committing = "UPDATE import_runs SET status='committing'"
        cases = (
            # The server ends the transaction before the second staging batch:
            # its steps must be skipped, never run as autocommit writes.
            ("staging transaction ended", "INSERT INTO import_records", 2, {"end_transaction": True}),
            ("finalization transaction ended", committing, 1, {"end_transaction": True}),
            ("finalization reply lost", committing, 1, {"drop_response": True}),
        )
        for number, (name, marker, occurrence, action) in enumerate(cases):
            with self.subTest(name):
                seen, faulted = [], []

                def fault(index, entry, marker=marker, occurrence=occurrence, action=action):
                    if entry["types"] == ["batch"] and any(marker in sql for sql in entry["sql"]):
                        seen.append(index)
                        if len(seen) == occurrence:
                            faulted.append(index)
                            return action
                    return None

                server = self.server(f"uncertain-{number}.db")
                with self.remote(server) as remote:
                    remote.migrate()
                server.fault = fault
                with self.assertRaisesRegex(SafeError, "^remote_transaction_unknown$"):
                    with self.remote(server) as remote:
                        remote.commit_export(source, owner_id=OWNER)
                # Nothing after the uncertain batch: no ROLLBACK, COMMIT, retry or close.
                self.assertEqual(len(server.requests), faulted[0] + 1)
                expire_streams(server)
                stored = counts(server.database)
                if name.startswith("staging"):
                    self.assertEqual(stored, dict.fromkeys(stored, 0))
                else:
                    self.assertEqual((stored["import_runs"], stored["items"], stored["item_revisions"]),
                                     (1, 0, 0))
                server.fault = lambda *_args: None
                with self.remote(server) as remote:  # A new session resumes from durable state.
                    self.assertEqual(remote.commit_export(source, owner_id=OWNER).status, "completed")

    def test_write_lock_spans_every_batch_of_one_transaction(self):
        server = self.server()
        observed, finalizing = [], []

        def contend(_index, entry):
            writes = entry["types"] == ["batch"] and any(
                sql.startswith("UPDATE import_runs SET status='committing'") for sql in entry["sql"])
            commit = bool(finalizing) and entry["sql"] == ["COMMIT"]
            if not (writes or commit):
                return None
            finalizing.append(entry["sql"][0])
            # Probe before the finalization's write batch runs, and after it but before COMMIT.
            other = sqlite3.connect(server.database, timeout=0, isolation_level=None)
            try:
                visible = other.execute("SELECT count(*) FROM items").fetchone()[0]
                try:
                    other.execute("BEGIN IMMEDIATE")
                    other.execute("ROLLBACK")
                    observed.append((visible, "acquired"))
                except sqlite3.OperationalError:
                    observed.append((visible, "locked"))
            finally:
                other.close()
            return None

        source = read_export(self.export(envelope(record(), record(2))))
        with self.remote(server) as remote:
            remote.migrate()
            server.fault = contend
            self.assertEqual(remote.commit_export(source, owner_id=OWNER).status, "completed")
        # No other writer can commit between this transaction's batches, and
        # readers see none of the finalization until COMMIT.
        self.assertEqual(observed, [(0, "locked"), (0, "locked")])
        self.assertEqual(counts(server.database)["items"], 2)


class BatchTransportTests(LoopbackCase):
    def reply(self, result):
        return json.dumps({"baton": "b1", "base_url": None, "results": [
            {"type": "ok", "response": {"type": "batch", "result": result}}]}).encode()

    def test_malformed_rejected_or_skipped_replies_end_the_session(self):
        ok = {"cols": [{"name": "v", "decltype": None}], "rows": [[{"type": "integer", "value": "1"}]],
              "affected_row_count": 0, "last_insert_rowid": None}
        error = {"message": "invented", "code": "SQLITE_ERROR"}
        rejected = json.dumps({"baton": "b1", "base_url": None, "results": [
            {"type": "error", "error": error}]}).encode()
        wrong_type = json.dumps({"baton": "b1", "base_url": None, "results": [
            {"type": "ok", "response": {"type": "execute", "result": ok}}]}).encode()
        cases = (
            ("length mismatch", self.reply({"step_results": [ok], "step_errors": [None]}), False,
             "remote_protocol_error"),
            ("result after a skipped step", self.reply({"step_results": [None, ok], "step_errors": [None, None]}),
             False, "remote_protocol_error"),
            ("result and error together", self.reply({"step_results": [ok, ok], "step_errors": [None, error]}),
             False, "remote_protocol_error"),
            ("result after a failed step", self.reply({"step_results": [None, ok], "step_errors": [error, None]}),
             False, "remote_protocol_error"),
            ("execute response for a batch", wrong_type, False, "remote_protocol_error"),
            ("request-level error", rejected, False, "remote_batch_rejected"),
            ("skipped outside a transaction", self.reply({"step_results": [ok, None], "step_errors": [None, None]}),
             False, "remote_protocol_error"),
            ("skipped inside a transaction", self.reply({"step_results": [ok, None], "step_errors": [None, None]}),
             True, "remote_transaction_lost"),
        )
        for name, body, in_transaction, code in cases:
            with self.subTest(name):
                server = self.server(f"{abs(hash(name))}.db", fault=lambda _i, _e, b=body: {"raw_body": b})
                transport = self.transport(server)
                for _ in range(2):  # The second call is refused locally.
                    with self.assertRaises(HranaTransportError) as caught:
                        transport.batch([("SELECT 1", ()), ("SELECT 2", ())], in_transaction=in_transaction)
                    self.assertEqual(caught.exception.code, code)
                self.assertEqual(len(server.requests), 1)

    def test_scope_and_size_bounds_are_refused_before_sending(self):
        server = self.server()
        with self.remote(server) as remote, Repository(self.root / "local.db") as local:
            remote.migrate()
            insert = ("INSERT INTO collections VALUES (?, ?, 'x', 'k', NULL, 'k', '2025-01-01T00:00:00.000000Z')",
                      ("c" * 32, OWNER))
            sent = len(server.requests)
            for repository in (local, remote):  # Writes are only batched atomically.
                with self.subTest(type(repository).__name__), \
                        self.assertRaisesRegex(SafeError, "^batch_requires_transaction$"):
                    repository._batch([insert])
            for statement in (insert, ("PRAGMA foreign_keys = OFF", ())):  # A PRAGMA can write.
                with self.assertRaisesRegex(SafeError, "^invalid_remote_operation$"):
                    remote.connection.batch([statement])
            # Self-review D2: SQLite runs these as transaction control.
            self.assertEqual([sql_command(s) for s in ("-- invented\n/* note */ commit;", "COMMIT--x", "BEGIN/**/")],
                             ["COMMIT", "COMMIT", "BEGIN"])
            with self.assertRaisesRegex(SafeError, "^remote_request_too_large$"):
                with remote.transaction():
                    for statement in ("-- invented\n/* note */ COMMIT", "SAVEPOINT s"):
                        with self.assertRaisesRegex(SafeError, "^invalid_remote_operation$"):
                            remote.connection.batch([insert, (statement, ())])
                    remote._batch([insert, ("SELECT ?", ("x" * MAX_REQUEST_BYTES,))])
            self.assertEqual([entry["sql"] for entry in server.requests[sent:]], [BEGIN_BATCH, ["ROLLBACK"]])
            self.assertEqual(remote.connection.execute("SELECT count(*) FROM collections").fetchone()[0], 0)

            reads = [("SELECT ?", (n,)) for n in range(2 * MAX_BATCH_STEPS + 1)]
            sent = len(server.requests)
            rows = remote._batch(reads)
            self.assertEqual([found[0][0] for found in rows], list(range(2 * MAX_BATCH_STEPS + 1)))
            self.assertEqual([len(entry["sql"]) for entry in server.requests[sent:]],
                             [MAX_BATCH_STEPS, MAX_BATCH_STEPS, 1])

    def test_each_batch_is_one_request_and_keeps_the_termination_slot(self):
        insert = ("INSERT INTO probe VALUES (?)", (1,))
        for budget, expected in ((3, "COMMIT"), (2, "ROLLBACK")):
            with self.subTest(budget=budget):
                server = self.server(f"budget-{budget}.db")
                connection = sqlite3.connect(server.database)
                connection.execute("CREATE TABLE probe(value INTEGER)")
                connection.commit()
                connection.close()
                with self.remote(server, CHITRAGUPTA_PHASE1B_MAX_REQUESTS=str(budget + 1)) as remote:
                    # The repository spends one request on its foreign-key check.
                    if budget == 3:
                        with remote.transaction():
                            remote._batch([insert, insert])
                    else:
                        with self.assertRaisesRegex(SafeError, "^remote_request_limit$"):
                            with remote.transaction():
                                remote._batch([insert, insert])
                    self.assertEqual(remote.connection.request_count, budget + 1)
                # The budget is spent, so the best-effort close sends nothing.
                self.assertEqual(server.requests[-1]["sql"], [expected])
                self.assertEqual(counts_probe(server.database), 2 if budget == 3 else 0)


def counts_probe(path):
    connection = sqlite3.connect(path)
    try:
        return connection.execute("SELECT count(*) FROM probe").fetchone()[0]
    finally:
        connection.close()


class CapturePagingTests(OfflineCase):
    def test_windowed_replay_still_reads_and_refuses_a_row_past_the_declared_count(self):
        # D-33: replay revalidation must not depend on database guards. A
        # privileged writer drops them and appends a row after the capture.
        source = read_export(self.export(envelope(record(), record(2), record(3))))
        path = self.root / "forged" / "forged.sqlite3"
        with Repository(path) as repository, patch("chitragupta.storage.CAPTURE_WINDOW_BYTES", 1):
            repository.migrate()
            self.assertEqual(repository.commit_export(source).status, "completed")
            self.assertEqual(repository.commit_export(source).status, "replayed")  # One window per row.
            privileged = sqlite3.connect(path, isolation_level=None)
            try:
                for (name,) in privileged.execute(
                        "SELECT name FROM sqlite_master WHERE type='trigger' AND tbl_name='import_records'").fetchall():
                    privileged.execute(f'DROP TRIGGER "{name}"')
                privileged.execute("INSERT INTO import_records SELECT 'forged',owner_id,run_id,3,item_id,revision_id,"
                                   "raw_json,normalized_json,outcome,effect,issues_json FROM import_records WHERE ordinal=0")
            finally:
                privileged.close()
            with self.assertRaisesRegex(SafeError, "^staged_capture_mismatch$"):
                repository.commit_export(source)

    def test_legacy_sealing_reads_every_page_and_still_refuses_an_extra_row(self):
        source = read_export(self.export(envelope(*(record(n) for n in range(1, 6)))))
        for extra in (False, True):
            with self.subTest(extra=extra), patch("chitragupta.storage.CAPTURE_PAGE", 2):
                repository = Repository(self.root / f"legacy-{extra}" / "legacy.sqlite3")
                self.addCleanup(repository.close)
                repository.migrate(migration_files()[:2])
                db = repository.connection
                db.execute("INSERT INTO collections VALUES ('c','local','x','k',NULL,'k','2025-01-01')")
                db.execute("INSERT INTO import_runs VALUES ('run','local','c','xutil_json','1','2',?,?,"
                           "'staged',NULL,'2025-01-01',NULL)", (source.file_digest, canonical(source.metadata)))
                rows = [(r.ordinal, r) for r in source.records] + ([(5, source.records[0])] if extra else [])
                for ordinal, observation in rows:
                    db.execute("INSERT INTO import_records VALUES (?,'local','run',?,NULL,NULL,?,?,'partial',NULL,?)",
                               (str(ordinal), ordinal, canonical(observation.raw),
                                canonical(observation.item.to_dict()), canonical(observation.issues)))
                if extra:  # Rows beyond the declared count are read from a later page and refused.
                    with self.assertRaisesRegex(SafeError, "^staged_capture_mismatch$"):
                        repository.migrate()
                    self.assertEqual(db.execute("SELECT count(*) FROM schema_migrations").fetchone()[0], 2)
                else:
                    repository.migrate()
                    self.assertEqual(db.execute("SELECT record_count FROM import_capture_seals").fetchone()[0], 5)


if __name__ == "__main__":
    import unittest
    unittest.main()
