# Dev DB integration — D-61 / A5

**Current disposition (2026-10-27):** Phase 2 is closed under D-63 using D-62 acceptance evidence and accepted operating limits. D-65 approves future bounded task-scoped Dev access under AGENTS.md; it does not reopen this one-shot verification or its unused budget. D-67 allows the single comprehensive implementation-plan approval to include bounded Dev tasks, without repeated milestone approval. The current workflow/hook update performs no database or credential access. The local guard now keeps credential display, spent verify-dev and unbounded remote serve closed; only reviewed bounded task commands can use its approval-record mechanism. That mechanism is not a network counter: the runner must enforce cumulative bounds across restarts before activation.

The implementation evidence and Git snapshots below are historical records from October 21. Owner-confirmed real-use acceptance is recorded in D-62; it is not a new agent-run private audit. New tasks must record their own scope/finite bounds and honor remote erasure refusal and uncertainty stops.

### Historical D-61 authorization

Owner-approved 2026-10-21. Scope: explicit local/Turso API modes, existing Hrana
transport, offline tests, then **one** verification of `chitragupta-dev` with at
most **100 total HTTP requests**, including close. No private export or personal
database access, installs, destructive reset, staging, publication or deployment.

## Implementation and boundaries

- `Settings` chooses exactly one local path or validated Dev configuration. Local
  mode never reads the credential file. Only explicit Turso startup/verification
  loads the ignored root `.env.chitragupta-dev`; values stay server-side and out of
  reprs, diagnostics, browser responses and tracked files. All seven existing
  configuration keys and the supplied `turso-dev` backend label are supported; no new dependency or dotenv interpolation.
- `TursoLibraryRepository` shares the library's validated operations and unchanged
  migration ledger with the existing bounded Hrana adapter. The Phase 1B class
  still defaults to its eight migrations. Library mode uses the eleven accepted
  migrations through `0002b`; none was edited.
- Notes, literal search, provenance, collection removal/restoration, revision
  pins and owner scoping remain application operations. Boolean binds are
  explicitly converted to SQL integers. Import projection reads/writes batch
  inside the same finalize transaction; smaller reimports measure stored state
  before grouping responses (D-42). Full pages avoid repeated detail/history reads.
- Loopback, launch-token sessions, CSRF, Host/Origin checks and the frontend
  contract are unchanged. Remote operations serialize in the single API process;
  an uncertain transaction stops all further database calls in that process.
  Do not restart and replay a write after uncertainty without reconciliation.
- Remote erasure remains disabled: the local connection-local authorization
  function, VACUUM and WAL cleanup are not available under this approval. The
  API returns its existing fixed `database_unavailable` error for that operation.
- `verify-dev` performs metadata-only preflight, compares schema and migration
  checksums against the accepted chain, refuses unknown objects and populated
  pending upgrades without a backup, then applies compatible forward migrations.
  It writes one invented item and one note under `dev-check:<random UUID>`, checks
  detail/search/provenance and integrity, and leaves those isolated rows intact.
  There is no deletion or reset. The normal UI owner is different.
- The verification uses one transport and one 100-request budget. An exclusive
  ignored `tmp/dev-db-verification.json` receipt prevents a second attempt. A
  failure or uncertain result stops the run; do not delete this receipt to retry.
  Normal owner-started UI operations have the existing bounded 200-request / 900 s
  session limits per operation; they are outside the one development verification.

## Historical evidence (self-review, D-58)

Branch preserved: `phase2/private-library`, base/HEAD `0c328ef2ebe60db53b37980d94214a8315460030`. Initial status/diff were
clean. Local `main` lacks the A4 commit; the current integration branch was retained
to preserve the existing implementation. All task changes remain unstaged.

