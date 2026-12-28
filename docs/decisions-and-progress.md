# MVP1 decisions, progress, and questions

Updated: 2026-11-22 (Asia/Calcutta). **D-82 was owner-published as `547d7a9`;
overall acceptance remains FAIL (self-review)** because its frozen useful-link comparison
misses the approved improvement target. Current local verification and the cumulative
live balance are in the handover below and [D-82 evidence](d82-verification.md).
Historical phase verdicts and owner approvals retain their original scope; this work
grants no publication, deployment, personal-data access or later-phase authority.

## Decision register

“Agreed” preserves user direction/principles. “Selected” is the justified architectural choice in this revision. Neither grants coding, database, provider, or deployment permission.

| ID | Status | Decision and reason | Consequence / revisit trigger |
| --- | --- | --- | --- |
| D-01 | Agreed | Start with controlled owner-supplied XUtil JSON; X bookmarks remain the first source. | Official X access/cost feasibility is separate; file import does not validate it. |
| D-02 | Agreed principle | Separate application owner, platform/string external ID, collection, and adapter/version. | Future adapters converge by identity without text-based deduplication or premature implementation. |
| D-03 | Agreed sequencing | Target Turso; local SQLite tests/review in Phase 1A precede a separately authorized, synthetic-only `chitragupta-dev` compatibility gate in Phase 1B, before UI/batch work. | Engine/client are now selected in D-20; exact endpoint/token scope remains open. Local success is not remote proof. No personal fallback. |
| D-04 | Agreed principle | Private raw observations and immutable normalized source revisions stay separate from user edits and generated output. | Preserve provenance, owner constraints, loss-aware normalization, and erasure coverage; no real data in Git/logs. |
| D-05 | Agreed principle; refined coverage | Preserve valid metadata-only items and unknown fields/states. Include every valid item in learning coverage, allowing unset category and an honest limited-context card. | The two empty-text items are never silently dropped, fabricated, or counted as substantive learning. |
| D-06 | Agreed principle | Additive imports, replay keys, conservative revision selection, visible conflicts. | Sparse later imports do not erase richer source data; absence does not imply deletion. |
| D-07 | Selected after comparison | Next.js App Router + strict TypeScript + Tailwind over one FastAPI domain API. Interactive import/learning controls justify typed reusable components; templates remain viable but are superseded. | Accept Python/Node maintenance cost; no second ORM/BFF/auth/domain implementation, Redux, broker, or competing frontend. See [comparison](mvp1-foundation.md#server-rendered-python-versus-nextjs). |
| D-08 | Agreed principle | One Python-owned checksummed forward migration ledger, populated synthetic upgrade tests, and appropriate backup/isolation before approved remote changes. | No live auto-migration on web/worker startup; no untested down-migration promise. |
| D-09 | Agreed behavior; bounded design | Every valid imported bookmark eventually gets automatic category suggestions and a short contextual card from a resumable, finite-budget batch. One combined provider operation, durable jobs, atomic reservations, bounded retries, and explicit uncertain-call handling. | Disabled/fake default until provider/data-sharing/scope/budget approval; no auto top-up, duplicate completed work, or forced processing without budget. Deep research stays user-initiated. |
| D-10 | Agreed principle | Revision-bound claim/citation integrity, read-only model source access, deterministic validated writes, separate source report/inference/recommendation labels. | Structural citation validity is not semantic support. No URL-only corroboration, automatic verified badge, or model write tools. |
| D-11 | Retained proposal | Retain source provenance while items exist; delete request temp copies promptly and abandoned staging after 24 hours; erase source-bearing jobs, labels/cards, and indexes with items. | Confirm provider retention and backup expiry before live processing/remote real-data operations. |
| D-12 | Historical Phase 1A authorization | Implement Phase 1A offline foundation and private local acceptance, review/fix verified issues, then commit/push to the existing branch. | No Phase 1B/later features, Turso/live DBs, paid calls, merge, deployment or schedules. Personal access remains separately prohibited. |
| D-13 | Retained scope control | No new reusable skills, frameworks, service scaffolds, CI or hosting manifests during documentation review. | Add only when a phase's acceptance needs them; no distributed worker infrastructure for a single-owner backlog. |
| D-14 | Phase 1A repair | Keep immutable evidence revisions; select current quality/metrics/provenance through an owner/item/revision-bound immutable observation. Add forward migration `0001a`; normalizer version 2 is separate from unchanged evidence schema 1. | No source-history rewrite or duplicate evidence for quality-only corrections; old databases need an explicit upgrade; see [repair evidence](phase1a.md#independent-findings-focused-repair). |
| D-15 | Linux/Windows source-tree evidence validated; same-workspace review PASS | Add a durable, immutable per-run seal; validate complete counts/ordinal continuity and envelope/source consistency before sealing and finalization/recovery. Captured set/data stay immutable; finalization alone may write operational results. | Preserve all applied migration checksums. Whole-run explicit cleanup/erasure remains possible; invalid legacy sets fail upgrade atomically. Fully independent external sign-off remains required before Phase 1B. |
| D-16 | Local Phase 1B preparation; no live approval | Select the direct Python client only after confirming the exact dev engine: `libsql==0.1.11` for classic libSQL or `turso-serverless==0.1.0` for Turso Database. Require exact dev allowlisting, short-lived database-only credentials, synthetic run ownership, bounded execution, deterministic reconciliation, and manifest-scoped cleanup. | Package availability is verified, not repository/remote compatibility. See [Phase 1B readiness](phase1b-readiness.md); live D1-01–D1-06 remain gated. |
| D-17 | Test defect fixed; final review still gated | Preserve POSIX `O_NOFOLLOW`/`0600`; on Windows atomically create a protected DACL for the database/private parent and refuse broad or inherited database ACLs and reparse points. Use explicit UTF-8 fixtures and a platform-available nonregular input. | Symlink setup failure is now an explicit skip; deterministic reparse, protected-broad-DACL and non-AppContainer regressions pass. Current unelevated creation probes fail with Windows errors 1314 (symlink) and 5 (junction); no setting/elevation change is justified. Actual reparse and POSIX execution, Windows wheel evidence and external sign-off remain open. |
| D-18 | Review workflow approved | Add the lightweight repository-local [`chitragupta-review`](../.agents/skills/chitragupta-review/SKILL.md) skill and a finite [Phase 1A closure checklist](phase1a-closure.md). | Reviews classify confirmed defects, missing verification and explicitly accepted risks; status is PASS/FAIL/BLOCKED. This narrow skill supersedes D-13 only for the expressly requested review workflow and grants no phase, live-access, cleanup, or publication authority. |
| D-19 | P1-07 local-closure risk accepted | The owner explicitly accepts the missing real-Windows-reparse execution and fresh-POSIX-runtime verification for local Phase 1A closure only. Existing deterministic/native Windows checks, static POSIX preservation evidence and historical POSIX evidence remain accurately scoped. | The two checks remain unrun/skipped, not passed. No security check may be weakened; deployment, live access and Phase 1B require their own approval/evidence. P1-08 and external reviewer closure remain separate gates. |
| D-20 | Phase 1B offline classic-libSQL implementation approved | Trusted dashboard metadata confirms `chitragupta-dev` uses classic libSQL (`libsql://`); select exactly `libsql==0.1.11`. Implement only the local adapter, fail-closed configuration and invented offline tests. | No client installation, Turso connection, credential access, remote migration, Phase 2 or publication. D1-02–D1-06 and real-client behavior remain gated. |
| D-21 | Four confirmed Phase 1B adapter repairs approved locally | Reproduce/fix post-unknown-commit writes, rollback budget exhaustion, cursor diagnostic leaks and unverified runtime/response bounds. Preserve all existing uncommitted work and migrations. | Terminal uncertainty cannot be reset; SQL budgets reserve termination; client failures use fixed diagnostics. Because real transport capabilities are unverified, construction is disabled even with the exact pin. Five focused regressions pass; independent re-review and package/live gates remain open. |
| D-22 | Project-venv review and permanent interpreter rule approved | Every Codex Python command, test, package inspection and separately approved installation must use `C:\task\chitragupta\.venv\Scripts\python.exe`; no global fallback or automatic install. This environment has Python 3.12.0, setuptools 80.9.0 and libsql 0.1.11. | Four repaired offline safety paths pass, but the installed native cursor is non-iterable and breaks the migration contract. Overall Phase 1B readiness FAIL; real transport stays disabled. This review changes documentation only and does not establish separate-reviewer identity. |
| D-23 | Native cursor repair approved and implemented locally | `CompatResult.__iter__` fetches rows with `fetchone()` inside the existing redacted/deadline boundary instead of assuming cursor iteration. One native in-memory regression covers migrate/repeat/verify/commit/replay and exact ledger checksums. | No network, credentials, installation, Phase 2 or publication. Real-client construction stays disabled; remote bounds and D1 gates are unchanged. Independent re-review pending. |
| D-24 | Offline transport investigation complete; decision open | Loopback-only probes of the real `libsql==0.1.11` client prove it has no transport deadline or cancellation, no response cap, undercounted HTTP requests (2–3 per SQL dispatch), and follows a server `base_url` to another host with the token. TLS verification is on; HTTP 307 is refused. Keep the real-client gate shut. | No adapter defect reproduced; comments only. Live D1 work needs an owner transport decision (see next checkpoint). Evidence: [transport investigation](phase1b-readiness.md#transport-capability-investigation-2026-10-17). |
| D-25 | Stdlib Hrana transport implemented offline (revises D-20's remote client) | The remote path is an in-repo Hrana 3 JSON-pipeline client: one stream per session, exact host on 443 with verified TLS 1.2+, no redirects or retries, total deadline on every I/O step, exact HTTP budget, 1 MiB request and 4 MiB response caps, and fail-closed batons, cross-origin `base_url` and uncertain commits. The native `libsql` client is never used remotely. | Loopback-verified against `sqlite3`-backed TLS servers and a native local comparison. Open: a cross-host `base_url` stops the session (live compatibility unknown); the 4 MiB ceiling needs owner agreement; independent review and live approval are pending. Evidence: [Hrana transport](phase1b-readiness.md#hrana-transport-implementation-2026-10-18). |
| D-26 | P1-08 verified; transport defect fixed; AGENTS.md aligned | The owner authorized one P1-08 run with disposable environments, the hash-verified cached setuptools wheel and no downloads. The local command guard was relaxed for that one directory only and restored byte-for-byte. The surrogate-decoding defect is fixed with a regression test. AGENTS.md now records the D-20–D-25 offline authority and that Phase 1A/1B are not closed. | P1-08 PASS (implementer evidence). Phase 1A final independent closure and Phase 1B independent review and live gates remain open. Evidence: [P1-08](phase1a-closure.md#p1-08--windows-wheel-and-reproducible-commands), [repair](phase1b-readiness.md#surrogate-decoding-repair-and-fixture-check-2026-10-18). |
| D-27 | Three independent-review defects repaired; re-review pending | P1-06: additive migration `0001c_run_status_transitions`, a transition whitelist that is stronger than the review's proposal because hand-set results without linked revisions cannot complete a run. P1-07: exact owner-SID token match. Hrana: the deadline socket wrapper no longer closes the TLS socket when `http.client` handles `Connection: close` framing. Earlier migrations are unchanged. | Each defect failed a new regression first and now passes. The reviewer's original probes pass. Full suite 121 run / 120 pass / 1 skip. The source changed, so P1-08 must be rerun, which needs fresh approval. Evidence: [Phase 1A repairs](phase1a-closure.md#repairs-after-independent-review-2026-10-18), [Phase 1B repair](phase1b-readiness.md#connection-close-repair-2026-10-18). |
| D-28 | P1-06 residual repaired; non-implementer re-review pending | Additive migration `0001d_run_completion_evidence`: completion also requires each normalized record to link to its own item identity and to a revision with its schema version and the same content apart from link `origin` (what the digest covers). `0001`–`0001c` are unchanged. | The re-review's probe was turned into a failing regression, now passing; a second regression protects legitimate origin-only revision reuse. Full suite 123 run / 122 pass / 1 skip. Implemented by the re-review session, so a different reviewer must re-review it. Correction (D-29): the follow-up note that "another connection can repoint `items.current_revision_id`" holds only when that connection leaves `PRAGMA foreign_keys` off. Without it, cross-item/cross-owner repoints were possible (repaired in D-29), while same-item switching remains an owner decision. Evidence: [P1-06 residual repair](phase1a-closure.md#p1-06-residual-repair-2026-10-18). |
| D-29 | Current-selection binding repaired; independent review pending | Additive migration `0001e_current_selection_binding`: immutable item identity; current revision must belong to the same owner/item; selected observation must be that owner's record of the item's current revision. Works without `PRAGMA foreign_keys`. Same-item revision selection is preserved. `0001`–`0001d` are unchanged. | Reproduced with foreign keys off: cross-item/cross-owner repoints were allowed, and the next import then selected a conflicting body (control: `conflict`). High; owner-scoped joins prevented cross-owner reads. Six-case regression red → green; upgrades from `0001b`–`0001d` pass; full suite 124 run / 123 pass / 1 skip. Implemented by the `0001d` implementer, so a separate reviewer is needed. Same-item switching without the FK pragma remains an owner decision. Evidence: [current-selection repair](phase1a-closure.md#current-selection-binding-repair-2026-10-18). |
| D-30 | Owner decisions recorded; final offline closure review FAIL | Owner decisions (2026-10-18): same-item version switching is accepted for Phase 1A; the 4 MiB response cap is approved; cross-host routing stays blocked; the synthetic TLS key is approved for tests only; a separate implementation session qualifies as independent review. | The final review was run in the session that implemented `0001d`/`0001e`, so its review of them is self-review. It confirmed two high defects: a second connection can INSERT an already-`completed` run (forged replay; also on `main`), and `INSERT OR REPLACE INTO items` rebinds item identity across owners, bypassing `0001e`. P1-08 is BLOCKED because the guard-exception edit was denied by the permission system; the guard is unchanged. Evidence: [final review](phase1a-closure.md#final-offline-closure-review-2026-10-18). |
| D-31 | Insert/replace/delete guards repaired; independent review pending | Additive migration `0001f_insert_delete_guards`. Runs can only be inserted `staged` without results. Item inserts cannot reuse an existing id or identity, which also closes `REPLACE`. Items still referenced by evidence or membership cannot be deleted, nor can current or referenced revisions. Works without `PRAGMA foreign_keys`. `0001`–`0001e` are unchanged. | Both D-30 defects, plus the matching DELETE paths (item delete/re-insert, current-revision delete), were reproduced first. The six-case regression went red → green. Upgrades from `0001b`–`0001e` pass, and the full suite is 125 run / 124 pass / 1 skip. Implemented by the `0001d`/`0001e` implementer, so a separate review is needed. P1-08 is BLOCKED: the guard exception was denied as self-modification. Evidence: [repair](phase1a-closure.md#insertreplacedelete-guard-repair-2026-10-18). |
| D-32 | Independent review of `0001d`–`0001f`: FAIL | First review by a session that implemented none of them (independent under D-30). Legitimate import, replay, recovery and `0001b`–`0001e`→`0001f` upgrades pass, as do 12 further bypass refusals; the accepted limitations behave as recorded. Two high defects are confirmed, each also with the FK pragma on. (A) Empty `staged` run → `committing` → `completed` reproduces the D-30 forged replay (0 of 2 items stored, not cleanable). A DB-only seal check is insufficient, because zero-record imports are valid. (B) Observation delete plus `current_revision_id = NULL` makes the next conflicting import select its body. | Narrowest corrections, which need approval and were feasibility-checked only on scratch databases: (A) re-verify a completed run with `_capture` against the supplied export before `replayed`; (B) an additive trigger refusing current-revision deselection while records reference the item. P1-08 BLOCKED (guard; no environment approval; tree must change). Evidence: [review](phase1a-closure.md#independent-review-of-0001d0001f-2026-10-18). |
| D-33 | **Independent review PASS (2026-10-18)** | Treat the Python repository/domain layer as the only trusted database writer. Adapters parse/normalize only; UI, AI and future source clients receive no SQL or credentials. A completed replay is accepted only after the sealed capture is revalidated against the supplied same-version envelope at every replay return path. Database guards remain defense-in-depth and are not weakened. | This avoids a new signing-key lifecycle and works on SQLite/libSQL, but it is application verification rather than cryptographic protection from a privileged operator who can alter schema and data. Mismatch fails closed and is never auto-deleted or silently repaired. Both replay return paths now use `_capture` before reading the summary. Completed initial issues come from immutable normalized quality; operational warnings remain untouched. See [repair evidence](phase1a-closure.md#d-33d-34-approved-repair-evidence-2026-10-18). |
| D-34 | **Phase 1A repair: independent review PASS (2026-10-18)** | Close D-32(B) with a forward-only `0001g_current_revision_required` migration that refuses non-NULL→NULL current-revision changes while import records reference the item, including with foreign keys off. Validate legacy state atomically and refuse an inconsistent upgrade rather than guessing a revision. The separately gated Phase 2 proposal remains: user selection becomes an append-only, owner-scoped pin; future automatic imports retain conflicting/additive observations but do not override a user pin. | `0001`–`0001f` remain byte-identical. Initial item creation and ordered owner-wide erasure remain possible. Both defect regressions failed before repair and now pass, along with populated upgrades, legacy refusal, rollback and erasure. Phase 2 user pins were not implemented. Independent PASS and affected private acceptance are now recorded; owner-executed P1-08 is now PASS (see final closure reconciliation). See [repair evidence](phase1a-closure.md#d-33d-34-approved-repair-evidence-2026-10-18). |
| D-35 | **Phase 2 development approach; approved as O10 by D-48** | After all existing E1–E7 entry gates pass, define database-free FastAPI/Pydantic contracts, export OpenAPI, generate strict TypeScript types, and develop the responsive Next.js UI against a deterministic in-memory typed mock client. Routine UI development needs no live database; later security/storage acceptance uses FastAPI and disposable local SQLite. | Mock development does not bypass the reviewed live Phase 1B compatibility entry gate, prove persistence/security, authorize dependencies, or start Phase 2. Exact pins and tool approvals remain required. |
| D-36 | **Owner-executed live D1-01–D1-05 harness prepared; not executed (2026-10-18)** | `chitragupta.phase1b_live` (`plan`/`fingerprint`/`run`/`cleanup`) runs eleven bounded Hrana sessions (each ≤200 requests, ≤900 s) on synthetic data. They cover a populated stepwise upgrade through all eight migrations, checksum refusal, two-owner commit/replay, rollback and guard probes, a disposable FTS5 probe, a request-cap probe and manifest-scoped cleanup with a residue check. Proposed run budget: 628 work + 134 cleanup reserve = 762 HTTP requests, 1800 s work wall clock. Offline loopback evidence only: see [harness preparation](phase1b-readiness.md#live-harness-preparation-2026-10-18). | Live execution still needs the owner's exact-target approval, a scoped short-lived token and an independent D1-06 review. No credentials, Turso or live SQL were used. Self-review only. |
| D-37 | **Local Git permission policy narrowed (2026-10-18)** | Owner-approved: under rule 7, safe local branch creation/switching on a clean tree is allowed. `stash`, `cherry-pick`, `revert`, `rebase` and non-destructive `reset` need per-command owner approval. Publication, `reset --hard`, `stash drop/clear`, path checkout, forced or remote-ref branching and deployment stay blocked. `AGENTS.md` is aligned; the local guard hook enforces it with 9 focused tests. | The hook is a backstop, not permission. The rule-7 clean-checkout precondition still applies. |
| D-38 | **Live harness repaired after independent offline review FAIL (2026-10-18)** | The independent review reproduced two medium defects: migration content was not pinned, and cleanup sent DELETEs right after `stopped_uncertain`. The repair is approved for these two defects only. It pins the eight migration names and ledger checksums before any socket and before every session. It adds a read-only `reconcile` session: after an uncertain or interrupted write, cleanup refuses until reconcile proves scope, an exact ledger prefix with matching objects, isolation and consistency, after a 120 s settle allowance, and cleanup re-reads that state digest before any DELETE. It also refuses non-private manifests and manifests whose recorded spending does not match their sessions. The budget is now 12 sessions: 628 work + 208 reserve = 836 HTTP requests, still 1800 s of work. See [repair](phase1b-readiness.md#independent-review-and-repair-2026-10-18-d-38). | Self-review only; independent re-review is required before execution. The new budget, the settle assumption, the 45-request upgrade transaction against an unverified server transaction limit, and target consumption after any failure past `legacy_schema` need owner approval. A partly migrated target is never reset. No migration changed; no credentials, Turso or live SQL. |
| D-39 | **Independent offline re-review of D-38: repairs PASS; live readiness BLOCKED (2026-10-18)** | A fresh Claude Code session that implemented neither D-36 nor D-38 confirmed both repairs. The exact eight-migration pin holds before any socket and before every session. Cleanup fails closed after uncertain or interrupted writes. Reconciliation is read-only, a moved state is refused, manifest privacy (Windows) and request accounting hold, and cleanup stays in scope. Seven reverse mutations are each caught. Focused 12/12; full suite 145 run, 144 pass, 1 skip. The 836-request ceiling is consistent with the code. Current libSQL stream expiry (10 s) supports the 120 s settle wait. | No code defect. One low documentation correction: the 45-request transactions are the two owner commits, not the upgrade (which takes 35); six transactions take 28–45 requests. Current Turso docs state a 5 s transaction limit. Its enforcement on Turso Cloud is unconfirmed: libsql #925 (2024) describes lock stealing only when another writer waits. Execution needs an owner decision on that risk plus the existing live approvals. See [re-review](phase1b-readiness.md#independent-re-review-of-d-38-2026-10-18). |
| D-40 | **Fail-stop Hrana transactional batching (2026-10-18); implemented offline, self-review only** | Owner-approved bounded cycle. Transactions remain interactive, with `BEGIN IMMEDIATE`/`COMMIT`/`ROLLBACK` as separate requests. The statements between them travel as Hrana 3 `batch` requests: each step requires its predecessor's success and, inside a transaction, `not is_autocommit`. Plain pipelines are never sent. The repository reads its lookups up front under the write lock, then sends the original writes in their original order (natively one by one). Requests are capped at 1 MiB and 500 steps. Capture reads use byte-bounded windows whose last window is unbounded. Staging, sealing, finalization, replay and migrations keep their semantics; migrations are byte-identical. | The longest harness transaction falls from 45 to 9 requests. A 300-record multi-MiB import takes 54 requests for 3,394 statements and matches native SQLite. New budget: 263 + 134 = 397 requests. Full suite 155 run / 154 pass / 1 skip; 10 new regressions; 10/10 mutation probes caught. Self-review found a medium state-read size regression and a low keyword-parsing gap; both are reproduced and fixed. Residual: live `batch`/`is_autocommit` support, the 5 s window at high latency for large imports, and stored state much larger than its estimate, which fails closed. Independent review is required before live use. See [batching](phase1b-readiness.md#fail-stop-hrana-transactional-batching-2026-10-18-d-40). |
| D-41 | **Review workflow: reviewer continuity, milestone gates (2026-10-18; owner-requested)** | Independent review stays mandatory at milestone gates: phase or evidence-gate acceptance, before any live, destructive or publication step, and to close a FAIL. Independence still means the reviewer authored none of the changes under review (D-30). An independent reviewer session may be resumed to re-verify repairs of defects it reported and to review later milestones, provided it never implements them. Small repairs within one approved milestone are reviewed together at its gate. Internal correction uses labeled self-review. | A new reviewer session is needed only if the reviewer implemented something under review, has lost the context, or the owner asks. This adds no live, publication or cleanup authority. See [AGENTS.md](../AGENTS.md) rule 8 and the [review skill](../.agents/skills/chitragupta-review/SKILL.md). |
| D-42 | **Independent review of D-40: PASS (2026-10-18)** | A fresh Claude Code session reviewed the D-40 diff before implementing anything. It could not resume the D-39 reviewer's context. Every criterion passes: fail-stop batches, the `is_autocommit` guard, transaction control, atomicity, owner isolation, replay, provenance, finalization, response bounds, uncertain commits and the 397-request budget. The harness refuses unauthorized targets and unexpected migrations before any transport. Focused 22/22; full suite 155/154/1 skip; 14 of 15 independent mutations caught (the survivor removed a redundant check). | No defect. One unaccepted residual risk: a re-import whose incoming items are much smaller than the stored state fails closed and never finalizes remotely. It is not a regression within the 200-request session bound. The same session then implemented D-43, so it cannot review D-43. See [review](phase1b-readiness.md#independent-review-of-d-40-2026-10-18-d-42). |
| D-43 | **Live D1-01 `remote_stream_lost`: server stream closure supported (2026-10-18); repaired offline, self-review only** | Owner-reported (redacted): read-only preflight stopped after 2 HTTP requests; no write started. Diagnosis by elimination and offline reproduction: reply 2 was authoritative with a null baton. Hrana 3 defines that as the server closing the stream. Turso reportedly closes autocommit streams; its exact rule is unconfirmed. Repair: closure is followed only when no transaction is held. Each `BEGIN` sets and verifies `foreign_keys` in one fixed batch on its own stream, with `ROLLBACK` before any write otherwise. The session check is one request. Closure inside a transaction stays terminal, and nothing is resent. | Same 397-request budget and caps; each session uses one request fewer. 4 new regressions; 5 existing tests adjusted for the `BEGIN` shape; 5/5 mutations caught (closure-always-fatal is the old behaviour). Full suite 159/158/1 skip. Live-only: Turso support for `BEGIN`/`PRAGMA` in a batch and its closure rule (fails closed if absent). Autocommit statements, used only for FK-free harness scratch objects, carry no FK guarantee. Independent review is needed before the next live attempt, which also needs a new `RUN_ID`. See [repair](phase1b-readiness.md#live-d1-01-stream-closure-and-repair-2026-10-18-d-43). Independent review: FAIL on one low defect, now repaired (D-44). |
| D-44 | **Independent review of D-43: FAIL, one low defect; R1 repaired offline, self-review only (2026-10-18)** | A fresh session that authored none of D-36 to D-43 confirmed the closure rules, the atomic `foreign_keys`/`BEGIN` batch, fail-stop failure handling, rollback uncertainty and the 397-request budget. Focused 50/50; full suite 159/158/1 skip; 9 of 13 mutations caught (the survivors are coverage gaps). D43-R1: the adapter treated `ROLLBACK TO` as transaction completion. After server closure on its reply, the next write ran on a new stream in autocommit and persisted, and `ROLLBACK TO` could take the slot reserved for the final `ROLLBACK`. No current caller issues it. Owner-approved repair: only a plain `COMMIT` or `ROLLBACK` (optionally followed by `TRANSACTION`) ends a transaction, and that one classification drives closure handling, `in_transaction` and the reserved slot. | The one new regression failed in both subtests before the repair and passes after it. Affected suites 132/131/1 skip; full suite 160/159/1 skip. Failure codes and other behaviour are unchanged; spellings with interleaved comments now fail closed. The reviewing session implemented the repair, so a session that authored none of D-36 to D-44 must re-verify R1 before the next live attempt. See [review and repair](phase1b-readiness.md#independent-review-of-d-43-and-r1-repair-2026-10-18-d-44). |
| D-45 | **Owner waiver: independent D-44 R1 re-check waived for the next dev-only live test (2026-10-18)** | D-44 developer regression and self-review: PASS. Independent D-44 re-check: WAIVED by the owner, not independently passed. The reviewing session declined to self-verify (BLOCKED on independence). The waiver applies only to the next bounded, synthetic-only Phase 1B test against `chitragupta-dev`. | It is not an independent pass. It does not cover later live attempts, Phase 1B acceptance, D1-06, publication or Phase 2, and it grants no live access, credential or cleanup authority. Still required for that run: exact target, a scoped short-lived token, a new `RUN_ID`, the 397-request budget, the 120 s settle wait, the 5 s risk and target consumption. Phase 1B live compatibility and D1-06 remain unverified. Unresolved and not accepted by this waiver: the D-42 smaller-re-import limitation, the D-43 live-only unknowns and the 5 s limit. See [waiver](phase1b-readiness.md#owner-waiver-of-the-independent-r1-re-check-2026-10-18-d-45). |
| D-46 | **D1-06 acceptance checkpoint: BLOCKED; live evidence consistent (2026-10-18; self-review)** | The owner's private manifest and report were read (aggregates only). The run reached `cleaned` with no reconciliation required, and all 11 executed sessions passed. Requests: 165/397 (work 148/263, cleanup 17/134), each session within its cap and exactly counted. D1-01 to D1-05 evidence is consistent: empty target, foreign keys on, batches accepted; owner commit/replay matched the native reference; rollback and 4 guards held; 8-row pinned ledger, repeat no-op and checksum refusal; FTS5 clean; cap refusal; zero owner and scratch residue, `foreign_key_check` empty, integrity ok. Turso's closure behaviour matched D-43 live. | Blocked on: (1) an independent D1-06 reviewer, since this session implemented D-44; (2) owner attestation that the run used the current working tree, because the manifest has no source digest; (3) owner attestation of token least-privilege scope and revocation (D1-01). Phase 1B live acceptance is not granted, and Phase 2 E1–E7 entry is not met. Still open: D-42, live timeout, unknown-commit and deferred-FK behaviour, the reconcile path, the 5 s limit at scale, and the D-44 coverage gaps. D-45 remains a waiver, not an independent pass. See [checkpoint](phase1b-readiness.md#d1-06-acceptance-checkpoint-attempt-2026-10-18-d-46). |
| D-47 | **Independent D1-06 acceptance review: PASS (2026-10-18)** | A fresh session that authored none of D-36 to D-46 read the owner's private manifest and report (aggregates only). It ran no tests and used no live access. D1-01 to D1-05 all pass: the target was isolated and empty; requests 165/397 (work 148/263, cleanup 17/134), each session exact and within its cap; both owners committed and replayed; rollback and the 4 guards held; the 8-row pinned ledger with repeat no-op and checksum refusal; FTS5 clean; cap refusal; zero owner and scratch residue. Static check: `passed` requires a match with the native reference, and `cleaned` requires a passed residue check. Owner attestations, not hash proof: the run used the current tree including D-44, and the token was `chitragupta-dev`-only. The owner reports the token is revoked. | Phase 1B live D1-01–D1-06 is accepted. Not accepted and still open: D-42 (a much smaller re-import never finalizes remotely). Not live-tested: timeout, unknown-commit, deferred-FK at COMMIT, the reconcile path, the 5 s limit at scale, and the D-44 coverage gaps. D-45 remains a waiver of the R1 re-check, not an independent pass. Owner follow-up: recoverable removal of the private manifest. No Phase 2, publication or further live authority. See [review](phase1b-readiness.md#independent-d1-06-acceptance-review-2026-10-18-d-47). |
| D-48 | **Phase 2 plan approved by the owner (2026-10-18)** | The owner approved [phase2-plan.md](phase2-plan.md) as the Phase 2 scope: O1–O7, O10 and every section 13 addition. O2–O4 approve the stacks and selection procedures. The exact versions, hashes, browser download and installs are approved separately at M0. D-35 is therefore approved as O10. D-42 is accepted as a bounded limitation: a much smaller remote re-import fails closed and never finalizes. It writes nothing partial, and Phase 2 is local-only, so no Phase 2 path uses it. The UI bar is now measurable: plan section 9.1 sets V1–V15, including Playwright screenshot/interaction checks, axe, overflow, target size, contrast, focus, motion, layout stability and an owner visual review. Section 9.2 sets the deterministic invented `synthetic-620` fixture. E1–E6 reconcile to PASS. E7 is open. FTS5 uses the probed default tokenizer. | O8 (private P2-02 acceptance) and O9 (`0002`/FTS on `chitragupta-dev`) stay separately gated. Revisit D-42 before any remote real-data import, O9 or Phase 4. The D-47 not-live-tested paths and the D-45 waiver remain as recorded. Independent review stays mandatory at M4 and M6. No installs, live access, Phase 3, publication or deployment. This planning update changed docs only. |
| D-50 | **Phase 2 M0–M2 complete; self-review only (2026-10-19)** | **M0 pins:** Next/eslint-config-next 16.4.2 and React 19.3.1 take the O3 security exception (the Oct 14 RCE/DoS advisories affect Next ≤ 16.4.0); TypeScript 5.9.3 (`openapi-typescript` needs TS 5); ESLint 9.39.5 (the eslint-config-next plugins do not support ESLint 10; npm marks 9.x unsupported, dev-only); Tailwind 4.3.3; openapi-typescript 7.13.0; Playwright and `playwright-core` 1.63.0 (pinned so `@axe-core/playwright`'s open peer range cannot pull in 1.64.1; the cached Chromium build 1243 is reused, nothing downloaded); FastAPI 0.141.1, Starlette 1.6.0, Pydantic 2.13.5, uvicorn 0.53.0, httpx 0.28.1. `requirements-api.lock` is the 16-package hashed closure from `pip lock --uploaded-prior-to 2026-09-21`; `web/package-lock.json` has 470 entries, all from registry.npmjs.org with sha512, and one install-script package (unrs-resolver), installed with `npm ci --ignore-scripts`; `pip check` is clean. **M1:** a database-free FastAPI contract with 15 paths and no docs or schema routes; validation failures return a fixed `400 invalid_request` (FastAPI's echoing 422 is removed); byte-stable `web/openapi.json` and generated `schema.gen.ts`; a typed `ApiClient` with HTTP and mock implementations; the `synthetic-620` generator uses the real `normalize()`, reproduces the documented shapes, and its mock data validates against the Pydantic models. The production build carries neither the dataset sentinel nor mock code in client bundles. **M2:** a token-only responsive UI for Library, item detail (triage, revisions, removal, provenance), Import, Learning and Data controls. The route is `/data-controls` because a local settings read rule covers `data/` paths. The plan section 9.1 matrix (30 states × 5 viewports) passes, plus the V5, V6, V8, V9, V10 and 320 px checks. | Gaps: Node is still 22.14.0, and the owner must install 24.21.0 before M5/M6 acceptance; V14 is unmeasured until M5; V15 owner review is pending; transitive npm packages are not audited (the guard denies `npm audit`); Starlette warns that `httpx2` will replace httpx for its test client. Self-review fixed: 4 px target spacing, a `/search` query-model rejection, a 0.11 detail-page layout shift from skeleton reuse, a triage "Saved." confirmation lost on remount, and Next's auto-generated `web/AGENTS.md` (disabled with `agentRules: false`). Mock evidence is UI evidence only, never P2-02/P2-05 evidence. |
| D-49 | **Shared Codex/Claude Code workflow (2026-10-18; owner-requested)** | Both tools follow one workflow in [AGENTS.md](../AGENTS.md) ("Shared agent workflow"). The tracked "Current handover" below is the single cross-tool handover. `CLAUDE.md` and `.claude/` stay local adapters with no extra authority. Agents resume from Git state and the handover, then continue the approved milestone without re-planning. One development session continues across self-review milestones. Every milestone ends with the same seven-item report. One independent reviewer session per phase is resumed for each gate (D-41). | A new development or reviewer session is opened only when context is lost, independence would be broken or the owner asks. Either tool may take over at a milestone boundary. Review gates and approval boundaries are unchanged. |
| D-52 | **M3/M4 implemented; self-review PASS, independent M4 review pending (2026-10-19)** | Local-only `0002`, annotations, literal FTS, pins, import/removal/erasure and a session-protected FastAPI-to-SQLite service. Legacy compatibility stays on eight migrations; local `LibraryRepository` explicitly enables the ninth in the same ledger. | 34 focused tests pass; full offline suite 201 run / 200 passed / one expected symlink skip. OpenAPI/generated types and `0001*` unchanged; typecheck PASS. Stop before M5 for independent API/security review. [Evidence and limits](phase2-m34-verification.md). |

| D-53 | **Independent M4 FAIL; three approved repairs self-review PASS, re-review pending (2026-10-19)** | Guard revision-selection DELETE with owner-specific explicit erasure authority; compare actual evidence for conflict counts; align removal/detail/list membership scope. Three failing regressions reproduced the findings before implementation changes. Only unaccepted `0002` is amended; `0001*` remains unchanged. | Focused 41/41; full offline 208 run/207 passed/one expected skip, no failures/errors. Same independent reviewer must re-verify; no M5. [Repair evidence](phase2-m34-verification.md#independent-findings-and-approved-repairs-d-53-2026-10-19). |

| D-54 | **Independent re-review FAIL on R1b; R2/R3 closed; R1b repair self-review PASS (2026-10-19)** | A non-author re-review closed R2, R3 and amended-`0002` upgrade/checksum behavior. It found R1b (high): explicit-rowid `INSERT OR REPLACE` removed a pin without firing the DELETE guard, so later imports promoted over it. The owner authorized only the narrow guard fix: `selection_insert_guard` now also refuses an existing `rowid`. Only unaccepted `0002` changed. New checksum `1c11572261e290bbda91a2a42aaa4d5aaaa9eefe5e230ad855ceb72ec79bab6c` (previous `599b8bf5…` databases fail closed). | Regression red→green; focused 42/42; full 209 run / 208 passed / one expected symlink skip. The re-review session implemented the fix, so a different non-author reviewer must verify R1b; M5 BLOCKED. Accepted `item_revisions` has an FK-off rowid-REPLACE gap, recorded for an owner decision. [Evidence](phase2-m34-verification.md#independent-re-review-and-r1b-repair-d-54-2026-10-19). |
| D-55 | **Owner-approved UI amendment A1 (2026-10-19)** | Owner's V15 rework direction, recorded as [plan section 17](phase2-plan.md#17-amendment-a1-d-55-warm-editorial-ui-and-saved-post-images): warm editorial light theme (ivory, charcoal, deep teal); organized library with workflow views and filter chips; balanced original-text cards; reading-first detail; persistent four-tab mobile navigation. Eligible saved-post images display automatically: the browser loads them directly, lazily, with no referrer, from exact allowlisted HTTPS hosts (`pbs.twimg.com`), with a visible opt-out and designed fallbacks. Only the needed contract/CSP/test changes: `ItemSummary.media` (≤ 4), CSP `img-src`, V13 image and opt-out-key exceptions. No image proxy, scraping, server download or media storage. | Supersedes the plan's "media as links only", "no third-party media" and `img-src 'self' data:` text, but only as section 17 states. The image host learns viewer address and view timing (owner-accepted, opt-out available). The opt-out key is the only browser-storage write. |
| D-56 | **M4 closed on the owner-reported independent R1b PASS (2026-10-19)** | The owner reports that a reviewer who authored none of R1b independently accepted it: original bypass reproduced, refused for every REPLACE/alias/rowid form with FK and `recursive_triggers` on/off, pins byte-identical, normal inserts, additive imports and owner-wide erasure correct, `0002` checksum `1c115722…` matching the guard-only change, focused 42/42, full 209 run / 208 passed / one expected symlink skip. This development session records that report; it did not rerun the review in its development role. | The review ran in the review-only first part of the same Claude Code conversation that then became the M5 developer. That conversation authored M5/A1 and **cannot** be the M6 independent reviewer. M5 may proceed; M6 needs a non-author reviewer. The `item_revisions` FK-off gap stays an open owner decision. |
| D-57 | **Owner M5 checkpoint decisions (amendment A2) and M5 self-review PASS (2026-10-20)** | Owner approved ([plan section 18](phase2-plan.md#18-amendment-a2-d-57-m5-checkpoint-decisions)): (1) SEC-1: replace the leaking `next.config` rewrite with a minimal fixed-target, loopback-only transport proxy that preserves every FastAPI check and cannot log private search text; (2) first-load JS budget **180 KiB compressed transfer** on production builds; (3) browser key `chitragupta.post-images` for the image opt-out flag only, with no external image request while opted out; (4) V15 approved (owner will also check locally); (5) verify and fix the `item_revisions` FK-off bypass by an additive forward migration. Implemented: `web/src/app/api/[...path]/route.ts`; `0002a_revision_rowid_guard` (red→green); stricter storage/opt-out tests; route-change focus repair. | Self-review only. Python 212/211/one symlink skip; focused 62/62; mock 221 passed/59 skipped/0 failed; integrated 105/105; V14 p95 87/61 ms, first-load JS 145.7 KiB. Self-review workflow (10 agents) fixed one origin-validation leak path; new unfixed owner decision: the same rowid-REPLACE pattern on `import_records` (high; sealed records removable even with foreign keys on), `import_capture_seals` and `items`. [Evidence](phase2-m5-verification.md#results-2026-10-20-final-tree). Next: owner local check, O8, M6 independent non-author review. |
| D-58 | **Owner decision: mandatory independent review removed for Codex and Claude Code (2026-10-20)** | Evidence-based self-review with focused regression tests replaces every mandatory independent review: milestone and phase gates, FAIL closure and the step before any live, destructive or publication action. Required evidence: failing-first reproduction, a focused regression, rerun of the original reproduction plus focused and full suites (integrated suite when the browser path is affected), a diff read against the affected invariants, evidence newer than the files it covers, exact commands and counts, labelled self-review. The same session may review and repair. Updated: `AGENTS.md` (rules 5 and 8, Phase 2 stops, shared workflow), the review skill, plan amendment A3 ([section 19](phase2-plan.md#19-amendment-a3-d-58-self-review-replaces-independent-review-gates)), `mvp1-foundation.md`, `data-and-ingestion.md`, README and the local Claude adapters. | Supersedes D-41's gates and reviewer continuity and the plan's M4/M6 independent reviews. Independent review runs only if the owner asks. Owner approval boundaries are unchanged (installs, private data, O8, O9, live access, destructive steps, publication, deployment, Phase 3). Recorded independent verdicts (D-33/D-34, D-39, D-42, D-44, D-47, M4/D-56) remain history. |
| D-59 | **M6 readiness findings F1/F2 repaired; self-review PASS (2026-10-20)** | A non-author read-only M6 readiness review returned FAIL on two confirmed defects. **F1 (high):** erasure left erased body words and user titles readable in the database file, because FTS5 deletes leave terms in live index segments that `VACUUM` keeps. Fixed by an FTS5 `'optimize'` inside the erasure transaction. **F2 (high, SQL-guard level):** explicit-rowid `INSERT OR REPLACE` removed sealed records or seals with foreign keys on, and items or runs with them off. Fixed by additive library-only migration `0002b_evidence_rowid_guards` (`63b1ff37…`); accepted `0001*`/`0002`/`0002a` unchanged. Both regressions red→green (8 failures → pass); focused 89/89; full 214 run / 213 passed / one expected skip; integrated 105/105 on rerun (first attempt hit one browser-closed environment error); V14 p95 86/68 ms, 145.7 KiB. [Evidence](phase2-m5-verification.md#m6-review-findings-and-repairs-d-58d-59-2026-10-20). | Self-review only (D-58). Existing local databases need `chitragupta migrate` for `0002b`. The Phase 1B eight-migration path keeps the F2 gap; the guards stop mistakes, not a hostile local writer; copies, backups and media remnants stay outside erasure. Single-process scope, post-commit erasure maintenance and local-only erasure authorization still need owner acceptance at M6. |
| D-60 | **Owner-approved amendment A4: 31 representative screenshot baselines (2026-10-20)** | V12 screenshots now cover 14 cells at mobile-390 and desktop-1440 plus 3 at tablet-768 ([plan section 20](phase2-plan.md#20-amendment-a4-d-60-representative-screenshot-baselines)). Every matrix cell is still rendered and asserted (V2–V4, V7) at all five viewports; V5, V6, V8–V11, V13, V14 and the integrated suite are unchanged. One declared `SNAPSHOTS` list in `web/tests/ui/matrix.spec.ts`; 134 baseline PNGs and two empty baseline folders deleted (165 → 31, 18.4 → 5.1 MiB). The full gallery stays in Git history at `8de764d`. | A purely visual regression with no other symptom on a dropped cell or viewport no longer fails automatically (owner-accepted trade-off). Results in the current handover. |
| D-61 | **Owner-approved Dev DB integration (2026-10-21), A5** | Explicit local/Turso library/API modes using existing bounded Hrana, exact ignored `.env.chitragupta-dev` access, offline tests first, then one metadata preflight / compatible forward migration / isolated synthetic verification capped at 100 HTTP requests including close. Shared permission exception is in AGENTS.md; Claude's local file guard allows only read access to the exact Dev env file. | No personal DB, private export, installs, reset, publication or deployment. Remote erasure disabled. O8 and Phase 2 closure remain gated. [Evidence and exact startup](dev-db-integration.md), [A5](phase2-plan.md#21-amendment-a5-d-61-approved-dev-db-integration-2026-10-21). |
| D-62 | **Final Phase 2 acceptance self-review PASS (2026-10-26)** | Reviewed the complete current tracked diff and all four untracked files for D-61/A5 and affected core workflows. Existing offline and bounded live evidence supports the changed paths; the owner now confirms real import, search, notes persistence after restart and mobile UI acceptance. No confirmed defect found; no additional test or private/remote run needed for this scoped review. | Owner testimony is real-use acceptance evidence, not a new agent execution or the plan's exact private P2-02 count report. Formal Phase 2 closure, including disposition of the existing operating limits, remains the owner's decision. No broader audit, Phase 3 or publication authority. |

| ID | Status | Decision and reason | Consequence / revisit trigger |
| --- | --- | --- | --- |
| D-63 | **Owner closes Phase 2 / PASS (2026-10-27)** | Accept D-62's scoped self-review and owner-attested real import, search, notes persistence after restart and mobile UI acceptance. Accept the recorded operating limits: single-process loopback runtime; finite request/deadline/response bounds; remote erasure refusal; no replay after uncertain writes without authorized reconciliation; local erasure post-commit maintenance and backup/media remnants outside its guarantee. D-48/D-60 bounded accepted risks remain scoped as recorded. | Disposes the remaining Phase 2 closure/O8 acceptance gate using this evidence; no repeat private audit is required, no exact private P2-02 count report or new test run is claimed. Phase 4 hardening and all new access/publication gates remain. |
| D-64 | **Expanded 3A–3D programme approved (2026-10-27); implementation separately gated** | Approve the consolidated product/architecture programme: organize/cards/discover; guided lessons/tutor/non-sensitive memory; user-controlled research/evidence; connections/brainstorming/editable plans. This amends the earlier programme exclusion of these deeper workflows. | Original P3-01–P3-06 and Phase 4 boundaries remain. A bounded evaluation/implementation milestone needs explicit approval; no coding, migration, install, provider use or framework selection is granted by programme approval. |
| D-65 | **Bounded task-scoped chitragupta-dev access approved (2026-10-27; source-read clarification)** | Within an explicitly authorized task/milestone, use existing bounded Hrana for the exact Dev target, with recorded operations, isolated synthetic writes, finite cumulative request/runtime limits including close, and stop conditions. An approved task may also read existing imported public X post bodies and non-secret source metadata from Dev when specifically needed. Exact ignored root Dev env may be read into memory only as needed; never disclose values. Offline checks and D-58 self-review precede live work. | Follow AGENTS.md's bounded Dev policy; resolve missing material bounds before access, without re-asking for covered actions. The source-read clarification does not authorize bulk exports, external AI/provider disclosure, private annotations/memories, the personal DB, remote erasure/reset, receipt reuse, unapproved migration/cleanup or uncertain-write retry. D-61's completed 75/100 run is history, not a fresh allowance. This documentation task accesses no DB or credentials. |
| D-66 | **Greater Codex/Claude autonomy within authorized milestones (2026-10-27)** | Both agents choose routine details, run authorized checks, repair in-scope defects, self-review and update the canonical handover without repeated permission requests; continue through already-authorized milestones. | Stop at a new owner gate, material scope/budget uncertainty, exhausted limit or three unsuccessful fix attempts. No expansion of installs, private/live/provider access, destructive actions, Git publication or Phase 4. Hooks remain in force; report conflicts rather than bypassing or changing them without authorization. |
| D-67 | **One comprehensive 3A–3D plan and one owner approval; existing workflow amendment reconciled here 2026-10-28** | Local `main` at `94c5078` already records D-67 in AGENTS.md, README, foundation and consolidated specification, but has no D-67 decision-table row. Preserve this single working-copy reconciliation: plan all milestones, acceptance/E1–E5, dependency/install and bounded Dev tasks together, then execute continuously after one owner approval. This is the existing workflow decision, not a second implementation approval. | Replaces per-milestone approval cadence only. The plan was initially proposed; D-68 below now records its actual section 10.1–10.3 approval. Provider/private/destructive/publication/Phase 4 boundaries remain except the precise D-68 copied-export read exception. Do not duplicate D-67 or infer newer remote-main state; no fetch/publication occurred. |
| D-68 | **Owner approves plan sections 10.1–10.3 with narrow amendments (2026-10-28)** | Approve the existing [M0–M9 implementation envelope](phase3-implementation-plan.md), subject to all prerequisites; Claude Code leads continuous implementation without routine owner checkpoints. Allow local read-only use of the owner's copied X_bookmark export only after its exact ignored `tmp/` path is supplied; never alter it, invent substitute user data or disclose it externally. Retain deterministic synthetic tests. Plan one post-3A checkpoint for short-lived Sarvam/Groq/OpenRouter credentials, disclosure consent and finite canary limits. Evaluate/pin suitable zero-price OpenRouter model/upstream routes against measurable quality, availability and privacy criteria; verify M0 OS isolation without weakening safeguards. | M0–M9 design/order and install/Dev limits unchanged. No model calls are authorized by credential availability or this record; copied export never enters canaries. Continue 3B–3D autonomously after the checkpoint, including unaffected offline work if activation is blocked. Missing exact export path blocks only that read; OS isolation, human quality evidence and Dev target/backup prerequisites remain. This Codex turn is documentation-only; no implementation, installs, DB/API calls, hook changes or Git publication. |
| D-69 | **Narrow D-68 amendment: real-bookmark OpenRouter canary (owner-approved 2026-10-29)** | Supersedes, for this canary only, the 10.1.1/10.4 rule that the copied export never enters canaries. Up to 12 owner-selected posts from the owner-supplied copied export may be sent as post text plus `body_state`/`truncated`/`language` (no handle, title, URL, media, IDs, timestamps or notes) to OpenRouter and exactly two pinned routes: `xingchen-agi/xing4.0-29b-a4b:free` on Phala (ZDR) and `nvidia/nemotron-3.5-super-vl:free` on Nvidia. For Nvidia, the owner **explicitly accepts unknown upstream retention/training practices** and allows `zdr:false` for that route only; no further privacy research. `data_collection:"deny"` stays, along with the owner's account settings with training (paid/free) and prompt logging off. Per model: ≤ 24 inference + 2 endpoint zero-price checks; USD 0; no fallback or retries; concurrency 1; canary day **2026-10-30 UTC** only. **Amended by the owner (2026-10-29):** the agent may automatically select up to 12 representative posts **from the first 40 records** of the approved export. The choice is deterministic and local (`canary select`: at most one metadata-only post, the rest text posts spread from shortest to longest within the input bound). The ignored selection file is generated locally; no IDs or content reach the agent conversation. The canary day **moves to 2026-10-29 UTC**. All other limits, privacy settings and stop rules are unchanged. | Purpose: E5 card/categorization quality comparison only. Outputs go to ignored local `tmp/` files for owner review, never to the app/Dev DB, tracked files or the agent conversation (aggregates only). No general activation: `PINNED_ROUTE` stays `None`. No other model, upstream, provider, private source or later use. Groq/Sarvam disabled. |
| D-70 | **Owner waives the Dev backup/restore prerequisite; authorizes OpenRouter diagnostics (2026-10-30)** | **Dev:** `chitragupta-dev` data is disposable and reproducible, so plan 10.3's backup/restore prerequisite is waived **for the bounded `phase3-final-synthetic-v1` verification only**. It allows limited schema checks, a controlled forward migration of exactly the checksummed pending migrations (one transaction, after preflight), and isolated synthetic reads and writes. Every other 10.3 bound is unchanged: 180 requests / 600 s, one invocation, no retry, stop on uncertainty, synthetic owners only, no delete/erasure/reset, no personal DB. **OpenRouter:** opt-in structured diagnostic logging (fixed fields; never secrets, prompts, bookmark content or raw responses), tested offline first. Then up to **20** live diagnostic requests in total: synthetic prompts, verified zero-price routes, no retries/fallback, hard USD 0, stop on unexpected charge or uncertainty. | Purpose: identify the D-69 429/404 causes and prove Phase 3 schema/domain compatibility on Dev. It is not provider activation (`PINNED_ROUTE` stays `None`), not real-data use, and not publication. |

| ID | Status | Decision and reason | Consequence / revisit trigger |
| --- | --- | --- | --- |
| D-71 | **Owner-approved new product direction: real Sarvam-powered Learn as the first usable release (2026-11-01)** | **Problem:** the M0–M9 build passed its tests but was not usable. No real model was active, all model work waited for a terminal `learning-run` command, and most UI tests ran against mocks. The owner reviewed the product/architecture proposal and approved one end-to-end workflow: open a post → Learn → ask naturally → real Sarvam answer → follow-ups → resume after a restart. **Provider:** Sarvam `sarvam-105b`, streamed, replaceable behind one adapter, with no other provider added. **Budget:** **₹100 total** initial testing allowance, enforced in code with a 400-request cap and worst-case reservation and settlement. ₹500, or the proposal's ₹1,000/month, is **not** authorized. **Data:** agent-run live tests use invented content only; no private export, Dev or personal database access. | **Future work, not completed or authorized by this decision:** the broader taxonomy redesign, GitHub ingestion, Research redesign, embeddings, single-process static hosting/launcher and obsolete-table cleanup. Each needs its own owner approval. Older lesson/tutor/draft workflows stay unchanged. Raising the allowance needs a new owner decision and a code change. |
| D-72 | **Owner-approved: automatic topic organization and a topic-first Home (2026-11-01/02)** | **Approved scope:** an editable category → topic → subtopic tree, including a dedicated GitHub category; automatic local organizing; correction learning and a review inbox; background jobs triggered by import and by a Home action, with no worker commands; a topic-first Home with nested browsing, counts, search and sort. **Dependencies:** FastEmbed 0.9.1 plus its closure, hash-locked in `requirements-phase3.lock`, and a small local CPU embedding model chosen by measurement. The owner named `BAAI/bge-small-en-v1.5` as the starting candidate, required evaluated alternatives, and ruled out falling back to character n-grams. **Data:** read-only aggregate inspection of the owner's copied export at `tmp/x_bookmarks.json` (D-68 path supplied). **Sarvam:** decides final placements only when the owner starts a capped job, inside the **shared ₹100 Learn allowance** (D-71); no bulk calls otherwise. | **Not in scope:** GitHub sync or Stars import, Research, deployment. The precision of automatic placements on real posts is unmeasured (no owner labels); the review inbox and the owner's corrections are the safety net. Placed posts are not re-checked when topics are added. Design, measurements and steps: [library-map.md](library-map.md). |
| D-73 | **Owner-requested: real, read-only GitHub Stars integration (2026-11-02)** | **Scope:** import every public starred repository through GitHub's official REST API, using the owner's token from the ignored root `.env.chitragupta-github-local` (`GITHUB_STARS_TOKEN`; server-only, never stored, logged or sent to the browser or Sarvam). **Sync:** automatic and manual, incremental (README ETags), rate-limit aware, with retries and restart recovery. **Storage:** README-first; repositories are first-class `github` items keyed by numeric repo id. Unstarred repositories are kept and marked, never deleted. **Repository Learn:** persistent Sarvam conversations over the saved README, plus bounded on-demand reads of ≤ 3 public source files at an exact commit. The references are stored per answer for the future Research engine. **Verification:** a bounded live GitHub check with the owner's token; Sarvam credits must not be spent in agent testing without separate authorization. | **Not in scope:** the Research workflow, private repositories, cloning, any GitHub write, deployment. Notes and triage on repositories are not implemented yet. The first real Sarvam answer about a repository is the owner's test. Design, evidence and steps: [github-stars.md](github-stars.md). |
| D-74 | **Owner-approved: Docker Desktop, GitHub Actions CI/CD and private GHCR (2026-11-02)** | **Scope** ([requirements](chitragupta-docker-cicd-requirements.md)): production images for the real FastAPI backend and Next.js frontend; Docker Compose on this PC only (`127.0.0.1`); SQLite in a persistent named volume; runtime keys as read-only secrets to the backend only; PR checks; private GHCR publishing after merges to `main` with the job-scoped `GITHUB_TOKEN`. **Approvals (IDs 0–11):** branch; Docker checks, base-image pulls and local builds; a copy of the owner's stopped library (`%TEMP%\chitragupta-phase3-manual\library.sqlite3`, original untouched) in the persistent volume, with pending migrations on the copy only; one real GitHub sync plus one incremental (~65 requests); up to **3** real Sarvam calls in total under an enforced cap; action SHA lookup; local workflow files. **Not approved:** push, publish, deploy, automatic deletion of old GHCR versions, `down -v` on the real project. | Mobile/public access, VM deployment, Turso and Research stay out of scope. The workflows first run when the owner pushes. Design, steps and evidence: [docker.md](docker.md). |
| D-75 | **Owner-requested: real AI Research in the Docker app (2026-11-03)** | **Scope:** start Research from a saved post or repository; Sarvam proposes sources (the post's links, commit-pinned repository files, and web pages only while *Share the question…* is granted) and writes evidence-backed report versions from the extracts the owner allowed it to read. The Phase 3C permissions, exact-URL fetcher, immutable evidence, assessments and append-only reports are reused unchanged. Citations are matched word for word against the saved extracts; unmatched findings are saved only as "insufficient". Calls share Learn's key, zero-retention confirmation and ₹100 allowance. Background steps (`0007_research_ai`: runs and suggestions) survive restarts; an interrupted step is reported as such and its hold settled. A seccomp-sandboxed Linux extraction worker makes page reading work in Docker; Compose enables fetching by default. The offline draft panel is removed from research sessions. | **Not in scope:** lessons, memory, brainstorming, X sync, deployment, UI redesign, own web search. Live Sarvam/fetch/GitHub checks on the owner's real stack need the owner's approval (listed in the handover). Design and testing steps: [research.md](research.md). |
| D-76 | **Owner-requested: simpler agent development permissions (2026-11-03)** | Routine development needs no per-command approval: Docker builds/Compose/container tests, `.venv` Python and dependency installs, npm, Playwright, local servers, public-network requests, read-only Git and `git fetch origin`. **Still prohibited:** `git add/commit/push/merge/pull`, publishing (`gh pr create/merge`, `docker push`, `npm publish`), Git forms that discard work, credential exposure (key files are never displayed or copied; applications load them themselves). **Confirmed per command, never silent:** deleting Docker volumes or database/backup files, history-rewriting Git, branch switching on a dirty tree. The Claude Code guard became a short denylist; the `.claude/task-permissions.json` approval cache is retired. AGENTS.md rule 9 and the Git paragraph are aligned. | Paid APIs, live/private data, deployment and Phase 4 boundaries are unchanged. The guard is a backstop, not a sandbox (interpreted code can still do anything its runtime allows). |
| D-77 | **Owner-approved: Revision 2 direction of the Learn/Research/Ask plan; S0 only authorized (2026-11-04)** | **Authorization:** [learn-research-ask-plan.md](learn-research-ask-plan.md) revision 2 is approved as the direction, and **S0 only** is authorized.<br>**O1/O6:** at most **₹5 additional** across all Sarvam calls combined (105B, Prism, checks and retries), enforced; no paid third-party search.<br>**O2:** relevant saved library information may be shared with Sarvam for Learn, Research and Ask My Library: saved posts, repositories, notes, evidence, reports and earlier answers when useful.<br>**O3:** one investigation-level approval replaces per-page approval; 6 searches, 12 pages and 2 rounds are configurable starting defaults.<br>**O5:** keep the existing runners; no GPT Researcher, LangGraph or investigator container for this build.<br>**O7:** the owner confirms the Sarvam training opt-out; the zero-retention configuration is to be verified.<br>**O4 (general web search) stays open.** | **S0 result: PASS** (self-review), ₹0.5872 spent. Results in [plan section 16](learn-research-ask-plan.md#16-s0-results-2026-11-04-claude-code-self-review).<br>**Not authorized:** S1 and later stages, paid search, commits.<br>**Note on O2:** it widens the D-71 Learn disclosure rule (notes were never sent). Implementing it in S4/S5 must follow this decision. |
| D-78 | **Owner-authorized legacy cleanup; agreed roadmap order (2026-11-05)** | **Retired:** Plans and Brainstorms (pages, nav links, `/api/v1/plans*` and `/api/v1/brainstorms*`, `action_plans.py`, their schemas, brainstorm/plan draft kinds and fake outputs, the drafts panel) and the library-wide lexical `/connections` page with `/api/v1/connections*` and `connections.py`. Item-level Connections (S5, `knowledge/links.py`, `/api/v1/items/{id}/connections*`) replace it on item and repository pages. **Kept:** migrations `0003d_plans`/`0003da_assist_runs` and every historical row (no data-removal decision); owner erasure still deletes those rows (`RETIRED_TABLES` in `library.py`); historical brainstorm/plan draft runs are never claimed, sent, listed, adopted, dismissed or cancelled. Research drafts (`/api/v1/drafts`, `research_draft` only) stay as an API with no UI. **Roadmap, in order (only step 1 is authorized):** 1. legacy cleanup (this decision); 2. Research improvements: general web search (evaluate Tavily's free API first; provider not final), report depth and readability, source quality and recall; 3. evolving knowledge graph: evaluate Cytoscape.js before adopting it, reuse SQLite and the existing embeddings, concepts and evidence-backed relationships with Confirm/Reject/Correct feedback, automatic updates of affected knowledge when sources change; 4. better Ask and Learn: graph relationships for retrieval and context, fix weak connection classification, assess citation quality; 5. proactive knowledge discovery: genuinely useful new connections with bounded processing and cost; 6. personalized learning and application: recommend concepts, experiments and practical applications from explicit learning feedback. | Steps 2–6 are roadmap only and each needs its own owner approval (paid APIs and provider choice included). Dropping the retired tables needs a separate, explicit data-removal decision. Evidence: Current handover below. |
| D-80 | **Owner-authorized knowledge quality milestone (2026-11-09)** | **Scope:** better concepts, connections, discoveries and learning recommendations; plain-English, evidence-grounded explanations of concepts and connections (cached, on request); verification of the Sarvam 105B, Prism and Tavily integrations through the real application path. No UI redesign, graph visualisation change, new database, framework or service. **Spending:** a new ₹5 cumulative allowance for Sarvam 105B and Prism together (retries and verification included), ledger `tmp/kq/spend.json`; Tavily free tier only. **Real library (owner answer in session):** a read-only copy of the Docker volume's library in ignored `tmp/kq/`, analysed locally with concept labels, counts and short quotes visible to the agent; nothing copied into docs, fixtures or chats beyond short examples; up to about 10 real items may reach Sarvam/Prism for explanation tests. No deletion of real data, no staging, commit, push or deployment. | Results, spend and limits: Current handover below and [knowledge-graph.md](knowledge-graph.md#quality-rules-d-80). The `synthetic-620` items found in the real library stay until the owner decides (see the handover). |
| D-79 | **Owner-authorized D-78 roadmap steps 2–6 in one continuous run (2026-11-06)** | Approved for this run: (2) Research improvements with Tavily alongside the scholarly providers, keeping the app's own safe fetching and citation validation (search snippets are never evidence); (3) an evolving knowledge graph in SQLite (no graph database), reusing embeddings, indexing and item-level Connections, with Confirm/Reject/Correct feedback, revised/deleted-source handling and incremental updates (evaluate Cytoscape.js first); (4) graph-aware Learn and Ask with citation-support checks; (5) bounded proactive discovery with feedback and no uncontrolled AI calls; (6) a personalized learning path from explicit owner progress only (never inferred from saving, reading or asking). Routine implementation, dependencies, local testing and fixes need no further approval. **Spending:** a new ₹5 cumulative testing allowance for Sarvam 105B and Prism combined (retries and verification included), separate from the S0–S7 spend, ledger `tmp/d78/spend.json`. **Tavily:** free-tier API testing only, no paid fallback; key in its own Git-ignored `.env.chitragupta-tavily-local`, mounted as a read-only Docker secret, loaded only by the app and never inspected, printed, copied or committed; no private notes or library content as queries. Plan and Brainstorm are not revived. No staging, commit, push, merge or deployment. | Results, limitations and spend: Current handover below; [knowledge-graph.md](knowledge-graph.md), [research.md](research.md#web-search-with-tavily-d-79-free-tier-only). |
| D-81 | **Owner-approved v2 "Ledger" UI/UX redesign; implementation approval (2026-11-11)** | Implement the approved interactive prototype ([tmp/ui-ux-preview](../tmp/ui-ux-preview), design-only) in `web/`. Approved choices: Library leaves primary navigation (Saved views Everything, Posts, GitHub Stars and Review stay reachable from Home, Search and links); phone navigation is five tabs (Home, Knowledge, Ask, Research, More); Ledger day/night themes, bento layout, restrained glass, editorial type with system fonts only; Cytoscape.js with fCoSE and performance safeguards; explicit-only D-80 concept and item-pair explanations that show evidence, stored state and the actual cost; the Devanagari mark; at most ₹3 of live explanation testing. Only demonstrated limits may add small read-only endpoints (no migrations, no change to the graph's intelligence). | Two read-only endpoints were added (line evidence; starred-repository list). Owner acceptance is required before merging or deploying. Revisit if the owner changes navigation, theme or the explanation cost rules. |
| D-83 | **Owner-approved v2 plan, 2026-12-27** ([v2-plan.md](v2-plan.md)). | Steps: (1) monthly ₹100 Sarvam allowance (UTC calendar month) and passphrase sign-in with persistent sessions; (2) always-on server with Cloudflare Tunnel + Access and off-server backups; (3) AI-built knowledge graph within the monthly budget; (4) official X API bookmarks/likes, read-only, ≤ $3/month; (5) YouTube/Reddit through official OAuth APIs and an AI lookup-tool layer (official free APIs first, then Monid) that keeps exact source URLs; (6) Today page and simpler screens; (7) browser-only assistant with no logged-in accounts. SQLite stays; PostgreSQL deferred until multi-user. | Step 1 is authorized now. Each later step that spends money, connects an account, deploys, or reads private data still needs the owner's go-ahead at that step. Supersedes D-71's "₹100 in total" wording. |
| D-82 | **Owner-approved plan and implementation testing budget, 2026-11-21.** | Use BERTopic and Microsoft GraphRAG for understanding and connecting X saves and starred repos. Keep SQLite, omit Neo4j, improve Knowledge and the immediate item explanation. Enter separate Research from a selected pattern. Preserve other UI and working workflows. | Follow the [approved knowledge experience plan](knowledge-experience-plan.md) when the owner starts Codex. All six steps form one assignment. Live calls share one ₹8 cumulative cap across providers, retries and verification. |

### Current handover (2026-12-27, D-83 v2 Step 1: basics)

Branch `feat/v2-basics` from `main` `56b91bf`; all changes uncommitted and unstaged for owner review. The
untracked owner draft `docs/CHITRAGUPTA_V2_ARCHITECTURE_AND_CLAUDE_CODE_SPEC.md` was carried over untouched.
Plan: [v2-plan.md](v2-plan.md).

- **Monthly allowance:** ₹100 / 400 requests and owner feature caps now count the current UTC calendar month;
  open holds always count (`ai/budgets.month_start`, `THIS_MONTH`). No schema change. UI text says "this month".
- **Passphrase sign-in:** migration `0017_owner_access`; `chitragupta/access.py` (scrypt hash, session store);
  `Sessions` persists sessions as SHA-256 ids and revokes within a minute; `POST /api/v1/session` takes exactly one
  of `launch_token`/`passphrase`; `chitragupta set-passphrase` and container `set-passphrase`; unlock page has
  Use passphrase / Use launch token. OpenAPI snapshot and generated types regenerated.
- **Self-review evidence:** Python 585 run / 581 passed / 4 existing skips / 0 failures (baseline 573/569/4/0);
  web lint, typecheck, production build and type-drift byte comparison PASS (portable Node 22.23.4, the CI
  version; the machine's Node 26 is outside `engines`). Playwright mock: unlock/spending/Ask flows 18/18 at
  360/1024 px. Screenshot matrix at 390/768/1440: **21 failures pre-exist on unchanged `main`** (baselines older
  than D-82 UI changes; identical set on both trees); the only new ones were the two intended `unlock-rejected`
  baselines, regenerated. Integrated (real API) suite: **116/116 passed** (6.7 min) with
  `CHITRAGUPTA_MODELS_DIR` pointing at an existing `tmp/phase3-models` copy; without it the library-map spec waits
  forever, because this checkout has no local embedding model (environment, not code: 104 passed/1 failed/11 not run).
- **Owner actions:** run `migrate`, then `set-passphrase`; replace the expired GitHub token in
  `.env.chitragupta-github-local`. Next gate: owner review/commit, then Step 2 (always-on server) needs the
  owner's server choice and Cloudflare account.

### Earlier handover (2026-11-22, D-82 workflow and CI follow-up)

Branch `codex/d82-knowledge-experience`, base `6c1776e`, clean at entry. The owner
published the earlier repair. GitHub then reported one rate-test failure. This follow-up
fixes the simulated clock, filters graph candidates before limiting them, retrieves
revision-bound passages, checks narrower relationship claims, and adds revision-cached
opt-in save explanations. Migration 0016 adds the brief cache and job record. The
working changes include the API and generated contract, existing graph/brief panels,
CI regression, Docker enablement, synthetic verification harnesses and this record.
Leave all unstaged for owner review. See [current evidence](d82-verification.md).

Local image, web, desktop/mobile Research, generated-brief, refresh and recovery checks
passed. Cold discovery improved from 8/10 to 10/10 and controlled useful top-three
from 8/10 to 9/10. Held-out checks were 4/4 on each path. Transfer→README is still
outside the first three in that direction. Live quality acceptance remains blocked by
one available request and the existing 6/10 live quality shortfall. ₹1.005810/₹8
spent, 39/40 requests, zero new live calls. The unpublished tree awaits hosted CI
after the owner's commit/push. Final Linux self-review PASS: 573 tests in 263.239 s,
561 passed, 12 existing skips, zero failures and errors. Both local CI images built
and passed the access and recovery smoke checks.

### Earlier handover (2026-11-22, PR #27 CI repair)

Owner published D-82 as `547d7a9` on `codex/d82-knowledge-experience` (PR #27).
The checkout was clean at this repair's entry; remain on this branch. Repair edits
are unstaged/uncommitted. No Git publication, live provider or private-data action.
See [CI repair evidence](d82-ci-repair.md); original D-82 acceptance findings below
remain unchanged and are not being tuned by this pipeline-only repair.

Observed hosted CI: web PASS; Python569 run/4 failures/12 skips; image job gated.
Cause: Python job omitted the isolated knowledge dependencies. Exact four failures
reproduce in fresh API-only Linux (4/4 fail,46.262 s). CI now creates a project
`.venv`, installs API locks plus worker locks in `.venv/d82-packages`, and runs through
that interpreter. No pins or assertions are weakened. Fresh read-only/non-root Linux
also exposed Numba caching beside protected package files: dependency-only fix3 pass/
1 error. `engines.run` now uses a private temporary compiled-code cache per call,
cleaned after completion/error/timeout; source payload still stays on stdin. This
restores intended behavior without changing model, clustering, retrieval or UI rules.

Original four tests now PASS4/4 (151.112 s). Windows knowledge/graph/Learn/API
regressions PASS34/34 (330.950 s). Isolated Compose image builds, startup, access,
backup/restore and replacement/integrity checks PASS. Empty keys, unique task-only
volumes/images, loopback3317; containers stopped and synthetic volumes retained.

The first full Linux run finished569 tests:556 passed,1 failed,12 skipped
(2235.917 s). The failure exposed a real-time assumption in the rate-limit test:
60 requests could exceed its60-second window on a slow runner. Only that test now
uses the existing injectable session clock, preserving all original assertions
and adding blocked-at59s/resumed-at60s checks. Production security limits are unchanged.
API security regressions PASS17/17 on Windows (22.558 s) and Linux (107.592 s).
Final full Linux suite **PASS:569 run,557 passed,12 existing skips,0 failures/
errors,256.999 s,exit0**. All original failures and the rate-limit regression pass.
The 12 skips are10 Windows-only checks, one absent local model artifact and one
optional native libsql-client check; no new skips. The private-free tracked source
snapshot plus the exact two Python repairs is copied into a read-only/non-root,
network-disabled test image to avoid Windows bind-mount overhead. No local
`.venv`, credentials or owner data enter it. Harness-only interrupted/zero-test
attempts and the restricted Windows fixture errors are recorded separately in the
[exact evidence/commands](d82-ci-repair.md); none counts as a passing suite.

**CI repair PASS (self-review)**: actual code diff, retained/added behavioral
assertions, relevant regressions, YAML job/security invariants and whitespace
checks reviewed. No feature/model/schema/pin changes, skipped assertions or new
live calls. Changes: `.github/workflows/ci.yml`, `knowledge/engines.py`, the existing
API security regression, this handover and `docs/d82-ci-repair.md`. Original D-82
acceptance remains FAIL for its separately recorded quality/layout gaps. A new
hosted run is pending the owner's commit/push; neither has been delegated here.
Live spend unchanged at₹1.005810/₹8;39 calls, no new calls in this repair.

### Earlier handover (2026-11-21, D-82 implementation self-review)



Branch `codex/d82-knowledge-experience`; clean local `main` base `896e892`.
Changes are unstaged/uncommitted. No publication, deployment, Dev/personal DB,
real-library or private-export access. Resume this tree; do not restart the plan.
[Exact commands, evidence, artifacts and limits](d82-verification.md).

**Acceptance: FAIL (self-review).** All six steps have implementation and recorded
verification. Required useful-link improvement failed after three iterations:
old8/10, final new6/10 on the same frozen invented set. Cross-wording transfer/README
2/2 and held-out idempotency/cache4/4 recovered; zero strong assertions for the
Atlas/repost/cake-repo controls and no fabricated accepted quotes. No further tuning
or live calls after the third unsuccessful quality attempt; no owner waiver is assumed.

- Delivered: actual BERTopic0.17.4 fit/transform and GraphRAG3.3.0 relationship/text-unit
  retrieval in an isolated project worker; atomic SQLite generations, revision/owner
  guards, fairer index batches, exact source briefs, cached interpretations, explicit
  candidate checks, focused responsive Knowledge and ordered Research references.
  Current owner connections are preferred on entry and override model corrections.
  Existing source controls, Learn identity, Concepts/Discoveries/Path and old APIs
  remain. Automatic paid brief enrichment has not been enabled.
- Backend full suite:568 run/565 passed/3 skips/0 failures/errors,614.112 s, before
  final bounded default-anchor selection repair. Current relevant graph/Learn/API
  group34/34 after that repair (341.629 s). Earlier owner/fallback reproduction33/33.
- Final typecheck/lint pass; static privacy/theme suite8/8 (21.6 s); production
  build passes, including the final caption spacing. Earlier Knowledge UI21 passed/
  1 viewport-specific skip;370-concept legacy-map fixture works. No baseline changed.
- Full integrated suite:95 passed/1 failed/20 not run (11.5 min). The remaining
  Library CLS failure at1024 px is0.055898 against0.05; its isolated original case
  plus prerequisites passes7/7 (3.3 min), so it remains intermittent and unresolved.
  The earlier52 px mobile Review-count wrap was reproduced and repaired. Diagnostic
  geometry recorded in the test; thresholds unchanged. The20 later workflows then
  passed in a separate26-test group (9.2 min), including GitHub sync, Learn, Research,
  Knowledge feedback/CSP, privacy/performance and erasure. A real new-canvas CSP
  defect was reproduced and fixed using the existing initialization marker; CSP unchanged.
- Final production Next→FastAPI→SQLite desktop1440/phone390 journey PASS: both
  passages, editable question, ordered references, no automatic investigation/fetch,
  no page/console errors, mobile Escape/focus, theme/resize/back-state retention,
  metadata-only names and missing README. Five screenshots reviewed in
  `tmp/d82-demo`; final cold/selection/expansion desktop1205/164/190 ms,
  phone481/111/174 ms. Caption overlap was visually reproduced and corrected.
- Both Docker images build. Backend final image/network-disabled tmpfs probe passes
  populated pre0015 upgrade, retained note/old session, backup/restore, disabled-engine
  source fallback and normal startup health200. Final frontend standalone `/unlock`
  returns200 with networking disabled/read-only root/tmpfs only. No owner volumes
  mounted or deleted. No full Compose deployment claimed.
- **Actual live spend₹1.005810 of₹8;39 Sarvam calls;₹0 open/uncertain;28 relation jobs
  complete.** Persistent ignored ledger `tmp/d82-live/library.sqlite3`; all providers,
  features and open holds included before dispatch. Guard40 cumulative requests,
  600-second dispatch deadline per invocation. **Do not reset/replace the ledger,
  rerun `--live` or silently extend bounds.** Demo usage is synthetic, not spend.
- Remaining: improve frozen useful-link quality; reproduce/fix residual Library CLS;
  missing historical UI/job-latency comparisons, physical-phone gestures, exact
  original owner visual-break trigger, and full live investigation. Topic fit capped
  2,000 docs, unbenchmarked at that limit. Final tests use invented data; no owner's
  corpus quality claim. Task-only demo servers stopped; ledgers/artifacts retained.

Next owner gate: review these failed criteria and the finite revised quality approach
before acceptance or publication. Git actions and deployment remain owner-controlled.

### Earlier handover (2026-11-12, D-81 repair)

- **D-81 repair: prototype fidelity and Sarvam Learn `provider_rejected` (Claude Code). Verdict: PASS for the
  authorized synthetic and invented-data verification (self-review); the owner's real failing item is unverified.**
  Branch `feat/ledger-ui-redesign` @ `22ab49d` (owner's D-81 commit); everything unstaged. Nothing staged,
  committed, pushed, merged or deployed. No migration, no real-library access, no infrastructure change; the owner's
  stopped Docker containers were not touched.
  - **Sarvam Learn cause:** live probes with invented text (`tmp/ui-redesign/diag_sarvam.py`) show Sarvam answers HTTP
    400 "unable to parse raw data as a unicode string" for text holding a lone UTF-16 surrogate. `learn/sarvam.py` now
    makes outgoing text valid (split pairs rejoined, lone surrogates become U+FFFD) and logs any 4xx refusal as one
    content-free line (`Sarvam refused a request: HTTP <status> <code>, at <field>, <category> (nothing charged).`).
    Stored library text cannot hold lone surrogates (ingestion rejects them), so the cause on the owner's library stays
    unconfirmed until the owner rebuilds the backend (`docker compose -f compose.yaml -f compose.build.yaml build
    backend`, then `up -d`), presses Learn on that item and reads `docker logs chitragupta-backend-1` for that line.
  - **Real Sarvam through the real app (2026-11-12):** production Next (`CHITRAGUPTA_E2E` build) → real `chitragupta
    serve --learn sarvam` → disposable SQLite of invented posts (`tmp/ui-redesign/real_serve.py`, driver
    `real_check.cjs`; GitHub left unconfigured). App caps set first (Learn ₹0.80, Ask ₹0.60 / ₹0, others ₹0).
    Unlock, Import page, knowledge graph (8 concepts, 13 sources, 11 links); Learn on an emoji/Devanagari post and a
    readiness post: complete, shown, stored against the right item, `usage_source` reported, still shown after reload;
    Ask: complete with 7 citations; concept explanation: generated, "Done. This request cost ₹0.03.", stored after
    reload. No Sarvam refusal lines, no console errors. New spend ₹0.605459 of the ₹4 (ledger
    `tmp/ui-redesign/spend-d81-verify.json`; first attempt aborted at unlock, ₹0); with the earlier ₹0.514063
    (`spend.json`) about ₹1.12 for the repair overall.
  - **Integrated suite (real Next → FastAPI → SQLite; loopback Sarvam/GitHub stand-ins; one worker):** matrix (5
    viewports) 96 passed; session, flow, learning, lessons, research, learn, library-map, github, knowledge 16 passed;
    session, flow, security, erase 14 passed. Free RAM stayed 4.3–6.8 GB. Stale pre-v2 specs updated (test-only):
    `10-session`, `30-keyboard`, `75-learn`, `78-library-map`, `79-github`, `95-knowledge`.
  - **Fixes from reproduced integration defects:** `dashboard.tsx` Topics rows `gap-2` and no negative margins on the
    Stars/Review tile links (real rows were 0 px apart, Stars 6 px from Sync now: V4); `library-map.tsx`
    `OrganizingNote` counts only an open job or pending sorting (Saved said "Sorting 620 posts… 0 done" while only
    indexing). Regressions: the integrated reruns, mock `matrix` + `home-search` subset 32 passed / 3 skipped with
    baselines unchanged, tsc and eslint clean.
  - **Known defect (pre-existing since D-78, not fixed: needs a scheduling change):** `organize/runner.py` `_loop`
    finishes a whole index pass (passages, then the knowledge graph) before it claims a newly queued job, so on 620
    posts an owner-started Sarvam decision waits minutes showing "0 of 0 posts done". `78-library-map` documents it.
  - **Earlier evidence:** focused Python suites OK (`test_ai_platform` 11, `test_learn` 32, `test_learn_context` 4,
    `test_ask` 7, `test_knowledge_graph` + `test_api_security` 29, `test_api_contract` 6); mock Playwright batches 1–5
    pass with intended baselines regenerated after visual review. Map size: `GET /api/v1/knowledge?limit=1..400`.
  - **Remaining gaps:** Saved (list + preview pane), Ask (three-pane chat), Research, Import and Data keep their
    pre-prototype layouts apart from the compact title row; Home's search stays the topic-map form.
  - **Next (owner):** rebuild the backend image and press Learn once on the previously failing item; decide on the
    organizer queue fix and the remaining layout gaps. Nothing else is authorized.

### Earlier handover (2026-11-12)

- **v2 Ledger UI/UX redesign (D-81) implemented; self-review PASS; live explanation check PASS at ₹0.04 of ₹3
  (2026-11-12, Claude Code).** Branch `feat/ledger-ui-redesign` from clean `main` @ `b5df1b2`; everything
  unstaged (the owner commits). Nothing staged, committed, pushed, merged or deployed. No migration, no real-library
  access, no infrastructure change.
  - **Screens** (`web/src`):
    - Shell: glass pill navigation from 768 px and a five-tab phone bar with More (Import, Data, theme).
    - Search library: an overlay opened by the header or Ctrl/Cmd+K, free and local; it hands the words to Ask.
    - Session-only day/night switch (nothing stored).
    - Home: a bento of real data only (map, graph, Ask allowance, GitHub Stars, discoveries, path, shelves).
    - Saved (`/library?view=everything|posts|stars|review`); `/home/review` redirects there.
    - Knowledge (`?view=graph|concepts|discoveries|path`, `?concept=`):
      - fCoSE graph with a seeded layout, at most 400 concepts, labels by zoom level, wheel and pinch zoom.
      - Find, filters, Fit and Tidy.
      - Inspector tabs Mentions, Linked, Explain and Manage; line evidence with exact quotes.
    - Item views Source, Learn, Connections, Concepts and Organize (`#learn` and the others open a view;
      Organize sits beside the views from 1280 px).
    - Explicit marigold "paid" actions show the stored state and the measured cost of each request.
  - **Backend (read-only, owner-scoped, no migration):**
    - `GET /api/v1/knowledge/concepts/{a}/shared/{b}` (`getConceptPairEvidence`): concept reads list at most 20
      mentions, so intersecting two of them missed shared sources. `shared` equals the link weight.
    - `GET /api/v1/github/repos` (`listGitHubRepos`): no API listed starred repositories.
    - Query allowlist entry for the second route. `openapi.json` and generated types were regenerated (no drift).
  - **Evidence:**
    - Backend: focused `tests.test_knowledge_graph tests.test_github_stars tests.test_api_contract` 23 OK;
      `tests.test_api_security` 17 OK. The full Python suite was not rerun (owner instruction).
    - Web: tsc and eslint clean; `next build` OK; Playwright static 8/8.
    - Playwright UI: the matrix at 360, 768, 1024, 390 and 1440 passes, with screenshot baselines regenerated after
      visual review. Every failure from the stopped full run was fixed and rerun per spec/project.
    - Integrated (live-backend) Playwright suites were updated but not run.
    - Live check (`tmp/ui-redesign/live_explain.py`, invented posts only):
      - Concept explanation 200 at ₹0.0212, pair explanation 200 at ₹0.0186; repeats were stored and free.
      - Ledger: `tmp/ui-redesign/spend.json`.
  - **Known limits:**
    - The graph overview still returns at most 40 concepts (the drawing cap is 400).
    - Starred-repository sort reads one key per repository.
    - At 390 px the fifth item tab wraps onto its own row.
    - The Knowledge graph remains a drawing; the Concepts view is the keyboard path.
  - **Next:** owner review and acceptance, then commit and merge. Nothing else is authorized.

### Earlier handover (2026-11-09)

- **Knowledge quality (D-80) done; self-review PASS; live verification PASS within ₹0.27 of the new ₹5
  (2026-11-09, Claude Code).** Branch `feat/knowledge-quality` from clean `main` @
  `b9918ee`; everything unstaged (owner commits). Nothing staged, committed, pushed, merged or deployed.
  - **Found in the real library (read-only copy, D-80):**
    - 620 of its 1,308 items come from the invented `synthetic-620` test export (`tests/synthetic620.py`,
      envelope owner `synthetic-owner`). They arrived on 2026-10-31 in an import 38 minutes before the owner's
      real export. They are the "test-like" concepts and recommendations ("Query Planner Log", "honest
      caveats", "laptop-sized dataset").
    - Nothing was deleted. Owner decision needed: remove those items (item removal is soft and reversible) or
      keep them.
    - Defect: the Windows app could not open the Docker library (`migration_checksum_mismatch`). Migrations
      0009–0012 were read as cp1252 on Windows; they are now read as UTF-8, and old Windows checksums are still
      accepted.
  - **What changed** ([knowledge-graph.md](knowledge-graph.md#quality-rules-d-80)):
    - Concept rules: an ordinary-English lexicon taken from the embedding model's own vocabulary, plus boilerplate,
      link, number, platform and contraction filters, and sentence-start and SHOUTED-text handling.
    - Connections are judged by the specificity of shared concepts (inverse document frequency, phrase bonus,
      broad-topic discount) together with meaning similarity. Each has a strength, a kind and a plain-English
      why, and is never repeated or double-counted. Reposts are labelled `duplicate`.
    - Discoveries: strong and non-duplicate only, preferring a post with a repository, at most one per item; an
      open one that no longer qualifies is hidden.
    - Recommendations: association with your marks, push-down from *not interested*, de-duplication, `basis:
      library` instead of the mislabelled `recent`, and `why`, `evidence` and `next_step` on each.
    - Cached, grounded Sarvam explanations of a concept or a pair (`/knowledge/concepts/{id}/explanation`,
      `/knowledge/pairs/{a}/{b}/explanation`).
    - Prism typing skips neighbours that only share an author or topic.
    - Migration `0014_knowledge_quality`: rebuilds derived graph rows, keeps concept ids and every owner decision,
      and adds `knowledge_explanations`.
    - Web: only mocks, generated types and the one basis sentence; no redesign.
  - **Real-library evaluation** (`scripts/kq/evaluate.py`, owner's 688 real items, synthetic import excluded in
    the work copy; agent-judged samples of 40 random connections):

    | Measure | Before | After |
    | --- | --- | --- |
    | Connections | 3,303 | 840 |
    | Median per item | 10 | 3 |
    | Repeated evidence quotes | 26% | 7% |
    | Meaningful on a fresh sample | 18/40 (45%), no strength labels | 24/40 (60%) |
    | by strength | — | strong 12/19, moderate 9/14, weak 3/7 |

    - A later platform and boilerplate filter removed 4 judged-bad connections and kept all 24 judged-good ones
      on that same sample (optimistic: the sample motivated it).
    - Recall: 8 of 18 baseline connections judged meaningful are still connections. The rest are still listed
      among item neighbours as weak "similar in meaning".
    - Discoveries, before: two reposts and a job post. After: a repository with the post explaining it (twice),
      and two posts about one product.
    - Recommendations with nothing marked, before: "state, click, install.sh, hooks…". After: "system design,
      coding agents, Codex, CLI, Python, MCP server…". With *system design* and *kubernetes* marked: "kubectl,
      ArgoCD, namespace, design interviews…".
  - **Live** (`scripts/kq/live_check.py`, ledger `tmp/kq/spend.json`; ₹0.187 synthetic run, ₹0.0196 + ₹0.0617
    real runs, total **₹0.268**, 0 open holds, usage reported by the provider; **1 Tavily free-tier search**):
    - Prism: typing, relevance gate and citation check.
    - Sarvam: Ask, and concept and pair explanations.
    - Synthetic run: unrelated pairs explained as `unrelated`, contradiction as `contradicts`, follow-up as
      `builds_on`. A repeated request was cached with no new charge, and no progress was inferred.
    - Real run: 8 real items reached Sarvam (allowed: about 10).
    - Harness defect found and corrected: the first real run summed the copy's historical spend into the ledger.
      The entry was corrected to the actual ₹0.0196, and the harness now counts only its own rows and sets caps
      relative to past spend.
  - **Evidence:**
    - Focused suites (`test_knowledge_quality`, `test_knowledge_graph`, `test_ask`, `test_api_contract`,
      `test_learn_context`, `test_knowledge_index`, `test_library`): 71 run / 71 pass.
    - The new concept tests fail on the old `extract` (reproduced).
    - Full offline suite: **not completed**. Claude Code stopped it under low system memory with no failure
      reported, and it was not rerun. The owner should run it before committing.
    - Web `tsc` and `eslint` clean. Mocked Playwright specs were not rerun (one spec's basis text was updated).
  - **Limits:**
    - Product-name overlaps ("ChatGPT Pro", "Claude Opus") can still be called strong.
    - Moderate connections are plausible, not established.
    - Recall loss on same-topic pairs.
    - Lexical concepts (no synonyms or word forms).
    - Explanations are model text.
    - The integrated Playwright suite was not rerun.
    - `tmp/kq/` holds private library copies (owner's to delete).
  - **Owner next steps:**
    1. Decide on the 620 `synthetic-620` items.
    2. Review and commit.
    3. Back up, then migrate (0014 rebuilds the graph in the background).
    4. Delete `tmp/kq/` when done.
  - **Next milestone (needs an owner decision):** desktop UI/UX redesign, including a focused graph explorer with
    a side detail panel that uses `strength`, `kind`, `why`, `next_step` and the explanation endpoints.

### Earlier handover (2026-11-06)

- **D-78 roadmap steps 2–6 (D-79) done; self-review PASS on every milestone; live verification PASS within
  ₹1.53 of the new ₹5 (2026-11-06, Claude Code; frontend slice by the `chitragupta-developer` subagent, reviewed
  and finished by the main session).** Branch `feat/d78-roadmap-2-6` from clean `main` @ `7cc296a` (after PR
  #22); everything unstaged (owner commits). Plan and Brainstorm not revived; nothing staged, committed, pushed,
  merged or deployed.
  - **What was built:**
    - **Research:** Tavily web search, with a key file of its own and local caps of 40 a day and 800 a month. It
      is free tier only: quota answers stop it and there is no paid fallback. Also: source-quality ordering, a
      per-site cap, an **Explained** section, and **Pages that could not be read**. Snippets are never evidence.
      See [research.md](research.md#web-search-with-tavily-d-79-free-tier-only) and
      [docker.md](docker.md#web-search-key-tavily-d-79).
    - **Knowledge graph, graph-aware Learn and Ask, discoveries, learning path:** see
      [knowledge-graph.md](knowledge-graph.md). Migration `0013_knowledge_graph` (research tables rebuilt with
      every row kept), `/knowledge` page, Home discoveries card, and item concepts and connection feedback.
    - **Cytoscape.js 3.34.4:** adopted, lazy-loaded (134 KB gzipped). Its `<style>` injection is pre-empted by
      a marker `<meta>`, so CSP stays `style-src 'self'`; a production-server CSP check found no violations. The
      list view is the phone default; Knowledge is in the desktop sidebar and the tablet tabs (text only), and
      the phone bar is unchanged.
  - **Live (separate D-79 ledger `tmp/d78/spend.json`; `scripts/d78/live_check.py`; invented posts; three runs;
    ₹0.485 + ₹0.531 + ₹0.511 = ₹1.528; 0 open holds; Tavily 17 free-tier credits: 9 in the three runs, 8 in two query diagnostics):**
    - **Knowledge graph and feedback:**
      - Graph: 13 sources, 12 concepts and 11 edges; 170/170 mention quotes exact.
      - Discoveries: 3, every quote exact.
      - Feedback: the corrected relation persists after reload and shows as owner-set; the rejected pair stays
        hidden; a discovery marked Not useful became a rejection.
      - Prism typing: correct on all 3 model-typed related pairs and both unrelated controls in each run (the
        script's `unrelated_pairs_shown: 2` counts those correctly typed unrelated controls, not mistakes).
    - **Learn and Ask:** graph links (`via` owner/model) in context; citation checks 2/2 and 2/2 supported in
      the final run. Run 1 had one false "insufficient" on a verbatim excerpt: a model judgement, shown as such.
    - **Progress:** 0 rows after reading and asking.
    - **Suggestions:** generated, labelled, every one tied to a listed excerpt.
    - **Research:** done in all three runs, with Tavily first and every section present. Citations exact: 2/2,
      3/3, then 0/0 in the final run (two plan-guessed pages returned 404 and no quote matched, so all findings
      were honestly "insufficient").
  - **Defects found live and fixed failing-first:**
    1. Ask dropped a search hit whenever its pair with another hit was rejected.
    2. Tavily drifted to a single word ("standard", "exponential") for long questions and keyword lists; the
       query is now a short phrase taken from the plan's sub-question.
    3. Tavily returned copies of one page (`?printable`, `?oldid`); these are now kept once.
  - **Defects found offline and fixed:**
    1. Feedback writes read a `body` the service had already flattened (500).
    2. Graph noise: unigram/bigram duplicates and everyday words; trigrams, subsumption, extra everyday words and
       a 0.65 one-concept edge threshold fixed it (28 → 12 concepts live).
    3. Owner-confirmed pairs below the thresholds lost their edge.
    4. A correction to "related" was not shown.
    5. The CI smoke test would have lacked the new Tavily secret file.
  - **Evidence:**
    - Full offline Python suite **542 run / 539 pass / 3 skip / 0 fail / 0 error** (`.venv` Python 3.12.0,
      468 s), run after every fix except the "related" correction. After that fix the knowledge graph and Ask
      suites and the API contract pass.
    - `tsc`, `eslint` and `next build` are clean.
    - **Mocked Playwright:**
      - Affected specs: 67 passed, and the 2 failures that came from the added "related" option were fixed
        (connections 8/8).
      - Full matrix, 5 viewports: 319 passed; the 11 failures were item-page screenshots, visually reviewed and
        re-baselined (they now pass, 25/25 on re-run).
      - Remaining specs: 116 passed / 0 failed.
    - **Integrated** (`npm run test:integrated`, real backend): **116 passed / 0 failed** (6.2 min), including
      the new `95-knowledge.spec.ts` (concepts with exact quotes, the graph under the real CSP, connection
      feedback that persists).
  - **Gaps:**
    - Research quality still varies from run to run (plan-guessed URLs that 404, a 4-page cap).
    - The citation check is a model judgement and can be wrong.
    - Concept extraction is lexical (no synonyms); recommendations are co-occurrence.
    - The API gives no list of past learning-path corrections (Undo works only right after the action); suggestion
      sources carry no excerpt text, so the UI shows the concept's own quote; edge relations have no direction.
    - The graph view is pointer/touch only; the list is the accessible path, and there are no concept deep links.
    - The tutor chat has no citation checks.
    - `tmp/tmpa849ct3_/x.sqlite3` (scratch synthetic DB from a migration check) was left for the owner to delete.
  - **Owner next steps:**
    1. Review the diff.
    2. Create `.env.chitragupta-tavily-local` for Docker if it is missing (an empty file keeps web search off).
    3. Back up before updating (migration 0013).
    4. Optionally open `/knowledge`.
    5. Commit.

- **Legacy cleanup (D-78) done, self-review PASS (2026-11-05, Claude Code).** Branch `chore/legacy-cleanup`
  from clean `main` @ `d3abb60`; everything unstaged (owner commits). Roadmap step 1 of 6; steps 2–6 (D-78)
  are not authorized.
  - **Removed:** `action_plans.py`, `connections.py`, `api/planning_{routes,schemas}.py`; brainstorm/plan
    draft kinds, prompts, models and fake outputs; `/plans`, `/brainstorms/[id]`, `/connections` pages; plan,
    brainstorm, connections-view and drafts-panel components; their client methods, types, mocks and label maps
    (`format.ts`, `workflow-status.tsx` helpers); the
    Learning-page Plans/Connections links and the Research-page "Plans and brainstorms" link; tests that
    covered only retired code (`test_action_plans`, `test_planning_api`, `ui/plans.spec.ts`, the plans part of
    the integrated research spec). The historical Dev verifier's `plan_draft` step is gone (its run is history).
  - **Kept:** migrations and all historical rows; erasure of the retired tables (`library.py`
    `RETIRED_TABLES`); research drafts (`/api/v1/drafts`, `research_draft` only, no UI); item-level
    Connections and `retrieval.related` (still used by it and by related items); all 31 A4 screenshot
    baselines (library/item/import/data/unlock, all active). No `.gitignore` change was needed (reports, test
    results, `.next`, `.cache` are already ignored); `tmp/`, `backups/`, `private/` were not touched.
  - **New regressions:** historical brainstorm/plan runs are never claimed, sent, listed, adopted, dismissed or
    cancelled, and erasure removes them (fails with the guards removed); upgrade + backup/restore + erasure
    covers legacy plan rows (fails if `_erase_retired` is a no-op); retired API routes are absent from the
    contract and return 404, and `DraftCreate.kind` is `research_draft` only; retired pages return the
    not-found page and no active page links to them (mock and integrated).
  - **Evidence:** full offline Python suite **521 run / 518 pass / 3 skip / 0 fail / 0 error** (`.venv` Python
    3.12.0, 246 s; was 524 before the retired-only tests were deleted and the new regressions added); integrated `npm run test:integrated` **115 passed /
    0 failed (6.8 min)**; focused mock Playwright (research, learning, investigation, item connections, matrix
    research/learning cells) **91 passed / 15 failed / 54 skipped**: all 15 failures were the new retired-route
    matrix cells, tripped by the matrix's strict console check on the expected 404. Those cells were moved to
    `ui/retired-routes.spec.ts` (**2 passed / 0 failed**); `tsc` and `eslint` clean; OpenAPI snapshot and `schema.gen.ts`
    regenerated (only the retired paths/schemas and the narrowed draft schemas changed).
  - **Gaps:** the full mock Playwright suite was not rerun (only affected specs). The research-draft API has no
    UI and stays only as API. The Dev verifier's live plan no longer exercises a draft workflow. Dropping the
    retired tables needs a separate data-removal decision.
  - **Next gate:** the owner reviews and commits; then roadmap step 2 (Research improvements) needs its own
    approval, including the web-search provider choice.

- **S1–S7 in progress (2026-11-05, Claude Code; owner-authorized continuous S1–S7 of
  [learn-research-ask-plan.md](learn-research-ask-plan.md), ₹5 total S0–S7).** Branch
  `feat/learn-research-ask-s1-s7` from clean `main` @ `217cc07`; everything unstaged. Self-review only.
  - **Stage verdicts (2026-11-05, self-review; details below and in the plan's section 17):** S1 PASS (owner
    gallery check pending); S2 PASS; S3 **FAIL** on one criterion (the four existing runners were not moved onto
    the shared run helper, so the ≥ 30% duplication cut is not met; every other S3 check passes); S4 PASS (owner's
    10 real questions pending); S5 **FAIL** (R2 "unrelated" precision 0.75 < 0.9; Ask ≥ 90% citation not
    demonstrated, 2 answers measured); S6 **BLOCKED** on R3 source recall (needs general web search, O4 open; the
    other S6 checks pass); S7 PASS except the 2-hour soak, which the owner waived (Python 524/521/3 skip,
    integrated 115/115, mock affected specs green). Integrated verdict: **working, with the S3/S5/S6 gaps above
    open for owner decision**.
  - **Frontend (S2/S4/S5/S6 UI + AI spending, subagent, reviewed here):** `/ask` (main nav tab), item
    Connections, Learn follow-ups and *Research this*, the investigation dialog/progress/review, Home search
    passages and research results, `/ai-spending` (If-Match, 412 handled), human messages for every new code.
    Agent's clean mock run: **516 pass / 237 skip / 0 fail** (753), 15 baselines regenerated for the Ask tab and
    the Connections section only; `/` first-load **151.6 KiB** (≤ 180). Re-checked here: `tsc` and lint clean;
    every client route matches a backend route. After that run two web changes were made here (a
    `data-skeleton` attribute on the loading placeholder; a richer focus-failure message in the keyboard helper):
    the full mock suite has **not** been rerun since.
  - **Integrated suite (`npm run test:integrated`):** it had not been green since D-72 changed the navigation on
    `main`. Stale specs repaired (not product defects): `/` → `/library` for the posts list (30-keyboard,
    40-matrix, as S1 did for the mock specs); the shelves check waits for shelves; the nav-order assertion gains
    Ask; the retired "Teach me" button is replaced by creating the lesson through the real API (the rest of the
    lesson test is unchanged). The phone keyboard walk failed intermittently: lazy item-page panels grew under
    the focused control on a loaded machine (the focused "Start research" button ended 57 px below the
    viewport). The spec now waits for no loading placeholder plus network quiet before tabbing; every stop is
    still checked. Later repairs: the Learn spec's request and ₹ totals now allow S4's relevance checks (each
    count paired with its exact total); the erase spec counts 623 items (620 posts + the 3 starred repositories
    79-github imports; stale since the GitHub Stars feature on `main`). Best complete run: **114 passed / 1
    failed of 115** (the erase locator, since fixed); the final run had 64/64 passing when Claude Code stopped it
    for low memory. **Final run (foreground, after all fixes): 115 passed / 0 failed (9.6 min).**
  - **Prism isolation regression (`tests/test_integrated_harness.py`, new):** with the integrated harness's
    stand-in started, chat and Prism both point at loopback, and a Prism request is answered locally while any
    non-loopback name resolution fails the test. Both tests fail under the pre-fix hard-coded address and pass
    with the fix; with `tests.test_ai_platform`, 11/11.
  - **Mock UI after the last web changes:** the affected specs (keyboard + the screenshot matrix) **353 passed /
    22 skipped / 0 failed**. The full mock suite was not rerun: the agent's clean full run (516/237/0) predates
    only an invisible attribute and a test-message change, both covered by the affected specs.
  - **Defect found by the integrated run (fixed, failing test first):** `PrismClient` used a hard-coded
    `https://api.sarvam.ai/v2/systemone`, so a harness that redirects `sarvam.BASE_URL` to a loopback stand-in
    (tests/integrated_server.py) did not catch Prism. In one integrated run (2026-11-05) the two Learn
    relevance checks went to the real Sarvam host with the harness's invented key and synthetic-620 text; both
    settled at ₹0 (refused), no real credential or private data was involved, and the answers continued without
    context. Earlier runs did not reach that step with an index ready (their ledgers show 2 requests). Fix:
    Prism's address now derives from `sarvam.BASE_URL` (production URL unchanged); the integrated stand-in
    answers `/v2/systemone` locally; the Learn spec accepts exactly the two valid totals (with or without the
    two ₹0.0012 relevance checks, depending on whether the background index has reached other posts).
  - **Soak (`scripts/s7/soak_check.py`, ₹0 stand-ins):** run 1 (120 min, 2,113 cycles): peak **442.4 MiB**
    (target ≤ 1 GiB), threads 3 → 3, 0 open holds, no crash, but after about 6 minutes every Learn/Ask call was
    correctly refused (`budget_exhausted`, 4,025 × 409): the shared allowance is **400 requests in total**
    (D-71) and the harness used it up. Harness fixed (allowance lifted in that process only; error codes now
    recorded). Run 2: **17 min, 300 cycles, 0 errors**, peak 443.6 MiB, 0 holds, threads 3, then stopped by
    Claude Code for low system memory (not restarted, per its rule). The 2-hour target is therefore **not met
    as specified**.
  - **Full offline Python suite (after all backend changes, including the Prism address fix):** **524 run /
    521 pass / 3 skip / 0 fail / 0 error** (`.venv` Python 3.12.0).
  - **Backend built (S2–S6):** migrations `0008`–`0012` (passage index, AI platform/budgets, Learn context,
    Ask/connections, research investigations); `knowledge/`, `ai/`, `ask/`, `research/search.py`,
    `research/investigate.py`; APIs `/ai/spending`, `/ask/*`, item connections, `/research/{id}/investigations`.
    S6 extraction: readability-lxml primary + stdlib fallback + bounded pypdf (PDF cap 8 MiB) inside both
    sandboxes; pins added to `requirements-phase3.lock`/`requirements-docker.lock` (no existing pin moved).
  - **Verified so far:** S2 R1 recall@10 0.803, p95 128.9 ms on 6k items; focused suites green (knowledge
    index 8, AI platform 8, Learn context 3, Ask 7, investigations 7, research 27, extraction/fetch/isolation
    26 with 2 Linux-only skips; the 10 extraction tests also pass in the hardened Linux image).
  - **Live (invented content, `scripts/s7/live_check.py`):** ₹1.2375 charged, cumulative **₹1.8247 of ₹5**
    (`tmp/s7/spend.json`), 0 open holds. Learn/Ask answered with context chips and a Markdown table; Ask said
    "nothing saved" at ₹0; relation typing 6/7 related pairs correct, 5/5 unrelated correct; one investigation
    finished with 4 pages read and 4/4 exact citation spans.
  - **Production-path evaluation (`scripts/s7/eval_check.py`, invented R1/R2 sets):** ₹0.9338, cumulative
    **₹2.7585 of ₹5**, 0 open holds. R1 context precision@5 **0.845** (S4 target ≥ 0.8 met), recall 0.64,
    unanswerable kept nothing **6/6**, answerable with no context 0/34. Ask answers: **only 2 measured**
    (2/2 cited a relevant item; 2/2 unanswerable said so at ₹0); 6 were refused by the run's own ₹0.9 Ask
    cap (₹0.18–0.26 per answer), so the ≥ 90% target is **not demonstrated**. R2 (30 pairs): accuracy
    **0.70** (target ≥ 0.7 met); unrelated precision **0.75: FAILS** the ≥ 0.9 target (one unrelated pair
    typed `alternative_to` at confidence 0.499). Not tuned on the same set.
  - **S7 checks:** full offline suite **522 run / 519 pass / 3 skip / 0 fail / 0 error** (before the Learn
    label fix; Learn 32/32 and Learn-context + Ask 11/11 rerun after it). Backup/restore keeps the passage index
    (FTS5), spending limits and Ask data (new test; container suite 14/14). Backfill memory
    (`scripts/s7/memory_check.py`, Windows, ₹0): 1,300 items, 2,452 passages, **peak 567 MiB** for the whole
    backend process (S2 target ≤ 0.7 GiB met). The first run reported 0 MiB because the probe passed the
    process handle untyped; fixed, and the same latent defect fixed in `scripts/s0/retrieval_eval.py`, whose
    unpublished 0 MiB artefact no document cites.
  - **Defects found and fixed (failing test first):** connection explain/classify provider failure was a bare
    500 → `ai_provider_failed` (502); research searches all went to arXiv → provider rotation
    (`search_plan`); Learn answers kept labels they were never given (`[L0]`) → removed, one cleaner shared
    with Ask; the new `Connection` schema renamed an existing one in the contract → `ItemConnection` (no
    existing schema name changed against `main`).
  - **2-hour soak waived by the owner for this acceptance round (2026-11-05).** Its evidence stays the 120-minute
    run 1 (stable memory, but answers refused after the allowance) and the 17-minute run 2 above. Next: owner UI
    review of the actual product, then functional gaps. Spend stays **₹2.7585 of ₹5**; the rest was deliberately not spent (a meaningful Ask
    ≥ 90% sample would use almost all of it at today's reasoning cost).
  - **Owner items:**
    1. add `SARVAM_TRAINING=opted_out` to the key file (the app refuses Learn/Ask/research without it; live
       checks supplied D-77's confirmation in-process only);
    2. Learn/Ask reasoning cost: `low` reasoning gives 3,793–4,096 output tokens per answer (≈ ₹0.16–0.26);
    3. the 400-request testing allowance now covers about 200 Learn answers (each also makes one Prism relevance
       request);
    4. R2 "unrelated" precision 0.75 < 0.9 (S5 FAIL) and Ask ≥ 90% not demonstrated;
    5. O4 general web search (blocks the R3 source-recall check);
    6. S3 runner consolidation not done (accept as is, or schedule it);
    7. the seeded `/gallery` (S1) and the 10 / 3 real-question checks (S4, S6);
    8. default run caps;
    9. OpenAlex polite-pool rate limits;
    10. disposable scratch folders in ignored `tmp/s7/` (deleting them needs confirmation);
    11. Docker image tag `chitragupta-backend:s6-test`;
    12. a `next start` on port 3377 started at 15:52 by an earlier helper process was left running (not stopped
        here, because its owner is unclear).

- **PR #20 repairs (2026-11-05, Claude Code; self-review), on branch `docs/learn-research-ask-s0`.** These
  are owner-requested fixes only; S1–S7 have not started.
  - **CI failure (= the date-dependent test).**
    - **Cause:** repository writes queue learning work through `jobs.sync_learning`, which reads the wall
      clock (correctly). The shared test harness created its policy with a fixed 2026-10-28 clock and a 7-day
      expiry. From 2026-11-04 12:00 UTC the policy was expired for real and nothing was queued, so line 361
      raised `IndexError`.
    - **Fix (test harness only; production expiry unchanged):** `LearningCase` routes `jobs.utcnow` to the
      test clock. New regression `test_a_repository_write_after_policy_expiry_queues_nothing`.
  - **Spec-page extraction.**
    - **Cause:** `extract_worker.py` skipped `<head>` until an explicit `</head>`, which HTML allows authors
      to omit, so pages such as W3C CSP3 lost all their text.
    - **Fix:** the head ends at the first body tag or text, as HTML specifies; `EXTRACTOR_VERSION` 1 → 2 for
      new evidence. New regression `test_head_ends_implicitly_like_html_parsers_do`, plus an isolated-worker
      check.
  - **Tests:**
    - Windows full suite: 483 run / 480 pass / 3 skip / 0 fail.
    - Linux CI replica (backend image venv, the same `requirements-docker.lock`, `unittest discover -q`,
      no network, read-only mounts): 483 run / 472 pass / 11 skip / 0 fail.
    - A wall clock forced to 2099 passes, and the expiry mutation is caught.
  - **GitHub CI:** not readable from this machine (no `gh`; the private repo's API returns 404 without a
    token). It is confirmed only once the owner pushes and the PR checks run.
  - **Unchanged:** the `.gitignore` Spec Kit change is preserved and not part of these fixes.

- **S0 of the Learn/Research/Ask plan (D-77, 2026-11-04, Claude Code; self-review): PASS.** Details are in
  [plan section 16](learn-research-ask-plan.md#16-s0-results-2026-11-04-claude-code-self-review).
  - **Spend:** ₹0.5872 of the ₹5 S0 cap (56 Sarvam calls; S0 ledger only, not the app ledger).
  - **Decisions taken from the measurements:**
    - readability-lxml with the stdlib fallback, plus pypdf, runs in both sandboxes;
    - trafilatura and the reranker are not adopted;
    - the Prism relevance gate passed (G1) and the claim check passed (G3); Prism source ranking failed (G2);
    - V1 with `reasoning_effort: null` and `json_schema` works for the research loop's JSON steps.
  - **Renderer stack:** 0 CSP violations; `/` first load 150.9 KiB; one 115.7 KiB lazy chunk.
  - **Tests:** full offline suite 481 run / 477 pass / 3 skip / 1 error. The error is a pre-existing
    date-dependent test (`test_learning_jobs`, policy expiry from a fixed 2026-10-28 clock), proven with a
    pinned clock and not fixed.
  - **Found, not fixed:**
    - the stdlib extractor returns empty text when `</head>` is omitted (W3C/WHATWG spec pages);
    - 2 of 6 arXiv PDFs exceed the 2 MiB fetch cap.
  - **Repository state:**
    - an unrelated `.gitignore` change (Spec Kit entries) is preserved;
    - new tracked files are `tests/eval/`, `tests/test_eval_sets.py` and `scripts/s0/`;
    - everything is unstaged on `main`.
  - **Next gate:** owner review and an S1 approval. S1 prerequisites: the stale UI specs and the
    date-dependent test.

- **Learn / Research / Ask My Library plan, revision 2 (2026-11-04, Claude Code): proposal only, awaiting
  owner review.** [learn-research-ask-plan.md](learn-research-ask-plan.md) was revised on owner feedback.
  - **Tools compared on evidence:** research frameworks, durable workflow engines, reading, search,
    retrieval, connection and rendering libraries.
  - **Recommendation:**
    - an app-owned research loop on Sarvam 105B with Prism (no GPT Researcher);
    - the existing in-process runners kept and consolidated (no LangGraph migration; E3 history in plan
      section 4.1);
    - no new container;
    - react-markdown + remark-gfm + rehype-sanitize + remend + lowlight + dagre for rendering;
    - a FastEmbed MiniLM reranker;
    - trafilatura or readability-lxml, plus pypdf, inside the existing sandbox;
    - scholarly search APIs first.
  - **Owner decisions:** O1–O7 in plan section 12.
  - **Baseline:** `main` @ `2562202`, clean; D-75 is merged.
  - **Not done:** no code, installs, API calls, DB access or app changes; suites were not rerun.
  - **Next gate:** owner review (O5, and O1 for any live check) and an implementation approval (a new
    D-77). The first step would be S0 offline spikes. The plan grants no authority.

- **D-75 report verification (2026-11-03, ₹4 owner cap, Claude Code; self-review): real report PASS; final suites not rerun.** Details are in [research.md](research.md#report-generation-owner-approved-additional-spend-of-at-most-4).
  - **Live (real Docker app, local images, the owner's library):**
    - two real Sarvam reports were saved as versions 1 and 2 of the same session, append-only;
    - their citations are exact matches; unmatched quotes were removed and the findings downgraded to insufficient;
    - both versions persisted through a recreation and 2 restarts, and through the switch back to the normal stack;
    - the reports render as structured Markdown inside Chitragupta (headings, block quotes, lists; desktop and 360 px), with no console errors.
  - **Spend:** ₹2.68 through the ledger plus under ₹0.01 of diagnostics, against the ₹4 cap (enforced at ₹3.95). The cap then refused further calls. The shared allowance stands at ₹5.12 of ₹100.
  - **Defects fixed** (each reproduced red, then green):
    - Research calls request ≥ 12,288 output tokens: Sarvam always reasons and used 8,803 tokens on a real report;
    - the Sarvam stream guard now scales with `max_tokens` (fixed 2 MiB broke long-reasoning calls; this also affected Learn on a Pro plan);
    - quotes match regardless of whitespace while storing the exact source span (every code and Markdown quote was being dropped);
    - untitled sources show their file name;
    - the version picker says "by Sarvam";
    - the phone header overflowed 360 px by 16 px after D-75 added the Research link.
  - **Tests:**
    - focused `test_research_ai`, `test_learn` and `test_research_extract`: 49 run / 47 pass / 2 skip;
    - web typecheck and lint pass.
  - **Final verification (same day, ₹0 of a further ₹2 approval used; self-review): PASS.** Runs were split by viewport, with 2 workers, so memory held.
    - **Full offline Python suite:** 477 run / 474 pass / 3 skip / 0 fail.
    - **Full mock UI suite:** 385 pass / 191 skip / 80 fail (recorded baseline 384 / 191 / 81). Every failure is a recorded stale item from D-71/D-72:
      - pre-redesign screenshot baselines;
      - specs that still expect the library at `/` (Load more, Filters, search, the "Library" link);
      - keyboard, Home shelves, the knowledge-card and *Teach me* specs, and V9.
    - The research spec passes at every viewport.
    - **Integrated** (isolated synthetic stack, `--no-deps` without the known-broken keyboard, matrix and lessons projects): 20 pass / 2 fail, both pre-existing: `70-learning` Home shelves and `60-erase`'s 620-vs-623 count.
    - **Regressions found and fixed:**
      - the first header fix cut the gaps between header links to 4 px, which failed V4 (8 px) on 55 mobile-360 pages. Spacing is restored and the room now comes from link padding; those 55 tests then passed;
      - the real app still scrolled sideways at 320 px (346 px wide). The V2 test missed it because mobile emulation widens `innerWidth` to fit overflowing content. The test now also compares the page width with 320 itself (red at 347, then green). Below 360 px the header now shows only the brand mark, and the name stays available to screen readers.
    - **Real Docker app** (rebuilt frontend image, bundle checked for the new classes):
      - at 360 and 320 px, seven pages (Home, All posts, Research, the research session, Import, Data, Review) fit exactly; header links are 44 px tall and 8 px apart;
      - report v1 and v2 render as structured sections, and the version picker switches between them;
      - the reports persisted through 2 further backend restarts and 2 frontend recreations;
      - no console errors.
  - **Not verified live:** continuation (no live reply was cut off with text; covered offline) and Sarvam web suggestions.
  - **Release readiness:** ready for owner review, commit and a PR. Before publishing:
    - the GHCR `:main` images predate migration `0007`, so the next published images must come from this branch;
    - the stale mock and integrated specs and baselines (D-71/D-72) remain a separate clean-up.
  - **Next gate:** owner review and the commit/publication decision.

- **D-75 live verification (2026-11-03, Claude Code; self-review): BLOCKED on one item, the real Sarvam report.** Everything else passed on the real Docker app; details in [research.md](research.md#live-verification-2026-11-03).
  - **Real state:**
    - `chitragupta-data` was migrated to `0007_research_ai` by `tools migrate`. Its own backup is `backups/chitragupta-20261103T140202Z-before-migrate.sqlite3`. Integrity is OK and all counts are unchanged (1,240 posts, 62 repositories).
    - The stack runs normally on `chitragupta-*:local` images. The older GHCR `:main` images predate `0007`, so use the local images until this branch is published.
    - Two research sessions about `skyzh/tiny-llm` remain in the library as test data.
  - **Live, passed:**
    - real GitHub file suggestions;
    - 4 real public fetches (raw GitHub files and a GitHub Pages HTML page) extracted cleanly by the Linux sandbox;
    - honest failure handling and ledger charging;
    - persistence across 3 recreations and a restart;
    - real-browser checks of the app (no console errors).
  - **Sarvam (3 calls, hard-capped; ₹1.05):**
    - call 1 was cut off at the 1,500-token suggestion limit;
    - call 2 was rejected (the account refuses reasoning effort `none`; ₹0);
    - call 3, the report, was cut off at 4,096 tokens. Nothing was saved.
  - **Defects fixed** (each reproduced red, then green):
    - repository-file ranking (the repository's own name matched test helpers; "batching" missed `batch.py`);
    - research calls now use the full per-call limit with Learn's "low" effort;
    - cut-off replies continue automatically (≤ 3 calls, only while text is added) and charge the usage reported after the cut;
    - steps record their call and token counts;
    - a stale nav assertion in `78-library-map`.
  - **Suites:**
    - Windows full 474 run / 471 pass / 3 skip / 0 fail;
    - the Linux full rerun was stopped by Claude Code for low system memory and not repeated. The earlier Linux run (before this task's fixes) failed only on the since-fixed clock-dependent test and on files that weren't mounted;
    - integrated (without the known-broken keyboard/matrix/lessons projects): 20 pass / 2 fail, both pre-existing: `70-learning` Home shelves (D-72) and `60-erase` expects 620 items while the GitHub stand-in adds 3 (D-73); erasure itself worked.
  - **Next gate:** owner approval of about 3 more Sarvam calls to verify a real report (and web suggestions) with the continuation fix.

- **D-76 agent permissions (2026-11-03, Claude Code; self-review): done.**
  - **Changed:** the local Claude Code `.claude/settings.json` and guard hooks (git-ignored) and the tracked `AGENTS.md` (rule 9, the Git paragraph and a new "Development command permissions" section).
  - **Evidence:**
    - hook suite 6/6 through the real hook: 39 allowed, 22 ask and 50 deny cases in Bash and PowerShell syntax;
    - live through Claude Code's own tools: `git fetch origin`, Docker Compose, a container run, `.venv` pip, npm and npx Playwright ran without prompts;
    - `git add/commit/merge` (dry-run probes), nested `git push`, an `.env` read (shell and Read tool) and a credential-variable print were all refused.
  - **Not changed:** Research (D-75) work is paused at its owner approval gate, as left.
  - **Observed:** the owner's real `chitragupta` containers had stopped cleanly (exit 143) about 8 hours earlier, before this task. The `chitragupta-data` volume is intact. They were not restarted.

- **D-75 Real AI Research (2026-11-03, Claude Code; self-review): offline and synthetic-Docker PASS; live checks wait for owner approval.**
  - **Git:** branch `feat/real-research` from `main` @ `4cba121`; everything unstaged and uncommitted.
  - **Backend:** `research/assist.py` (suggest/report runs, citation matching, ledger charging, restart recovery); `research/sandbox_linux.py` and `extract.py` (seccomp Linux worker, proof required); migration `0007_research_ai` (runs, suggestions); `github/inspect.research_files`; anchored sessions and the `anchor_item_id` list filter (also allowed by the query allowlist in `api/security.py`); `POST /research/{id}/suggestions` and `/report/sarvam`; four new error codes; Compose `CHITRAGUPTA_RESEARCH_FETCH` (default `enabled`), passed by `container.serve`.
  - **Web:** Research card on post and repository pages; a Research nav link; on the session page the Sarvam card (what is shared, Suggest sources, Write report, step status with polling) and Suggested sources (Add address). The offline drafts panel is removed from research sessions. Contract regenerated (additive only).
  - **Defects found and fixed in self-review:**
    - GitHub file suggestions failed with `batch_requires_transaction`;
    - `/research?anchor_item_id=` was rejected by the query allowlist;
    - new schema names collided with existing `Run`/`Suggestion`;
    - one shared cancel event stopped steps started after an erasure (reproduced red, then fixed with one event per run);
    - a shutdown mid-call was reported as a provider error (now interrupted);
    - a clock-dependent test was fixed.
  - **Evidence:**

    | Check | Result |
    | --- | --- |
    | Full Windows suite | 472 run / 468 pass / 3 skip / 1 fail. The failure was the clock-dependent test, since fixed: `tests.test_research_ai` 8/8 |
    | Full Linux suite (hardened image, read-only, no capabilities, no network) | 470 run / 455 pass / 11 skip (Windows-only) / 1 fail (the same test) / 3 errors (`web/`, `scripts/` not mounted). Those 4 modules rerun with the files: 23/23 |
    | Linux seccomp sandbox | blocks socket, exec, fork, signals, write/create/unlink/mkdir; the broker refuses missing or weak proof |
    | Web | typecheck and lint pass; `tests/ui/research.spec.ts` 7/7 (mobile-360) |
    | Synthetic Docker run (own project, port 3300, invented key, stand-in Sarvam and pages, real sandbox; removed afterwards) | Suggest without sharing: links only, Sarvam not asked. Shared: web proposal. Fetch and extract: script dropped. Report v1 by the model, not fake: 1 supported, 1 insufficient, 1 citation dropped, unshared page not sent. v2 appended, v1 identical. HTTP 500 → failed `provider_error`. After `down`/`up`: sessions, evidence, suggestions and reports kept; mid-call step interrupted (`app_restarted`); all 6 ledger rows settled; no key or page text in logs |

  - **Mock UI suite:** 384 pass / 191 skip / 81 fail. The failures are the stale specs and V12 baselines recorded under D-71/D-72: Knowledge card, *Teach me*, Home/Library matrix, keyboard. Keyboard fails identically without the new nav link; `plans` passes alone. Item-page baselines change further because of the new Research card. Not regenerated.
  - **Not run (owner approval needed):** applying `0007` to the real volume (`tools migrate`, which backs up first) and running the real stack on the new images; one real research session; up to 3 capped Sarvam calls; up to 2 GitHub requests; up to 3 exact public fetches; the integrated Playwright suite.

- **D-74 CI fix (2026-11-03, Claude Code; self-review): PR #18's smoke step failed with `{"error":"operation_failed"}` on the backup.**
  - **Cause, reproduced locally:** on a Linux host Docker creates the missing bind-mounted backups folder owned by root. The non-root tools (uid 10001) got `PermissionError` (errno 13). Docker Desktop on Windows does not enforce this, so it passed locally.
  - **Fix:**
    - CI creates the folder owned by uid 10001 (mode 0700) first;
    - `backup` now refuses up front with a clear `backup_folder_not_writable`, and removes its own unfinished copy on any failure;
    - a docker.md troubleshooting row explains the error.
  - **Smoke test:** split into named steps. The forged-Host check is exact (421). New coverage: restore refused while running, containers replaced with the volume kept, then restore, restart and an integrity/schema check. Nothing essential removed. Container security unchanged (non-root, read-only, no capabilities).
  - **Evidence:**
    - root-owned folder gives the clear refusal; the owned folder backs up and restores (in the image, synthetic);
    - `tests.test_container` 13/13 on Windows and Linux;
    - full Windows suite 462 run / 461 pass / 1 skip / 0 fail;
    - workflow static check passes;
    - the new smoke sequence passes locally on its own project and volume.
  - **Unverified:** the GitHub-hosted rerun (the owner pushes).

- **D-74: Docker Desktop, GitHub Actions CI/CD and private GHCR implemented. Local images, the owner's real library (a copy), GitHub Stars and one real Learn answer verified on Docker Desktop: PASS (self-review). GitHub-hosted runs and the first GHCR publish wait for the owner's push and merge (2026-11-02, Claude Code).**

  **Git:** branch `feat/docker-ghcr` from `main` @ `56278fd`. The owner created it (the guard refuses branch creation with the owner's untracked requirements doc present). All changes are unstaged and uncommitted.

  **What changed** (details in [docker.md](docker.md)):
  - **Images** (`docker/`):
    - backend: python:3.12-slim by digest; hash-locked wheels; the pinned model downloaded and SHA-256 verified at build; non-root;
    - frontend: node:22-slim by digest; `npm ci --ignore-scripts`; Next standalone, enabled only by `CHITRAGUPTA_STANDALONE=1`.
  - **Allowlist `.dockerignore`:** no key files, databases, `private/` or `tmp/` reach a build.
  - **`compose.yaml`:**
    - the frontend shares the backend's network namespace, so every Host/Origin/CSRF/session check is unchanged;
    - only `127.0.0.1:${CHITRAGUPTA_PORT:-3000}` is published;
    - named volume `chitragupta-data`;
    - key files as read-only secrets to the backend only;
    - read-only, capability-free, non-root containers;
    - healthchecks and ordered start;
    - a `tools` service.
  - **`compose.build.yaml`:** local builds.
  - **`src/chitragupta/container.py`:**
    - serve preflight: never creates or migrates a library, and refuses unfinished journals;
    - `import`, `backup`, `restore`, `migrate` (backs up first) and `new-library`, under a library lock;
    - nothing is ever deleted.
  - **`config_paths.py`:** absolute environment overrides for the two key files and the model folder. Defaults are unchanged.
  - **Defect fixed:** onnxruntime 1.31 starts Microsoft 1DS telemetry, with HTTPS uploads, on import on Linux. It is now disabled in code before any import (`ORT_DISABLE_TELEMETRY=1`) and in the image.
  - **`requirements-docker.lock`:** the same 36 versions as `requirements-phase3.lock` with Linux wheel hashes. All 25 pure-Python wheel hashes are identical to the Windows lock.
  - **Workflows:** `.github/workflows/ci.yml` (PR checks plus synthetic container smoke) and `publish.yml` (main only; `packages: write` in its one job; anonymous-read privacy check before and after pushing; no deletion of old versions). Actions are pinned to verified release SHAs.
  - **Tests:**
    - new `tests/test_container.py` (12);
    - Linux-compatibility repairs: `test_dev_database` (POSIX 0600 for the fake server's file); `test_research_extract` (the AppContainer worker refuses on non-Windows);
    - two timing races removed: `test_learn` reattach waits for the real attach point; `test_library_map` checks the pre-import state without a waking read.

  **Evidence:**

  | Check | Result |
  | --- | --- |
  | Full offline suite, Windows `.venv` 3.12.0 | 461 run / 460 pass / 1 expected skip / 0 fail |
  | Full offline suite, Linux (backend image, Python 3.12.16, SQLite 3.40.1) | 461 run / 450 pass / 11 skipped (Windows-only) / 0 fail |
  | `tests.test_container` (Windows and Linux) | 12/12 |
  | Web (CI commands): lint, build, typecheck | pass. `check:types-drift` differs only by CRLF in the Windows working copy (Git stores LF), so it is identical on CI |
  | Workflow static check (YAML, permissions, verified pins, no secrets, CI never publishes) | pass. It caught and fixed a YAML error in `ci.yml` |
  | CI image job run locally (own project/volume, empty keys) | empty volume refused (exit 3); new library; healthy; unlock 200, health 200, no session 401, forged Host 421, FastAPI unreachable; Learn "not set up"; backup and check ok; removed with `down -v` |
  | Real library | copy SHA-256 equal to the original, original unchanged; integrity ok, 22 migrations, nothing pending (no migration run) |
  | Running app on Docker Desktop | posts, topics, search, GitHub (README page) and 4 saved Learn conversations served through `127.0.0.1:3000`; security checks pass; no secret patterns in responses or images |
  | GitHub Stars, real (ID 6) | sync: 61 seen, 1 added with README, 14 `304`, 16 requests; incremental: 1 request |
  | Sarvam, real (ID 7) | transport-level hard cap of 3, dry-run first; **1 request used**; repository answer complete, saved with README reference; ₹0.23 reported |
  | Persistence, backup/restore, shutdown | identical counts after restart, recreate, Learn and restore. Restore refused while running and keeps the replaced library. Clean SIGTERM shutdown (143) |

  **Real state left for the owner:**
  - The `chitragupta` stack is running from local images, with volume `chitragupta-data`.
  - Inside the volume: the library (+1 synced repository, +1 Learn conversation) and `library.sqlite3.before-restore-20261102T174508Z` from the drill.
  - Repository-root `backups/` (ignored) holds two backups of real data.
  - Removed: test projects, their synthetic volumes and the superseded images. Base images and build cache are kept.

  **Not run / limits:**
  - GitHub-hosted workflow runs and the GHCR publish (the owner pushes and merges).
  - `docker/ghcr-private-check.sh` was inspected, not executed: the guard blocks nested shells and non-loopback curl. It fails closed.
  - Research extraction stays Windows-only.
  - amd64 only.
  - Earlier notes about other integrated/mock UI specs still apply.

  **Next gate:** owner review, commit, push and PR (CI runs), merge (publish runs). Then confirm both packages are Private, `docker login ghcr.io` with a `read:packages` token, `docker compose pull` and `up -d` (docker.md).

- **D-73: GitHub Stars integration implemented. Offline, real-stack and bounded live GitHub verification PASS (self-review). The real Sarvam repository answer was not run (no spending authorized); ₹0 spent (2026-11-02, Claude Code).**

  **Git:** branch `feat/github-stars-integration`, created from local `main` @ `ab51bfd` (the owner's merge of the D-72 work). All changes are unstaged and uncommitted.

  **What changed** (details in [github-stars.md](github-stars.md)):
  - **Migration `0006_github_stars`** (additive): `github_repos`, immutable `github_repo_revisions`, `github_sync_runs`, `github_file_reads`, `github_trees`, `learn_message_sources`.
  - **Repositories as items:** each repository is a `github` item with no X revision, so the X import, FTS, reindex and Phase 3 projections are untouched.
  - **Package `github/`:**
    - `client`: token loader, bounded HTTP, rate-limit and retry handling, fixed error codes;
    - `store`;
    - `sync`: an in-process scheduler thread that runs at start and every 6 h, with Sync now, resume after restart and wait-for-reset;
    - `inspect`: bounded source-file reads.
  - **API:** `GET /api/v1/github/status`, `POST /api/v1/github/sync`, `GET /api/v1/github/repos/{id}`. `ItemSummary` gains `source` and `repo`; Learn messages gain `sources`.
  - **Organizer:** repositories are organized into GitHub and technical topics, and Home search matches their words.
  - **Learn:** a `Source` abstraction (post or repository), repository instructions, and stored per-answer references. Code questions read files outside the write lock.
  - **Web:**
    - *GitHub Stars* card on Import;
    - repository cards in search and topics;
    - new page `/github/[id]` (README, details, topics, Learn with linked `path @ commit` references);
    - the empty Home now shows the topic map (repositories without posts).

  **Evidence:**

  | Check | Result |
  | --- | --- |
  | `tests.test_github_stars` | 6/6, three consecutive runs (scripted GitHub; see github-stars.md for coverage) |
  | `tests.test_learn` + `tests.test_library_map` + `tests.test_api_security` | 61/61 |
  | Full offline suite | 449 run / 448 pass / 1 expected skip / 0 fail |
  | Integrated browser (`integrated-session`, `-flow`, `-library-map`, new `-github`, `--no-deps`) | 7/7 |
  | Typecheck, lint, OpenAPI snapshot, regenerated TypeScript types | pass / in sync |
  | **Live GitHub, owner's token, real `serve` on a disposable DB, `--learn disabled`** | 60 public stars imported automatically in 61 requests (60 READMEs). Organized: 60 in GitHub, 59 also in a technical topic, 1 for review. Stored README equals the API's. Sync now: 2 requests, no downloads. Live source inspection: 5 requests, 3 files at one commit; the Learn context holds exactly the README and those files. Token absent from the DB; 0 Sarvam requests |

  The disposable live database (the owner's public star data only) is in this session's temporary scratchpad, not the repository.

  **Not run:** a real Sarvam answer about a repository (needs the owner's go-ahead to spend credits). The other integrated specs and the mock-UI suite were not run; D-72's note about `30-keyboard`, `40-matrix`, `80-lessons-memory` and the mock specs still applies.

  **Limitations:**
  - No notes or triage on repositories.
  - Repositories are not in All posts or FTS (their word search is a separate scan).
  - A new repository whose README download fails stays hidden until the next run.
  - Choosing files is heuristic.
  - Auto sync runs only while the app runs.

  **Next gate:** owner testing (steps in github-stars.md, including the first real repository Learn answer), then commit and merge by the owner.

- **D-72 follow-up: ready-to-use Home, simplified navigation, fully automatic organizing. Offline and real-stack verification PASS (self-review); ₹0 spent; no paid call is ever made automatically (2026-11-02, Claude Code).**

  **Git:** branch `feat/topic-first-organization` @ `28c9344`, clean at start; all changes are unstaged and uncommitted. The owner reports `main` is at merge `48ea63b`, but this checkout cannot see it: local `main` and `origin/main` are at `863b2a6`, and the command guard blocks `git fetch`. The branch was not updated; its own commit `28c9344` is the D-72 work the owner reports as merged.

  **What changed** (details in [library-map.md](library-map.md)):
  - **Automatic organizing, no button.** With no job open, the organizer thread queues one by itself for new, changed or never-organized posts. It wakes when `serve` starts (opt-in app lifespan), after imports, after topic edits (which also re-check posts waiting for review) and when a library-map read finds open or pending work. Unchanged posts are never queued or embedded again. A failed automatic run backs off 10 minutes. No schema change.
  - **Navigation:** Home is `/` (`/home` redirects), All posts moved to `/library`, Review is in the navigation; Learning is no longer in it. The retired offline workflows lose their entry points on posts and topics (*Teach me*; a knowledge card shows only where one already exists). Their routes and data are kept. **Learn** on each post is unchanged.
  - **Home:** search, then **Browse by topic** (primary, with *See all posts*), a progress line only while sorting runs, the Review card, Recently added, Continue, then earlier topics. The old flat category/topic shelves were dropped from Home; they are still available as filters under All posts.
  - **Topic pages:** A to Z and Z to A sorts (card heading, then text), next to newest, oldest and best match.
  - **Review:** "Let Sarvam decide" moved to a collapsed, optional section at the bottom of Review. Corrections are unchanged.
  - **Tests:** an `ApiSecurityTests` cleanup now waits for the import-started organizer before deleting its temp directory (a Windows file-lock flake, 2 of 3 runs before the fix).

  **Evidence:**

  | Check | Result |
  | --- | --- |
  | `tests.test_library_map` + `tests.test_api_security` | 30/30, three consecutive runs. New tests cover: existing posts organized with no action and only once; resume at server start; failure back-off; re-check after a topic edit; A–Z/Z–A order and an invalid sort |
  | Full offline suite | 443 run / 442 pass / 1 expected skip / 0 fail |
  | Integrated browser (real `serve`, real local model, production Next, loopback Sarvam stand-in): `integrated-session`, `integrated-flow` and `integrated-library-map` with `--no-deps` | 6/6. The workflow covers `/home` redirect, no organize button, navigation, A–Z/Z–A, Learn link, correction, Review from the navigation, the collapsed Sarvam section and its capped decision, All posts, search, adding a subtopic, and axe and target-size checks |
  | Typecheck, lint, OpenAPI snapshot, regenerated TypeScript types | pass / in sync |

  One UI-only fix came after the browser run (the Home progress line no longer appears while a Sarvam job runs); typecheck and lint were rerun on it.

  **Not run (owner asked for focused tests and one browser workflow):** the other integrated specs and the mock-UI suite. These are expected to need updates for the new routes and removed entry points: `30-keyboard` (tabs to a "Library" link), `40-matrix` (`/` states), `80-lessons-memory` (*Teach me* button), and the mock specs `interactions`, `keyboard`, `quality`, `knowledge`, `lessons` and `matrix`.

  **Limitations:** detecting pending work is a linear scan per idle Home read. 5,000–6,000 posts are unmeasured (an estimated ≈ 5 minutes of one-time embedding). A topic-edit re-check request is lost if the server stops first. All D-72 limitations below still apply.

  **Next gate:** owner testing (steps in library-map.md), then commit and merge by the owner.

- **D-72: automatic topic organization and the topic-first Home are implemented. Offline and real-stack verification PASS (self-review). Live Sarvam decisions are BLOCKED until the owner adds a key; ₹0 spent (2026-11-02, Claude Code).**

  **Git:** branch `feat/topic-first-organization`, created from `main` @ `863b2a6` after the owner pulled `main`. All changes are unstaged and uncommitted. Design, measurements and owner steps: [library-map.md](library-map.md).

  **Dependencies:** FastEmbed 0.9.1 plus its closure.
  - Installed offline from hash-verified wheels: `requirements-phase3.in` / `.lock`, 38 pins with the existing API pins unchanged; `pip check` is clean.
  - Two candidate models were downloaded to the ignored `tmp/phase3-models` (201 MB total). Only `bge-small-en-v1.5` @ `aa8f8b06` is used; its five files are SHA-256 pinned in code.

  **Real-export inspection:** read-only and aggregate-only on `tmp/x_bookmarks.json`. No content was printed, logged, copied into tests or sent to any service.

  **Backend:**
  - Migration `0005_library_map`: tables `taxonomy_nodes`, `item_placements`, `item_organize_state`, `item_vectors`, `organize_jobs` and `provider_spend_tags`.
  - Package `organize/`: `embedder`, `classifier` (measured policy), `store`, `views`, `decide` (Sarvam prompt and parse) and `runner` (in-process organizer).
  - API: `/api/v1/library-map/*` and `/api/v1/items/{id}/placements`.
  - Behaviour: imports auto-queue organizing; Learn recovery also knows about organize spend holds; erasure stops the organizer and deletes the map.

  **Web:**
  - Home gains search, organizing progress, a review card, category cards and your earlier topics; the old shelves are kept.
  - New pages `/home/map/[id]` and `/home/review`, plus a *Topic map* panel on the post page.

  **Evidence:**

  | Check | Result |
  | --- | --- |
  | `tests.test_library_map` | 10/10 (policy, import → background organize, corrections and near-duplicate learning, editing and archiving, hybrid search, erasure and isolation, Sarvam decisions on the shared ledger, caps before sending, real pinned model smoke) |
  | Full offline suite | 440 run / 439 pass / 1 expected skip / 0 fail (before the final UI-only spacing fixes and the 2-thread embedder cap; focused tests rerun after: 10/10) |
  | Integrated browser suite (real `serve`, real local model, production Next, loopback Sarvam stand-in) | 114/114, including new `78-library-map` (organize, browse, sort, Learn link, remove, review accept, Sarvam decide 8 posts, search, add subtopic, axe and target-size checks) |
  | Shipped organizer on a temporary copy of the real export (deleted afterwards) | 620 posts in 66.5 s, peak 510 MiB: 383 placed, 199 review, 38 unsorted, 24 in GitHub |
  | Typecheck, lint, OpenAPI and TypeScript regeneration | pass |

  **Repaired during verification:**
  - A 21 px link in the post-page panel and a 35 px **Learn** link (V4 target size).
  - 6 px spacing between the post card and its **Learn** link.
  - A keyboard-spec flake while the organizer saturated the CPU; ONNX is now capped at 2 threads, with no measured slowdown.

  **Limitations:**
  - Placement precision on real posts is unmeasured (no owner labels).
  - Re-organizing re-checks only review and unsorted posts.
  - Local backend only.
  - The real Sarvam decision call is not live-verified.

  **Next gate:** owner testing (steps in library-map.md), then commit and merge by the owner.

### Earlier handover (2026-11-01)

- **Learn fix within D-71: long answers, continuation and multi-turn context (2026-11-01, Claude Code; self-review).** Branch `feat/sarvam-learn` @ `f8eab0b`, clean at start; changes are unstaged and uncommitted. The owner reports `main` is at merge `5a659e9`, but this checkout cannot see it: the local `main` and `origin/main` are still at `82ca543`, and the command guard blocks `git fetch`. The branch was not updated (see the report).

  **Confirmed issues fixed:**
  - 2,500 output tokens per call, shared with reasoning.
  - History limited to complete pairs, 12 turns or 16 KB.
  - Interrupted answers dropped, so "continue" could not work.

  **Changes:**
  - **Output limits:** per-call output follows Sarvam's documented plan limit. `SARVAM_PLAN` is optional (Starter 4,096 by default; Learn uses at most 16,384).
  - **Automatic continuation:** when a call hits the length limit, the same answer continues automatically (at most 4 calls per answer). The first call uses `low` reasoning; continuations use `none`, with a one-time fallback to `low` if refused.
  - **No repeats:** overlap and restart trimming at the start of each continuation.
  - **Context:** recent turns go in full, unfinished answers are marked, older turns are condensed deterministically into a bounded block, and dropped turns are counted.
  - **Continue:** a Continue button and typed "continue" extend the same answer in place. The new endpoint is `POST /api/v1/learn/messages/{id}/continue`.
  - **Restart:** text is checkpointed every 3 s, so a restart keeps it.
  - **Accounting:** migration `0004a_learn_continuation` links each spend row to its answer and purpose. Each call is reserved and settled separately, and the answer shows totals and parts. The ₹100 / 400-request cap is unchanged.

  **Evidence:**

  | Check | Result |
  | --- | --- |
  | `tests.test_learn` | 31/31, three runs in a row (8 new continuation and context tests) |
  | Full offline suite | 430 run / 429 pass / 1 expected skip / 0 fail |
  | Integrated browser suite (real `serve`, production Next, loopback model stand-in) | 113/113; `75-learn` now covers automatic continuation, Continue on a cut answer, and reload |
  | Real-process check | a hard kill mid-answer keeps checkpointed text; after restart, Continue finishes the same answer (2 calls); follow-up context sees it; ledger sums exact |
  | Static checks, types, lint, contract drift | pass |

  **Live Sarvam is still BLOCKED (no key); ₹0 spent.**

- **D-71: real Sarvam-powered Learn implemented; offline and real-stack verification PASS (self-review); live Sarvam BLOCKED until the owner adds a key (2026-11-01, Claude Code).** Git: branch `feat/sarvam-learn` from `main` @ `82ca543` (clean at start). All changes are unstaged and uncommitted. **What it does:** see [docs/learn.md](learn.md) for setup, privacy, costs and states.

  **Backend:**
  - Migration `0004_learn.sql` adds `learn_conversations`, `learn_messages` and `learn_spend`. The spend ledger is append-and-settle only, with triggers that stop deletion and edits.
  - Package `src/chitragupta/learn/`: `sarvam.py` (key loader and streaming adapter), `conversations.py` (context, allowance, persistence, recovery, erasure) and `runner.py` (an in-process answer thread with reattachable streams).
  - API `/api/v1/items/{id}/learn`, `…/learn/messages` (NDJSON stream), `/learn/messages/{id}/stream` and `/learn/messages/{id}/stop`.
  - `serve --learn sarvam|disabled` (default `sarvam`; nothing is sent until set up and asked).
  - The middleware body replay no longer reports a disconnect once the body is consumed. This was a real defect that cut every streaming response to zero events; red→green reproduced.

  **Web:** a Learn panel on the post page (starter questions, Enter to send, streaming, stop, retry, clear, cost and allowance), a safe Markdown renderer, and an NDJSON client. The mock client honestly reports Learn as unavailable.

  **Evidence** (Windows, `C:\task\chitragupta\.venv\Scripts\python.exe` 3.12.0, httpx 0.28.1, FastAPI 0.141.1, Starlette 1.6.0):

  | Check | Result |
  | --- | --- |
  | `tests.test_learn` (real HTTP and the real Sarvam adapter over a scripted SSE transport; no sockets) | 23/23 |
  | Full offline suite | **422 run / 421 pass / 1 expected skip / 0 fail** |
  | Permission hooks | OK |
  | Integrated browser suite (production Next → real `chitragupta serve` → loopback Sarvam stand-in), including the new `75-learn` | **113/113**, run twice on final code |
  | Real `serve` process restart check (invented post, scratch script) | normal restart keeps history; a hard kill mid-answer gives `interrupted/app_restarted`, with the hold charged in full on the next ask; the follow-up context excludes the cut turn; spend arithmetic exact |
  | Web typecheck, lint, OpenAPI/type drift, static V8 | pass |
  | Mock UI matrix | 22 V12 screenshot-only failures. V2/V3/V4/V7 pass on every cell. Library, unlock, import and data cells fail too, so the baselines were already stale (an open owner gate). Item cells also change because Learn is new. **Baselines not regenerated** |

  **Red→green reproductions:**
  - The streaming replay defect.
  - The OpenRouter loader rejecting `SARVAM_DATA_RETENTION`.
  - Long non-Latin posts refused as `context_too_large` (the bounds are now in bytes).
  - Five findings from a fresh read by a read-only reviewer: a non-ASCII key charged without sending; a just-finished answer read as interrupted; untrusted running usage on cut streams; erasure not stopping answers in flight; a failed thread start blocking the conversation. Front-end L3/L5 (unsaved `done`, no stream abort) are fixed and type-checked only.

  **Live Sarvam: BLOCKED.** The local key file has no Sarvam key (`learn_key_missing`), so no paid call was made and ₹0 was spent. Sarvam facts (endpoint, `sarvam-105b`, ₹15/₹60 per million tokens, reasoning billed as output, "No retention" for Model APIs) come from Sarvam's documentation on 2026-11-01 and are unverified live. Streamed usage chunk placement is unverified; when it is missing or arrives before a cut, the full reservation is charged.

  **Next owner gate:** add the Sarvam key and the retention confirmation, migrate the local database, then run a short live check (see docs/learn.md). There is no other pending approval for this scope.

### Historical handover (2026-10-28)

- **D-70: OpenRouter diagnostics done (causes found, USD 0); Dev verification BLOCKED after one attempt, with the root cause fixed offline (2026-10-30, Claude Code; self-review).** Git: `main` @ `7dd30cc`, clean at start; all changes below are unstaged and uncommitted.

  **OpenRouter** ([record](phase3-provider-checkpoint.md#d-70-openrouter-diagnostics-2026-10-30-ist-1911z-on-2026-10-29-causes-of-the-d-69-429404)):
  - **Logging:** opt-in structured diagnostic logging (`learning/diagnostics.py`; `learning-run --diagnostic-log tmp/x.jsonl`) with allowlisted fields and token-only values. Error text is reduced to a fixed category; rate-limit headers are kept as integers.
  - **Live use:** 7 of the 20 authorized requests, USD 0 (account usage 0 → 0), no retries.
  - **Nvidia 404:** the account's free-model-training privacy setting. The request-level `data_collection` value makes no difference.
  - **Phala 429:** not reproduced today (HTTP 200 on the first request; no quota pressure), so most likely transient upstream limiting; not confirmed.
  - **New blocker:** Xing output fails the card contract (`schema_violation`). `PINNED_ROUTE` stays `None`.

  **Dev** ([record](phase3-dev-verification.md)): D-70 waived the backup/restore prerequisite.
  - **Runner:** `phase3_dev_verification.py`; 180 requests / 600 s; one-shot receipt.
  - **Attempt 1: BLOCKED `remote_request_limit`.** The forward migration of 7 pending migrations used all 180 requests, and COMMIT was never sent, so nothing was committed. No synthetic data was written.
  - **Root cause:** the 0003a FTS rebuild cost about 11 round trips per item (Dev has 621 items). The rehearsal had used 2 items.
  - **Fix:** `search.rebuild_batched`. Rows are identical to the per-item rebuild on 620 items. A populated 620-item upgrade now costs 94 requests (≤ 100 asserted). The Dev-sized rehearsal of the re-planned scope passes at 157/180.
  - **Next owner gate:** authorize a second attempt (for example `phase3-final-synthetic-v2`, same bounds). The consumed receipt is preserved.

  **Evidence:**

  | Check | Result |
  | --- | --- |
  | `test_openrouter_diagnostics` | 11/11 |
  | Provider, CLI and canary suites | 57/57 |
  | `test_phase3_dev_verification` | 5/5 |
  | `test_dev_database` + `test_library` + `test_organization(_hrana)` | pass |
  | Full offline suite | **399 run / 398 pass / 1 expected skip / 0 fail** |

  **Defects found and fixed:**
  - The probe runner chose a control route even when a variant had answered.
  - Dev rehearsal underestimated cost; a populated rehearsal now reproduces Dev size.
  - Per-item FTS rebuild (above).
- **M5–M9 offline work complete; offline self-review PASS. Dev task BLOCKED; live provider not activated (2026-10-29, Claude Code with a UI developer subagent).** Git: `main` @ `84f8eee`; everything below is unstaged and uncommitted. The earlier workflow CLI fix was preserved, not rebuilt.

  **Model-assisted drafts (M6/M7):**
  *(Retired 2026-11-05, D-78: the brainstorm and plan parts below, `/connections` and the drafts panel were removed; this entry is history.)*
  - Migration `0003da_assist_runs.sql` adds `assist_runs`, `assist_attempts`, `assist_budget_links` and `assist_proposals`, with the same guards as the workflow tables.
  - `learning/workflows.py` now serves both table sets (`Tables`: `WORKFLOW`/`ASSIST`).
  - New `learning/assist.py` produces research-answer, brainstorm and plan drafts. A user action queues a run under the active policy. Only `learning-run --work drafts`, on the fake provider, processes it. There is no automatic run.
  - **Research drafts** disclose only extracts with a current `disclose_evidence_to_model` permission. The permission is rechecked at dispatch and at acceptance. A revocation mid-dispatch leaves no proposal and keeps the charge. Every citation must quote a permitted extract exactly.
  - **Output is a proposal only.** Adoption is explicit and takes If-Match (report number, brainstorm number or plan version), so a late result never replaces a manual edit. Adoption writes model- and fake-attributed versions in one transaction; research adoption still needs `save_report`.
  - **Deletion:** deleting evidence, a session, a brainstorm or a plan deletes its drafts, and erasure covers all assist tables. To make this atomic, `reports.assess`/`save_report` and `add_brainstorm_version` now have inner non-transactional forms.
  - API `/api/v1/drafts` provides queue, list, adopt, dismiss and cancel. `GET /api/v1/brainstorms` was added because the UI found brainstorms unreachable without it. The research error codes were added to the contract enum.

  **Web UI (M5–M7):**
  *(Retired 2026-11-05, D-78: the brainstorm and plan parts below, `/connections` and the drafts panel were removed; this entry is history.)*
  - Research list and session pages: permission ledger with exact-set review, fetch with honest refusal codes, evidence, exact-quote assessments, report versions and review.
  - Plans: list with brainstorms, editable plan with stable step IDs, pause/resume/abandon, versions. There is **no step-execution control**.
  - Brainstorm page (labelled speculative), `/connections` page, and a shared drafts panel ("Model draft" / "Fake/offline"; 412 shown as "changed since you looked"). The panel says drafts run only via the owner's CLI.
  - New specs: `tests/ui/{research,plans}.spec.ts` and `tests/integrated/90-research-plans.spec.ts`.

  **Redacted OpenRouter failure diagnostics:**
  - On a non-200 response, at most 4 KiB of the error body is read, and only the HTTP status, a numeric `error.code` and the upstream are kept. The upstream is reported as the pinned name or the fixed word `other`.
  - Messages, raw upstream text and echoed content are never kept. The test first leaked a free-text provider name through a slug regex; this was fixed by switching to a fixed allowlist.
  - Worker and CLI summaries add redacted `diagnostics` counts.

  **M8:** [E2/E3 record](phase3-evaluations.md).
  - **E2:** the lexical baseline was measured (frozen 30 queries and 30 pairs; synthetic 620 and 5,580 items). Embeddings were **not adopted**: candidates are not installed, so they are unmeasured. No `0003e` migration.
  - **E3:** app-native workflow and memory are kept. Pydantic Graph, LangGraph and Mem0 are not installed, so no comparison was claimed.
  - A defect in my own harness (tie-break and pair selection by per-import IDs) was caught failing-first by the full suite and fixed.

  **M9:** `tests/test_phase3_lifecycle.py` covers:
  - a populated forward upgrade to `0003da`;
  - SQLite online backup → restore (refused until private, then passes checksum `verify()` with identical rows, holds and fence);
  - erasure of the restore, with holds charged and the source untouched.

  **Defects found, reproduced failing, then fixed:**
  - Draft session expiry was checked against wall-clock time instead of `at`.
  - The drafts list query was rejected by the security query allowlist.
  - Free-text upstream names leaked into diagnostics.
  - E2 numbers were not reproducible.

  **Evidence** (interpreter `C:\task\chitragupta\.venv\Scripts\python.exe` 3.12.0):

  | Check | Result |
  | --- | --- |
  | `test_assist_drafts` + `test_draft_api` | 9/9 |
  | `test_learning_workflow_cli` | 6/6 |
  | `test_openrouter` + `test_learning_provider` + CLI | 30/30 |
  | `test_phase3_evaluations` | 3/3 |
  | `test_phase3_lifecycle` | 1/1 |
  | `test_planning_api` + `test_api_contract` | 7/7 |
  | Full offline Python suite | **383 run / 382 pass / 1 expected skip / 0 fail** |
  | Web `typecheck` / `lint` / `build` | clean (19 routes) |
  | Mock `research` + `plans` specs | 32 pass / 48 viewport skips |
  | Lessons/memory mock specs (subagent) | 28 pass / 42 skips |
  | `test:integrated` (final) | **112 / 112 pass** |

  The subagent saw one transient `30-keyboard` "obscured" failure once in four integrated runs; it passed in the other runs, including the final one.

  **Full mock `test:e2e`: 441 pass / 191 skip; every failure was a stale V12 screenshot, plus one functional test.** That test was `interactions.spec.ts:60`, which failed deterministically on two viewports with an exact-text strict-mode clash. "Your choice" is also the committed 3A manual-label badge, which the synthetic intents show on the same item. I scoped the assertion to the Revisions group; that spec now passes (22 pass / 33 skip). No product code changed and no baseline was touched. The matrix rerun gave **298 pass / 22 fail**, all 22 being the known stale V12 `toHaveScreenshot` cells; this needs owner visual review.

  **Not done, and why:**
  - **Screenshot baselines:** the 22 stale V12 Phase 2 baselines still await the owner's visual review (D-60). None was replaced.
  - **D-65 Dev task: BLOCKED.** Plan 10.3 requires owner-provided, independently restorable backup and restore evidence before a populated migration. None was supplied, so Dev was not accessed.
  - **Real provider: not activated.** No verified OpenRouter route exists (D-69 canary result), so drafts and E5 actual-model quality remain fake/offline only.
  - **Integrated drafts:** only queue/list/cancel are covered there, because the integrated server runs no worker. Adoption and 412 handling are covered by unit, API and mock specs.
  - **Connections UI:** shows item links without titles, because the API returns IDs only.

  **Next owner gates:** baseline visual review; Dev backup/restore evidence; any provider activation decision. Phase acceptance and publication remain the owner's.
- **Gap fixed: explicit CLI path for lesson/tutor/memory runs (2026-10-29, Claude Code; self-review).** Git: `main` @ `84f8eee` (the owner's WIP commit of M3–M7), clean at start; this change is unstaged.

  **The gap (verified):** `learning/worker.py:run_workflows()` processed queued lesson, tutor and memory runs, but nothing called it. `learning-run` only ran the routine-card loop, so M3/M4 work queued through the API could never finish outside tests.

  **Change:** `learning-run` gains `--work {cards,workflows}`, defaulting to `cards`, so existing card processing is byte-for-byte the same call. `--work workflows` runs `worker.run_workflows` with the same bounds (`--max-jobs` ≤ 620, `--max-seconds` ≤ 900) and the same local-only checks: existing database, `verify()`, no migration. It is **fake provider only**; `openrouter` or any other provider is refused before the database or a key is opened. Claiming, policy/budget recheck, dispatch reservation, fencing, the provider-mismatch pause and uncertain handling are all reused unchanged. There is no schedule, startup hook or live provider.

  **Evidence:** new `tests/test_learning_workflow_cli.py` 3/3. Before the change the `--work` argument did not exist (argparse refusal). The tests show:
  - a queued lesson, three tutor turns and the automatic memory run finish (`completed`, fake-labelled answers, one inferred preference);
  - card runs stay untouched by the workflow loop and are still finished by the default command;
  - a 5xx after send is reported as `uncertain` and never retried;
  - a turn whose history was cleared is reported as `history_cleared`;
  - `day_request_cap=1` stops with `budget_exhausted` after one dispatch;
  - provider and argument refusals.

  The new and affected suites (`test_learning_workflow_cli`, `test_learning_api`, `test_lessons`, `test_lesson_api`, `test_memory_api`) pass 32/32. Full offline suite: **368 run / 367 pass / 1 expected skip / 0 fail**. The only failure during development was a test-helper recursion in my own test (a patched factory calling itself), not a product defect.

  **Limits:** the card loop labels a budget stop `budget_paused` while the workflow loop reports `budget_exhausted` (pre-existing naming difference, unchanged). The README status was refreshed (it still said Phase 3 was unauthorized). Next work is unchanged from the bullet below.
- **Resumed after an unexpected Windows restart; M3–M7 offline work continued (2026-10-29, Claude Code).** Git: `main` @ `081abd9`, all changes unstaged and uncommitted (D-69 canary, M3–M7 code, docs).

  **What the restart interrupted, and what had actually completed:**
  - The full-suite shell command had **completed**: 356 run / 355 pass / 1 skip; typecheck clean.
  - The "M3 lesson/tutor web UI" subagent had **substantially completed** M3 and M4 UI before stopping: lessons list/reader, source selector, tutor chat, My Memory page, mocks, `tests/ui/{lessons,memory}.spec.ts`, `tests/integrated/80-lessons-memory.spec.ts`. Its shared-file edits were reviewed: additive client methods, labels, nav and the integrated project order. It was verified rather than restarted: typecheck and lint clean, `npm run build` clean, new mock specs **28 pass / 42 viewport skips**.
  - One interrupted doc-link fix was reapplied.

  **D-69 canary (done earlier the same day, before the restart):** **no suitable verified candidate**; see [checkpoint](phase3-provider-checkpoint.md#d-69-canary-result-2026-10-29-utc-as-amended-no-suitable-verified-candidate). Xing/Phala 429 twice; Nemotron/Nvidia 404 then halted; 6 requests; USD 0; no cards.

  **New since the last bullet:**
  - **M5:** `research/{fetch,extract,extract_worker,sessions}.py`, migration `0003c_research.sql`, research API (sessions, exact-URL resources, permission ledger bound to question/resource versions, two-phase fetch with revocation recheck at commit, evidence read and delete, session delete) and `serve --research-fetch` (default disabled, local only).
  - **M6:** `research/reports.py` (assessments with exact span citations, independent-extract counting, weakened flag after evidence deletion; append-only reports with manifest, staleness and a single human review) and its API.
  - **M7 (retired 2026-11-05, D-78; migration and rows kept):** migration `0003d_plans.sql`, `connections.py` (reasoned pairs; dismissal holds until the reasons change), `action_plans.py` (explicit brainstorms; bounded, versioned plans with If-Match, step status, pause/resume/abandon, delete; no execution path) and its API. Erasure covers 3C and 3D.

  **Defects reproduced red, then fixed:** session deletion referenced a non-existent column (a late fetch could still record; now denied); a plan's creation version violated its CHECK; the fetch test connector lost its socket timeout (production now sets its read timeout explicitly).

  **Evidence:**

  | Check | Result |
  | --- | --- |
  | `tests.test_research_fetch` | 8/8 (×3 stable) |
  | `tests.test_research_extract` | 3/3 (real AppContainer) |
  | `tests.test_research_permissions` + `test_research_evidence` + `test_research_api` | 15/15 |
  | `tests.test_action_plans` | 4/4 |
  | `tests.test_planning_api` | 2/2 |
  | Full offline Python suite (final, after M7) | **363 run / 362 pass / 1 expected skip / 0 fail** |
  | Web `typecheck`, `lint`, `build` (after M5–M7 contract regeneration) | clean |
  | `test:integrated` (real API, fake provider; includes new `80-lessons-memory`) | **110 pass / 0 fail** |
  | Full mock `test:e2e` | **359 pass / 143 skip / 22 fail** |

  **The 22 mock failures are stale screenshots, not functional regressions.** They are all V12 screenshot assertions on Phase 2 baselines (`tests/__screenshots__`, last changed in Phase 2 commits `32f5bd2`/`8de764d`/`0c328ef`) for item, library, import, unlock and data cells. Reproduced in isolation (`item-typical`), the actual page differs by the committed 3A UI: the Home/Manage nav, the labels panel, the knowledge card and related items (1950 → 4716 px). The only M3/M4 addition visible is the "Teach me from this item…" button; every non-pixel assertion (overflow, axe, targets, type) passes. Refreshing the baselines needs a human visual review under D-60, so it is left for the owner. The failing set varies slightly between full runs (load timing), which a review should also note.


  **Remaining (in scope, no owner gate):**
  - shared model-assisted generation runs for research drafts, brainstorms and plans (the committed `workflow_runs` kind CHECK covers only lesson/tutor/memory, so a new run table is needed);
  - M5–M7 web UI;
  - M8 (E2 retrieval decision);
  - M9 (regression, docs and the D-65 Dev task, which needs owner backup/restore evidence);
  - the E3 records.

  **Genuine owner-side blockers:** OpenRouter quality evidence (canary failed availability); M9 Dev migration needs owner-provided backup/restore evidence.
- **M3 lesson/tutor API slice implemented; offline self-review (2026-10-29, Claude Code with a developer subagent).** Git: `main` @ `081abd9`, unstaged.
  - **New:** `api/lesson_routes.py` and `lesson_schemas.py` (11 operations: create/list/get, versions regenerate or authored, version read, progress with If-Match, messages list/ask/edit, history clear, lesson delete; CSRF on writes, strict schemas) and `tests/test_lesson_api.py`.
  - **Modified:** `app.py`, `service.py`, `security.py` (JSON bodies allowed on the lesson write paths) and `lessons.py`; OpenAPI and types regenerated (additions only).
  - **Defects reproduced red, then fixed in `lessons.py`:** deleted lessons stayed listed; a version of lesson A could be read through lesson B; message edits had no lesson scoping (unknown message → 500).
  - **Addition:** `create_lesson` optionally pins the selected revisions (`stale_input`, never substituted).

  **Evidence:** `tests.test_lesson_api` 3 red → 5/5; web `typecheck` clean; full offline suite rerun by the main session **327 run / 326 pass / 1 skip / 0 fail**; diff read for security and lessons changes. **Gaps (M3 still open):** single-message delete (semantics for its answer, summaries and memory support undecided; a plan-level detail, not a new owner gate); the topic-anchor source suggestions on create; lesson UI (`lessons/[id]`, source selector, tutor chat) and the integrated spec; E3 lesson-flow record. Next: implement those, then the M3 gate.
- **D-69 real-bookmark OpenRouter canary approved; runner implemented and self-reviewed offline; runs due 2026-10-30 UTC (2026-10-29, Claude Code).** Git: `main` @ `081abd9`; all changes unstaged and uncommitted. **Scope:**
  - new `learning/canary.py` (day-gated, ledger-charged runner for 12 owner-selected posts and two pinned routes; aggregate summary and local owner review page);
  - `providers.py`: nonzero `usage.cost` → `uncertain/nonzero_cost`; `served_aliases`;
  - `openrouter.py`: `Route.served_aliases` and `reasoning_off`, with `reasoning` required by the endpoint check when set;
  - new `tests/test_canary.py`;
  - docs: D-69 row, checkpoint runbook and evaluation note.

  **Evidence:** `tests.test_canary` 9/9; affected suites 58/58; full offline **322 run / 321 pass / 1 skip / 0 fail**. The one initial failure (sorting a `None` intent in the aggregates) was fixed. A local no-network `check` parsed the real export: 620/620 valid. No API or inference requests were made today. **Blocker for 10-30:** the owner must write `tmp/canary-selection.txt` (12 IDs); it does not exist yet. **Then:** runbook steps 2–5 in [phase3-provider-checkpoint.md](phase3-provider-checkpoint.md), the aggregate comparison, and the owner's human scores. `PINNED_ROUTE` stays `None`. Offline Phase 3 continues: the M3/M4 drafts' gate is next.
- **Real-bookmark OpenRouter canary: draft D-68 amendment prepared; STOPPED for owner approval (2026-10-29, Claude Code).** The owner asked to evaluate with owner-selected real bookmarks from the copied export, with ZDR optional and training/logging off. Plan 10.1.1/10.4 forbid that disclosure, so a narrow amendment was drafted rather than executed: [phase3-provider-checkpoint.md](phase3-provider-checkpoint.md#proposed-d-68-amendment-real-bookmark-canary-draft--not-approved-2026-10-29). The export was **not** accessed and no API or inference request was made; only public terms pages were read. **Upstream terms:** Phala is eligible (ZDR per the OpenRouter list); Google AI Studio free is excluded (Gemini API Unpaid Services terms, 2026-04-28: trains, human review, no personal data); Nvidia free is unresolved (primary trial terms PDF not decodable locally, secondary sources disagree). So only one pair is confirmed eligible. **Next owner gate:** R1–R4 in that section. Only docs changed, unstaged.
- **OpenRouter read-only discovery complete; STOPPED for owner pin/canary decisions (2026-10-29, Claude Code).** Git: `main` @ `081abd9` (owner commit of the offline setup), clean at start. Only the three docs below have been changed, and they are unstaged; no source change was made. **Scope:** under exact owner authorizations, **6 GETs** were made: 1 catalog, 4 model endpoint lookups and 1 `endpoints/zdr` list. A local ledger enforced this; all returned 200, there were no retries and no inference. The key was read only in memory via `load_secret`, and no account or privacy setting was touched. **Verified:** 18 zero-price models out of 457 (the earlier gpt-oss/llama shortlist is gone). 4 passed the capability screen and the repository's `verify_endpoints`. Only **`xingchen-agi/xing4.0-29b-a4b:free` on Phala** is ZDR at zero price; the free Nvidia and Google AI Studio routes are not ZDR. The owner's "one-request discovery overrun" could not be confirmed against the ledger, which shows each authorization used exactly. The discrepancy is recorded in the checkpoint record. **Unverified:** quality (E5), served-model naming, rate limits and availability; reasoning is on by default for this model, and turning it off needs a reviewed route change. **Next owner gate:** decisions 1–5 in [phase3-provider-checkpoint.md](phase3-provider-checkpoint.md) (accept the single candidate, pin, reasoning-off change, limits/canary day, disclosure to Phala). No route is pinned. M3–M9 status is unchanged.
- **Post-3A provider setup, OpenRouter only — offline complete; STOPPED for owner consent (2026-10-29, Claude Code).** Git: `main` @ `f873d79` (owner commit of 3A), clean at start; all changes below are unstaged and uncommitted, and no branch was created (owner instruction: leave unstaged). **Scope:** new `learning/openrouter.py` (local key loader for the Git-ignored `.env.chitragupta-ai-local`, which reads only `OPENROUTER_API_KEY`; exact `Route` with a single upstream, no fallbacks, `max_price` 0, `data_collection:"deny"` and `zdr`; endpoint zero-price/route verifier, discovery helper and single-GET catalog lookup; activation gate), `learning/isolation_echo_worker.py` plus `isolation.preflight` (a real AppContainer launch at every activation). The adapter now verifies the served upstream via `X-OpenRouter-Metadata`/`openrouter_metadata` and refuses `models`/`route`/`plugins`/tool keys. Policies for OpenRouter must be USD with zero prices and caps, and the pinned route is part of `config_hash`. Settings/CLI accept `openrouter` but allow nothing while `PINNED_ROUTE` is `None`. Groq and Sarvam are refused. `allowed_providers` schema was extended and the OpenAPI/types regenerated. **Not done (needs consent):** any catalog or inference call, the route pin, live price, privacy and quality evidence. **Evidence:** focused `tests.test_openrouter tests.test_learning_provider tests.test_learning_isolation` 30/30 (the new isolation preflight is a real launch); affected `tests.test_openrouter tests.test_learning_provider tests.test_learning_jobs tests.test_api_contract` 47/47; full offline suite **313 run / 312 pass / 1 expected skip / 0 fail**; `git diff --check` clean; web `typecheck` and `lint` clean. Initial failures were a test-helper kwarg clash and CRLF from text-mode stdout in the echo worker; both were fixed, with no source defects. The command guard blocked even a path-only `git check-ignore` of the key file, so the owner checks that at setup step 3. **Next owner gate:** the decisions in [phase3-provider-checkpoint.md](phase3-provider-checkpoint.md) (limits, disclosure consent, account settings, ZDR choice). M3–M9 are not started in this task.
- **Phase 3A (M1–M2) self-review PASS; STOPPED at the post-M2 provider checkpoint (2026-10-28, Claude Code).** Git: `main` @ `75eec4f` (owner commit of the earlier Phase 3 work); all later changes unstaged/uncommitted, no branch (rule 7). M3/M4 drafts preserved untouched apart from shared fixes below; M5–M9 not started. **Completed this step:** 3A web UI (learning coverage/spend/batches/fake-only policy, knowledge card with labelled claims and citation evidence drawer, regeneration, category picker with explicit empty and 412, effective AI-vs-user labels, related items, `/home` dashboard, `/topics/[id]` rename/merge/delete with previews, category/label-origin filters; regenerated types/client/mocks); integrated spec `web/tests/integrated/70-learning.spec.ts` (harness serves with explicit `--learning-provider fake`); M2 API over loopback Hrana `tests/test_organization_hrana.py`. **Self-review findings (reviewer subagent, D-58) reproduced red then fixed:** D1 high — `INSERT OR REPLACE` through the current-card index / run work identity / policy keys deleted protected rows (FK on or off); D2 medium — budgets, reservations and policies were rewritable (cap reset); both closed by new additive `0003ba_learning_guards.sql` (committed `0003*` untouched). D3 medium — r1→r2→r1 left coverage "full" with no current card; re-selection now restores that revision's newest card and coverage counts full/limited only with a current card. D4 medium — valid Phase 2 topic strings (blank, ZWJ emoji, soft hyphen) blocked the `0003a` upgrade and annotation edits; now tolerated without changing annotation bytes. Earlier: exact topic-membership filter fix. **Evidence:** full offline Python **300 run / 299 pass / 1 expected skip / 0 fail**; reviewer focused 90/90 before repairs, repair-affected suites 94/94; web `typecheck`, `lint`, `build` clean; new mock UI specs 28 pass / 42 viewport skips; full mock `test:e2e` **279 pass / 101 skip / 0 fail**; `test:integrated` **108 pass / 0 fail** (the Phase 2 integrated `learning` matrix cell now expects the honest `paused` state). Remote costs: 3A API calls 8–30 Hrana requests; 50-item labelled API page 109 (≤200 bound); historical D-61 rehearsal 97/100 (M9 replaces it). Limits: fake output only; no real-provider quality (E5), availability or price evidence; no live calls or credentials. **Next owner gate:** the single post-M2 provider checkpoint — decisions listed in [phase3-provider-checkpoint.md](phase3-provider-checkpoint.md). Afterwards 3B–3D continue autonomously (offline work proceeds even if activation is declined).
- **Latest state (2026-10-28, Claude Code; paused by owner after interruption, no new milestone started).** Git: local `main` @ `8782f92`, all changes unstaged/uncommitted, no branch (rule 7, dirty tree); untracked `sh.exe.stackdump` preserved. **M2 API slice** (subagent; organization/topic/dashboard/related routes, `PUT /items/{id}/categories`, effective `labels` in item responses, `category`/`label_origin` filters, `serve --learning-provider {disabled,fake}`, regenerated `web/openapi.json`) reported full suite 297 run / 296 pass / 1 skip. **Confirmed defect fixed (self-review):** `/items?topic=` used an FTS phrase match, so "Idempotency" matched "Idempotency Keys" and "Database Reliability" matched separate "Database"/"Reliability" tags; reproduced red by `tests.test_organization...test_topic_filter_is_exact_membership_not_a_phrase_match` and the subagent repro, now exact case-insensitive effective-topic membership (`library.list_items`; legacy FTS phrase only before `0003a`). Removed duplicate inherited tutor tests in `tests/test_lessons.py` (16 → 13 distinct). Focused rerun only: `tests.test_lessons tests.test_organization tests.test_organization_api tests.test_library` **56 run / 56 pass**. **M3/M4 backend drafted, not yet gated or reviewed:** `0003b_lessons_memory`, `learning/{workflows,lessons,memory}.py`, fake lesson/tutor/memory outputs, `worker.run_workflows`, erasure integration. Not done: M1/M2 web UI (`web/src` behind `openapi.json`), M2 Hrana coverage of new routes (list pages now cost one extra label read per item), M2 self-review/report, then the post-M2 provider checkpoint ([preparation](phase3-provider-checkpoint.md)); M3–M9 API/UI and later milestones. Next action awaits the owner's instruction.
- **Phase 3 M1 backend + API/CLI implemented; M2 backend implemented; M2 API/UI next (2026-10-28, Claude Code).** New: migrations `0003_derived_knowledge`, `0003a_organization` (backfill follow-up: manual topics → stable identities, FTS rebuild; annotation bytes unchanged) and `0003b_lessons_memory` (schema only, for M3–M4); `learning/{budgets,cards,jobs,worker}.py`, `organization.py`, `retrieval.py`; `api/learning_{routes,schemas}.py` + CLI `learning-status/-reconcile/-run` (subagent slice, fake provider only, local only). Same-transaction hooks: import finalization, revision selection, removal and annotation edits run learning sync → effective-label recompute → search projection; card publish recomputes labels and FTS atomically. Erasure deletes all derived/organization rows, converts holds to worst-case spend, keeps budget rows and the opaque account, advances the deletion fence. Evidence so far: P3-01 synthetic620 → **618 full + 2 limited**, replay/reconcile/restart add nothing; crash/fence/budget-rollover/citation/P3-05/erasure/tamper/two-owner tests; local vs loopback-Hrana parity for jobs and labels; remote 620 import 95–97 requests (≤200 bound). Phase 3 focused suites 43/43 + API 28/28 before the latest gate. Provider checkpoint preparation recorded in [phase3-provider-checkpoint.md](phase3-provider-checkpoint.md) (public docs only; no calls). Watch: historical D-61 rehearsal now 97/100 requests as migrations grow (M9 replaces it with the 180-request Phase 3 runner).
- **Phase 3 M0 self-review PASS (2026-10-28, Claude Code); M1 in progress.** Git: local `main` @ `8782f92`, dirty (all unstaged), so no branch per rule 7; untracked `sh.exe.stackdump` is a shell crash dump, preserved. M0 delivered `src/chitragupta/learning/{contracts,providers,context,isolation}.py`, `tests/{test_learning_provider,test_learning_isolation,phase3_cases,isolation_probe_worker}.py`, `docs/phase3-evaluations.md`, `Settings.learning_provider` (`disabled` default / explicit `fake`) and a `learning` extra with the existing pins. **E1:** the direct typed HTTPX adapter was selected and passes 12/12 frozen cases. PydanticAI-slim 2.62.0 and any-llm-sdk 1.40.2 were rejected at dependency review (second `httpx2` HTTP stack, all-provider/telemetry/remote-download dependencies); **0 packages installed**. **Isolation PASS on this host:** a zero-capability AppContainer plus job object with a hash-verified runtime copy; all mandatory probes executed and none were skipped ([record](phase3-evaluations.md)). Subagent review found D1–D4 (D1 medium: gzip negotiation); all were reproduced red and fixed, and a total dispatch deadline was added. Tests: M0 focused **17/17**; full offline gate **238 run / 237 pass / 1 expected skip** (before the review repairs; M1's gate reruns everything). Network: 2 `pip lock` metadata resolutions plus 3 PyPI JSON reads; nothing paid. Next: finish M1 (`0003` migration, budgets, jobs, cards, worker, API/CLI/UI).
- **Claude Code workflow preparation (2026-10-28, after the Codex entry below):** started clean on local `main` at `8782f92` (PR #11 merge), so the Git snapshot in the next bullet is historical. Ignored local adapters only, plus this bullet: `CLAUDE.md`, `.claude/commands/{resume,handover}.md` and `.claude/handover.md` now point to the D-68 plan and continuous M0–M9. Two command-guard defects were found and repaired, failing-first: (1) a recorded approval never covered the AGENTS.md PowerShell `& 'python.exe' …` form; (2) plan section 10.2's hash-locked download into `tmp/phase3-dependencies`, its `--no-index --find-links` install and installed-environment `pip_audit` were denied. These now ask, or are covered by a recorded approval. All looser variants stay denied. An 8.3-short-name test fixture was also corrected. Hook suite: **46 run / 46 passed**, up from a 42 run / 39 passed / 3 failed baseline. No `src`/tests/migrations/locks were touched, no M0 work started, and no installs, DB, credential, export or provider access occurred. Self-review **PASS**. Next action: start M0 per plan section 4.
- **Git / preservation:** began on `codex/phase3-implementation-plan`, HEAD and local `main` `94c50787a2966e224af85759c4100c47cc59eab3`, with existing unstaged `docs/decisions-and-progress.md` and untracked `docs/phase3-implementation-plan.md`. Preserved/amended both in place; no branch switch, staging, commit, fetch, push, PR or other Git publication. Added only necessary shared-policy edits to `AGENTS.md`. No code, tests, migrations, locks or hooks changed.
- **Owner authority / execution lead:** D-68 records approval of plan sections 10.1–10.3 subject to existing prerequisites. **Claude Code leads continuous M0–M9**, starting M0; all milestones remain not started in this documentation task. Do not re-plan them or re-ask for routine milestones, dependency choices or the approved finite Dev task. The owner has not requested this Codex turn to start implementation or contact another chat.
- **Amendments completed:** conditional read-only owner-copy use (exact ignored `tmp/` path not yet supplied; no search/access); one post-3A/M2 checkpoint for short-lived Sarvam/Groq/OpenRouter credentials, explicit disclosure and finite canary limits; measurable zero-price OpenRouter quality/availability/privacy and exact model/upstream pinning with no hidden switching/fallback; executed OS-level M0 isolation probes required without relaxation. Synthetic tests remain separate from real-input evidence. The copy may never be externally disclosed, including to canaries/coding-agent output. Current amendments grant no persistent real-data import.
- **D-67 reconciliation:** local `main` at the inspected hash contains D-67 in governing docs, not the decision table. Updated the one existing working-copy D-67 reconciliation row and added the distinct actual approval D-68; no duplicate D-67 or guessed remote state. Older programme-only status and prior planning handover are historical, superseded by this approval.
- **Verification / self-review:** documentation amendment **PASS**, runtime/isolation/model quality **not verified**. Reviewed the current diff and the complete plan amendment against AGENTS and the repository review skill. M0–M9 scope/order, P3-01–P3-06, E1–E5, migration design and original installation/Dev ceilings retained. Project interpreter metadata rechecked: `C:\task\chitragupta\.venv\Scripts\python.exe`, Python 3.12.0; no package-dependent or application tests.
- **Exact checks/results:** `git status --short`, `git branch --show-current`, `git log -5 --oneline`, `git diff --stat`, `git diff --cached --name-only`, `git rev-parse HEAD`, `git rev-parse main` and read-only `git show main:docs/decisions-and-progress.md` / `git show main:AGENTS.md` established preservation and D-67 provenance. `& 'C:\task\chitragupta\.venv\Scripts\python.exe' -I -B -` with the inline stdlib-only documentation checker: **18 run / 18 passed / 0 failed / 0 skipped**, including exact three-document scope, empty index, single D-67/D-68/current handover, approval/privacy/checkpoint/isolation/zero-price boundaries, retained bounds/P3/E mapping, **83 resolving local Markdown file links** and all **65 original main decision rows preserved**. An in-memory text comparison against this turn's pre-edit plan: **11 preservation checks / 11 passed**, covering M0–M9 deliverables/order, M1–M8 design, migration design, cross-cutting tests, E1–E5 criteria, dependency candidate envelope and Dev operations/budgets/prerequisites. `git diff --check`: exit 0. No application/OS/model tests executed (0 run); no current compatibility/isolation/live PASS claimed.
- **Genuine prerequisites:** owner-supplied exact export path only before optional read-only validation; M0 actual OS isolation and in-envelope dependency verification during implementation; short-lived credentials, consent and concrete finite canary limits at the one post-3A checkpoint; verified OpenRouter route/zero price/privacy/availability and human semantic evidence before activation; exact Dev target/credentials and populated-upgrade backup/restore evidence before the already-approved 180-request/600-second task. Missing/expired/failed activation gates keep the affected provider disabled while Claude continues unaffected 3B–3D work. No new general implementation approval is pending.
- **Changed documents:** `AGENTS.md`, `docs/phase3-implementation-plan.md`, and this canonical log only; leave all changes unstaged and uncommitted. No export or credential path was supplied/read; no coding, installs, DB/API calls, OS probes, services, hook changes or publication occurred.

### Historical planning handover (2026-10-28; before D-68 approval)

- **Git:** started clean on local `main` at `94c50787a2966e224af85759c4100c47cc59eab3` (policy-alignment merge). Created `codex/phase3-implementation-plan` from that local HEAD under rule 7; sandbox ref-write denial was resolved by approved escalation. Final scope: ` M docs/decisions-and-progress.md` and `?? docs/phase3-implementation-plan.md`, unstaged/uncommitted; HEAD unchanged. No other owner changes existed at start.
- **Completed scope:** inspected actual source, migrations, test assertions/fixtures/configs, dependency pins and installed metadata; wrote one implementation-ready plan for all 3A–3D, M0–M9, proposed `0003`–`0003d` and conditional semantic-cache migration. Each feature maps reuse/gaps to files, APIs/UI, dependencies, failure tests and deletion behavior. P3-01–P3-06, E1–E5 and Phase 4 boundaries retained. Proposed single-approval installation/selection envelope and one Dev task (180 requests / 600 seconds including closure); neither is activated. No feature coding or runtime checks.
- **Reconciled evidence:** eleven actual library SQL migrations end at `0002b`; Phase 1 path remains eight. Learning is `not_enabled` in API/repository/UI. `planning.py` is the import planner, not action plans. Local and batched Turso search projections need coordinated extension; existing erasure covers only current tables. D-67 was already in governing docs but absent here. Static inspection of ignored `.claude/hooks/guard_commands.py` now finds `approved_task_command` with command/hash/expiry checks; the prior blanket-denial description is historical. No hook/cache was modified, run or treated as consent.
- **Environment evidence:** explicit project `.venv\Scripts\python.exe`, Python 3.12.0; installed FastAPI 0.141.1, Starlette 1.6.0, Pydantic 2.13.5, Uvicorn 0.53.0, HTTPX 0.28.1 and libsql 0.1.11 match inspected pins. Named Phase 3 package metadata lookups report not installed (list in plan). Node v24.21.0 / npm 10.9.0; installed Next 16.4.2 and Playwright 1.63.0 package files match declarations. No new candidate compatibility or browser execution is claimed.
- **Self-review:** plan-completeness **PASS**, implementation **not authorized**. Reviewed the complete new plan and log diff against the repository-local review skill, source contracts and approval boundaries. Clarified M8's implementation files, explicit OpenAPI command, retained non-content budget identity across erasure and the trusted owner attestation needed for populated Dev backup evidence. No confirmed runtime defect asserted. Application tests: **0 run**, no runtime PASS; historical D-62 counts were not repeated.
- **Validation commands/results:** `git status --short`, `git branch --show-current`, `git log -5 --oneline`, `git diff --stat` established the baseline; `git rev-parse HEAD` verified the full base hash. `& 'C:\task\chitragupta\.venv\Scripts\python.exe' -I -B -` with an inline stdlib-only documentation checker: **15 run / 15 passed / 0 failed**, checking interpreter, base/branch, exact tracked/untracked scope, empty index, P3/E coverage, all ten milestones/feature families, proposed authority/Dev bounds, eleven unchanged migration files, all **65 historical decision rows preserved verbatim**, single current handover/D-67 reconciliation, whitespace/fences, **79 resolving local Markdown links**, and six installed package pins. No skipped/error cases. `git diff --check`: exit 0; `git diff --cached --name-only`: empty. Full new plan and `git diff -- docs/decisions-and-progress.md` reviewed; no code/migration/lock/test change. Initial profile startup emitted missing optional shell-prompt-tool warnings; subsequent commands used `login:false`. One PowerShell brace-expansion search failed before running and was rerun with explicit paths; neither is application-test evidence.
- **Gaps / next owner gate:** review/approve the complete [plan](phase3-implementation-plan.md), including section 10's proposed permissions. E1–E5 selection/quality and OS-isolation evidence are future work, not reasons to request ordinary per-stage choices again. Actual-model semantic acceptance needs human-reviewed evidence and a separately approved provider/disclosure/finite-cost policy. Dev needs exact target/credential and populated-upgrade backup/restore evidence before its one attempt; absence blocks that verification, not unrelated offline work. No private/personal access, schedules, deployment or Git publication is granted. If implementation begins while these documents remain dirty, continue without switching branches unless the owner explicitly decides preservation under rule 7.
- **Documents changed:** only `docs/phase3-implementation-plan.md` (new) and this canonical handover/decision log. Source/tests/migrations/locks and local hook files unchanged. No installs, credentials, database/API calls, live services, staging, commits, pushes, PRs or deployment.

### Historical handover (2026-10-27; superseded by the planning handover above)

- **Git:** started clean on local `main` at `65f90042a64719d0ef8de804d444ccb51ce9a857` (Phase 3 specification); preceding integration merge `b38a4db`. Created `codex/phase3-policy-alignment` from that local HEAD under rule 7. The initial sandbox ref-write refusal was resolved through approved escalation; no Git publication or staging. Historical October 26 references to uncommitted Phase 2 work are superseded by this Git state.
- **Completed scope:** documentation and agent-policy alignment for D-63–D-66 only. Phase 2 closed on the existing D-62 evidence; 3A–3D approved as a programme, with no implementation milestone authorized. Local ignored CLAUDE.md retains its AGENTS import, hooks, optional subagents and shared handover mechanics.
- **Evidence retained:** D-62 owner testimony is acceptance evidence, not a private count audit. Historical Python 224 run / 223 pass / one expected skip; integrated browser 105/105; permission hooks 34/34; D-61 one-shot Dev verification 75/100 including close. No tests, private import or remote request repeated for this update.
- **Operating limits:** D-63 accepts the limits listed in its decision row for Phase 2 closure only. Full operational backup/restore, remote routing/auth, personal access and deployment remain Phase 4 gates. The old Dev receipt and unused allowance remain closed; future authorized tasks use D-65 with their own finite scope.
- **Hook inspection (static; unchanged):** `.claude/hooks/guard_commands.py` retains blanket private/.env argument and Dev-variable/live-harness denials and per-command mutation prompts; it has no task-aware D-65/D-66 authorization. A future separately authorized hook change would need narrow scope/budget authorization checks and regression tests, not global allowlisting. Broad shell networking/Turso CLI and other safety restrictions are not lifted. Do not bypass hooks via Python/scripts. This does not block the documentation update.
- **Self-review PASS (documentation/policy scope only):** reviewed the complete tracked diff and local Claude-file diffs against the four owner decisions. The first `git diff --check` identified two changed lines with trailing whitespace; corrected, then exit 0. No application tests run (0 run; not a runtime PASS), and no application/test/migration/hook edits, installs, DB/credential access, staging, commit, push, merge or deployment occurred. Hook-policy mismatch remains a separately scoped future code change, not unfinished documentation work.
- **Validation commands/results:** `git diff --check` (exit 0); `git diff --cached --name-only` (empty); `git check-ignore -v CLAUDE.md .claude/handover.md` (both ignored); `git ls-files CLAUDE.md .claude/handover.md` (empty). `& 'C:\task\chitragupta\.venv\Scripts\python.exe' -I -B -` with the inline stdlib-only documentation checker: **12 checks / 12 pass / 0 fail**, including allowed file scope, empty index, ignored local files, unchanged P3-01–P3-06 and Phase 4, 61 historical decision rows, retained D-62 handover, unchanged E1–E5, hook hash, Claude mechanics, UTF-8 and **125 resolving local file links**. `Get-FileHash .claude/hooks/guard_commands.py -Algorithm SHA256` matches before/after: `126075d6fbfea801a43c53b6f6ad2842a463d0ec8231a7516269b6db55cdde7e`. Project interpreter metadata verified Python 3.12.0; no package-dependent execution. Final tracked status: eight modified Markdown files only, all unstaged; HEAD unchanged at `65f9004`.
- **Documents:** AGENTS.md, README.md, foundation/data design, Phase 2 plan, Dev evidence annotations, consolidated Phase 3 specification and this canonical log. Local CLAUDE.md and handover pointer remain ignored.
- **Next owner gate:** approve a bounded evaluation/implementation milestone with acceptance criteria and necessary dependency/access bounds. E1–E5 results and final library choices remain open; no Phase 3 feature implementation begins from this handover. Leave this work unstaged and uncommitted.

### Historical handover (2026-10-26; superseded by D-63–D-66)


- **Git:** `phase2/private-library`, base/HEAD `0c328ef2ebe60db53b37980d94214a8315460030`. The October 21 implementation started clean; this October 26 review started with its existing 11 modified tracked files and four untracked files, no staged changes. Preserved the branch and all owner work. This review changes only this canonical handover/decision document; implementation/docs/tests remain unstaged and uncommitted. The ignored Claude permission mechanics were updated during D-61, not during this review.
- **Reconciliation:** the previous handover described A4 as pending and HEAD as `8de764d`; actual Git has the completed A4 at `0c328ef`. D-60 and plan section 20 remain authoritative. Phase 1A/1B PASS and Phase 2 M0–M5/D-59 historical self-review results remain recorded above and in their evidence documents.
- **Active scope:** final acceptance self-review under D-58, limited to uncommitted A5 / D-61 and affected approved core workflows. Read AGENTS, review skill, plan, architecture boundaries, evidence guide, relevant implementation and complete working-tree diff, including all four untracked files. No unrelated audit or UI aesthetics review. No credential-file read, private import, remote access, install, staging, commit, push or deployment in this review.
- **Implemented:** exact scoped env loader; local/Turso settings and repository factory; explicit `serve --backend turso`; `verify-dev`; batched import projection, stored-state sizing repair, bounded full-page summaries, integer SQL boolean binds. Accepted migrations, frontend API contract and authentication unchanged. Remote erasure refuses.
- **Offline evidence:** focused 88/88; new/updated Dev tests plus original transient failure 11/11; permission hooks 34/34; browser integration 105/105 (5.2 min), list/search p95 65/47 ms, first-load JS 145.7 KiB. Verifier rehearsal 79/100 HTTP requests including close. `synthetic-620` remote-loopback import 48 requests before close; 50-item page 57 before close; native projection/card comparison passes.
- **Pre-live self-review PASS:** final full suite 224 run / 223 pass / one expected Windows symlink skip / zero failures or errors (119.216 s), including the supplied `turso-dev` label regression. Actual tracked/new-file diff, auth/owner/provenance/migration/request invariants and credential-exposure checks passed. Earlier failures and exact commands are in the evidence guide. The single live run has now passed; details below.
- **Dev verification PASS:** exactly one run, **75/100 HTTP requests including close**, exit 0; eight checksummed migrations and zero items/runs at read-only preflight; safely applied the three unchanged Phase 2 migrations, then one isolated synthetic import/item/note. Detail, note persistence, FTS, provenance, FK/integrity and aggregate delta checks passed. No unexpected mutation or uncertainty. The isolated rows remain; the ignored receipt prevents another attempt. No further live access is authorized by the unused budget.
- **Final A5 / D-61: self-review PASS.** Final full offline suite: 224 run / 223 pass / one expected symlink skip (119.216 s); integrated browser 105/105; permission hooks 34/34. [Exact commands, failure history, remote operations, Git snapshot and startup instructions](dev-db-integration.md).
- **Owner acceptance evidence (2026-10-26):** the owner explicitly confirms real import, search, notes persistence after restart and mobile UI acceptance. This supersedes the October 21 request to perform those owner checks. These are owner-attested outcomes; no export, records, device details, counts or timings were supplied or inspected. Do not describe them as an agent-run private P2-02 audit or invent its planned 618/2 counts. No repeat private import is requested by this review.
- **Final acceptance self-review (D-62): PASS within the requested scope.** No unresolved confirmed defect or mandatory verification gap for the changed integration/core workflows. Criterion evidence is below. Historical commands/counts remain in the [Dev evidence guide](dev-db-integration.md); the final full suite postdates the last application change. No application/test file changed in this review, so no test suite was repeated. Rechecked the project `.venv` (Python 3.12.0 and the recorded FastAPI/Starlette/Pydantic/Uvicorn/HTTPX/libsql pins), Git status, complete tracked/untracked diff and `git diff --check` (exit 0). Migrations and frontend contracts have no diff. **New remote HTTP requests: 0; private imports: 0.** Historical development verification remains 75/100, with no unused-budget reuse.
- **Operating limits:** retain single-process loopback operation, finite per-operation request/deadline/response bounds, remote erasure refusal and the requirement to reconcile an uncertain write before restarting/replaying it. Local erasure's post-commit maintenance and backup/media limitations remain as documented in D-59. D-48's bounded D-42 limitation and D-60's representative screenshot trade-off are previously owner-accepted; this review does not invent acceptance of other risks. The owner's successful import supports that real-use path, not unrestricted volume or latency guarantees.
- **Exact closure step:** the owner records the final Phase 2 closure decision, accepting the scoped evidence above and explicitly accepting or dispositioning the existing single-process/local-erasure operating limits. No further technical verification is requested for this review. Staging/commits/publication remain optional separate owner actions, not actions for this agent. Do not access the export or personal DB, rerun Dev verification, remove its receipt, perform cleanup or begin Phase 3.

| Reviewed criterion | Disposition and evidence |
| --- | --- |
| Dev-only connection and credential isolation | **PASS:** explicit local/Turso settings; fixed ignored Dev env path; strict keys, Dev environment/name and exact configured host match; personal-target refusal; redacted configuration/errors. Local mode does not load credentials. Static review plus existing loader/permission/transport regressions and the October 21 exact-target verification; no credentials read now. |
| FastAPI authentication and owner boundaries | **PASS:** unchanged loopback/Host/Origin/session/CSRF middleware runs before data operations; session owner is checked against configured owner; repository reads/writes bind owner identity. Existing API security and Dev API tests prove unauthorized/CSRF refusals without database calls and owner isolation. |
| Import integrity, duplicates and provenance | **PASS:** shared digest replay, capture/seal validation, owner-scoped identity and revision planning are preserved. Dev projection runs inside atomic finalization. Existing replay/conflict/recovery suites, smaller-reimport regression and synthetic-620 Hrana/native projection comparison support the changes; owner confirms real import. |
| Search, notes and revision persistence | **PASS:** literal owner-scoped search, selected-observation joins, versioned annotations and revision pins remain shared; notes stay excluded from FTS. Existing annotation/reopen, stale-version, pin/reimport, provenance and index-consistency tests pass. Owner separately confirms real search and notes persistence after restart. |
| Migration compatibility | **PASS:** accepted eleven-migration chain unchanged; preflight rejects unknown schema/checksums and populated pending upgrades without backup; API startup does not migrate. Existing offline refusal/rollback tests and historical live eight-to-eleven forward migration verify the intended path. No schema inspected remotely now. |
| Fail-stop after uncertain remote writes | **PASS:** terminal adapter state prevents retry/automatic rollback on an unknown transaction; service serializes remote operations and latches database-unavailable for later calls. Existing lost-reply, bounded-request, constructor-accounting and API latch tests support static review. Restart/reconciliation is an owner-controlled operational boundary. |
| Core browser and owner acceptance | **PASS:** historical integrated browser suite 105/105 covers the local browser/API regression path. Owner confirms mobile UI acceptance and the real-use outcomes above. No new aesthetics review or claim that local browser timings measure Turso performance. |

### D-53: independent M4 findings and authorized repairs (2026-10-19)

The independent review was read directly from the non-author review chat above;
it changed no source, tests or docs. Its three confirmed findings supersede
D-52's initial self-review conclusion. The owner authorized only their repair,
offline verification and handover update, preserving the complete unstaged tree
on `phase2/private-library`, HEAD/base `32f5bd26187ab5b04e546ac011fd067a0a8d3bb3`.

Before implementation edits, three new regressions failed exactly as reported:
selection DELETE did not raise, additive promotion produced `conflict_count=1`,
and API removal returned true while detail returned false. After targeted repairs
the unchanged reproductions passed. Further tests cover plain SQL with FK on/off,
cross-owner deletion during erasure, rollback resetting erasure authority,
preserved pin history, compatible populated upgrades, true conflicts, default
and explicit/nondefault collection scope, replay/restore, timestamps and FTS
rollback. The final focused and full results are in the current handover above.

Repair files: `0002_library_search.sql`, `library.py`, `search.py`,
`api/service.py`, `tests/test_library.py`, `tests/test_api_security.py`, plus the
existing verification report and status/handover docs. No accepted migration,
API contract, frontend, dependency or Git state was changed by this repair.
One new test's alternate SQLite connection initially prevented fixture cleanup;
explicit closing fixed the test resource handling, and validated host cleanup
removed only its leftover synthetic fixture. All output and limitations are
recorded in [the existing verification report](phase2-m34-verification.md).

**Developer repair verification PASS; last independent M4 verdict FAIL; M5
BLOCKED pending independent re-review.** No new reviewer was spawned, no M5 work
was started, and no installation, private input, credential, Turso connection,
staging, commit, push or deployment occurred.

### D-52: M3/M4 continuous development (2026-10-19)

Owner authorized M3 then M4 in one development cycle, stopping at independent M4
review. Branch `phase2/private-library`, base `32f5bd2`; existing M2 configuration
and documentation changes are preserved. No installs, private inputs, Turso or
publication are authorized.

**M3 self-review PASS:** 13 focused real-SQLite tests pass; full offline suite
185 run / 184 passed / one expected Windows symlink skip (101.777 s), using the
verified project `.venv` Python 3.12.0 / SQLite 3.42.0 and existing pinned extras.
Commands: project interpreter `-B -m unittest tests.test_library -q`, then
`-B -m unittest discover -s tests -v` (host run bounded to 300 s; synthetic data
and loopback transports only). Log: `web/.cache/m2-debug/m3-regression.log`.
Initial focused runs caught two test setup mistakes (generator function name and
the existing duplicate-key error code), then a missing `possible_truncation`
field in real list responses; all were corrected before the passing full run.

Implemented `0002_library_search`, persistent/versioned annotations, derived
projection and literal FTS5, keyset lists/search, append-only revision selections
and import pins, same-transaction finalize synchronization, bounded bytes parsing,
preview/commit/history, membership removal/restore, owner-wide erasure and
explicit `migrate`/`reindex` CLI. `LibraryRepository` opts into the ninth migration
in the same ledger; the existing `Repository`/Hrana compatibility path remains
on its eight approved Phase 1 migrations and refuses a library ledger. This
keeps `0002` local-only without changing prior migration files or remote budgets.
CLI library imports now use the library repository. Migration and index failure
rollback, two-owner isolation, sealed-stage recovery, replay, pin persistence,
readonly preview, real response shapes and synthetic-620 (618 text-bearing plus
two metadata-only items) are covered.

**M4 self-review PASS; mandatory independent gate BLOCKED pending reviewer.**
Configured FastAPI now delegates to request-scoped local SQLite connections after
session/Host/Origin/CSRF/bounds checks. It uses explicit one-time launch-token
bootstrap, expiry/logout, rate limits, serialized writes, optimistic annotation
versions, one concurrent import and an erasure epoch that blocks late pre-erasure
uploads. Errors and diagnostic output remain fixed/redacted. HTTP startup never
migrates. OpenAPI and generated types remain unchanged. Final focused suite:
34 run / 34 passed / zero failures/errors/skips (11.740 s). Final full offline
suite: 201 run / 200 passed / zero failures/errors / one expected Windows symlink
skip (75.158 s). Typecheck and `git diff --check` PASS. The initial 34-test run's
sole failure was a test timestamp expectation; the normalizer's existing
microsecond format was retained and the exact expected string corrected.

[M3/M4 evidence](phase2-m34-verification.md) records commands, logs, changed
boundaries and review scope. Important limits: in-process single-server locks;
the documented HTTP-loopback cookie exception; logical erasure commits before
checkpoint/VACUUM and cannot be rolled back if that maintenance fails. Browser
integration, proxy-hop bounds, CSP and V14 are M5 work, not proven by direct API
tests. V15, Node upgrade and separately gated O8/O9 remain open. Stop here; the
implementer cannot pass the independent gate and has not begun M5.

### D-51: M2 detail failure and Playwright server ownership (2026-10-19)

Scope: owner-requested debugging on `phase2/private-library` at `32f5bd2`, using
installed dependencies and synthetic fixtures only. This session implements the
repair, so its evidence is **self-review**, not independent phase acceptance.

**Reproduction and cause.** Read-only host process inspection identified
`127.0.0.1:3000` as `node.exe` PID **33732**, parent **27528**, created
2026-10-19 11:22:03 local, running
`web/node_modules/next/dist/server/lib/start-server.js`. The saved
`web/test-results/ui-matrix-item-typical-mobile-390/trace.zip` records a detail
document HTTP **500** at 07:15:18 UTC, followed by the missing ready-state
assertion and V13 console failures. The fresh reproduction recorded the same
HTTP 500 at 07:26:25 UTC. With `DEBUG=pw:webserver`, Playwright logged HTTP 200
for `/learning` and **WebServer is already available**: `reuseExistingServer:
true` silently accepted that unhealthy pre-existing process. This is a
confirmed medium test-environment selection defect. It explains why the item
could not render; there is no evidence of a mobile layout defect or a specific
outdated source revision in that server.

Next's error was **Jest worker encountered 2 child process exceptions, exceeding
retry limit**. Its development log also records repeated **write EPIPE** errors.
The original reason for those worker exits is not established by the available
log/trace and must not be presented as a proven dependency or application bug.
No termination command was issued for PID 33732. A later read-only check found
it and its port-3000 listener absent after configuration edits; Next watches
its configuration for reloads, and the broken process's exact exit cause was
not captured. No claim is made that it survived unchanged.

**Minimal repair.** Playwright owns a loopback Next development server on
**3100** and sets `reuseExistingServer: false`. `CHITRAGUPTA_E2E=1` selects
`.next/e2e` so its compiler state/lock cannot collide with the manual server's
`.next/dev`. TypeScript includes the generated types for both directories to
avoid Next rewriting its configuration. The command invokes the already
installed Next CLI directly. UI code, assertions, timeouts, retries and
screenshot baselines are unchanged. A second startup attempt while the test
server occupied 3100 correctly exited **1** with **is already used**, preserving
the existing PID **20120**; no tests ran in that refusal probe.

**Evidence environment and commands.** Windows; Node 22.14.0; Next 16.4.2;
React 19.3.1; Playwright/playwright-core 1.63.0; TypeScript 5.9.3; cached Chromium
build 1243 at the owner's existing local `ms-playwright` cache. The sandbox's
separate browser-cache path was absent; the approved host execution used the
existing cache without downloading. Python commands use
`C:\task\chitragupta\.venv\Scripts\python.exe` (3.12.0; SQLite 3.42.0;
FastAPI 0.141.1, Starlette 1.6.0, Pydantic 2.13.5, httpx 0.28.1).

From `C:\task\chitragupta\web`, the original focused reproduction used:
`node node_modules/@playwright/test/cli.js test --project=mobile-390 --grep=item-typical --workers=1 --reporter=line --output=test-results-debug-before`.
It failed **1/1**, and its artifacts were moved without deletion into
`.cache/m2-debug/before/`. The unchanged original `test-results` evidence is
also preserved. After repair, the same selection with
`--output=.cache/m2-debug/focused` passed **1/1**, with detail HTTP **200** and
unchanged screenshot, axe, overflow, target, typography and V13 assertions.
`npm.cmd run typecheck` and `npm.cmd run lint` both exited **0**.

The full browser run uses
`node node_modules/@playwright/test/cli.js test --reporter=line --output=.cache/m2-debug/regression`;
its log is `web/.cache/m2-debug/regression.log`. The optional broader Python run
uses the project interpreter's `-B -m unittest discover -s tests -v`.
Its sandbox attempt stalled at the first API TestClient check and was
interrupted, **incomplete**, without changing tests. The host retry is bounded
to 240 seconds; its log is `web/.cache/m2-debug/python-regression-host.log`.
The host retry completed successfully. The log names containing `phase1b-live`
refer to the offline harness exercised against synthetic/local transports;
this run made no live database connection.

| Criterion | Disposition | Current evidence |
| --- | --- | --- |
| Original mobile-390 detail reproduction | **PASS after repair; self-review** | Before: 1 failed (HTTP 500, missing ready state, V13 console errors). After: 1 passed in 21.7 s, HTTP 200, original assertions/baseline unchanged. |
| Server ownership and collision handling | **PASS** | Fresh server started on 3100; occupied-port probe refused startup with exit 1 and retained PID 20120. Final read-only check: no listeners on 3000 or 3100. |
| Full frontend regression | **PASS** | 233 scheduled, 193 passed, 40 pre-existing viewport-scoped skips, zero failures; 9.5 min. Covers all 150 matrix screenshots plus interaction, keyboard, motion, contrast, layout stability, 320 px reflow and mock/static checks. |
| TypeScript / ESLint | **PASS** | `npm.cmd run typecheck` and `npm.cmd run lint`, both exit 0. |
| Full offline Python regression | **PASS on host retry** | 172 run, 171 passed, one explicit symlink-fixture skip (Windows 1314), zero failures/errors; 212.058 s. The interrupted sandbox attempt remains incomplete. Starlette/httpx and AnyIO alias deprecation warnings remain visible. |
| M2 repair disposition | **PASS, self-review** | No UI or test assertion changes; diff checked, artifacts preserved. No independent acceptance claimed. |
| V15 / overall Phase 2 acceptance | **BLOCKED / not granted** | Owner visual acceptance remains pending; M3 onward and independent M4/M6 evidence are outside this debug task. |

Remaining boundaries: Node 24.21.0 upgrade before M5/M6, V14 performance evidence
at M5, V15 owner visual acceptance, and the previously recorded dependency-audit
gap remain open. M4/M6 independent gates, O8/O9 and further live access are not
closed by mock UI tests. No installs, live access, private data, staging, commits,
pushes or later milestone implementation occurred.

## Progress and evidence

Historical records below preserve the status at each checkpoint; D-63–D-68 and the Current handover above govern current work.

Phase 1A evidence (historical unless noted): the published Linux evidence records the earlier focused 64-test set and editable/isolated-wheel 92-test suites passing. The initial native-Windows Python 3.12 audit discovered all 92 tests but produced 14 passes, 76 errors and 2 failures. The portability repair addressed unconditional `O_NOFOLLOW`, invalid POSIX mode enforcement, locale-default fixture writes and unconditional FIFO construction. The confirmed reparse-test false pass was reproduced and fixed: Windows 11/Python 3.12.0/SQLite 3.42.0 results were **67 run / 66 passed / 1 explicit symlink-fixture skip** focused and **95 run / 94 passed / 1 explicit symlink-fixture skip** full. Deterministic reparse refusal, protected-broad-DACL refusal, non-AppContainer descriptor construction and journal privacy passed. A final unelevated disposable probe confirmed that Developer Mode is not configured/readable, the token has no listed symlink privilege, both symlink variants fail with error 1314, and a junction fails with error 5; cleanup succeeded. That checkpoint found no confirmed application defect. Aggregate-only private dry-run/commit/replay/provenance evidence closed P1-01/P1-02 for that tree; P1-03 through P1-06 also passed at that point. The owner accepts the still-unrun real-reparse and fresh-POSIX checks for local Phase 1A closure only, so P1-07 passes under that recorded risk without claiming those checks ran. P1-08 was then blocked because the pinned build artifact was unavailable; D-26 records the later one-time run. It is historical evidence and does not cover the repaired final tree now required after D-32. `master_handover.md` is not a repository prerequisite. Current remaining Phase 1A work is in the [closure checklist](phase1a-closure.md); the Phase 1B offline implementation/review is described below. No live access occurred.

Phase 1B remains on `phase1b/libsql-compatibility` with all work unstaged and
uncommitted. The read-only review reproduced four defects despite the original
103-pass suite: unknown commits allowed more writes; exhausted budgets blocked
rollback; cursor exceptions leaked diagnostics; and elapsed-time checks did not
enforce remote runtime/response bounds. Before repair, four new regression
methods produced 17 failing assertions/subtests. These were confirmed code
defects, not environment failures.

The authorized repair now makes uncertain commit/rollback/deadline states
terminal, reserves one SQL dispatch for transaction completion, redacts the
full client/result lifecycle, and refuses late fake results. No automatic
reconciliation or flag reset was added: future resumption requires separately
approved read-only reconciliation of the exact run. The real-client factory
fails closed with `libsql_bounds_unverified` even when the pin matches, because
enforceable connect/execute/fetch/close deadlines, response-byte limits and
actual transport request accounting are not verified. The `.invalid`-only
injection path is trusted offline test code, not a remote capability bypass.

Windows 11 / Python 3.12.0 / SQLite 3.42.0: **14 focused tests passed; full suite
109 run, 108 passed, one explicit real-symlink skip (error 1314)**. Five focused
regression methods protect the four findings and client-lifecycle failures.
All three migration blobs match local `main`; Phase 1A code/tests are untouched.
The repair-time non-venv interpreter lacked `libsql==0.1.11`; that inventory
does not describe the project `.venv` verified below. No download/install was
attempted. Local repair regression evidence was PASS, with package-backed
readiness and independent repair review then BLOCKED.
Detailed commands, failure evidence and remaining gates are in
[Phase 1B readiness](phase1b-readiness.md#four-defect-repair-evidence-2026-10-17).

Current focused project-venv review: exact `sys.executable`/prefix verified,
Python **3.12.0**, setuptools **80.9.0**, libsql **0.1.11**, pip **26.2.1**;
no requested package is missing. Using only that interpreter, **14 focused
tests pass; 109 full-suite tests run / 108 pass / one error-1314 symlink skip**.
The four repaired offline safety paths pass, and the default factory refuses
with `libsql_bounds_unverified` before native connect even with the installed
version. All three migration blobs match local `main`.

**Confirmed medium defect:** the installed native `libsql.Cursor` does not
support iteration, while `CompatResult.__iter__` assumes it. The existing
migration/commit/replay test, with only its injected factory replaced in-process
by literal `libsql.connect(':memory:', isolation_level=None)`, produces **one
error**, `remote_result_failed`, during migration ledger verification. A
separate probe confirms rollback leaves no transaction and zero schema objects.
This is an adapter/client contract failure, not an environment failure or live
result. No application/test file was changed; a narrow fetch-based iteration
repair needs implementation approval.

The installed extension exposes `timeout`, but a 1-ms setting maps to local
`busy_timeout`; a finite query completes in approximately 0.125 s, not within a
1-ms deadline. No public cancellation, response-byte cap, redirect policy or
HTTP request accounting control was exposed in the inspected API. Native
remote semantics remain unverified; do not infer them from this local probe.
The four repaired safety scenarios are **PASS**, installed-client migration
compatibility **FAIL**, and enforceable remote bounds/live gates **BLOCKED**.
Overall Phase 1B readiness is **FAIL**. The skill distinguishes this defect
from missing verification and retains the real-transport fail-closed gate.
This same-conversation review is not separate-reviewer sign-off. See
[the reproducible findings](phase1b-readiness.md#project-venv-focused-review-2026-10-17).

**Native cursor repair (2026-10-17, D-23):** the new native in-memory
regression reproduced the defect first (one error, `remote_result_failed` in
`Repository._verify`). After the one-method fix, using only the project `.venv`:
**15 focused tests pass; 110 full-suite tests run / 109 pass / one error-1314
symlink skip**. All three migrations match local `main`; Phase 1A code is
unchanged. Installed-client local contract is now **PASS** (implementer
evidence); overall Phase 1B remains **BLOCKED** on independent re-review,
enforceable transport bounds and live approval. Details:
[cursor repair](phase1b-readiness.md#native-cursor-repair-2026-10-17).

**Transport capability investigation (2026-10-17, D-24):** cursor and adapter
regressions re-verified (**15/15 focused; 110 run / 109 pass / 1 symlink
skip**). The real native client was driven against loopback-only fake Hrana
servers with invented data. It blocked past a 45 s kill despite `timeout=0.5`,
ignored a Python interrupt, accepted a 256 MiB reply (about 1 GiB peak), and
sent 6 HTTP requests for BEGIN/INSERT/COMMIT. It also followed a server
`base_url` to another loopback host with the bearer token. TLS refused an
untrusted leaf, and a 307 was not followed. D1-04 is now proven unattainable with this
client in-process; no adapter defect was found, so only comments changed.
P1-08's pinned setuptools wheel was found in the local pip HTTP cache with the
locked digest; the closure checklist's wheel digest was corrected (it named the
sdist hash). P1-08 is now blocked only on approval to create disposable
environments and install offline. Details:
[transport investigation](phase1b-readiness.md#transport-capability-investigation-2026-10-17).

**Hrana transport (2026-10-18, D-25):** the bounded stdlib transport replaces
the native remote path. Nine loopback tests pass against a TLS Hrana server
backed by real `sqlite3`:

- a four-session repository flow (46/65/65/56 HTTP requests) matches a native
  local run row for row;
- TLS, exact-host, `base_url`, baton, deadline, size, budget and
  uncertain-commit handling all fail closed.

Mutation checks show each safeguard is detected by its test. Full suite:
**118 run, 117 pass, 1 symlink skip**. The Phase 2 implementation plan is
drafted in [phase2-plan.md](phase2-plan.md) (not approved). Details:
[Hrana transport](phase1b-readiness.md#hrana-transport-implementation-2026-10-18).

**P1-08 and review follow-up (2026-10-18, D-26):**

- **Surrogate defect:** reproduced (red), then fixed. Focused suite 23/23 pass;
  full suite 118 run, 117 pass, 1 symlink skip.
- **Wheel build:** source manifest `d77beb04…`, built offline in disposable
  environments with hash-verified setuptools 80.9.0. The wheel is
  `31831bb9…`; its inventory is clean and byte-identical to the tree.
- **Installed-wheel suite:** 118 run, 116 pass, 2 skips (symlink 1314, and
  the optional `libsql` extra, which is intentionally not installed).
- **CLI:** help, preview, commit, replay and cleanup preview all pass from
  outside the tree.
- **Environments:** removed after verification; the guard hook was restored
  (hash verified).
- **Fixtures:** the only private key in the tree is the synthetic `.invalid`
  test key; no real credentials were found.

**Independent review (2026-10-18):** Claude Code (`claude-opus-5-5`), in a
separate session that authored none of the reviewed changes. It is the same
AI tool as the implementer, so the owner decides whether this meets the
reviewer-separation gate.

The review used only the project `.venv` and made documentation-only changes:
no installation, Turso access, credentials or real data.

- **Full suite:** **118 run, 117 pass, 1 symlink skip**.
- **Focused suites:** Phase 1B **23/23**; Phase 1A **95 run, 94 pass, 1 skip**.
- **P1-08 artifact, re-verified:** the manifest reproduces `d77beb04…`. The
  wheel is `31831bb9…`, its inventory is clean and every module is
  byte-identical to the tree. The extracted wheel passes 118 run / 117 pass /
  1 skip.

Three defects are confirmed and reproduced. None was fixed, because
implementation is not approved.

- **High, Phase 1A (P1-06):** another connection can mark a sealed staged
  run `completed` without finalization. Later commits then report a forged
  `replayed` result with no items, and cleanup cannot remove the run.
- **Low, Phase 1A (P1-07):** the Windows owner check matches a SID by prefix.
- **Medium, Phase 1B:** every valid reply framed with `Connection: close` is
  lost as `remote_transport_failed`. The loopback server never sends that
  framing.

Verdicts: Phase 1A closure **FAIL**; Phase 1B offline readiness **FAIL**;
Git publication of the current tree **FAIL**. Details are in the
[closure review](phase1a-closure.md#independent-closure-review-2026-10-18)
and the [Phase 1B review](phase1b-readiness.md#independent-review-2026-10-18).

**Repairs of the three review defects (2026-10-18, D-27; implementer evidence):**

- **Before:** each defect reproduced as a failing regression first. All
  three forgery paths were allowed, the `…-10011` owner was accepted, and both
  close framings failed.
- **After:** all pass. The reviewer's original probes pass, run unchanged:
  `probe_close.py` succeeds in 8/8 cases, `owner_prefix.py` refuses both
  owners, and `forged_completion.py` is refused at the `committing`→`staged`
  flip.
- **Populated upgrade:** `0001b`→`0001c` replays with no FK violations.
- **Results:** focused Phase 1A **97 run, 96 pass, 1 skip**; Phase 1B
  **24/24**; full suite **121 run, 120 pass, 1 skip**.
- **Still open:** P1-08 must be rerun on the changed tree, and a
  non-implementer must re-review.

**Independent re-review of D-27 (2026-10-18):** the same separate Claude
Code (`claude-opus-5-5`) review session, which authored none of the repairs.
It made no code change and used no download, credential, Turso access or
real data. Using the project `.venv`, the focused and full suites each give
**121 run, 120 pass, 1 skip**.

Repairs verified:

- **P1-07:** the exact owner-SID match is correct.
- **Hrana `Connection: close`:** both framings are delivered, and the
  deadline and response cap still hold.
- **Shared paths:** legitimate finalization, populated `0001b`→`0001c`
  upgrade with recovery of a pre-upgrade staged run, and replay all pass.
  FK violations are 0 and integrity is `ok`.
- **Publication safety scan:** clean. The only hosts are invented, and the
  only private key is the synthetic TLS fixture, which has a narrow
  `.gitignore` exception.

Remaining:

- **Confirmed, high (P1-06 residual):** a second connection can still
  complete a staged run by linking its records to *existing, stale*
  revisions. `0001c` checks only that a revision exists. The newer evidence
  is then never stored, and later commits report `replayed`.
- **P1-08 rerun BLOCKED:** the local guard hook refused `-m venv`, and it
  must not be bypassed.

Verdicts:

- Phase 1A **FAIL**.
- Phase 1B offline **BLOCKED** on the Phase 1A contract defect; the transport
  and adapter criteria pass.
- Phase 1B live **BLOCKED**.
- Git publication **FAIL**.

**P1-06 residual repair (2026-10-18, D-28; implementer evidence):**

- **Fix:** additive `0001d`, which rejects completion when any normalized
  record links to a foreign item or a revision whose version or content
  (ignoring link origin) differs.
- **Before:** the re-review probe, as a regression, failed in both subtests.
- **After:** both are refused, the legitimate origin-only reuse regression
  passes, and the original probes still behave correctly.
- **Upgrades:** `0001b`→`0001d` and `0001c`→`0001d` recover, replay and
  commit cleanly.
- **Results:** focused **95 run, 94 pass, 1 skip**; full suite **123 run,
  122 pass, 1 skip**.
- **Still open:** non-implementer re-review, the P1-08 rerun (guard), and an
  owner decision on direct current-revision repointing.

**Current-selection binding repair (2026-10-18, D-29; implementer evidence):**

Made on `phase1b/libsql-compatibility` at `520c886` (equal to `main`, which
includes `0001d`). `main` was not modified.

- **Reproduced:** with `PRAGMA foreign_keys` off, a second connection could
  point an item's current revision at another item's or another owner's
  revision, or point its observation at another item's record. The next
  legitimate import then planned `inserted` and selected a conflicting body.
  The untampered control stays `conflict`. With the pragma on, all of these
  are refused. This corrects D-28's overstated wording.
- **Fix:** additive `0001e`, whose guards work without the FK pragma.
  Same-item selection stays possible.
- **Evidence:** the six-case regression went red → green. Upgrades from
  `0001b`, `0001c` and `0001d` recover, replay and commit. The full suite
  gives **124 run, 123 pass, 1 skip**.
- **Open:** independent review of `0001d`/`0001e`, the P1-08 rerun
  (BLOCKED), and owner decisions on same-item switching and reviewer
  separation.

**Final offline closure review (2026-10-18, D-30):**

The review ran in the session that implemented `0001d`/`0001e`, so for those
two migrations it is self-review. It made no code change.

- **Tests:** full suite **124 run, 123 pass, 1 skip**; focused Phase 1A
  **100/99/1 skip**; Phase 1B **24/24**.
- **Reproductions:** every original reproduction stays refused.
- **Upgrades:** from `0001b`, `0001c` and `0001d` to `0001e`, each recovers,
  replays and commits cleanly.

Two new high defects were confirmed:

1. A second connection can `INSERT` a run that is already `completed`. A
   later import of that export then returns `replayed` and stores none of
   its items. This also applies on `main`.
2. `INSERT OR REPLACE INTO items` moves an item to another owner, or changes
   its external id, without tripping `0001e`'s update-only guard. The
   original owner's next import then selects a conflicting body.

P1-08 is **BLOCKED**: the permission system denied the authorized guard
edit, and the guard is unchanged.

Verdicts:

- Phase 1A **FAIL**.
- Phase 1B offline **BLOCKED**: its own criteria pass, and the owner
  decisions are recorded, but it carries the Phase 1A contract.
- Phase 1B live **BLOCKED**.
- Publication **FAIL**.

**Insert/replace/delete guard repair (2026-10-18, D-31; implementer evidence):**

- **Reproduced first:**
  - forged `completed` run insert: replayed with 1 of 3 items; the control
    imports all 3;
  - `REPLACE` owner move and external-id change;
  - item delete, and delete then re-insert for another owner;
  - current-revision delete.
- **Fix:** additive `0001f`. Every path above is refused, and each
  downstream import matches the control.
- **Regression:** six cases, red → green.
- **Upgrades:** from `0001b`, `0001c`, `0001d` and `0001e`, each recovers,
  replays and commits cleanly.
- **Results:** focused Phase 1A **101/100/1 skip**; Phase 1B **24/24**;
  full suite **125 run, 124 pass, 1 skip**.
- **Limitations kept, not defects:**
  - deleting a selected observation (same-item, accepted);
  - whole-run deletion as the erasure boundary (with FKs off it orphans
    rows, and `migrate` fails closed);
  - history before the upgrade stays unauthenticated.
- **P1-08: BLOCKED.** The guard exception was denied as self-modification;
  the guard is unchanged.

Verdicts:

- Phase 1A **BLOCKED**: no open confirmed defect; independent review of
  `0001d`–`0001f` and P1-08 are pending.
- Phase 1B offline **BLOCKED**: same review, and it carries the Phase 1A
  contract.
- Phase 1B live **BLOCKED**.
- Publication **BLOCKED**.

**Independent review of `0001d`–`0001f` (2026-10-18, D-32):**

- **Reviewer:** a new Claude Code session that implemented none of the three
  migrations. It made no code change.
- **Tests:** full suite **125 run, 124 pass, 1 skip**; Phase 1A focused
  **101/100/1 skip**; Phase 1B **24/24**.
- **Legitimate paths:** upgrades from `0001b`–`0001e` with recovery, replay
  and partial commit pass. Twelve further plain-DML bypasses are refused.
- **Two high defects, reproduced with the FK pragma on and off:**
  - (A) an empty `staged` run can be moved to `committing`, then
    `completed`, so the real import is `replayed` with 0 items;
  - (B) deleting the observation and setting the current revision to NULL
    makes the next conflicting import select its body.
- **P1-08:** BLOCKED.

Verdicts:

- Phase 1A **FAIL**.
- Phase 1B offline **BLOCKED**: its own criteria pass, but it carries the
  failing Phase 1A contract.
- P1-08 **BLOCKED**.
- Publication **FAIL**.
- Phase 1B live **BLOCKED**.

Details: [re-review](phase1a-closure.md#independent-re-review-of-the-repairs-2026-10-18),
[Phase 1B re-review](phase1b-readiness.md#independent-re-review-2026-10-18).

| Work | Status | Evidence / next gate |
| --- | --- | --- |
| Initial repository/export review | Completed | Full 620-record read-only audit and structural findings in [export review](export-review.md); no private content copied into docs |
| Upstream instruction reconciliation | Completed | Fetched the existing GitHub branch, preserved its newer AGENTS rules, and rebased the local branch onto that revision; no merge commit or source changes |
| Automatic-learning refinement | Documented, not implemented | All-valid-item coverage, limited-context outcomes, backlog/backfill, leases, budgets, attempts, uncertainty, and erasure now specified |
| UI architecture review | Completed planning decision | Next.js/TypeScript/Tailwind selected with explicit tradeoffs and one FastAPI ownership/security boundary |
| Early dev gate | Locally prepared, not executed | Dashboard-reported classic `libsql://` engine and client pin are recorded in [Phase 1B readiness](phase1b-readiness.md); exact endpoint, credential scope and separate access approval remain required |
| Phase 1A | **PASS, local closure** | Independent review, private acceptance and owner-executed final-tree P1-08 reconciled; D-19 accepted platform risks retained. |
| Staged-capture repair | Same-workspace review PASS; external sign-off pending | Complete-set sealing; strict counts/ordinals/envelope/source checks; safe cleanup race/retry; unchanged old migrations and source data; 92 tests pass in both installations |
| Independent findings repair | Locally validated; re-review pending | Verified `HEAD`/remote `main` at implementation `cc6d1dd`, reproduced all three defects before fixing; 87 tests plus repeated private acceptance pass; additive upgrade tested against actual baseline code |
| Phase 1B | **PASS (offline and live)** | Independent adapter/transport evidence and 24/24 checks plus Phase 1A closure; owner-run synthetic live D1-01–D1-05 and independent D1-06 review (D-46/D-47). D-42 accepted as bounded (D-48). |
| Phase 2 plan | **Approved (D-48)** | [phase2-plan.md](phase2-plan.md): reconciled E1–E7, `0002`, API/security boundaries, measurable UI quality bar (V1–V15), `synthetic-620` fixture, Playwright checks, typed mocks, milestones/checkpoints; O1–O7/O10 approved, O8/O9 separately gated |
| Phase 2 | **D-53 repairs self-review PASS; independent M4 FAIL awaits re-review** | Focused 41/41; full offline 208 run/207 passed/one expected skip. Three original defect regressions red→green. M2 UI still uses mocks; no M5 work. V15, integrated browser evidence and later gates remain outstanding. |
| Phase 3 | Not approved; not started | Automatic batch/category/card gates P3-01–P3-06; separate live-provider consent and finite budget required |
| Phase 4 | Not approved; not started | Operational auth/recovery/retention gates; no first-time dev validation deferred here |
| Official X/API/deep research | Outside MVP1; unverified | Later user-initiated/scoped feasibility and access/cost approval |
| Application tests and integrations | **Offline evidence PASS (2026-10-19, D-51 self-review)** | Fresh host project suite 172 run / 171 pass / 1 symlink skip; initial sandbox attempt interrupted. Phase 2 web: 193 passed against unchanged baselines / 40 existing viewport skips. Focused detail, collision refusal, typecheck and lint PASS. Owner installed-wheel suite 133/131/two expected skips remains historical. |
| Documentation validation | Repair evidence and handover updated | Existing planning changes are preserved. The repair changes shared storage, adds `0001g`, updates focused regressions and the adapter migration expectation, and records current evidence. Earlier migration blobs and Phase 2 code are unchanged; changes remain unstaged and uncommitted. |
| Phase 1A closure | **PASS** | Owner P1-08 resolves the former artifact blocker; independent D-33/D-34 and private P1-02 remain PASS. |
| Repository review skill | Created and format-validated locally | [`chitragupta-review`](../.agents/skills/chitragupta-review/SKILL.md) defines requirement/invariant mapping, evidence classes, severity, minimal regressions and deterministic PASS/FAIL/BLOCKED closure. The bundled validator passes. |
| Publication | Owner-performed only | The owner merged the Phase 1B work into `main` (PR #5, `b9c33c0`). Agents performed no staging, commit, push, merge, rebase, pull request or deployment. The D-48/D-49 planning edits are unstaged. |

### Review evidence and risks

The earlier complete-file audit checked 620 unique identities, five key profiles, all field/null/type and array shapes, timezone-aware dates, URL syntax without fetching, and content-quality heuristics. It did not verify claims, infer semantic categories, or validate an importer/provider. No application test success is implied.

The prior planning revision reviewed every repository Markdown document for obsolete on-demand-only learning, permanently skipped placeholders, template-only UI, deferred compatibility, stale publication restrictions, broken references, and missing gates. Local checks passed for links/anchors, ordered implementation stages, acceptance IDs, and migration ownership. Privacy scans found no exact matches to private exported values; those historical checks validate the planning documents, not application functionality. Phase 1A's Linux evidence and adversarial self-review are recorded in [the results](phase1a.md#review-findings-and-resolution). The Windows repair keeps POSIX checks unchanged, adds protected Windows ACL/reparse validation, and corrects only platform-dependent fixtures. At that historical checkpoint, independent re-review remained pending; the current closure reconciliation above supersedes that status.

Principal implementation risks and mitigations are in [the foundation plan](mvp1-foundation.md#security-review-risks-and-controls). Especially review uncertain paid attempts, budget rollover, revision/deletion races, client/engine FTS compatibility, and Next.js cache/session boundaries. If a required capability or permission is absent, report the precise blocker; do not quietly switch architecture or skip a gate.

## Remaining questions and defaults

| Question | Default / decision boundary | Resolve before |
| --- | --- | --- |
| Independent D-33/D-34 review | Resolved: fresh Codex reviewer session implemented none of the changes; PASS with original reproductions and focused/full offline checks | Complete; rerun affected review only if implementation changes |
| Final-tree P1-08 | Resolved by owner execution; recorded suite, migration, synthetic CLI/integrity and disposable cleanup PASS. No agent guard bypass or new run here | Complete for the identified implementation |
| Which exact dev endpoint, token scope, scratch isolation and cleanup? | Resolved for the D-47 run: fingerprint-enforced empty target, owner-attested `chitragupta-dev`-only token (reported revoked), manifest-scoped cleanup. Later Dev tasks follow D-65 with explicit task scope and finite bounds; prior receipts/budgets cannot be reused | Before each authorized Dev task |
| What if required dev FTS/transaction/constraint behavior fails? | D1-06 PASS for the probed shapes. A later O9 difference stops for compatibility review; do not silently replace search/storage or use personal | O9, Phase 3 batch commitment |
| Which maintained authentication solution/private runtime? | Next.js routing with FastAPI owner/session authority; local-only until approved; no invented auth framework | Non-loopback use; deployment separately authorized |
| Which supported Node/Next.js/TypeScript/Tailwind versions, type generator, browser tools and exact build routing? | **Resolved.** Pins and installs approved at M0 (D-50); routing amended to a fixed-target transport proxy and first-load JS budget set to 180 KiB compressed (D-57) | Closed |
| Which topic vocabulary and manual-override UX? | Approved (O7): five intents plus unset; ≤ 10 editable topics of ≤ 40 chars; AI label distinct from user choices | Phase 3 schema freeze for AI labels |
| Which AI provider/model, retention/data-sharing consent, trusted pricing, cost ceilings, expiry, and batch/future-import scope? | Automatic backlog is agreed; provider disabled until a finite policy is approved; one worker/concurrency one initially | Any live canary/batch or paid request |
| How should over-limit text or unresolved uncertain calls proceed? | Pause without truncation/retry; approve a bounded input strategy or reconcile the reserved attempt | Dispatch/resumption of affected jobs |
| What retention, backup expiry, and erasure guarantees apply? | Keep private source provenance while items exist; clear temps/staging; never revive erased items from a late job | Durable remote real-data storage/provider use |
| When may personal data or `chitragupta-personal` be accessed? | Never under dev/coding approval; no separate authorization exists | Any such access, including read-only probes |

## Approval record and next checkpoint

**Current (2026-10-28, D-63–D-68):** owner approval of [plan sections 10.1–10.3](phase3-implementation-plan.md) is recorded, subject to existing prerequisites. Claude Code leads continuous M0–M9 without routine owner checkpoints; one planned post-3A credential/disclosure/finite-canary checkpoint remains. The exact-path copied-export exception is read-only and prohibits external disclosure; OpenRouter requires verified zero-price exact routing and M0 requires actual OS isolation proof. This documentation task executes none of that work. The remaining paragraphs are historical approval records, not active stop instructions.

Historically, the user explicitly approved **Phase 1A implementation only**, the private local 620-post acceptance run, requirement-derived synthetic tests, review/fixes, and commit/push to the existing branch after review. This supersedes the earlier documentation-only boundary for Phase 1A, not for later phases or live access.

Current independent review closes both D-32 defects through D-33/D-34. Focused/full offline tests and affected
private P1-01/P1-02 pass. P1-07 retains its accepted local-only risks. See [independent evidence](phase1a-closure.md#independent-d-33d-34-review-and-affected-acceptance-2026-10-18). No live database,
paid API or publication operation occurred.

**Live harness (2026-10-18, D-36/D-38):** prepared on `phase1b/turso-live-verification` and verified offline only. An independent offline review returned FAIL for two medium defects. The D-38 repair passes offline (focused 12/12 in three consecutive runs; full suite 145 run, 144 pass, 1 skip). The independent re-review (D-39) confirms both repairs PASS with the same counts, and finds live readiness BLOCKED on owner approvals and the 5 s transaction-limit decision. The owner then approved one bounded batching cycle (D-40). It passed offline and passed independent review (D-42). An owner-run live attempt then stopped in read-only D1-01 with `remote_stream_lost` after 2 requests, writing nothing. The owner approved an offline investigation, and the D-43 repair handles that supported server stream closure. It passes offline (full suite 159 run, 158 pass, 1 skip). Its independent review (D-44) returned FAIL on one low defect, R1 (`ROLLBACK TO` counted as transaction completion). R1 is repaired with self-review only: the regression reproduces it and passes, and the full suite is 160 run, 159 pass, 1 skip. The owner waived the independent re-check for the next bounded, synthetic-only dev test only (D-45). This is not an independent pass, and Phase 1B live compatibility and D1-06 remain unverified. Owner execution needs the approvals listed in [harness preparation](phase1b-readiness.md#live-harness-preparation-2026-10-18).

**Historical closure (2026-10-18): Phase 1A PASS; Phase 1B offline PASS.** Owner-executed P1-08 evidence resolves the former blocker. See [owner-executed P1-08 and final disposition](phase1a-closure.md#owner-executed-p1-08-and-final-disposition-2026-10-18). No tests were rerun. Stop before live Phase 1B: exact-target synthetic-only approval, live evidence and independent D1-06 review remain required. Phase 2 and publication are not approved.

**Historical checkpoint (2026-10-20, D-58/D-59):** independent review is no longer mandatory (D-58). The M6 readiness findings F1/F2 are repaired with self-review PASS (D-59). **Stop:** the owner's local UI check, O8 private P2-02 acceptance, the M6 self-review and the owner's Phase 2 closure decision. No install, live access, private data, staging, commit or push occurred. The D-57 paragraph below is history.

**Earlier checkpoint (2026-10-20, D-57):** M4 is closed (D-56). The owner approved amendment A1 (D-55) and the M5 checkpoint decisions A2 (D-57); M5 with both has **self-review PASS** ([evidence](phase2-m5-verification.md)). **Stop:** the owner's local UI check, O8 private P2-02 acceptance and the M6 independent review by a session that authored none of M5/A1/D-57. The rowid-REPLACE pattern on `import_records` (high), `import_capture_seals` and `items` awaits an owner decision. No install, live access, private data, staging, commit or push occurred. O9, Phase 3, publication and deployment remain separately gated. Earlier checkpoint paragraphs are history.

**Earlier checkpoint (2026-10-19, D-53):** the owner authorized repair of all three independent M3/M4 findings. Developer regression and self-review pass; **stop for the same independent reviewer's re-verification before M5**. The independent FAIL is not yet closed. No new installation authority was used. O8, O9, further live access, Phase 3, publication and deployment remain separately gated. Earlier approval paragraphs are history.

The transport is enabled in code, but only an explicit live approval plus the `CHITRAGUPTA_PHASE1B_ALLOW_REMOTE` opt-in and supplied credentials can make it connect. Live approval must specify the exact `chitragupta-dev` endpoint, scoped credential, empty/disposable isolation, synthetic DDL/DML/FTS operations, finite runtime/request/response bounds, reconciliation and cleanup. D1-01–D1-06 remain unclosed. Personal data, later features, paid calls, publication, deployment, and schedules stay excluded.
