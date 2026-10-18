# Phase 1B local readiness and dev-only execution plan

Status (2026-10-18, D-47): Phase 1B live D1-01–D1-06 **PASS** after an independent review of the owner-run, synthetic-only `chitragupta-dev` run (165/397 requests, `cleaned`). See [independent D1-06 acceptance review](#independent-d1-06-acceptance-review-2026-10-18-d-47). The D-42 limitation stays unaccepted, and D-45 remains a waiver. The history below is kept as recorded.

Earlier status (2026-10-18): Phase 1A **PASS**; Phase 1B offline **PASS**; Phase 1B live **BLOCKED**. Owner-reported P1-08 evidence records 133 installed tests / 131 passed / two expected skips, eight migrations through `0001g`, synthetic CLI/integrity PASS and validated disposable cleanup PASS. It closes the former artifact blocker alongside the recorded independent D-33/D-34 review and private P1-02 acceptance. No tests were rerun for this documentation reconciliation. See [owner-executed P1-08 and final disposition](phase1a-closure.md#owner-executed-p1-08-and-final-disposition-2026-10-18). Live D1-01–D1-06 require separate approval and evidence; Phase 2 and publication remain unapproved.

Update (2026-10-18, D-36/D-38): the owner-executed D1-01–D1-05 harness is prepared and passes offline. An independent offline review found two defects (FAIL); the D-38 repair fixes them and awaits independent re-review. It has not been run live. See [live harness preparation](#live-harness-preparation-2026-10-18) and [independent review and repair](#independent-review-and-repair-2026-10-18-d-38).

- D-33/D-34 now provide completed-replay capture verification and additive
  `0001g_current_revision_required`; both now pass independent review.
- The approved 4 MiB response cap, blocked cross-host routing and test-only
  synthetic TLS-key decision remain unchanged.
- Live D1-01–D1-06 still require separate exact-target, synthetic-only access
  approval and independent compatibility review. The remote opt-in remains unset;
  no endpoint, credential or Turso access is authorized.

**Current carry-forward after D-32:** Independent D-33/D-34 and private P1-02 acceptance remain PASS. Owner-executed P1-08 now closes Phase 1A. Combined with the recorded independent adapter/transport re-review and 24/24 native/Hrana checks (64/68/68/56 requests, below 200), Phase 1B offline is PASS. Live compatibility remains BLOCKED; no live execution is authorized. See [owner-executed P1-08 and final disposition](phase1a-closure.md#owner-executed-p1-08-and-final-disposition-2026-10-18).

## Readiness result

The Phase 1A sealing implementation is present at `4a877ef`: `0001b_capture_sealing.sql`, shared capture validation in `storage.py`, and `tests/test_staged_integrity.py` cover sealed-set immutability, legacy mismatch refusal, recovery, empty/partial captures, and cleanup races. `0001_import_foundation.sql` and `0001a_observation_integrity.sql` have no diff from the `394701b` baseline.

The initial native-Windows run discovered all 92 tests but finished with 14 passed, 76 errors, and 2 failures. Root causes were separated rather than treated as one application failure: unconditional `os.O_NOFOLLOW` and POSIX mode enforcement were application portability defects; unconditional `os.mkfifo` and locale-default fixture writes were test defects; the byte-limit failure was a consequence of CP-1252 fixture bytes being read by the correctly UTF-8-only importer.

The repair keeps POSIX `O_NOFOLLOW` and `0600` checks unchanged. Windows now atomically creates the database and a newly needed private parent with a protected DACL, rejects broad/inherited database ACLs and final-path reparse points, and accounts only for the current user, SYSTEM, Administrators, the exact AppContainer (when present), and exact logon session used by SQLite's journal. Regressions verify private database/directory creation, refusal of an inherited public file, symlink/reparse refusal where constructible, and rollback-journal ACLs. Fixtures write UTF-8 explicitly; Windows uses a directory as its constructible nonregular input while POSIX retains the FIFO case.

Verified on Windows 11 with Python 3.12.0 and SQLite 3.42.0 after the reparse-test repair: full source-tree suite **95 run, 94 passed, 1 explicitly skipped**; focused sealing/storage/review suite **67 run, 66 passed, 1 explicitly skipped**. The skip records unavailable real symlink construction (Windows error 1314); deterministic reparse-attribute refusal, protected-but-broad DACL refusal, non-AppContainer descriptor construction and rollback-journal privacy all pass. A final unelevated disposable probe confirmed that Developer Mode is not configured/readable, the token has no listed symlink privilege, both symlink variants fail with error 1314, and a junction fails with error 5; cleanup succeeded. All three migrations are unchanged. A subsequent authorized aggregate-only private acceptance closes P1-01/P1-02 with 620 unique identities, 618 text-bearing and 2 metadata-only records, 220 enriched/400 base, zero quarantine, exact replay, unchanged preview DB bytes, complete provenance matches, no duplicate groups or FK violations, integrity `ok`, no socket calls, an unchanged export and completed disposable cleanup. At that earlier build checkpoint, pip 25.0.1 was available but the exact setuptools 80.9.0 artifact was absent from inspected offline caches; no wrong-version wheel build was attempted. The current project-venv review below verifies installed setuptools 80.9.0 and pip 26.2.1, but does not build/test an isolated Windows application wheel or validate a build-lock artifact.

At that earlier checkpoint, the independent-review gate was not satisfied. The false-pass defect was fixed: symlink setup failure became an explicit skip, while deterministic reparse refusal and durable broad-DACL/non-AppContainer cases passed. A prior evidence-led review also verified local rollback-journal privacy, rolled back an invalid combined legacy upgrade, and blocked seven additional seal/REPLACE mutations. It found no confirmed Phase 1A application defect. The owner explicitly accepted the still-unrun real-Windows-reparse and fresh-POSIX-runtime checks for local Phase 1A closure only; P1-07 therefore closes under that recorded risk without claiming either check passed. P1-08 was then blocked because no isolated Windows wheel build/test had been established. The later one-time P1-08 run is recorded below, but it predates the eventual repaired final tree and cannot close that future artifact. `master_handover.md` is a ChatGPT Project Source and is not a repository prerequisite. Phase 1B live execution must not begin before sign-off.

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
3. Apply the complete independently accepted Phase 1A chain through the same ordered/checksummed migration runner. The implemented chain is `0001` through `0001g`; independent acceptance and Phase 1A closure must precede this live step. Exercise fresh migration, repeat/no-op, checksum refusal, populated stepwise upgrade, insert/replace/delete guards, run-status/completion-evidence refusal (including `0001d` JSON functions), current-selection binding and required-current-revision refusal, invalid-legacy rollback, deferred composite FKs, triggers with recursive triggers on/off, seal mutation prevention, staged recovery/refusal and verified completed replay. Do not take `0001g` to the dev target until it passes independent review and receives this separate live approval.
4. Run the repository contract with invented Unicode, large decimal-string IDs, metadata-only and quarantined positions, two owners, replay, rollback, timeout/error injection, and deterministic unknown-commit reconciliation. No real export values may be used.
5. Create one disposable FTS5 table/index set prefixed `cg_p1b_<run_id>_`; test create, parameterized insert, literal query, update, delete, rebuild, and drop. Do not implement Phase 2 search.
6. Record aggregate pass/fail/blocked results, client/engine versions, request/runtime bounds, residue check, and cleanup result. A reviewer other than the implementer decides pass, design change, or blocked.

Read-only credentials are insufficient for steps 3–5 and must be reported as blocked, not passed. Unsupported transactions, constraints/triggers, or FTS5 block the current Turso design; they do not authorize a substitute service.

The installed-client local in-memory portion of D1-02/D1-03 passes for the
current `0001`–`0001g` chain, including the current independent verification.
Shared-contract acceptance and final Phase 1A closure PASS;
the remote/FTS portions are unrun, so neither criterion is closed.
D1-04 remains **BLOCKED** until live evidence exists, but its offline part
now passes: the Hrana transport enforces deadline, request, response,
routing and uncertainty bounds on loopback. Local safety checks are not
live passes. D1-05 remains **BLOCKED** on authorized
manifest-scoped cleanup/residue evidence. D1-06 remains **BLOCKED** on
independent acceptance and completed gates.

## Safe cleanup procedure

Before the first write, save an ignored, private local manifest containing the run ID, hashed target identity, the pre-existing object inventory counts and digest, every planned scratch object, and zero secret values. Use synthetic owners `phase1b:<run_id>:a|b|legacy` and collection/run identifiers containing that same UUID. The harness (`chitragupta.phase1b_live`) implements this procedure.

On a normal or failed run:

1. Stop new writes. If any write session ended uncertain (unknown commit, lost stream, timeout) or was interrupted mid-session, issue no cleanup SQL until a separate read-only `reconcile` session proves the outcome. Reconcile waits a fixed settle allowance after the last possible write activity. It then proves all of the following:
   - only application objects and an all-or-none set of the listed FTS objects exist;
   - the migration ledger is an exact prefix of the eight pinned migrations, and the objects are exactly those that prefix creates;
   - no other owner's rows exist;
   - no transient run status exists, and foreign-key and integrity checks pass.
2. Before its first DELETE, cleanup re-reads that state digest; any change stops it. Then delete only rows owned by the synthetic owners, in one transaction per owner, through the application parent/owner boundaries.
3. Drop only `cg_p1b_<run_id>_*` FTS objects listed in the manifest (matched by exact name). Abort rather than broaden a pattern.
4. Leave the applied migrations (all eight after a successful run, or the reconciled prefix after a failure) and the empty application tables in place on the named dev database. Dropping them requires an additional explicit destructive-cleanup approval and proof that the database was empty before this run. Never delete the database itself under Phase 1B. A partly migrated target is never reset; a later run on it is refused at preflight.
5. Re-inventory objects and exact run-ID rows and record aggregate zero-residue evidence. Revoke the short-lived token. Keep the private manifest uncommitted until the D1-06 review closes, then remove it and any credential material through a recoverable local process.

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


### Offline closure reconciliation (2026-10-18)

Owner-executed P1-08 closes the sole remaining shared-contract closure blocker. **Offline PASS** relies on the existing independent adapter/cursor/transport reviews, D-30 owner decisions, current 24/24 offline evidence and final Phase 1A acceptance. No test was rerun. The installed-wheel native-client skip is explicit; the native project-venv check already passed. **Live D1-01–D1-06 remain BLOCKED**, including target identity, real-engine behavior, remote migration/FTS, bounds, cleanup and independent live sign-off. See [owner-executed P1-08 and final disposition](phase1a-closure.md#owner-executed-p1-08-and-final-disposition-2026-10-18). No credentials or live target were accessed.

### Live harness preparation (2026-10-18)

The owner approved preparing the owner-executed D1-01–D1-05 harness, with
offline verification only. The work is on branch
`phase1b/turso-live-verification` (created by the owner from clean `main` at
`f72fb8b`) and is unstaged.

- No Turso access, credentials, live SQL or installation took place.
- Migrations are unchanged.
- This is implementer and same-session self-review evidence, not
  independent review.

**Code.** `src/chitragupta/phase1b_live.py` is invoked as
`python -m chitragupta.phase1b_live plan|fingerprint|run|reconcile|cleanup`.
The only existing-code change is `LibsqlConnectionAdapter.transport_request_count`, a
read-only property that exposes the transport's exact HTTP request count.

**Design.**

- **Configuration and sessions:** the harness reads only the ten settings in
  the configuration contract above, through `Phase1BConfig`. Each session is a
  fresh `LibsqlRepository`, which means one Hrana stream on the exact host over
  verified TLS. Its config is narrowed to that session's cap, and to at most
  900 s and 200 requests.
- **Target confirmation:** `run`/`reconcile`/`cleanup` require
  `--expect-fingerprint`, which must equal the hashed target identity. A run ID
  can be used only once.
- **Pinned migrations:** before any socket or manifest, and again before every
  session, the local chain must equal the eight pinned names and ledger
  checksums (`0001g` matches [phase1a-closure.md](phase1a-closure.md)).
  Otherwise the harness refuses with `migration_chain_unexpected`.
- **Manifest:** a private manifest is claimed before the first session. It
  holds the run ID, target hash, budgets, inventory counts and digest, every
  planned synthetic owner and scratch object, and the codes and request counts
  of each session. It never contains the URL, host, token or data rows.
  `reconcile` and `cleanup` refuse a manifest or directory that is not private
  (`manifest_not_private`), and refuse one whose recorded spending does not
  equal the sum of its sessions or exceeds the total (`manifest_invalid`).
- **Report:** an aggregate-only report is written for the D1-06 reviewer.
- **Contract comparison:** each contract step first runs on a private local
  SQLite reference. Any remote divergence stops the run (`contract_divergence`).
- **Stopping:** the first failure stops the work. No SQL is sent on a lost or
  uncertain stream, and after a failure the harness never cleans up
  automatically. A completed run cleans up and checks for residue itself.
- **Reconciliation:** after an uncertain stop (`stopped_uncertain`,
  `cleanup_uncertain`) or a write session interrupted mid-run (for example by
  Ctrl+C), `cleanup` refuses with `reconciliation_required` without
  connecting.
  - `reconcile` waits `RECONCILE_SETTLE_SECONDS` (120 s) after the last
    possible write activity. For an interrupted session, that is its start
    plus its deadline.
  - It then runs one read-only session that proves the outcome, as described
    in the safe cleanup procedure, and records a state digest.
  - `cleanup` re-reads that digest before its first DELETE, and any change
    stops it with `reconciliation_stale`.
  - A state that cannot be proven ends in `reconciliation_failed`. Cleanup
    then stays blocked and the owner requests manual review.

Request counts below are with D-40 fail-stop batching and the D-43
one-request session check (the reviewed per-statement counts are in
brackets). A server that closes idle streams only removes close requests
(a full loopback run takes 165–168 requests instead of 175).

| Session (gate) | What it proves | Loopback HTTP requests | Cap |
| --- | --- | --- | --- |
| preflight (D1-01) | FK pragma, server SQLite version, one read-only fail-stop batch, object inventory. Any non-internal object → `target_not_isolated` before any write | 5 [5] | 10 |
| legacy_schema (D1-03) | Applies `0001`–`0001a` and stages a synthetic legacy capture | 12 [38] | 20 |
| upgrade_and_checksum (D1-03) | Populated upgrade through `0001g` (backfill and sealing), repeat no-op, verify, 8-row ledger equals local checksums, altered-checksum refusal with the ledger unchanged | 23 [52] | 40 |
| owner_a / owner_b commit_replay (D1-02) | Commit and exact replay per owner: Unicode, 25-digit decimal IDs, metadata-only and quarantined records | 20 each [70] | 35 each |
| overlap_preview_legacy (D1-02) | Preview, partial-overlap commit, legacy capture finalize and replay | 33 [95] | 55 |
| rollback_and_guards (D1-02/03) | A duplicate-key statement error rolls back. Four guard probes (revision update, sealed-record delete, current-revision clear, completed-run insert) are refused with the owner-scoped digest unchanged | 25 [61] | 40 |
| fts5_probe (D1-03) | Manifest-listed `cg_p1b_<run>_fts`: create, parameterized insert, MATCH, update, delete, `rebuild`, `integrity-check`, drop; no shadow tables remain | 15 | 25 |
| request_cap_probe (D1-04) | With cap 3, the session check and two SELECTs fill the cap and the fourth request is refused locally (`remote_request_limit`) | 3 | 3 |
| reconcile (D1-05) | Only after an uncertain or interrupted write. Read-only proof of scope, exact ledger prefix and matching objects, isolation and consistency; records the state digest | 9 [17] | 15 |
| cleanup (D1-05) | After reconcile, the state digest must be unchanged, else `reconciliation_stale`. Inventory must contain only the application schema and listed scratch objects, else `cleanup_scope_unexpected`. Then owner-scoped run-first erasure (one batch per owner) and a drop of listed FTS objects | 12 (14 with FTS present; 19 after reconcile) [28–44] | 40 |
| residue (D1-05) | Zero owner rows and zero scratch objects; `foreign_key_check` empty; `integrity_check` ok; 8-row ledger kept | 7 | 12 |

**Proposed budget** (enforced in code and persisted after every session;
replaces the reviewed 628 + 208 = 836):

- **Session caps:** about 1.5× the deterministic loopback counts, each at most
  200.
- **Sessions:** 12. Nine work sessions, plus reconcile, cleanup and residue,
  which draw on the reserve.
- **Work budget W:** 263 requests, the sum of the work caps.
- **Cleanup reserve R:** 134 requests, enough for two complete reconcile,
  cleanup and residue attempts (2 × (15 + 40 + 12)). Work sessions can never
  draw on it.
- **Total T:** 397 HTTP requests per run.
- **Longest transaction:** 9 requests (45 before batching).
- **Work wall clock:** 1800 s. Each session is also limited to 900 s.
- **Charging:** the full cap is charged before connecting, then reconciled to
  the exact count. A session with an unknown count stays charged at its full
  cap.
- **Expected spend:** about 156 work requests and about 19 cleanup requests on
  an empty target.

**Offline evidence.** All commands used the project `.venv` (Python 3.12.0,
SQLite 3.42.0), `PYTHONPATH=src` and `-B`.

- **Focused:** `tests.test_phase1b_live`, 12/12 in three consecutive runs
  after the repair below (8/8 before it).
- **Transport and adapter:** `tests.test_hrana_http tests.test_libsql_compat`,
  24/24.
- **Full suite:** 145 run, 144 pass, 1 skip (the existing symlink fixture,
  Windows error 1314).
- **Hygiene:** `git diff --check` is clean.

The focused tests cover:

- a full run over the TLS loopback server, with every cap and budget respected
  and no token, host or `libsql://` in the manifest, report or output;
- non-empty targets (a foreign table, or a migrated schema with a foreign
  owner's rows), refused with only PRAGMA/SELECT and an unchanged server dump;
- reserve protection;
- a mid-commit stream loss, which stops the run as `stopped_uncertain` with no
  further requests. `cleanup` and an early `reconcile` then refuse without
  connecting; after reconcile, cleanup removes the residue;
- a stream lost during the stepwise upgrade. Reconcile fails closed on a
  foreign owner's row or on a later migration's object without its ledger
  row, and then passes on the exact 2-row prefix. A write after the proof
  stops cleanup (`reconciliation_stale`) with only read-only SQL sent;
- Ctrl+C after the legacy commit. The interrupted session is reconciled at
  the 2-row prefix and cleaned; the partly migrated schema stays, and a new
  run refuses it (`target_not_isolated`);
- a non-private manifest, and one that under-reports spending, both refused
  before any socket;
- an altered migration, refused before any socket by all three commands, and
  an edit after preflight, refused before the next session connects;
- a certain, statement-level stop after the FTS table exists. An unlisted
  scratch object then aborts cleanup with no DELETE/DROP, while foreign rows
  stay byte-identical;
- fingerprint mismatch and run-ID reuse, refused before any socket;
- injected transports, refused for non-`.invalid` hosts.

One credential-boundary note: during development, a single CLI smoke test of
`fingerprint` read the `CHITRAGUPTA_*` names from the developer shell. The
opt-in was unset, so it refused with `remote_not_authorized` and displayed or
stored no value.

**Limitations.**

- **Guard probes compare state only:** server error text is not visible
  through the transport. A local test maps each probe to its trigger, but only
  on SQLite.
- **Not probed:** a deferred-FK violation at COMMIT, because any COMMIT failure
  is terminal commit-unknown by design.
- **Not induced live:** timeout and unknown commit, which are offline-proven
  only.
- **Platform objects:** server-internal objects not prefixed `sqlite_` make
  preflight refuse, failing closed.
- **No second run on the same target:** a successful run leaves the migrated,
  empty application tables and the ledger in place, so a second run is refused
  with `target_not_isolated`. This also applies after **any** failure once
  `legacy_schema` has committed: the target keeps its reconciled ledger prefix
  (for example `0001`–`0001a`) and is never reset. A retry needs separate
  destructive approval or another disposable database.
- **Open server transactions:** after an uncertain stop, an open server
  transaction can block cleanup until its stream expires. Cleanup's `BEGIN`
  then fails as uncertain, and the owner reconciles and retries from the
  reserve.
- **Settle allowance:** the 120 s wait before reconcile is an assumption about
  server stream and request expiry, not live-verified. The digest re-check
  before the first DELETE narrows, but cannot exclude, a write that lands
  after the residue check.
- **Interactive-transaction duration (reduced by D-40, still unverified
  live):** before batching, the longest transactions were the two owner
  commits at 45 sequential HTTP requests. With D-40 fail-stop batching the
  longest is 9 requests. Each request still opens a fresh TCP+TLS connection.
  Current Turso documentation states a 5 s transaction limit, so 9 requests
  need about 0.55 s or less per request. If the server ends a transaction,
  later batch steps are skipped (never autocommitted), the run stops as
  `stopped_uncertain`, and the target is consumed as described above.
  - The limit and the real per-request latency are not verified offline.
  - Preflight's `elapsed_seconds / requests` in the report gives a latency
    estimate before any write, but the harness does not stop on it.
- **Not provable by the harness:** token least-privilege scope and the
  backup/recovery options need owner attestation for D1-01 and D1-04.

**Owner execution procedure.** Run this only after the approvals below.

1. Open a **new** PowerShell 7 window used only for this run. Run
   `Set-PSReadLineOption -HistorySaveStyle SaveNothing`, then:

   ```powershell
   Set-Location C:\task\chitragupta
   $env:PYTHONPATH = 'src'
   $env:PYTHONDONTWRITEBYTECODE = '1'
   ```

2. Review the plan with
   `& 'C:\task\chitragupta\.venv\Scripts\python.exe' -B -m chitragupta.phase1b_live plan`.
3. Set the non-secret selectors in this window:
   - `CHITRAGUPTA_DB_ENV=dev`
   - `CHITRAGUPTA_TURSO_DATABASE_NAME=chitragupta-dev`
   - `CHITRAGUPTA_TURSO_ENGINE=libsql`
   - `CHITRAGUPTA_PHASE1B_ALLOW_REMOTE=YES_PHASE1B_DEV_ONLY`
   - `CHITRAGUPTA_PHASE1B_MAX_SECONDS=900`
   - `CHITRAGUPTA_PHASE1B_MAX_REQUESTS=200`
   - `CHITRAGUPTA_PHASE1B_RUN_ID=([guid]::NewGuid().ToString())`

   Enter the URL, the expected host and the token without echoing them, for
   example:

   ```powershell
   $env:CHITRAGUPTA_TURSO_AUTH_TOKEN = [Net.NetworkCredential]::new('', (Read-Host 'token' -AsSecureString)).Password
   ```

4. Compute the fingerprint independently from the dashboard host. Do not use
   `$host`, which is reserved in PowerShell:

   ```powershell
   [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData([Text.Encoding]::UTF8.GetBytes("libsql`0chitragupta-dev`0$approvedHost"))).ToLower()
   ```

   Then run `... -m chitragupta.phase1b_live fingerprint`. Both values must be
   equal.
5. Run:

   ```powershell
   & 'C:\task\chitragupta\.venv\Scripts\python.exe' -B -m chitragupta.phase1b_live run --manifest-dir 'C:\task\chitragupta\private\phase1b-live' --expect-fingerprint <hex>
   ```

   Exit code 0 means the state is `cleaned`. `/private/` is gitignored.
6. If the run exits 2, read the `state` in the manifest and keep the same
   `RUN_ID`:
   - `stopped` or `cleanup_failed`: rerun with `cleanup` in place of `run`.
   - `stopped_uncertain` or `cleanup_uncertain` (or a Ctrl+C during the run):
     run `reconcile` first. If it refuses with `reconciliation_not_settled`,
     wait and retry. After it exits 0 (state `reconciled`), run `cleanup`.
   - `reconciliation_failed`, or `reconciliation_stale` from cleanup: run
     `reconcile` once more. If it fails again, stop: issue no SQL, revoke the
     token and request manual review.
   - `preflight_refused`: no cleanup is needed; stop and report it.
   - Any state with `writes_started: false` (a read-only preflight failure,
     such as the D-43 `remote_stream_lost`): nothing was written, so
     `reconcile` and `cleanup` refuse as not required. Report the code; a new
     attempt needs a new `RUN_ID`.
7. Remove the settings with `Remove-Item Env:CHITRAGUPTA_*`, close the window
   and revoke the token.
8. Give only `phase1b-<run_id>-report.json` to the D1-06 reviewer. Keep the
   manifest private and uncommitted.

**Still required before execution:**

- the owner's explicit live approval for this exact target, this sequence,
  synthetic data only, and these bounds: 200 requests and 900 s per session;
  12 sessions; 397 requests (263 work + 134 reserve) and 1800 s of work per
  run; a 120 s reconcile settle allowance;
- an owner decision on the residual 5 s transaction risk at up to 9 requests
  per transaction (D-40; previously 28–45, see the D-38 re-review below);
- ~~independent review of the D-40 batching change~~: PASS on 2026-10-18
  (D-42);
- independent review of the D-43 stream-closure repair below;
- acceptance that any failure after `legacy_schema` consumes the dev target
  (no reset; a retry needs separate destructive approval or another database);
- confirmation that `chitragupta-dev` is empty, or acceptance that preflight
  will refuse it;
- a short-lived read-write token scoped to `chitragupta-dev` only (a read-only
  token blocks D1-02–D1-05), with its scope attested by the owner;
- acceptance that the migrated, empty schema and ledger stay on the dev
  database;
- ~~independent re-review of the D-38 repair~~: done on 2026-10-18. Both
  repairs PASS; see the re-review below.

### Independent review and repair (2026-10-18, D-38)

**Independent review.** An offline review by a separate Claude Code session,
which did not implement the harness, found the harness **FAIL** for live
readiness. The owner decides whether that reviewer satisfies the gate's
independence requirement.

- **Defect 1 (medium): migration content was not pinned.** Only the count and
  the last name were checked. A locally edited `0001g` was applied to the
  target and the run still ended `cleaned`.
- **Defect 2 (medium): cleanup ran without reconciliation.** It sent DELETEs
  directly after `stopped_uncertain`, contrary to the safe cleanup procedure.
- **Low:** D-36/D-37 did not render as table rows, and the cleanup procedure
  was stale.

**Repair** (approved scope; same-session implementer self-review):

- the pinned chain;
- the `reconcile` command and session, with the cleanup gate and digest
  re-check;
- tracking of interrupted write sessions;
- manifest privacy and spending checks;
- the corrected docs.

No migration changed.

**Failing-before evidence.**

- **Pre-fix code (reproduced during the review):** defect 1, and the original
  stream-loss test, in which cleanup succeeded straight after
  `stopped_uncertain`.
- **Restored pre-fix behaviors:** the pre-fix file was untracked and is now
  edited. Restoring each old behavior in place makes the new regressions fail:
  - an unpinned chain: 1/1 fails;
  - cleanup ignoring uncertainty: 2/2 fail;
  - interrupts not tracked: 1/1 fails;
  - an unchecked manifest: 1/1 fails;
  - no digest re-check: 1/1 fails.

**Passing-after evidence.** All twelve focused tests and the full suite pass,
as listed under offline evidence above.

**Not changed (out of scope).** These remain review risks:

- the host fingerprint is an unsalted hash;
- the guard hook allows wrapper forms;
- server identity is still owner-attested.

The live run now needs the updated bounds above and an independent
re-review.

### Independent re-review of D-38 (2026-10-18)

**Result: both repairs PASS. Live readiness BLOCKED.** No confirmed defect
remains, but owner approvals are outstanding, including a decision on the
documented 5 s transaction limit.

**Reviewer.** A fresh Claude Code session that implemented neither D-36 nor
D-38. This is independent under D-30.

**Scope.** Offline only. No credentials, Turso connection, live SQL, install,
code change or Git change. The tree was at `f72fb8b` with the unstaged D-36/D-38
work and was unchanged before the review.

**Commands.** All used the project `.venv` (Python 3.12.0) with
`PYTHONPATH=src`, `PYTHONDONTWRITEBYTECODE=1` and `-B`.

- **Focused:** `-m unittest tests.test_phase1b_live -v` ran 12 tests, 12
  passed.
- **Full:** `-m unittest discover -q` ran 145 tests: 144 passed, 0 failed,
  0 errors and 1 skip (the existing symlink fixture).
- **Scratch probes** (outside the repository, mock-only, loopback only): the
  mutations and the transaction census below.

| Criterion | Status | Evidence |
| --- | --- | --- |
| Exact eight-migration pin before remote connection | PASS | The eight names and checksums were recomputed from the file bytes and from the `HEAD` blobs. All match `APPROVED_MIGRATIONS`, and `0001g` matches [phase1a-closure.md](phase1a-closure.md). `_check_target` checks the chain before the manifest or any socket for `run`/`reconcile`/`cleanup`, and `_Run.session` checks it again before each connection. Restoring the old count-and-last-name check makes the regression fail. |
| Fail-closed cleanup after uncertain or interrupted writes | PASS | Transport failures end in terminal `remote_*` codes, which count as uncertain. `remote_operation_failed` comes only from an authoritative server error reply. A rollback after a server-side abort becomes `remote_rollback_unknown`. An interrupted write session stays `started` and counts as pending. Disabling the uncertainty gate (4 failures and 1 error across 3 tests, including subtests) or the interrupt tracking makes the regressions fail. |
| Read-only reconciliation | PASS | `_target_state` sends only `SELECT`/`PRAGMA`, and the regressions check every request. Reconcile refuses before connecting until the settle time has passed, and removing that wait is caught. |
| Stale-state refusal | PASS | Cleanup re-reads the full state digest (objects, ledger rows, owner rows) on its own stream before any DELETE. Skipping that re-check is caught. A foreign write ends in `reconciliation_isolation_lost` instead. The documented residual remains: a write that lands after the re-check. |
| Manifest privacy | PASS (Windows) | Non-private manifests are refused before any socket; disabling that check is caught. The manifest and report contain no URL, host or token. The POSIX branch was not run on this platform. |
| Request accounting | PASS | The transport counts each request before sending it, including `close`. The full cap is charged before connecting. Every loopback scenario ends with recorded spending equal to the requests the server received. Disabling the spending check is caught. |
| Cleanup scope | PASS | Erasure is limited to the synthetic owners. Listed FTS objects are dropped by exact name, and any unlisted object aborts cleanup before any DELETE or DROP. Foreign rows stay byte-identical. |
| 836-request ceiling and 120 s wait | Supported; owner approval needed | See the bounds assessment below. |
| Interactive-transaction duration | BLOCKED (owner decision) | See the bounds assessment below. |

**Bounds assessment.**

- **836 requests:** consistent with the code. `Plan` requires R ≥ 2 × (26 +
  66 + 12) and W = Σ work caps = 628. Measured spend is about 410 work and 36
  cleanup requests, a margin of about 1.5×.
  - Cleanup and reconcile request counts depend on the fixed statement list,
    not on the number of rows.
  - This is a safety ceiling. Billing was not assessed.
- **120 s settle:** supported by current sources.
  - Turso's [HTTP reference](https://docs.turso.tech/sdk/http/reference) says
    idle connections close after 10 s.
  - [`libsql-server` `stream.rs`](https://github.com/tursodatabase/libsql/blob/main/libsql-server/src/hrana/http/stream.rs)
    on `main` sets `EXPIRATION` to 10 s, reset by each request. A stream is
    not expired while a request holds it. With an empty expiry queue the
    pump next checks after 60 s. If a new stream does not wake it sooner,
    expiry may take about 70 s, still within 120 s.
  - Dropping the connection ends any open SQLite transaction. That is an
    inference from SQLite semantics; the source does not state it.
  - Residual: the deployed Turso Cloud version and configuration, and how
    long the server may keep executing a request, are not verifiable offline.
- **Transaction duration (correction):** the D-36/D-38 docs named the
  stepwise upgrade as the 45-request transaction. The census of all 24
  transactions in a full loopback run shows otherwise:
  - the two owner commits take 45 requests each; the overlap and legacy
    commits take 29 and 32;
  - the upgrade migration takes 35 and the legacy migration 28.
- **Current documented behavior:** Turso's
  [TypeScript reference](https://docs.turso.tech/sdk/ts/reference) states that
  interactive transactions lock writes "with a 5-second timeout". The HTTP
  reference says transactions have "a 5 seconds window to complete".
  `libsql-server` `main` defines `TXN_TIMEOUT` as 5 s.
- **Historical or unconfirmed:** [libsql #925](https://github.com/tursodatabase/libsql/issues/925)
  (January 2024, still open) describes enforcement by lock stealing. A long
  transaction is timed out only when another writer waits, so an uncontended
  one may run longer. This review did not confirm how Turso Cloud enforces the
  limit today.
- **Exposure:** each request opens a new TCP+TLS connection, so it costs at
  least three round trips. At 0.1 s per request the longest transaction takes
  about 4.5 s. At 0.2 s per request, 6 of the 24 transactions exceed 5 s.
- **If a transaction times out:** the run fails closed. The server's abort
  makes ROLLBACK fail, the state becomes `stopped_uncertain`, and reconcile
  proves the earlier prefix. But once `legacy_schema` has committed, the
  target is consumed.
- **Beyond this harness:** commit transactions grow with the number of
  records, so a real import over this transport would exceed both 5 s and
  the 200-request session cap. That is a D1-06 and architecture input, not a
  harness defect.

**Findings.**

- **Confirmed defects:** none in code.
- **Low (documentation):** the attribution of the longest transaction was
  wrong. It is corrected under Limitations and Still required.
- **Missing verification:**
  - live transaction-limit behavior and real per-request latency, which need
    authorized execution;
  - the POSIX manifest-privacy branch.
- **Known risks, outside this review's scope:** the unsalted fingerprint, the
  owner-attested server identity, and the guard hook's wrapper forms.

**Before execution.** The owner must either explicitly accept the 5 s risk,
which on a failure consumes the target, or separately approve a narrow change.
One example is stopping after preflight, before any write, when the measured
per-request latency × 45 would exceed about 4 s. This review does not make or
propose a redesign. The other approvals under "Still required before
execution" are unchanged.

### Fail-stop Hrana transactional batching (2026-10-18, D-40)

**Result: implemented and verified offline; self-review only.** The owner
approved one bounded implementation cycle. No credentials, Turso access, live
SQL, real import, installation, migration change or Git change took place.

**Problem.** Each statement was one HTTP request inside its transaction.
Finalization took 8 + 12 × items requests, so the harness's longest
transaction was 45 requests and a 620-item import would need about 7,450.
That cannot fit Turso's documented 5 s window.

**Design.**

- **Transactions stay interactive.** `BEGIN IMMEDIATE`, `COMMIT` and
  `ROLLBACK` remain separate `execute` requests, so the commit-unknown boundary
  is unchanged. Batches never carry transaction control.
- **Fail-stop batches.** The statements in between travel as Hrana 3 `batch`
  requests. Each step runs only if the previous one succeeded and, inside a
  transaction, only while it is still open (`not is_autocommit`). Plain
  multi-request pipelines are never sent, because the server runs every
  request in them even after an error.
- **Read, plan, write.** Each transaction reads its lookups up front under the
  write lock (in bounded batches), plans in Python, then sends the original write
  statements in their original order. Ids assigned earlier in the same
  finalization are tracked in memory, which is exactly what the old
  in-transaction SELECTs returned. Native SQLite runs the same statement lists
  one by one, so the Phase 1A suite validates the logic.
- **Unchanged semantics.** Staging, sealing, finalization and replay remain
  separate atomic transactions. The seal is still written only after the
  stored capture is read back and checked, and finalization is all-or-nothing.
  Migrations are byte-identical. Consecutive migrations share one batch, which
  is flushed where the backfill, sealing or `0001g` check needs results.
- **Bounds for large imports.** Each request is at most 1 MiB (exact encoded
  size) and 500 steps; responses keep the 4 MiB cap.
  - Capture rows are read in ordered windows of about 1 MiB of expected
    stored bytes, taken from the envelope (256-row pages without one).
  - The last window is unbounded, so a row past the declared count is still
    read and refused (D-33).
  - State lookups are grouped so that the expected stored state per batch
    stays under 2 MiB. The estimate comes from the incoming items and is
    doubled for JSON escaping.
  - Only `SELECT` may be batched outside a transaction. Writes, including a
    writing `PRAGMA`, are refused there (`batch_requires_transaction`).

**Failure classification.**

| Batch outcome | Classification |
| --- | --- |
| A step fails (server reply received) | Certain: later steps were skipped; Repository sends `ROLLBACK` |
| Steps skipped without an error inside a transaction | Terminal `remote_transaction_unknown`; no `ROLLBACK`, retry or close |
| Lost reply, transport failure or deadline | Terminal `remote_transaction_unknown` inside a transaction |
| Request-level error | Terminal `remote_batch_rejected` |
| Malformed `BatchResult` | Terminal `remote_protocol_error` |
| Oversized step, transaction control, or a write outside a transaction | Refused before sending |

**Harness.** Preflight now sends one read-only two-step batch, so a server
that rejects batches fails before any write. Owner digests, legacy setup and
per-owner erasure use batches. Caps were re-derived (see the table above):
W = 263, R = 134, T = 397; the longest transaction is 9 requests.

**Evidence** (project `.venv`, Python 3.12.0, SQLite 3.42.0,
`PYTHONPATH=src`, `-B`):

- **Baseline before the change:** full suite 145 run, 144 pass, 1 skip.
- **New regressions:** `tests.test_hrana_batch`, 10/10. They cover:
  - a 300-record, multi-MiB import that matches native SQLite exactly: 54
    requests for 3,394 statements, longest transaction 14 requests, every
    request within 1 MiB and 500 steps, every in-transaction step guarded;
  - preview and re-import of records with 200 KB bodies, matching native
    SQLite (self-review D1);
  - a failed step mid-batch, rolled back with a certain `ROLLBACK`, then
    resumed;
  - the server ending the transaction before the second staging batch or the
    finalization batch, and a lost finalization reply. Each is terminal, sends
    nothing more, persists nothing partial, and a new session resumes;
  - the write lock held across batches: another writer is locked out, and
    readers see nothing before `COMMIT`;
  - malformed, rejected and skipped replies;
  - scope, size and budget refusals before sending;
  - legacy row paging and windowed replay, which refuse a forged row past the
    declared count.
- **Existing suites:** storage, staged-integrity, review-fixes, adapter,
  transport and harness all pass. Harness 12/12 with the new caps.
- **Full suite:** 155 run, 154 pass, 0 fail, 0 error, 1 skip (the existing
  symlink fixture). `git diff --check` is clean.
- **Mutation probes** (scratch, mock-only): each of these is caught by a
  regression:
  - removing the `is_autocommit` guard;
  - removing the `ok` chain;
  - treating skipped steps as success;
  - ignoring the byte budget;
  - allowing writes outside a transaction;
  - forgetting ids assigned within one finalization;
  - bounding the last capture window;
  - removing the state-read grouping;
  - whitespace-split keyword parsing;
  - committing on failure.
- **Native suites with one-row windows and pages:** 81 run, 0 failures.
- **Self-review** (reviewer subagent of this session, not independent) found
  three issues, all fixed:
  - **D1, medium.** State reads were cut only by step count, so a re-import of
    large bodies exceeded the 4 MiB response cap and could never finalize
    remotely. Reproduced, then fixed with byte-bounded groups and a
    regression.
  - **D2, low.** `sql_command("COMMIT--x")` misread the keyword, and a
    `PRAGMA` counted as a read. Fixed by matching letters only and batching
    only `SELECT` outside a transaction.
  - **Observation.** `_after_record` fired before any write, so two older
    rollback tests no longer exercised a real rollback. It now fires after the
    write batch and before `COMMIT`, and both tests catch a commit-on-failure
    mutation.

**Residual risks.**

- **Live batch support is unverified.** Preflight proves `batch` read-only.
  The `is_autocommit` condition is first used inside the first write
  transaction; a rejection there stops before any `COMMIT`.
- **The 5 s window is reduced, not removed.** The harness needs at most 9
  requests per transaction. Large imports need about one request per MiB
  written or read, plus one per 500 state lookups. At high latency, if the
  limit is enforced, a large import fails closed and its staging stays
  resumable.
- **Response estimates.** Groups and windows use expected sizes derived from
  the incoming export. A stored state or capture row far larger than its
  incoming counterpart (more than about 2×), or a single row over 4 MiB,
  fails closed with no write. During preview this is
  `remote_response_too_large`; inside a staging or finalization transaction
  it is terminal `remote_transaction_unknown`. The staged run is kept, but
  resuming it hits the same limit, so that import cannot finalize remotely
  (reproduced by D-42 with invented records; not a regression within the
  200-request session bound, where HEAD failed earlier).
- **Review status.** Independent review PASS (D-42, below).

### Independent review of D-40 (2026-10-18, D-42)

**Result: PASS (offline).** A fresh Claude Code session reviewed the D-40 diff
before implementing anything. It could not resume the D-39 reviewer's context.

- **Criteria, all PASS:** fail-stop batches; the `is_autocommit` guard; separate
  `BEGIN`/`COMMIT`/`ROLLBACK`; atomicity across batches; owner isolation;
  replay and provenance; finalization equivalence; response bounds (fail
  closed); uncertain commits; the 397-request budget. Unauthorized targets and
  unexpected migrations were refused before any transport or manifest
  (9 probes).
- **Evidence:** focused 22/22; full suite 155 run, 154 pass, 1 skip. 14 of 15
  independent mutations were caught. The survivor removed a redundant
  post-batch deadline check.
- **Findings:** no confirmed defect. One residual risk is unaccepted: a
  re-import whose incoming items are much smaller than the stored state fails
  closed and never finalizes remotely (see above).
- **Independence for later changes:** this session then implemented D-43, so
  it cannot review D-43.

### Live D1-01 stream closure and repair (2026-10-18, D-43)

**Owner-reported live result (redacted, from chat only):** a live attempt
stopped in the read-only D1-01 preflight with `remote_stream_lost`
after 2 HTTP requests. No write session started, so reconcile and cleanup do
not apply. No manifest, credential or live access was used for this analysis.

**Diagnosis.** Only one response sequence produces that exact signature,
reproduced offline. Reply 2 (`PRAGMA foreign_keys`) was a complete,
authoritative reply with valid results and `baton: null`. The transport then
refused the third request locally. The other candidates give different
results:

| Candidate | Result |
| --- | --- |
| Null baton on reply 1 | Stops after 1 request |
| 400 "stream expired" | `remote_http_status` |
| Statement error | `remote_operation_failed` |
| Foreign `base_url` | `remote_routing_refused` |

- **The spec allows it.** The Hrana 3 spec says a null response baton means
  the server closed the stream, and a request with a null baton opens a new
  one. Open-source libsql-server closes a stream only on an explicit `close`.
- **Turso differs.** Third-party reports (not official) say Turso Cloud
  returns null batons on most autocommit replies, keeps the baton inside
  `BEGIN` and drops it after `COMMIT`. The live trace fits: reply 1 kept its
  baton and reply 2 did not.
- **Classification.** This is supported server closure, not a server fault.
  The client's single-stream assumption was incompatible with it and failed
  closed. Turso's exact closure rule is still unconfirmed.

**Why the naive fix is unsafe.** `foreign_keys` is per connection. Simply
continuing on a new stream would let writes run with foreign keys off.

**Repair** (`hrana_http.py`, `libsql_compat.py`, `phase1b_live.py`):

- **Where closure is accepted.** Only after an authoritative reply, and only
  when the client holds no transaction afterwards:
  - autocommit statements and read batches;
  - a completed `COMMIT` or `ROLLBACK`.
- **Where it stays terminal.** Inside a transaction, including the `BEGIN`
  reply, and after other transaction control (`SAVEPOINT`, `END`).
  `HranaHttpConnection.execute` keeps fail-closed as its default.
- **New stream.** It opens with a null baton on the pinned origin, with the
  same TLS, host, token, request budget and deadline. Nothing is resent.
- **Each `BEGIN`.** It is one fixed fail-stop batch on the transaction's own
  stream: `PRAGMA foreign_keys = ON`, then `BEGIN`, then a read of
  `foreign_keys`. Any value other than 1 gives `ROLLBACK` before any write,
  and the session stops with `foreign_keys_unavailable`. General batches still
  refuse transaction control.
- **Session check.** One request on one stream (`foreign_keys()`), so every
  session uses one request fewer. The request-cap probe now sends two SELECTs
  before the refused third. Caps and the 397-request budget are unchanged.
- **Evidence for D1-06.** The manifest records `server_stream_closures` per
  session.

**Evidence** (`.venv`, Python 3.12.0, SQLite 3.42.0):

- **Reproduction:** a loopback null baton on reply 2 gives exactly
  `remote_stream_lost` with 2 requests and `writes_started: false`.
- **New regressions (4):**
  - full harness runs, closing on the second reply (the live sequence) and on
    every autocommit reply: every gate passes within the caps, accounting is
    exact and there is no residue;
  - a transaction on a replaced stream enforces foreign keys;
  - closure on the `BEGIN` reply, inside a transaction or after `SAVEPOINT` is
    terminal, sends nothing more and persists nothing;
  - a stream that cannot enable foreign keys gets `ROLLBACK`, writes nothing
    and stops.
- **Mutations:** five of five caught.
  - Closure always fatal (the old behaviour) fails all four regressions.
  - Also caught: closure followed inside a transaction, no foreign-key setup
    or check, no value check, and closure followed after `SAVEPOINT`.
- **Updated tests:** five existing tests changed for the new `BEGIN` shape
  and the one-request session check. Transaction-finding helpers now
  recognise the `BEGIN` batch instead of passing vacuously.
- **Full suite:** 159 run, 158 pass, 0 fail, 0 error, 1 skip. `git diff
  --check` is clean and migrations are unchanged.

**Residual live risks:**

- whether Turso accepts `BEGIN` and `PRAGMA` inside a batch, and keeps the
  baton inside a transaction (if not, the session fails closed:
  `remote_transaction_unknown`, then reconcile);
- whether Turso evaluates closure per pipeline;
- autocommit statements carry no foreign-key guarantee on a replaced stream.
  Only the harness FTS probe and scratch drops use them, on FK-free objects;
  every Repository write is transactional.

**Review status.** Independent review returned FAIL for one low-severity
defect (D43-R1, below). It is repaired with self-review only. The owner waived
the independent re-check for the next bounded dev-only live test only (D-45).

### Independent review of D-43 and R1 repair (2026-10-18, D-44)

**Independent review: FAIL (one low defect).** A fresh Claude Code session
that authored none of D-36 to D-43 reviewed the diff before changing anything.

- **Verified:**
  - Closure is followed only outside a transaction and is terminal inside one.
  - The `foreign_keys` set, `BEGIN` and read form one batch on one stream.
  - A failed step or COMMIT error followed by closure ends as rollback- or
    commit-unknown, with nothing sent afterwards.
  - Every Repository write is transactional.
  - The 397-request budget still holds, and closure never adds requests.
- **Evidence:** focused 50/50; full suite 159 run, 158 pass, 1 skip. Eight
  scratch loopback probes. Of 13 independent mutations, 9 were caught; the 4
  survivors are coverage gaps, not code defects.
- **D43-R1 (low).** The adapter treated `ROLLBACK TO` as transaction
  completion. Server closure on its reply was therefore followed while the
  transaction was still open, and the next write ran on a new stream in
  autocommit and persisted. The same classification cleared
  `in_transaction` and let `ROLLBACK TO` take the slot reserved for the final
  `ROLLBACK`. Neither Repository nor the harness issues `SAVEPOINT` or
  `ROLLBACK TO`, and `batch()` refuses transaction control, so no current
  caller can reach it.

**Repair (`libsql_compat.py`; implemented by the reviewing session).** Only a
plain `COMMIT` or `ROLLBACK`, optionally followed by `TRANSACTION`, now ends a
transaction. That one classification drives stream closure, `in_transaction`
tracking and the reserved slot. Any other spelling, `ROLLBACK TO` included,
keeps the transaction open, which fails closed. Failure codes are unchanged:
a failed `ROLLBACK TO` is still terminal `remote_rollback_unknown`.

**Evidence** (`.venv`, Python 3.12.0, SQLite 3.42.0, `PYTHONPATH=src`, `-B`):

- **Regression** `test_rollback_to_savepoint_keeps_the_transaction_open`
  failed in both subtests before the repair:
  - closure after `ROLLBACK TO` sent the next INSERT on a new stream
    (`remote_operation_failed` instead of `remote_transaction_unknown`);
  - with a 5-request cap, `ROLLBACK TO` took the last request, so the final
    `ROLLBACK` was never sent.

  It passes after the repair: the session ends as terminal
  `remote_transaction_unknown`, nothing is sent after `ROLLBACK TO` and
  nothing persists, and under the cap the final `ROLLBACK` is sent as request
  5 of 5.
- **Affected suites** (libsql_compat, hrana_http, hrana_batch, phase1b_live,
  storage, review_fixes, staged_integrity): 132 run, 131 pass, 0 fail,
  0 error, 1 skip.
- **Full suite:** 160 run, 159 pass, 0 fail, 0 error, 1 skip (the existing
  symlink fixture). `git diff --check` is clean and migrations are unchanged.

**Review status.** The R1 repair has self-review only. The reviewing session
implemented it, so under D-41 it can no longer review this change. Its later
re-run of the original R1 reproduction (now terminal
`remote_transaction_unknown`, nothing sent, nothing persisted) and of the
focused tests (18 run, 18 pass) is also self-review. Its verdict was BLOCKED
on independence, not PASS.

### Owner waiver of the independent R1 re-check (2026-10-18, D-45)

The owner explicitly waived the independent re-check of the D-44 R1 repair.
The waiver covers the next bounded, synthetic-only Phase 1B test against
`chitragupta-dev`, and nothing else.

- **Recorded status:**
  - D-44 developer regression and self-review: PASS.
  - Independent D-44 re-check: WAIVED by the owner. It did not pass
    independently, and no independent reviewer has verified the R1 repair.
- **Scope of the waiver:**
  - It applies only to this dev-only live-test gate.
  - It is not an independent pass, and it does not extend to a later live
    attempt, Phase 1B acceptance, the D1-06 review, publication or Phase 2.
  - It grants no live access, credentials, cleanup authority or
    `chitragupta-personal` access.
  - The other approvals listed under "Still required before execution" stay
    open: exact target, scoped short-lived token, a new `RUN_ID`, the
    397-request budget, the 120 s settle wait, the 5 s transaction-limit risk,
    and target consumption after `legacy_schema`.
- **Still unverified:**
  - Phase 1B live compatibility (D1-01 to D1-05).
  - The independent D1-06 review.
- **Unresolved risks are kept, not accepted by this waiver:**
  - the D-42 limitation: a re-import much smaller than the stored state fails
    closed and never finalizes remotely;
  - the D-43 live-only unknowns: Turso's closure rule, `BEGIN`/`PRAGMA` inside
    a batch, and closure after an error inside a transaction;
  - the 5 s transaction limit;
  - the D-44 mutation survivors, which are coverage gaps.

### D1-06 acceptance checkpoint attempt (2026-10-18, D-46)

**Result: BLOCKED.** The live evidence is consistent with D1-01–D1-05, and no
defect was found. Acceptance is blocked only by reviewer independence and two
owner attestations. This review is self-review: the session implemented the
D-44 R1 repair, so it is not independent for D1-06 (AGENTS.md rule 8, D-41).
The D-45 waiver does not cover D1-06.

**Evidence read:** the owner's private manifest and report for `RUN_ID`
91662675-b07c-46c4-9d6b-e635ebcb4000, kept outside the repository. Only
aggregates are recorded here. No Turso access or credentials were used.

- **Run:** `state: cleaned`, `reconciliation_required: false`, all 11
  executed sessions `passed`. The conditional `reconcile` session was not
  needed. The manifest and report agree.
- **Accounting:** 165/397 requests. Work used 148 of 263 (4 + 11 + 22 + 19
  + 19 + 32 + 24 + 14 + 3) and cleanup 17 of 134 (11 + 6). Every session
  stayed within its cap, and all counts are exact (`requests_known`). Each
  count is one below the offline loopback figure, except the cap-filled
  probe: the server closed its streams (3 to 14 closures per session), so no
  close request was sent. No transaction lost its stream. The run took about
  24 s in total.
- **D1-01:**
  - Target classified `empty` (0 objects).
  - `foreign_keys` on; the fail-stop batch accepted; server SQLite 3.47.0.
  - The target fingerprint matched the owner-supplied expectation before
    connecting (enforced by the harness, not re-derived here).
- **D1-02:**
  - Both owners committed and replayed, matching the native-SQLite reference
    (4 records: 3 inserted, 1 quarantined).
  - Preview, overlap commit and legacy finalize/replay matched the reference.
  - A duplicate-key statement error rolled back.
  - All four guard probes were refused with the owner digest unchanged.
- **D1-03:**
  - Legacy schema at 2 migrations, then populated upgrade to 8 ledger rows
    with 1 legacy capture sealed.
  - The remote ledger equals the pinned local names and checksums, and the
    harness re-checks the pinned chain before every session.
  - Repeating the upgrade was a no-op.
  - An altered checksum was refused (`migration_checksum_mismatch`) with the
    ledger unchanged.
  - FTS5: 6 objects created, MATCH 3 then 1 after update/delete, `rebuild`
    and `integrity-check` ok, 0 objects remaining.
- **D1-04:** the fourth request was refused locally (`remote_request_limit`)
  at cap 3. Timeout and unknown-commit remain offline-proven only, as
  planned.
- **D1-05:**
  - All 3 owners erased.
  - Residue: 0 owner rows and 0 scratch objects; `foreign_key_check` empty;
    `integrity_check` ok.
  - The 40 migrated application objects, including the 8-row ledger, remain
    by design. Removing them needs separate destructive approval.
- **Resolved live (D-43 unknowns):**
  - Turso accepted `PRAGMA`/`BEGIN` inside a batch and the `is_autocommit`
    condition.
  - It kept the stream for the whole of every transaction, closed autocommit
    streams, and kept the stream after statement errors inside a transaction.

**Gaps that block acceptance:**

1. **Reviewer independence.** An independent D1-06 review by a session that
   authored none of D-36 to D-44.
2. **Code provenance.** The manifest records no source digest. The owner must
   attest that the run used the current working tree, including the D-44
   repair. The live request pattern matches that tree.
3. **D1-01 token evidence.** The owner must attest that the token was
   least-privilege for `chitragupta-dev` only, and that it was revoked after
   the run (cleanup step 5).

**Still visible, not tested live and not accepted:**

- the D-42 smaller-re-import limitation;
- live timeout, unknown-commit and deferred-FK-at-COMMIT behaviour;
- the reconcile path;
- the 5 s transaction limit under large imports (this run's transactions were
  small);
- the D-44 coverage gaps.

D-45 remains an owner waiver of the R1 re-check, not an independent pass.

**Phase 2:** the E1–E7 entry criteria are not met until D1-06 is closed by an
independent review.

### Independent D1-06 acceptance review (2026-10-18, D-47)

**Result: PASS.** A fresh Claude Code session that authored none of D-36 to
D-46 reviewed the D-46 evidence. It changed nothing before reaching this
verdict. The review was bounded to D1-01–D1-05 evidence: it ran no tests and
used no live access or credentials.

**Evidence read:** the owner's private manifest and report for `RUN_ID`
91662675-b07c-46c4-9d6b-e635ebcb4000, kept outside the repository. Only
aggregates are recorded here. Both files agree. Statically checked against the
current harness: a session is `passed` only if its result equals the local
native-SQLite reference; `cleaned` is set only after `_residue` passes; and
`APPROVED_MIGRATIONS` pins the eight checksums, with `0001g` equal to
[phase1a-closure.md](phase1a-closure.md). Migrations have no diff.

| Criterion | Disposition | Evidence |
| --- | --- | --- |
| D1-01 target isolation | PASS | Fingerprint enforced before connecting; target `empty` (0 objects, 0 internal); `foreign_keys` on; fail-stop batch accepted; SQLite 3.47.0. Token scope: owner-attested (below). |
| Request accounting | PASS | 165/397 requests. Work used 148/263 and cleanup 17/134. Every session was within its cap and exactly counted, and the session sum equals `consumed_requests`. Reconcile was not required. |
| D1-02 owners, replay, rollback | PASS | Owners A and B committed and replayed (4 records: 3 inserted, 1 quarantined). Preview, overlap commit and legacy finalize/replay matched the reference. A statement error rolled back, and all 4 guards were refused with the owner digest unchanged. |
| D1-03 migrations, FTS5 | PASS | 2 then 8 ledger rows, 1 legacy capture sealed, repeat no-op and `migration_checksum_mismatch` refusal. FTS5: 6 objects, MATCH 3→1, `rebuild` and `integrity-check` ok, 0 remaining. |
| D1-04 bounds | PASS | `remote_request_limit` was refused locally at cap 3. Timeout and unknown-commit are offline-proven only, as planned. |
| D1-05 cleanup, residue | PASS | 3 owners erased; 0 owner rows; 0 scratch objects; `foreign_key_check` empty; `integrity_check` ok. 40 application objects and the 8-row ledger remain by design. Token revoked (owner-reported). |

**Owner attestations (not hash proof):**

- **Code provenance.** The owner confirmed that the run used the current
  working tree, including the D-44 repair. The manifest holds no source
  digest, so this is an attestation only. The live request pattern is
  consistent with it.
- **Token.** The owner confirmed that the token was scoped to
  `chitragupta-dev` only, and reported that it has been revoked.

**Carried forward, not accepted by this review:**

- D-45 remains an owner waiver of the R1 re-check, not an independent pass.
  This review assessed the live evidence, not the R1 repair diff.
- The D-42 limitation remains unresolved and unaccepted: a re-import much
  smaller than the stored state fails closed and never finalizes remotely.
- Still not live-tested: timeout, unknown-commit, deferred-FK at COMMIT, the
  reconcile path, the 5 s transaction limit at scale and the D-44 coverage
  gaps.

**Owner follow-up:** delete the private manifest and any credential material
through a recoverable local process (cleanup step 5). Keep the migrated empty
schema on `chitragupta-dev` unless a separate destructive approval says
otherwise.

**Phase 2:** this review grants nothing for Phase 2. `docs/phase2-plan.md`
remains an unapproved draft. Its E1–E7 entry criteria were not assessed here.