Environment: `C:\task\chitragupta\.venv\Scripts\python.exe`, Python 3.12.0;
FastAPI 0.141.1, Starlette 1.6.0, Pydantic 2.13.5, Uvicorn 0.53.0, HTTPX 0.28.1; optional native libsql 0.1.11 (used only by offline tests).
Node 24.21.0, npm 10.9.0, Next 16.4.2, React 19.3.1, Playwright 1.63.0,
TypeScript 5.9.3. No installs. The installed Starlette/HTTPX deprecation warning
is reported; it is not an installation instruction.

Python commands below use PowerShell with `$env:PYTHONPATH='src'` and
`$env:PYTHONDONTWRITEBYTECODE='1'` in the repository root. Loopback suites ran on
the host because sandbox sockets were blocked. Test fixtures enforce loopback-only
connections. The initial sandbox run: 4 run / 1 pass / 3 environment errors.

| Exact command (after the environment assignments above) | Result |
| --- | --- |
| `& 'C:\task\chitragupta\.venv\Scripts\python.exe' -B -m unittest tests.test_dev_database -v` | Initial host reproduction: 4 run / 1 pass / 3 errors: 620-item projection request exhaustion, boolean note bind refusal, smaller-reimport response overflow. First repair rerun: 4 / 3 pass / 1 error exposed 50-item list request exhaustion. Second repair: 4 / 4 pass |
| Same command after adding the verifier/API checks | 8 run / 7 pass / 1 fail: verifier used PRAGMA outside a transaction batch. Corrected to a read snapshot |
| `& 'C:\task\chitragupta\.venv\Scripts\python.exe' -B -m unittest tests.test_dev_database tests.test_library tests.test_api_security tests.test_hrana_batch tests.test_hrana_http tests.test_libsql_compat -q` | 88 run / 88 pass / 0 fail, skip or error; 73.105 s. Verifier rehearsal including close: 79/100 HTTP requests |
| `& 'C:\task\chitragupta\.venv\Scripts\python.exe' -B -m unittest discover -s .claude/hooks -q` | 34 run / 34 pass / 0 fail, skip or error; 5.991 s. Initial two failures were obsolete blanket-env permission expectations; replaced by exact-path read-only guard checks |

Additional verification:

- Initial full suite: 223 run / 220 pass / one expected symlink skip / two errors
  in 165.814 s. The native comparison fixture needed its Windows private ACL set;
  an existing Hrana dropped-reply test also errored during concurrent browser load.
  No product fix or test weakening was made for that transient transport result.
- Original failure rerun plus Dev tests:
  `& 'C:\task\chitragupta\.venv\Scripts\python.exe' -B -m unittest tests.test_dev_database tests.test_hrana_batch.BatchedRepositoryTests.test_uncertain_batches_inside_transactions_are_terminal_and_never_partly_persist -q`:
  11 run / 11 pass / no skips, failures or errors, 27.972 s.
- Full offline rerun:
  `& 'C:\task\chitragupta\.venv\Scripts\python.exe' -B -m unittest discover -q`:
  224 run / 223 pass / one expected Windows symlink skip / zero failures or errors,
  114.669 s. The new tests also check the actual `synthetic-620` fixture against
  native list cards/projection, read-only schema refusal, budget exhaustion, lost
  commit replies, constructor-failure accounting, exact env parsing and API CSRF.
- Supplied configuration label `turso-dev` initially failed the loader's enum check.
  The synthetic reproduction
  `& 'C:\task\chitragupta\.venv\Scripts\python.exe' -B -m unittest tests.test_dev_database.DevLibraryTests.test_env_loader_accepts_only_explicit_dev_keys_and_redacts_values -v`
  was red (one error) then green (1/1, 0.014 s) after accepting that exact Dev label.
  Target/environment/host/token validation is unchanged. Final full rerun follows below.
