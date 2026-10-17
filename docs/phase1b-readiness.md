# Phase 1B local readiness and dev-only execution plan

Status: the independent review (2026-10-18) **FAILED** offline readiness: every valid Hrana reply framed with `Connection: close` was lost as `remote_transport_failed` ([review](#independent-review-2026-10-18)). That defect is now [repaired with regressions](#connection-close-repair-2026-10-18), and the [independent re-review](#independent-re-review-2026-10-18) **verified the repair**. Offline readiness stays **BLOCKED**, because Phase 1A (whose repository contract this adapter carries) re-reviewed **FAIL**. Its P1-06 residual is now repaired by additive `0001d` (D-28), and its current-selection binding by additive `0001e` (D-29). The native `libsql` and Hrana loopback migration tests pass with both, and the migration session now uses 56 HTTP requests. Both repairs await independent review. **Final offline closure review (2026-10-18, D-30):**

- Phase 1B's own transport and adapter criteria still pass (24/24).
- The owner decided: the 4 MiB response cap is approved, cross-host routing
  stays blocked, and the synthetic TLS key is approved for tests only.
- Offline readiness stays **BLOCKED**, because the Phase 1A contract it
  carries **FAILED** on two new high defects
  ([details](phase1a-closure.md#final-offline-closure-review-2026-10-18)).
  Both are now repaired by additive `0001f` (D-31), pending independent
  review ([repair](phase1a-closure.md#insertreplacedelete-guard-repair-2026-10-18)).
  The native `libsql` and Hrana loopback migration tests pass with it; the
  migration session uses 61 HTTP requests.
- **Independent review of `0001d`–`0001f` (2026-10-18, D-32):**
  - Phase 1B's own criteria pass again (24/24; full suite 125/124/1 skip).
  - Offline readiness stays **BLOCKED**, because the Phase 1A contract it
    carries **FAILED** on two high defects
    ([details](phase1a-closure.md#independent-review-of-0001d0001f-2026-10-18)):
    - (A) forged completion of an empty `staged` run;
    - (B) deselecting the current revision.
  - Both are schema/application integrity defects, so they would apply
    equally through the libSQL adapter.
- Live stays **BLOCKED**. The native `libsql==0.1.11` remote path is replaced by a bounded stdlib Hrana-over-HTTP transport, whose loopback bounds and fail-closed handling the review re-verified ([Hrana transport](#hrana-transport-implementation-2026-10-18)). Repaired adapter safety regressions and the native in-memory contract still **PASS**. The same-session review's low-severity surrogate-decoding defect has been [repaired](#surrogate-decoding-repair-and-fixture-check-2026-10-18). Live execution remains **BLOCKED** on independent review and separate live approval. Updated: 2026-10-18 (Asia/Calcutta). No installation, credential access or Turso contact occurred.

## Readiness result

The Phase 1A sealing implementation is present at `4a877ef`: `0001b_capture_sealing.sql`, shared capture validation in `storage.py`, and `tests/test_staged_integrity.py` cover sealed-set immutability, legacy mismatch refusal, recovery, empty/partial captures, and cleanup races. `0001_import_foundation.sql` and `0001a_observation_integrity.sql` have no diff from the `394701b` baseline.

The initial native-Windows run discovered all 92 tests but finished with 14 passed, 76 errors, and 2 failures. Root causes were separated rather than treated as one application failure: unconditional `os.O_NOFOLLOW` and POSIX mode enforcement were application portability defects; unconditional `os.mkfifo` and locale-default fixture writes were test defects; the byte-limit failure was a consequence of CP-1252 fixture bytes being read by the correctly UTF-8-only importer.

The repair keeps POSIX `O_NOFOLLOW` and `0600` checks unchanged. Windows now atomically creates the database and a newly needed private parent with a protected DACL, rejects broad/inherited database ACLs and final-path reparse points, and accounts only for the current user, SYSTEM, Administrators, the exact AppContainer (when present), and exact logon session used by SQLite's journal. Regressions verify private database/directory creation, refusal of an inherited public file, symlink/reparse refusal where constructible, and rollback-journal ACLs. Fixtures write UTF-8 explicitly; Windows uses a directory as its constructible nonregular input while POSIX retains the FIFO case.

Verified on Windows 11 with Python 3.12.0 and SQLite 3.42.0 after the reparse-test repair: full source-tree suite **95 run, 94 passed, 1 explicitly skipped**; focused sealing/storage/review suite **67 run, 66 passed, 1 explicitly skipped**. The skip records unavailable real symlink construction (Windows error 1314); deterministic reparse-attribute refusal, protected-but-broad DACL refusal, non-AppContainer descriptor construction and rollback-journal privacy all pass. A final unelevated disposable probe confirmed that Developer Mode is not configured/readable, the token has no listed symlink privilege, both symlink variants fail with error 1314, and a junction fails with error 5; cleanup succeeded. All three migrations are unchanged. A subsequent authorized aggregate-only private acceptance closes P1-01/P1-02 with 620 unique identities, 618 text-bearing and 2 metadata-only records, 220 enriched/400 base, zero quarantine, exact replay, unchanged preview DB bytes, complete provenance matches, no duplicate groups or FK violations, integrity `ok`, no socket calls, an unchanged export and completed disposable cleanup. At that earlier build checkpoint, pip 25.0.1 was available but the exact setuptools 80.9.0 artifact was absent from inspected offline caches; no wrong-version wheel build was attempted. The current project-venv review below verifies installed setuptools 80.9.0 and pip 26.2.1, but does not build/test an isolated Windows application wheel or validate a build-lock artifact.

The independent-review gate is not satisfied. The false-pass defect is fixed: symlink setup failure is now an explicit skip, while deterministic reparse refusal and durable broad-DACL/non-AppContainer cases pass. A prior evidence-led review also verified local rollback-journal privacy, rolled back an invalid combined legacy upgrade, and blocked seven additional seal/REPLACE mutations. It found no confirmed Phase 1A application defect. The owner explicitly accepted the still-unrun real-Windows-reparse and fresh-POSIX-runtime checks for local Phase 1A closure only; P1-07 therefore closes under that recorded risk without claiming either check passed. Final disposition remains **BLOCKED** on P1-08 because no isolated Windows wheel build/test is established; current installed setuptools availability alone does not close it. Reviewer-separation evidence also remains open. `master_handover.md` is a ChatGPT Project Source and is not a repository prerequisite. Phase 1B live execution must not begin before sign-off.

## Offline implementation evidence

The owner confirmed from the trusted dashboard that `chitragupta-dev` is classic
libSQL with a `libsql://` endpoint and authorized local Phase 1B implementation
only. `libsql_compat.py` provides the minimal repository/transaction adapter and
normalizes client cursor rows. Configuration
validates the exact dev environment, database name, engine, endpoint scheme and
hostname, explicit opt-in, canonical run UUID, token shape and bounds before
dependency lookup or client construction. URLs, hostnames and tokens are
redacted from representations and fixed-code failures.

The optional package metadata pins `libsql==0.1.11`; no alternative client or
version is accepted. The earlier non-venv interpreter lacked the distribution;
that finding does not describe the now-verified project `.venv` (see the focused
review below). Remote behavior remains unverified. Offline tests inject an in-memory DB-API fake under
the outbound socket sentinel. The initial focused suite had **9 passes**, and
the full suite had **104 run: 103 passed, 1 real-symlink skip**. Those passes did
not establish correct uncertainty, rollback budgeting, cursor redaction, or
runtime bounds: the subsequent read-only review reproduced all four defects.
The contract test applies all three unchanged migrations, commits invented
text/metadata-only data, and proves exact replay. A focused self-review first
reproduced a direct-constructor configuration bypass (the connector was called
for a personal-looking target), acceptance of a control-character-bearing
endpoint normalized by the URL parser, and passthrough of a connector-raised
secret-bearing `SafeError`. Validation now lives in the immutable config object,
target controls are rejected, and all connector failures collapse to a fixed
code. This is implementation evidence, not independent D1-06 review or live
compatibility evidence.

### Four-defect repair evidence (2026-10-17)

At that repair checkpoint, authorization covered only these repairs, synthetic offline verification and
documentation on the existing branch. `chitragupta-review` guided reproduction,
classification and focused regressions. Before implementation changes, the four
new regression methods failed with 17 failing assertions/subtests; these were
application failures, not missing dependencies or Windows fixture limitations.

| Confirmed root cause | Repair and current evidence |
| --- | --- |
| Unknown COMMIT set a flag without checking it on later operations | Terminal state now refuses all subsequent SQL and cursor consumption. A fake commits an actual in-memory SQLite transaction and then loses its acknowledgement; subsequent write/begin/read/rollback and stale-result access are refused without another dispatch. |
| Every operation consumed the last slot, including the rollback needed after budget failure | BEGIN and transaction-body SQL reserve one slot for COMMIT or ROLLBACK. Failed dispatches still count. Four-slot reproduction now refuses the insert and rolls back within four calls; five slots complete normally. Failed rollback becomes terminal `remote_rollback_unknown`, never a retry or a claimed rollback success. |
| Redaction surrounded execute/connect but not cursor operations | Description, rowcount, fetchone/fetchall, iterator creation/advance and row conversion share fixed diagnostics, including client-raised `SafeError`. Version lookup, execution, constructor fetch and close are covered. A close failure does not replace an earlier uncertain-commit error. |
| Pre-dispatch clock checks were incorrectly treated as enforceable remote bounds | Timing starts before connection setup and late synthetic connect/execute/fetch results are refused. Deadline exhaustion inside a transaction is terminal uncertainty, not permission for extra cleanup SQL. These checks cannot interrupt native calls or cap response allocation, so the real-client factory now refuses with `libsql_bounds_unverified` even when the exact version is reported available. |

There is no flag-reset or automatic retry/reconciliation API. Dispose of a
terminal connection; retain the run manifest. Before a future write session,
reconcile the exact owner/run/replay identity through a separately approved
read-only connection. `in_transaction=False` on a terminal adapter prevents the
repository from automatically guessing a rollback; `transaction_unknown=True`
explicitly means server transaction termination is **not** established.

Only explicit injected offline doubles with `.invalid` hosts can exercise this
adapter. The test hook is trusted executable test code, not a sandbox or a
transport capability certificate. Tests deny Python socket operations. The
request counter measures SQL execute dispatches, including failed calls and
termination, **not verified HTTP request counts**. Fetching and best-effort
close are not proven transport-bounded. No response-byte ceiling or cancellable
native deadline was established during that repair; installation alone does
not establish either capability.

Current mandatory project-venv commands (also rerun in the review below):

```powershell
$env:PYTHONPATH = 'src'
$env:PYTHONDONTWRITEBYTECODE = '1'
& 'C:\task\chitragupta\.venv\Scripts\python.exe' -B -m unittest tests.test_libsql_compat -v
& 'C:\task\chitragupta\.venv\Scripts\python.exe' -B -m unittest discover -q
```

Results: **14 focused tests passed; 109 full-suite tests run, 108 passed and one
pre-existing real-symlink fixture skipped (Windows error 1314)**. Five focused
regression methods cover the four findings and client-lifecycle error handling.
All three migration blobs still match local `main`; Phase 1A implementation and
tests are unchanged. The four original reproductions now pass their required
refusal/rollback/redaction assertions. This is a reviewed implementation pass
by the repairing agent, not independent acceptance of the repaired diff.

Repair-time disposition: local regressions **PASS**; package-backed readiness
was **BLOCKED** under the earlier interpreter. The project-venv inspection
below supersedes that package-availability finding and identifies a concrete
cursor compatibility failure. Enforceable connect/execute/fetch/close timeout
and cancellation semantics, pre-allocation response-byte limits, request/retry
accounting, TLS and redirect controls remain unverified. Agree an explicit
response-size ceiling. If those
capabilities cannot enforce the approved budget, keep the real-client path
disabled and report the incompatibility; do not unlock it merely because the
version matches or substitute a guessed timeout argument/thread wrapper.

### Project-venv focused review (2026-10-17)

Used only `C:\task\chitragupta\.venv\Scripts\python.exe` for Python commands,
inspection and execution. Verified `sys.executable` and prefix point to that
environment: Python **3.12.0**, Windows 11 AMD64, setuptools **80.9.0**, libSQL
Python client **0.1.11**, pip **26.2.1**. No requested package is missing there.
The installed native wheel tag is `cp312-cp312-win_amd64`; the wrapper is a
re-export of a compiled `.pyd`, with no native implementation source or method
documentation bundled. All seven hashed installed files match their RECORD
entries. This is installed-file consistency, not independent verification of
the original wheel's official release digest. Native binary SHA-256:
`966545f2468df7235f896cc12babfd4b5892b244cf7e3fef80cbc1bfa05e1a41`.

The focused **14 tests pass**; full source-tree suite **109 run / 108 pass / one
explicit symlink-fixture skip, Windows error 1314**. The four repaired paths
remain correct within the tested offline surface: post-commit lockout,
reserved rollback budget and terminal rollback uncertainty, fixed diagnostics
across client/results, and refusal of late results/unverified real transport.
With actual installed-version lookup, a patched `libsql.connect` was never
called: the default repository factory still returns `libsql_bounds_unverified`.
No new failure of those four repairs was reproduced. The `.venv` run does not
turn the existing fake-based suite into an actual-client contract test.

**Confirmed defect — medium: installed-client cursor iteration breaks the
repository contract.** `CompatResult.__iter__` calls `iter(self._cursor)`, but
the installed `libsql.Cursor` does not implement iteration. Minimal local
reproduction: `libsql.connect(':memory:', isolation_level=None)`, execute
`SELECT 1`, then `iter(cursor)` raises `TypeError`; `fetchone()` returns `(1,)`
and then `None`. Substituting only this fixed in-memory client factory into the
existing migration/commit/replay test produces **one error**, not a pass:
`Repository._verify` → `CompatResult.__iter__` → `remote_result_failed` while
reading the migration ledger. A separate reproduction confirms rollback ends
the transaction and leaves **zero schema objects**, so this is a compatibility
failure, not corruption, missing-package error, or a Turso observation.
Narrow correction requiring new implementation approval: normalize iteration
using the client's supported fetch API inside the existing diagnostic/deadline
boundary, then rerun the exact in-memory contract and regression suite. No
application code or test file was changed by this review.

Installed-client capability inspection and finite local experiment:

| Capability | Verified local finding / remaining limitation |
| --- | --- |
| Timeout | `connect(database, timeout=5.0, isolation_level=Ellipsis, _check_same_thread=True, _uri=False, sync_url=None, sync_interval=None, offline=False, auth_token='', encryption_key=None, autocommit=Ellipsis)`. With `timeout=0.001`, local `PRAGMA busy_timeout` returns 1 ms; a finite recursive sum of 200,000 integers succeeds in approximately 0.125 s. This parameter is not a hard local query deadline. Remote connect/request/fetch timeout semantics are unverified. |
| Cancellation | No public cancel/interrupt/progress-handler API exposed on the inspected Connection/Cursor types. `close()` exists, but safe concurrent cancellation and remote cancellation are not established. |
| Response limits | `arraysize` and `fetchmany(size=None)` exist; no response-byte ceiling is exposed. Fetch batch size is not evidence of a native/HTTP pre-allocation limit. |
| Redirects / TLS | No public redirect policy or transport-injection setting is exposed in the inspected signature/types. Native redirect and TLS behavior cannot be established from the wrapper/signatures; no remote test occurred. |
| Request accounting | No public request counter, retry-policy control, or transport instrumentation hook is exposed. The adapter's SQL execute counter does not establish actual HTTP requests, internal retries or fetch requests. |

All direct native calls used literal `:memory:`, no sync endpoint and no auth
token. Python sockets were denied as an additional sentinel; it is not claimed
to intercept native Rust networking. No remote URL was passed to the native
client. Native source/build provenance or other authoritative capability
evidence is still needed before enabling transport; do not infer either safe
remote behavior or absolute native impossibility from API inspection alone.

Review disposition: repaired offline safety cases **PASS**; D1-02 and the
installed-client migration portion of D1-03 **FAIL**; D1-01 live identity/scope,
D1-04 remote bounds, D1-05 cleanup and D1-06 final independent acceptance
**BLOCKED**. Overall Phase 1B readiness is **FAIL** while the confirmed cursor
defect remains. This focused same-conversation review does not establish
separate-reviewer identity. P1-08 also remains unclosed: pinned setuptools is
now present in `.venv`, but this task did not build/test an isolated application
wheel or verify an offline build artifact's provenance.

Review-only change audit: only `AGENTS.md`, this report,
`decisions-and-progress.md` and `data-and-ingestion.md` changed during this
review. Existing application/test/config changes are byte-for-byte preserved;
HEAD and the Git index are unchanged on `phase1b/libsql-compatibility`. All
three migration files match local `main`. `git diff --check` passes. No
dependency installation, credential inspection or external operation occurred.

### Native cursor repair (2026-10-17)

Approved scope: this defect only, on the existing branch, with no network,
credentials, installation or publication. Interpreter verified as
`C:\task\chitragupta\.venv\Scripts\python.exe`, Python 3.12.0, libsql 0.1.11.

Reproduction before the change: a literal `:memory:` probe showed
`libsql.Cursor` has no `__iter__` (`iter()` raises `TypeError`); `fetchone()`
and `fetchmany()` work, but DDL cursors return `None` from `fetchmany()`. The
new regression, `test_native_in_memory_client_runs_migrations_commit_and_replay`,
injects `libsql.connect(':memory:', isolation_level=None)` and failed with one
error: `Repository._verify` → `CompatResult.__iter__` → `remote_result_failed`.

Fix: `CompatResult.__iter__` now loops over `self.fetchone()` until `None`.
Each row is fetched and converted inside the existing `_result_call` boundary,
so one-row-per-call fetching, deadline checks, fixed redacted diagnostics,
terminal-state refusal and transaction behavior are unchanged. No SQL dispatch
or request-budget accounting changed. The same path serves stdlib `sqlite3`
fakes. The regression migrates twice (repeat no-op), verifies, commits invented
text and metadata-only records, replays exactly, and asserts the ledger equals
the checksums of all three unchanged migration files. It skips explicitly only
if the optional client is not installed.

Results with the project `.venv` (`PYTHONPATH=src`, `-B`): regression alone
**1 error before, pass after**; focused `tests.test_libsql_compat` **15 run,
15 passed**; full `unittest discover` **110 run, 109 passed, 1 skipped** (the
pre-existing symlink fixture, Windows error 1314). All three migration files
match local `main`; `git diff --check` passes; Phase 1A code is unchanged.

Scope limits: this proves local native-client SQL/cursor compatibility for the
repository contract only. The real-client factory still refuses with
`libsql_bounds_unverified`; remote transport, timeout/cancellation, response
limits, request accounting and live D1 gates are unchanged and unverified.
The existing redaction test's `iteration`/`next` subcases now reach the client
through `fetchone`, which remains redacted. Same-conversation implementer
evidence, not independent re-review.

### Transport capability investigation (2026-10-17)

Approved scope: offline Phase 1B readiness, no remote access. Interpreter
re-verified (`.venv`, Python 3.12.0, SQLite 3.42.0, libsql 0.1.11). Focused
suite **15/15 pass**; full suite **110 run / 109 pass / 1 symlink skip
(error 1314)**, before and after this section's comment-only code change.

Method: (1) read-only inventory of crate paths compiled into the native
`.pyd`; (2) the real native client driven against throwaway HTTP/1.1 Hrana
servers bound only to `127.0.0.1`/`127.0.0.2`, with invented SQL and an invented
token, each client in a separate `.venv` subprocess killed at a hard wall-clock
limit. No hostname, DNS, credential, Turso endpoint or external network was
used. A disposable self-signed certificate served the TLS cases. The probe
script stayed outside the repository.

Linked transport (static): `libsql`/`libsql-hrana` 0.9.22 over `hyper` 0.14.30,
`hyper-rustls` 0.25, `rustls` 0.22.4 with `rustls-native-certs` 0.7.1 (Windows
store) and `tokio` 1.47; no `reqwest`. The binary contains the literal
`interrupt is not supported for remote connections`.

| Requirement | Proven local behavior (loopback) | Consequence |
| --- | --- | --- |
| Deadline / timeout | Server that never answers: the call still blocked at the 45 s kill with `timeout=5.0` and `timeout=0.5`; same when the cursor body stalls after its first chunk. `timeout` only sets SQLite `busy_timeout`. | No transport deadline; only killing the process bounds a call. |
| Cancellation | No cancel/interrupt/progress API on `Connection`/`Cursor`; `_thread.interrupt_main()` after 2 s did not unblock a hung call (killed at 30 s). | No in-process cancellation. |
| Response size | One 256 MiB text value accepted; peak commit rose from about 11 MiB to about 1030 MiB. | No ceiling at or below 256 MiB; about 4× memory amplification. |
| Request accounting | Each statement = `describe` + execution request. SELECT + `fetchone` = 3 (`describe`, `/v3/cursor`, stream `close` sent during fetch); BEGIN/INSERT/COMMIT = 6. One 503 and one 307: one request, no retry. | Adapter counts SQL dispatches (1 and 3 here), undercounting HTTP 2–3×; untested paths (`executemany`, stream expiry, hyper connection reuse) are unbounded by evidence. |
| Redirects | HTTP 307 not followed (error, 0 requests at target). A server-supplied Hrana `base_url` **is** followed: all later requests, with the bearer token, went to another host (`127.0.0.2`); its scheme is honored (http→https switch proven). | Exact-host invariant cannot be enforced in-client; an https→http downgrade via `base_url` is plausible but unproven offline. |
| TLS | `libsql://` opens TLS (ClientHello `16 03 01`). An untrusted non-CA leaf is refused (`UnknownIssuer`) for `https://` and `libsql://` before any HTTP request, so no token is sent. | Certificate verification is on; no client option disables it, and `?tls=` style query strings are already refused by config validation. |
| Diagnostics | Client errors embed server bodies (e.g. `status=503 …, body=…`). | Confirms the existing fixed-code redaction is required. |

Disposition: D1-04 moves from unverified to **proven incompatible** for the
in-process `libsql==0.1.11` client. No adapter defect was reproduced, and no
fix is justified while the real-client factory refuses with
`libsql_bounds_unverified`. That refusal is kept. Only the factory and module
comments changed, to state the verified reasons. Enabling any real transport
now needs an owner architecture decision (see
[next checkpoint](decisions-and-progress.md#approval-record-and-next-checkpoint)).

### Hrana transport implementation (2026-10-18)

Approved scope: implement a minimal, secure Hrana-over-HTTP transport that
replaces the unsafe remote libSQL path. Offline only, existing branch, no
Turso, credentials, real data, installation or Git mutation. Interpreter:
`.venv` Python 3.12.0, SQLite 3.42.0. Protocol source: the published
[Hrana 3 specification](https://github.com/tursodatabase/libsql/blob/main/docs/HRANA_3_SPEC.md)
(v3 JSON pipeline, batons, `base_url`, value encoding).

Design (`src/chitragupta/hrana_http.py`, stdlib `http.client` + `ssl` only):

- **Protocol scope:** only `execute` (one statement, positional arguments,
  `want_rows`) and `close` on `POST v3/pipeline`. Integers are int64 decimal
  strings; floats must be finite; text must be valid UTF-8. `bool`, `bytes`,
  named arguments and out-of-range values are refused before sending. Replies
  are strictly validated: duplicate keys, NaN, a wrong result count or type,
  ragged rows or bad values are protocol errors.
- **Session = one stream:** a single baton chain carries `PRAGMA
  foreign_keys`, the transaction and the repository session. A null response
  baton, a malformed or reused baton (over 4096 chars, non-printable, equal to
  the request's), or a non-same-origin `base_url` keeps that authoritative
  reply. Every later request is then refused (`remote_stream_lost`,
  `remote_protocol_error`, `remote_routing_refused`). A same-origin https
  `base_url` path is followed, as the specification requires.
- **Exact host:** one fresh TLS connection per request to the configured host
  on port 443. The client uses the system trust store, TLS 1.2 or later and
  hostname verification, with no keep-alive, proxy, redirect or retry. Any
  non-200 status ends the stream (`remote_http_status`), and its body is never
  read into diagnostics. Test hooks (`_address`, `_ssl_context`) work only for
  `.invalid` hosts, and an injected context that weakens verification is
  refused.
- **Bounds:** a total session deadline (`max_seconds`) applies to DNS
  (resolved on a daemon thread joined with the remaining time), TCP connect,
  the TLS handshake, every send and every read, including slow drips. The HTTP
  request budget (`max_requests`) counts every attempt and refuses before
  sending. Request bodies are capped at 1 MiB. Responses are capped at 4 MiB
  (**approved by the owner on 2026-10-18, D-30**), with the declared length
  checked first and reads bounded for chunked replies.
- **Uncertainty:** transport failure is stream-fatal. The adapter maps it to
  `remote_commit_unknown`, `remote_rollback_unknown` or
  `remote_transaction_unknown` inside a transaction, or to the fixed transport
  code otherwise. It never sends rollback, close or retry on a lost stream.
  Statement-level SQL errors keep the stream, so the repository rolls back
  normally. Server messages, SQL, URL and token never appear in diagnostics.
- `LibsqlRepository` now uses this transport by default. The native-client
  version gate and `libsql_bounds_unverified` are removed. Injected connectors
  remain `.invalid`-only (`remote_test_double_refused`). The optional
  `libsql==0.1.11` pin remains only for the local native in-memory
  comparison test.

Verification (`tests/test_hrana_http.py`): a TLS loopback Hrana server
(`tests/hrana_server.py`) backs each stream with a real `sqlite3`
connection and uses a throwaway test CA (`tests/fixtures/tls/`, test-only key,
trusted nowhere else). Sockets may connect only to `127.0.0.1`.

| Requirement | Evidence (9 tests, all pass, 3 consecutive runs) |
| --- | --- |
| Repository contract vs native local | Four sessions (migrate ×2 and verify; two owners each committing and replaying three records; preview, a later partial-overlap commit, and cleanup preview and commit) give results and a full logical dump (schema plus all rows, random ids/timestamps mapped) identical to a local SQLite `Repository`. Each session is one baton chain with exact host, path and token. HTTP requests per session are **46 / 65 / 65 / 56**, equal to SQL dispatches + 1 close. |
| Values | int64 bounds, Unicode, long decimal strings, float, empty text, NULL and blob decode equal native `sqlite3`. Unsupported values send nothing. |
| Statement errors | A duplicate-key failure inside a transaction rolls back on the same stream. `PRAGMA foreign_keys` is still 1, and a server message with a sentinel is absent from the traceback. |
| TLS / exact host | An untrusted issuer and a hostname mismatch fail the handshake with zero HTTP requests, so no token is sent. Weakened contexts and hooks for real hosts are refused. `repr` contains no token. |
| Batons / routing | A foreign host or port, an http downgrade, userinfo or query in `base_url`, a closed stream and non-string, oversized, spaced or reused batons each deliver the current reply and refuse the next request without contacting the foreign server. Same-origin routing is followed. Foreign routing inside a transaction gives `remote_transaction_unknown`, with `BEGIN` as the last request sent. |
| Deadline | Silent and slow-drip servers and a hanging DNS resolver all stop with `remote_time_limit` in under 2.5 s at `max_seconds=1`. |
| Size caps | A declared 4 MiB + 1 reply, an over-cap chunked reply and about 4.8 MB of padding headers are refused. Every received byte counts toward the 4 MiB body cap plus a 64 KiB header/framing allowance. A 1 MiB request is refused before any request is sent, and the session stays usable. |
| Budget / retries / redaction | A 500 or 307 is one request, never retried or followed, and the second call is refused locally. Budget 2 allows exactly 2 requests, and the best-effort close does not exceed it. A malformed reply containing a sentinel is `remote_protocol_error`, with the sentinel absent from the whole exception chain (`__context__` included), not just the rendered traceback. |
| Uncertain commit | A lost staging or finalize COMMIT reply is `remote_commit_unknown`, with no further request. A new session's `commit_export` completes or replays, with exactly 1 run, 2 items and 2 records. |

Reproduced hazards: the native client's unsafe behaviors were reproduced on
2026-10-17 (above). In-process mutation checks then disabled one safeguard at
a time:

- following any `base_url`, accepting bad or null batons, removing the
  response cap, removing the request cap, and rolling back after stream loss
  each made the matching test fail;
- removing the per-read deadline made the deadline test hang until it was
  killed at 200 s.

A same-session read-only self-review, which is not the independent gate,
confirmed two defects and two risks, all now resolved:

- **Medium:** `.gitignore`'s `*.pem` silently excluded the TLS fixtures, so a
  clean checkout would error all transport tests. Reproduced with
  `git check-ignore`; fixed with a negation for `tests/fixtures/tls/*.pem`
  only (other `.pem`/`.key` files stay ignored).
- **Low:** headers were not counted toward the response cap (about 6 MB
  accepted). Reproduced by the new header test (red), then fixed.
- **Risk:** raw reply text was reachable through the suppressed
  `JSONDecodeError` context. Reproduced (red); fixed by raising every fixed
  code outside `except` blocks.
- **Risk:** cleanup commit was not covered; added to the comparison.

The owner must decide whether to commit `tests/fixtures/tls/server.pem`, a
private key for a `.invalid` name, trusted nowhere else, which secret
scanners may flag.

Commands, with `PYTHONPATH=src`, `PYTHONDONTWRITEBYTECODE=1` and `-B`:
`-m unittest tests.test_hrana_http tests.test_libsql_compat` gives **23 run,
all pass**. `-m unittest discover` gives **118 run, 117 pass, 1 skip** (the
existing symlink fixture, Windows error 1314). The three migration files
match local `main`, and `git diff --check` passes.

Known limits and live-only questions:

- **Routing compatibility:** if the service legitimately returns a
  cross-host `base_url`, the session stops fail-closed rather than send the
  token elsewhere. Only live D1 can show whether that happens. Allowing a
  routed host would need an explicit owner allowlist decision.
- **Stream expiry:** the specification sets no idle timeout. An expired stream
  ends the session (`remote_http_status`), or makes it transaction-unknown if
  a transaction is open.
- **Per-request TLS:** each request makes a new handshake, so live latency
  determines how many statements fit in `max_seconds`. Large commits must be
  split across sessions to stay within 200 requests.
- **DNS:** a resolver thread stuck past the deadline is abandoned, never used.
- **COMMIT errors:** any failure on `COMMIT`, including a definite SQL error,
  is conservatively treated as commit-unknown. After a SQL-level error (the
  stream is still valid), disposal still sends one Hrana `close`, which ends
  the server stream. Nothing is sent after a lost reply.

### Surrogate decoding repair and fixture check (2026-10-18)

- **Defect (low, from the same-session review):** `_decode_value()` accepted
  Hrana text containing an unpaired surrogate (`"\ud800"`), which native
  `sqlite3` refuses ("Could not decode to UTF-8").
- **Fix:** the new `unpaired surrogate text` subtest failed first
  (`HranaTransportError not raised`). The fix requires decoded text to be
  UTF-8-encodable, otherwise `remote_protocol_error`, raised outside the
  handler so the value is not chained. The subtest now passes.
- **Results:** focused `tests.test_hrana_http tests.test_libsql_compat`
  **23 run, all pass**. Full suite **118 run, 117 pass, 1 skip** (symlink,
  error 1314). Migrations unchanged.
- **Fixtures, metadata only:** `ca.pem` holds one CA certificate (CA key
  destroyed at generation). `server.pem` holds one leaf certificate (SAN
  `DNS:synthetic-dev.example.invalid`, valid to 2126) plus its unencrypted EC
  private key, which loads and matches.
- **Credential scan:** across the whole working tree (excluding `.git` and
  `.venv`) there are no JWT-like tokens, bearer literals, `*.turso.io` hosts
  or real `libsql://` hosts. The only private-key block is that synthetic
  test key. Secret scanners may still flag it, so the owner should record
  the exception when committing.

### Independent review (2026-10-18)

Reviewer: Claude Code (`claude-opus-5-5`), in a separate session that authored
none of the reviewed changes. It is the same AI tool as the implementer, so
the owner decides whether this meets the "reviewer other than the implementer"
gate. Method: `chitragupta-review`. Read-only apart from this documentation.
No installation, credentials, Turso contact or real data was used.

Environment: project `.venv` (`sys.executable` verified), Python 3.12.0,
SQLite 3.42.0, OpenSSL 3.0.11, libsql 0.1.11, setuptools 80.9.0, pip 26.2.1.

Reviewed tree: HEAD `6a7af3d` plus the uncommitted working tree. Its
P1-08-style source manifest reproduces `d77beb04…` (27 files). Phase 1A
modules and all three migrations equal `main`.

Re-verified:

- **Tests:** focused `tests.test_libsql_compat tests.test_hrana_http` gives
  **23 run, all pass**. The full suite gives **118 run, 117 pass, 1 skip**
  (symlink, error 1314).
- **Fixed defects and adapter:** each of the four adapter defects, the
  cursor repair and the surrogate repair has a direct regression, and each
  passes. From code inspection: uncertain COMMIT, ROLLBACK and deadline
  states are terminal; one dispatch stays reserved for COMMIT or ROLLBACK;
  and a lost stream never sends rollback, close or retry.
- **Credential isolation:** the token is sent only after a verified TLS
  handshake, only to the configured host on port 443, and is never sent
  through redirects, proxies or a cross-origin `base_url`. Configuration and
  connection `repr` values are redacted.
- **Changed files:** the only hosts are invented `.invalid`/`.test` names. The
  only private key is the synthetic `.invalid` fixture: its CA key is absent,
  and it is valid to 2126.

**Confirmed defect: medium (functional; stays fail-closed).** Any valid reply
whose framing makes `http.client` close the connection is lost. That covers a
`Connection: close` response header and read-until-close bodies. Each such
request fails with `remote_transport_failed`, even for a 10-character result.
Cause: `HTTPConnection.getresponse()` calls `close()` when `will_close` is
set, which normally only drops a reference. Here `_DeadlineSocket.close()`
closes the TLS socket outright, before the body is read.

The transport sends `Connection: close` itself, and RFC 9112 servers then
close after the response, typically echoing that header. The loopback test
server never echoes it, so all 23 tests miss the defect. Whether
`chitragupta-dev` echoes the header is unverified, and live access is not
approved. Possible impact: every live D1 request fails, and an unread COMMIT
reply becomes `remote_commit_unknown`. Integrity and credential isolation hold.

Reproduction: a scratch probe outside the repository used the repository's
loopback server with a `("Connection", "close")` header. Results of 10, 4,000,
20,000 and 200,000 characters each failed (`remote_transport_failed`) with
the header and succeeded without it. With `_DeadlineSocket.close` stubbed out
in-process only, all eight cases succeeded; `_post`'s `finally` still closes
the socket.

Narrowest correction (needs implementation approval): do not close the TLS
socket from `_DeadlineSocket.close`, and add one regression proving that a
`Connection: close` reply is delivered.

Disposition:

- Phase 1B offline readiness is **FAIL** on this defect.
- Live D1-01–D1-06 remain **BLOCKED** on the repair, an independent re-review
  of it, the owner decisions (4 MiB ceiling, cross-host `base_url`, test-key
  commit) and separate live approval.

### Connection-close repair (2026-10-18)

The owner approved repairing exactly the confirmed defect. This is
implementer evidence; independent re-review is pending.

- **Fix:** `_DeadlineSocket.close()` no longer closes the TLS socket. When
  `http.client` sees `Connection: close` framing it calls `close()` before
  reading the body, and that call now only drops its reference. The socket is
  still read only through the deadline-bound, byte-counting reader, and
  `_post` still closes it in `finally` on every path. Deadlines, TLS, the
  response cap and credential handling are unchanged.
- **Regression:** `test_connection_close_replies_are_delivered` covers a
  `Connection: close` header and a close-delimited body (no `Content-Length`),
  each with a 20,000-character result and a second request on the same
  stream. A new close-delimited subtest in the size-cap test proves an
  over-cap close-delimited body is still refused (`remote_response_too_large`).
  The test server now supports close-delimited replies.
- **Before the fix:** both delivery cases failed (`remote_transport_failed`),
  and the over-cap case returned the wrong code.
- **After the fix:** all pass. The reviewer's original `probe_close.py`, run
  unchanged, now succeeds for all eight cases (10 to 200,000 characters, with
  and without the header).
- **Results:** focused `tests.test_hrana_http tests.test_libsql_compat`
  **24 run, all pass**. Full suite **121 run, 120 pass, 1 skip** (symlink,
  error 1314). The migration session now uses 48 HTTP requests; the extra two
  are `0001c`'s statement and its ledger row.
- **Remaining:** non-implementer re-review, the owner decisions above, and
  separate live approval. Whether the real server uses close-delimited framing
  is still a live-only question; both framings are now handled.

### Independent re-review (2026-10-18)

The same separate review session re-reviewed this repair, with no code
change, credentials or Turso access.

- **Reproduction:** the original `probe_close.py`, rerun, succeeds in all
  eight cases.
- **Code:** `_DeadlineSocket.close()` is a no-op, and `_post`'s `finally`
  still closes the TLS socket on every path. All reads still pass through the
  deadline-bound, byte-counting `_DeadlineReader`, so deadlines and the
  response cap hold for any framing (static evidence). The new subtests prove
  delivery for both framings and refusal of an over-cap close-delimited body.
- **TLS, routing and credential handling:** unchanged.
- **Suite:** **121 run, 120 pass, 1 skip**.
- **TLS fixture:** the `.gitignore` exception re-includes only
  `tests/fixtures/tls/*.pem`; other `.pem`/`.key` files stay ignored. Only
  the loopback test server uses it.

Disposition:

- Transport and adapter criteria pass, with no open Phase 1B defect.
- Phase 1B offline readiness is **BLOCKED**: it carries Phase 1A's
  repository contract, and the re-review left a high P1-06 defect open (see
  [phase1a-closure.md](phase1a-closure.md#independent-re-review-of-the-repairs-2026-10-18)).
  The reviewer-separation decision is also open.
- Live D1-01–D1-06 remain **BLOCKED** on Phase 1A, the owner decisions and
  separate live approval.

## Current Python client decision

The trusted dashboard confirms that `chitragupta-dev` uses classic libSQL and a
`libsql://` endpoint. The selected client is therefore exactly
`libsql==0.1.11`:

| Confirmed engine | Direct remote client candidate | Local compatibility finding |
| --- | --- | --- |
| Classic libSQL | Remote: in-repo stdlib Hrana 3 HTTP transport (D-25). `libsql==0.1.11` is kept only for local native comparison. | The native client is proven unable to enforce bounds, so it is never used remotely. The Hrana transport passes the loopback contract, bounds and fail-closed tests. Actual remote transaction, trigger, deferred-FK, FTS5, routing, stream-expiry and unknown-commit behavior remain untested. |
| Turso Database (`--tursodb`) | Pin `turso-serverless==0.1.0` | Official guidance uses this pure-Python DB-API/HTTP client for direct remote Turso Database access. It is beta and supports Python 3.10+. Repository behavior and required SQL features remain untested. |

`pyturso==0.8.3` is the current stable local/embedded or sync client, not the default direct-remote choice for this gate. Its current PyPI release has no Windows wheel, so adopting it in this workspace would add a source-build/toolchain risk. The old `libsql-client==0.3.1` package is not selected: it was last released in 2024 and current official documentation directs new work to engine-specific clients.

The exact pin is exposed only as the `phase1b` optional dependency and is now
verified installed in the project `.venv`. No installation was performed in
this review. The local package-backed contract passes after the cursor
repair; remote compatibility remains untested. Preserve the pin. Original wheel
provenance was not independently assessed; installed RECORD consistency alone
is not that proof. Any future download/reinstallation needs separate approval.

Sources checked on 2026-10-16: [official Turso Python quickstart](https://github.com/tursodatabase/turso-docs/blob/main/sdk/python/quickstart.mdx), [turso-serverless package source](https://github.com/tursodatabase/turso/blob/main/serverless/python/pyproject.toml), [turso-serverless 0.1.0 metadata](https://pypi.org/project/turso-serverless/0.1.0/), [libsql 0.1.11 files](https://pypi.org/project/libsql/0.1.11/), and [pyturso 0.8.3 files](https://pypi.org/project/pyturso/0.8.3/).

## Exact dev-only configuration contract

Dashboard-observed configuration, as reported by the owner: database
`chitragupta-dev`, classic libSQL engine, connection scheme `libsql://`, matching
client `libsql==0.1.11`. Thus the non-secret selectors are
`CHITRAGUPTA_DB_ENV=dev`, `CHITRAGUPTA_TURSO_DATABASE_NAME=chitragupta-dev`, and
`CHITRAGUPTA_TURSO_ENGINE=libsql`. The endpoint template is
`libsql://<exact-approved-host>`; no actual hostname or credential was read or
recorded. Scheme/engine confirmation does not prove endpoint identity, token
scope, TLS/redirect behavior, or live compatibility. Keep remote opt-in unset
outside explicitly authorized testing; the adapter capability gate stays shut.

All values are server-side process settings. `.env*` is ignored, but a secret file is not required and must not be committed. The harness must validate every non-secret selector before constructing a client, and must never print the URL, hostname, or token.

| Setting | Required value / rule |
| --- | --- |
| `CHITRAGUPTA_DB_ENV` | Literal `dev` |
| `CHITRAGUPTA_TURSO_DATABASE_NAME` | Literal `chitragupta-dev` |
| `CHITRAGUPTA_TURSO_ENGINE` | Literal `libsql` for the dashboard-confirmed classic-libSQL target |
| `CHITRAGUPTA_TURSO_DATABASE_URL` | Exact endpoint supplied through the secret channel; scheme and normalized host must match the confirmed engine and allowlist |
| `CHITRAGUPTA_TURSO_EXPECTED_HOST` | Exact approved hostname obtained independently from trusted Turso configuration; no wildcard, substring, redirect, DNS discovery, or fallback |
| `CHITRAGUPTA_TURSO_AUTH_TOKEN` | Short-lived, revocable token scoped only to the existing `chitragupta-dev` database and the approved SQL operations |
| `CHITRAGUPTA_PHASE1B_ALLOW_REMOTE` | Literal `YES_PHASE1B_DEV_ONLY`; absent by default and checked before client creation |
| `CHITRAGUPTA_PHASE1B_RUN_ID` | Fresh UUID recorded in the local run manifest; used in every synthetic owner, collection, row, and scratch-object name |
| `CHITRAGUPTA_PHASE1B_MAX_SECONDS` | Approved positive bound; proposed maximum 900 seconds |
| `CHITRAGUPTA_PHASE1B_MAX_REQUESTS` | Approved positive bound; proposed maximum 200 HTTP requests per session (exact with the Hrana transport: one per SQL statement plus close) |

Validation currently enforced by `Phase1BConfig` (verified against code
2026-10-18). Every check runs before any socket, and failures are fixed codes
with no value echoed.

- **Check order:** opt-in, then environment, then database name, then engine
  (codes `remote_not_authorized`, `invalid_remote_environment`,
  `invalid_remote_database`, `invalid_remote_engine`). Each is an exact,
  case-sensitive match.
- **Expected host:** lowercase, no surrounding whitespace or trailing dot.
  Dot-separated `[a-z0-9-]` labels of 1–63 characters, not starting or ending
  with `-`, at least two labels and at most 253 characters. No wildcard.
- **URL:** starts with `libsql://`. Its parsed host must equal the expected
  host exactly. It must have no port, user info, query or fragment; its path
  must be empty or `/`. Control characters, space and DEL are rejected, and a
  case-insensitive `personal` substring is refused anywhere
  (`invalid_remote_target`). The transport always connects to the expected
  host on port 443 over verified TLS.
- **Token:** non-empty, at most 8192 characters, no leading or trailing
  whitespace, no control characters below 0x20 (`remote_credentials_missing`).
  It is sent only as `Authorization: Bearer` after the TLS handshake to the
  exact host, and is redacted from `repr` and diagnostics.
- **Run ID:** the canonical lowercase hyphenated UUID form
  (`invalid_remote_run_id`).
- **Bounds:** ASCII decimal integers, 1–900 seconds and 1–200 requests
  (`invalid_remote_bounds`).
- **Fixed in code, not settings:** a 1 MiB request cap, a 4 MiB response cap
  plus 64 KiB headers (proposed, owner agreement pending), port 443, TLS 1.2+
  with system trust, and same-origin-only `base_url`.

The token must not grant organization/platform administration, database creation/deletion, access to any other database, or a route to `chitragupta-personal`. If Turso cannot issue that scope, stop and request a narrower disposable target; do not accept a broader token silently. A target URL containing `personal`, a database-name mismatch, a redirect, missing settings, an unrecognized engine, or a host mismatch must fail before network activity. Offline fakes prove these refusal paths; they must never probe forbidden resources.

## Critical invariants and realistic failure scenarios

| Invariant | Failure scenario and required response |
| --- | --- |
| Exact dev target only | A copied token points to another database or the URL redirects. Validate environment, name, engine, scheme, and exact host before client creation; disable redirects where the client permits; stop without fallback or discovery. |
| Synthetic isolation | Existing dev rows or objects could be overwritten by fixed Phase 1A table names. Apply actual migrations only to a verified empty `chitragupta-dev` or an explicitly approved disposable database-level branch; otherwise stop. Use a unique run ID for every row and prefixed FTS probe. |
| Same repository semantics | A driver autocommits DDL, omits deferred FK checks, handles `INSERT OR REPLACE`/triggers differently, or loses a transaction on timeout. Compare local and remote outcomes; any divergence in required integrity behavior blocks the architecture. |
| No ambiguous retry | The connection drops after a commit request and the client cannot say whether it committed. Stop writes, reconcile by deterministic run ID in a read-only operation, and retry only after the state is known. Never create a second run speculatively. |
| Migration history is exact | A pre-existing or partial ledger, checksum drift, unsupported trigger, or bad backfill appears. Roll back if the engine can prove rollback; otherwise stop and preserve evidence. Never edit a checksum or skip a migration. |
| Cleanup is ownership-scoped | A cleanup query could match pre-existing rows or tables. Delete only exact run-ID rows and drop only scratch objects listed in the pre-write manifest; abort on unexpected ownership/counts. Never delete the database. |
| Bounds are enforced | Request count, runtime, response size, timeout, rate limit, or cost risk exceeds approval. Stop immediately, record the last unambiguous operation, and perform only approved reconciliation/cleanup. |
| Secrets and evidence stay private | An exception or driver log could expose URL/token/data. Redact diagnostics, log only aggregate outcomes and hashed target identity, and never persist credentials in repository files or test output. |

## Synthetic test scope

D1-01's offline configuration/adapter portion is implemented and passes with
invented fakes. After the remaining Phase 1A disposition and explicit live
approval, run the still-unverified gates in this order:

1. **D1-01 offline refusal subset PASS; criterion BLOCKED:** missing/wrong/personal targets, malformed URLs, host mismatch, unknown engine, absent opt-in, invalid bounds/run ID, test doubles for real hosts and connector errors fail before or at the intended boundary without outbound access or secret-bearing diagnostics. The Hrana transport's TLS, exact-host, redirect and `base_url` refusals pass on loopback. Least-privilege token scope and the real endpoint's TLS/routing behavior still need authorized preflight evidence, so D1-01 is not closed.
2. A single read-only identity/capability preflight against the exact endpoint: record only engine/server/client versions, hashed target identity, existing object names/counts needed to prove emptiness/isolation, TLS result, and supported limits. Stop if the target is not empty enough for fixed-name migrations and no disposable branch was approved.
3. Apply the unmodified `0001`, `0001a`, `0001b`, `0001c`, `0001d`, `0001e` and `0001f` scripts through the same ordered/checksummed migration runner. Exercise fresh migration, repeat/no-op, checksum refusal, populated `0001`→`0001a`→`0001b`→`0001c`→`0001d`→`0001e`→`0001f` upgrade, insert/replace/delete guard refusal, run-status transition and completion-evidence refusal (including the JSON functions the `0001d` trigger uses), current-selection binding refusal, failed backfill rollback, deferred composite FKs, triggers with recursive triggers on/off, REPLACE prevention, seal mutation prevention, and staged recovery/refusal.
4. Run the repository contract with invented Unicode, large decimal-string IDs, metadata-only and quarantined positions, two owners, replay, rollback, timeout/error injection, and deterministic unknown-commit reconciliation. No real export values may be used.
5. Create one disposable FTS5 table/index set prefixed `cg_p1b_<run_id>_`; test create, parameterized insert, literal query, update, delete, rebuild, and drop. Do not implement Phase 2 search.
6. Record aggregate pass/fail/blocked results, client/engine versions, request/runtime bounds, residue check, and cleanup result. A reviewer other than the implementer decides pass, design change, or blocked.

Read-only credentials are insufficient for steps 3–5 and must be reported as blocked, not passed. Unsupported transactions, constraints/triggers, or FTS5 block the current Turso design; they do not authorize a substitute service.

The installed-client local in-memory portion of D1-02/D1-03 now passes after
the cursor repair (pending independent re-review); their remote/FTS portions
are unrun, so neither criterion is closed.
D1-04 remains **BLOCKED** until live evidence exists, but its offline part
now passes: the Hrana transport enforces deadline, request, response,
routing and uncertainty bounds on loopback. Local safety checks are not
live passes. D1-05 remains **BLOCKED** on authorized
manifest-scoped cleanup/residue evidence. D1-06 remains **BLOCKED** on
independent acceptance and completed gates.

## Safe cleanup procedure

Before the first write, save an ignored local manifest containing the run ID, hashed target identity, the pre-existing object inventory, every planned scratch object, and zero secret values. Use the synthetic owner `phase1b:<run_id>` and collection/run identifiers containing that same UUID.

On a normal or failed run:

1. Stop new writes and resolve every unknown commit outcome by exact run ID.
2. In one transaction where supported, delete only rows owned by `phase1b:<run_id>` through the application parent/owner boundaries; verify cascades, zero matching rows, and foreign-key integrity.
3. Drop only `cg_p1b_<run_id>_*` FTS objects that are listed in the manifest and whose definitions match the test harness. Abort rather than broaden a pattern.
4. Leave the three application migrations and empty application tables in place on the named dev database. Dropping them requires an additional explicit destructive-cleanup approval and proof that the database was empty before this run. Never delete the database itself under Phase 1B.
5. Re-inventory objects and exact run-ID rows, record aggregate zero-residue evidence, revoke the short-lived token, and remove the ignored local manifest/credential material through a recoverable local process.

If isolation, ownership, or commit state cannot be proven, do not issue cleanup SQL. Preserve the manifest, revoke the token, and request manual review.

## Approvals and credentials still required

Before any connection, the owner must provide or explicitly approve all of the following:

- independent Phase 1A reviewer identity, findings, and resolved disposition for the sealing and Windows portability changes;
- the exact approved endpoint/hostname for the confirmed classic-libSQL database, and confirmation whether it is empty/disposable or has an approved database-level scratch branch;
- independent review of the cursor-iteration repair, the four adapter repairs and the Hrana transport (`hrana_http.py`, its loopback tests and the test-only TLS fixtures);
- ~~agreement on the 4 MiB response ceiling and the cross-host `base_url` policy~~: decided on 2026-10-18 (D-30). The 4 MiB cap is approved, and cross-host routing stays blocked (the session stops);
- a short-lived least-privilege database token supplied outside Git/chat/logs, with synthetic SELECT/INSERT/UPDATE/DELETE and the exact CREATE/DROP/trigger/FTS/migration operations approved;
- explicit permission for the live D1-01–D1-05 sequence, the 900-second/200-request (or replacement) bounds, and the cleanup rules above;
- separate destructive approval if application migration tables must be removed rather than retained empty;
- an independent D1-06 compatibility review after execution.

No approval in this list permits real bookmark import, access to `chitragupta-personal`, database creation/deletion, paid AI/X calls, Phase 2 work, deployment, scheduling, staging, commit, or push.