- In `web`, with `NEXT_TELEMETRY_DISABLED=1`, `NPM_CONFIG_UPDATE_NOTIFIER=false`,
  `NPM_CONFIG_AUDIT=false`, `NPM_CONFIG_FUND=false`: `npm.cmd run test:integrated`
  **105/105 passed**, no skips or failures, 5.2 min. It builds normal and integrated
  production bundles. Local list/search p95 65/47 ms; first-load JS 145.7 KiB.
  This proves the local browser/API regression path, not remote latency at scale.
- `git diff --check`: exit 0. Accepted migrations and OpenAPI/generated TypeScript
  have no diff. CLI `serve --help` exposes explicit local/Turso modes. Local
  configuration validation and an in-memory scan of all 15 changed/new text files
  found no credential or actual endpoint exposure; nothing sensitive was printed.

### Pre-live self-review: PASS (2026-10-21)

Final full offline command above: **224 run / 223 passed / one expected Windows
symlink skip / zero failures or errors**, 119.216 s, after the last code change.
The full suite repeats the original repaired failures and all 10 new Dev tests.
Integrated browser 105/105 and permission hooks 34/34 remain current.

Reviewed the actual tracked diff and the three new Python files against the A5
invariants: explicit target/credential boundary, unchanged auth and contracts,
owner-scoped writes, immutable provenance, accepted checksummed migrations,
atomic projection, notes excluded from search, bounded requests and terminal
uncertainty. The dry configuration check passed; the one-shot receipt is absent.
No unresolved confirmed defect or missing offline acceptance evidence remains.
This permits only the already-authorized single bounded Dev verification.

Remote bulk-import latency, the recorded server transaction lifetime at scale,
and private-export acceptance are **not** proven by loopback tests. They are not
part of the minimal live verification; request/size/deadline limits remain
fail-closed. No native remote client, automatic retry or timeout relaxation was added.

### Live verification and final self-review: PASS (2026-10-21)

Exact command (repository root, same Python environment assignments):

```powershell
& 'C:\task\chitragupta\.venv\Scripts\python.exe' -B -m chitragupta verify-dev
```

Exit **0**. **75/100 HTTP requests including closure**, one transport/session,
25 unspent requests. No retry, uncertain transaction or unexpected mutation.
No further remote request was made after this verification.

| Operation | Observed result |
| --- | --- |
| Exact target/configuration | Approved Dev file validated; environment `dev`, database `chitragupta-dev`, engine `libsql`, exact host/URL match and personal-target refusal. No endpoint or token in evidence |
| Read-only schema preflight | Eight accepted migrations with matching checksums/schema; **0 items, 0 import runs**. No existing item data read |
| Forward migrations | Applied unchanged `0002_library_search`, `0002a_revision_rowid_guard`, `0002b_evidence_rowid_guards`; final eleven-entry ledger verified |
| Isolated application writes | One completed synthetic import containing one invented item, then one versioned synthetic note |
| Read checks | Selected detail, persisted note, literal FTS match and one provenance observation passed |
| Integrity/delta | Foreign-key check empty; integrity check `ok`; total items and runs each increased by exactly one |
| Retention | One synthetic item/run/note retained under `dev-check:1f0e0e39-0997-4526-95ad-4b38ca6ea3e4`. No cleanup/reset or existing-data deletion. Owner UI uses `dev-library` |

The ignored aggregate receipt is `tmp/dev-db-verification.json`. It prevents another
attempt. **Do not remove it or reuse remaining budget for further agent access.**
New live work requires its own authorization. The request count is transport-wide;
it is not a SQL-statement count and is not split into invented per-phase counts.

Final D-58 self-review: **PASS for A5 / D-61's approved integration and bounded
verification**. Offline regression evidence postdates every application change;
the live receipt then confirms the intended schema and minimal persistence path.
The diff preserves authentication, owner isolation, immutable evidence, migration
checksums and the terminal uncertainty guard. No private export or personal DB was
accessed. No installs, staging, commits, pushes, reset or deployment occurred.

Historical October 21 boundaries (owner acceptance later recorded in D-62; closure granted in D-63): owner-run UI import/acceptance and overall Phase 2 closure;
remote erasure remains disabled. A large live import's server-time-limit behavior
is not proven by the minimal check; `synthetic-620` is verified offline over Hrana
and against native projection/card results. No Phase 3 capability is enabled.

## Exact owner startup instructions

Phase 2 acceptance/closure is recorded in D-62/D-63. These remain owner startup instructions, not agent startup authority for a documentation task.
The agent does not read your export; you select it in the UI. Keep the existing
ignored `.env.chitragupta-dev` in the repository root. Never paste its values into
terminal commands, chat, browser configuration or `NEXT_PUBLIC_*` variables.

API terminal (PowerShell):

```powershell
Set-Location C:\task\chitragupta
$env:PYTHONPATH = 'C:\task\chitragupta\src'
$env:PYTHONDONTWRITEBYTECODE = '1'
& 'C:\task\chitragupta\.venv\Scripts\python.exe' -B -m chitragupta serve --backend turso --owner dev-library --port 8000 --frontend-port 3000
```

The API verifies the ledger but never migrates at startup. Copy its one-time
local launch token directly into the unlock page; keep it out of chat/logs.
The Dev database token is never printed. Do not start a second API writer.

UI terminal (PowerShell; existing installed dependencies only):

```powershell
Set-Location C:\task\chitragupta\web
$env:NEXT_TELEMETRY_DISABLED = '1'
$env:NPM_CONFIG_UPDATE_NOTIFIER = 'false'
$env:NPM_CONFIG_AUDIT = 'false'
$env:NPM_CONFIG_FUND = 'false'
$env:CHITRAGUPTA_API_ORIGIN = 'http://127.0.0.1:8000'
Remove-Item Env:CHITRAGUPTA_E2E -ErrorAction SilentlyContinue
npm.cmd run build
if ($LASTEXITCODE -ne 0) { throw 'Build failed.' }
npm.cmd run start
```

Open `http://127.0.0.1:3000/unlock`, unlock, then use Import → preview → confirm.
Use the same `--owner dev-library` on future starts to see the same library.
Stop each server with Ctrl+C. No migration or verification command is required on
ordinary startup. Do not rerun `verify-dev` after this task's single attempt.

Local mode remains explicit and does not load Dev credentials:

```powershell
& 'C:\task\chitragupta\.venv\Scripts\python.exe' -B -m chitragupta migrate --database C:\task\chitragupta\data\local-library.sqlite3
& 'C:\task\chitragupta\.venv\Scripts\python.exe' -B -m chitragupta serve --backend local --database C:\task\chitragupta\data\local-library.sqlite3 --owner local
```

The local commands require the same root/PYTHONPATH setup as the API terminal and
a private database directory. They are instructions for owner execution, not
evidence that this task created or migrated an owner database.


## Historical final working-tree record (2026-10-21)

`git diff --check` passed; `git diff --cached --name-only` returned no entries.
All implementation, tests and documentation are unstaged. The shared permission
policy is tracked in AGENTS.md. Ignored Claude settings, its scoped guard/tests and
handover pointer changed locally; no `.codex` config existed to edit.

```text
 M AGENTS.md
 M README.md
 M docs/data-and-ingestion.md
 M docs/decisions-and-progress.md
 M docs/phase2-plan.md
 M src/chitragupta/api/service.py
 M src/chitragupta/api/settings.py
 M src/chitragupta/cli.py
 M src/chitragupta/library.py
 M src/chitragupta/libsql_compat.py
 M src/chitragupta/storage.py
?? docs/dev-db-integration.md
?? src/chitragupta/dev_database.py
?? src/chitragupta/dev_verification.py
?? tests/test_dev_database.py
```

Docs changed: AGENTS.md task permission exception; README current integration link;
Phase 2 A5 plan; data/ingestion compatibility addendum; canonical decisions/handover;
this evidence/startup guide. The local Claude handover points to the canonical one.
