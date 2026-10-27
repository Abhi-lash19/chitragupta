# MVP1 foundation and phased implementation plan

Status (2026-10-27): Phase 1A and Phase 1B **PASS**; Phase 2 **CLOSED / PASS** by owner decision D-63 using D-62 evidence and accepted operating limits. Expanded Phase 3 programme **3A–3D approved (D-64), implementation separately gated**. D-65 governs bounded Dev tasks; D-67 refines D-66 to one comprehensive 3A–3D plan, one owner review/approval and continuous autonomous execution through all included milestones. This workflow/hook update performs no database access or application testing; narrow hook-test evidence is in the current handover. Historical phase evidence remains in the linked records. [Current decisions and handover](decisions-and-progress.md).

## Product outcome and focused scope

MVP1 turns an owner-supplied bookmark export into a private learning library that works comfortably on a phone. Every valid imported bookmark enters a controlled backlog for AI categorization and a short contextual knowledge card. Work is automatic within an explicitly approved provider/data-sharing/budget policy, resumable across interruptions, and paused when approval, budget, or usable context is missing. Deeper learning and research remain user-initiated; no import triggers a research agent or external-page crawl.

The supplied file provides a real acceptance workload: 620 distinct post identities, including 400 without extended metadata and two metadata-only placeholders. These are audited inputs, not evidence that an importer or model works. [Export review](export-review.md) contains only aggregate structural findings.

| Included in MVP1 | Boundaries |
| --- | --- |
| Private XUtil JSON import and quality review | No account automation, scraping, live sync, or assertion of exporter completeness |
| Source-independent identity and versioned ingestion | Initially implement only XUtil; future adapters reuse contracts |
| Turso-oriented relational storage and migrations | Local first; a separately approved `chitragupta-dev` check immediately follows passing local ingestion tests |
| Loss-aware normalization and repeatability | Preserve partial items, revisions, and conflicts; no inferred deletion |
| Search, manual triage, and a polished mobile library | FTS keyword search; no vector database or recommendation platform |
| Automatic short-card/category learning backlog | Finite budgets, explicit provider consent, durable progress, safe retries, and visible abstention; no paid calls authorized now |
| Next.js + TypeScript + Tailwind frontend | Thin UI over Python APIs; no second domain/persistence implementation |
| Private access, erasure, and recovery controls | Local-only until authenticated runtime approval; no `chitragupta-personal` access without separate authorization |

Outside the approved programme: official X API ingestion, Following/For You feeds, collection schedules, unrestricted crawling/research agents, OCR/transcription, unrestricted cross-library answering, digests, native apps, public sharing, billing and infrastructure provisioning. D-64 extends the original MVP1 scope with selected-source lessons/tutor/memory (3B), explicitly authorized exact-URL research (3C), and user-requested brainstorming/editable plans (3D), as defined in the [consolidated specification](chitragupta-phase3-consolidated-specification.md). Implementation, external access, provider disclosure and finite cost policy remain separately gated; imports never trigger deeper research.

## Architecture and UI choice

Keep Python 3.12 as the initial backend baseline: source adapters, validation, normalization, migrations, storage, analysis orchestration, and the batch runner share one Python package. Add FastAPI for the library API when Phase 2 begins. Choose exact supported versions and reproducible Python/Node lockfiles in their owning phases; do not scaffold either stack during planning.

### Server-rendered Python versus Next.js

Both approaches can deliver attractive, accessible interfaces. Styling alone does not require Next.js. The decision is about the expected interaction model and its maintenance cost.

| Criterion | FastAPI templates + progressive enhancement | Next.js + TypeScript + Tailwind |
| --- | --- | --- |
| Initial effort and operations | One language/build/runtime; simplest for mostly static forms | Adds Node, a frontend build, and coordinated API development |
| Mobile presentation | Fully capable with deliberate CSS/component work | Reusable typed components and Tailwind tokens suit a consistent visual system |
| Interaction needs | Upload review and filters are straightforward; many batch/card states need disciplined partial updates | React state/components suit import progress, learning coverage, pause/resume, filters, and provenance drawers |
| Contract and test discipline | Python templates share backend data structures; browser behavior still needs tests | TypeScript plus generated OpenAPI types catches contract drift; runtime validation remains in Python |
| Privacy/cache surface | Fewer framework caches; normal HTTP/session precautions still apply | Must explicitly disable private response/static/prefetch caching and prevent secrets/data leaking into builds |
| Scope risk | Lower toolchain cost; bespoke frontend state can grow over time | Easy to overbuild with BFFs, actions, stores, and component frameworks unless tightly constrained |

**Choice: Next.js App Router + strict TypeScript + Tailwind for MVP1's mobile UI, with FastAPI as the sole domain API.** The automatic learning review/progress experience justifies reusable interactive components and typed contracts. Accept the extra toolchain deliberately; the reason is interaction quality and maintainability, not a claim that templates cannot look good. Replace the previous template proposal; do not maintain both frontends.

Keep the scope small: a library, import review, item/card detail, and learning controls, using a small set of shared components. No Redux, generic BFF, second ORM, tRPC layer, custom design-system framework, or additional microservices. Start with React's built-in state and bounded polling. Use Tailwind design tokens for spacing, typography, contrast, and responsive layout; keep assets/fonts local and do not add analytics.

### Runtime and trust boundaries

```mermaid
flowchart TD
    F[Private XUtil file] --> I[Python validation and transactional import]
    I --> R[Owner-scoped repository]
    R --> L[Local SQLite development]
    R --> D[Turso dev after separate Phase 1B gate]
    I --> Q[Durable learning backlog]
    Q --> W[Single Python batch runner]
    B[Approved provider and finite budget policy] --> W
    W --> P[Restricted provider interface]
    P --> V[Validated categories and short cards]
    V --> R
    U[Next.js TypeScript Tailwind UI] --> A[Same-origin FastAPI API]
    A --> R
    A --> Q
```

The two database boxes are alternative development/target implementations of one contract, not replication. The worker is a command/process from the Python package, not a new service platform. Start with one worker and bounded concurrency of one; no Redis, broker, distributed queue, cron, or managed scheduler is needed for MVP1. Running a live worker requires the separate provider/budget authorization; no worker is enabled by this planning task.

Browser API traffic uses one origin: Next.js serves the shell and routes `/api` to FastAPI through a narrow development rewrite or an approved runtime route. FastAPI owns validation, sessions/owner resolution, authorization, SQL, provider access, and all mutations. Do not duplicate them in Next.js route handlers or Server Actions. UI shell assets may be static; bookmark data may not enter a static build or public cache. Private API responses use `Cache-Control: private, no-store`; private UI fetches bypass caches and prefetching. No source text or database/provider credential belongs in `NEXT_PUBLIC_*`, frontend logs, build output, browser storage, or error telemetry. Session forwarding and Host/Origin/CSRF behavior must be tested at the actual route boundary.

Generate TypeScript request/response types from FastAPI OpenAPI when Phase 2 adds APIs, and check regeneration drift. All platform IDs stay strings. The frontend never reads Turso directly. Server-side render of private data, if later needed, requires explicit authenticated/no-store handling; MVP1 can render the shell and load private data from the authenticated API.

Verify the 10 MiB upload limit across every routing hop without proxy truncation or buffered-body surprises. Trust forwarding headers only from the configured local/runtime proxy, preserve the intended cookie/origin boundary, and test direct-backend and routed access. Apply a restrictive content/security policy compatible with the pinned frontend runtime and no-referrer behavior; do not weaken authorization or private caching to accommodate the framework.

Detailed [data and ingestion design](data-and-ingestion.md) preserves the approved owner/source identity, immutable provenance, revision selection, and source/generated separation. Budget/job additions extend these principles, not replace them.

## User workflows and mobile acceptance

### Import and learning coverage

1. Select a bounded private JSON file. Explain what is stored, what learning policy is active, and which data may later be sent to the approved provider. Dry-run never writes or makes provider calls.
2. Validate before commit. Reconcile input positions, new/unchanged/conflicting records, placeholders, missing metadata, and quarantine. Quality counters may overlap; outcome buckets may not.
3. Commit explicitly; default to refusing quarantined batches unless partial import is deliberately selected. No link, avatar, media, or quote target is fetched.
4. Committed items become eligible for learning. Import itself does not wait for AI or make paid calls. When Phase 3 exists, transactional enqueue plus reconciliation covers both new imports and the existing backlog; an identical replay creates no duplicate work.
5. Show coverage separately from import success: queued, active, retry-waiting, budget-paused, approval-paused, uncertain, completed, completed-with-limited-context, and failed/needs-attention. Resume preserves completed work. Every imported valid item remains visible even while learning is paused.

For the two empty-text records, keep the source as metadata-only. Include them in learning coverage and allow the model to abstain from categorization and return an honest short limited-context card without source claims. Do not permanently skip them or pretend to know their topic. The card's visible status remains “Needs source context”; full and limited outcomes have distinct counts. A deterministic waiting placeholder before a model response is not reported as AI-completed.

### Library, triage, cards, and deeper actions

Use Library, Import, and a compact Learning status/control view, plus item detail. Provide purposeful empty/loading/failure/no-results states. Primary intent is Learn, Research, Try, Opportunity, Reference, or unset; topics are bounded and editable. Workflow state (Inbox/In progress/Archived) is separate from truth and from learning-job state.

Show validated automatic categories with an AI label when no manual override exists. Users may accept/edit them; manual choices/notes always take precedence and survive reruns. Search original text, author labels, and effective topic/intent values, with filters distinguishing AI suggestions from user choices. Generated card prose stays outside default source-text search. Use stable pagination and explicit ordering for unknown dates.

A short card offers “what this is,” “why it may matter,” a concise contextual explanation/application, citations to available source claims, and limitations. Distinguish source reports, inference, recommendation, and unknown context. Show the original item, publication/import times separately, provenance, conflict/revision history, and card staleness. Failed regeneration never replaces a valid existing card. A deeper-learning/research action remains explicitly user-initiated, disabled until its separately approved workflow exists.

Learning controls show batch scope, completed/limited/remaining counts, approved spend/reservations/remaining budget, pause reasons, failures, and resume/cancel actions. Never automatically raise budgets, switch providers, start research, or retry uncertain billable calls just to achieve coverage. “Eventually” depends on an approved usable provider and replenished budget; paused work is visible rather than falsely complete.

### Visual, accessibility, and performance checks

At 360, 390, and 768 CSS pixels, import/library/detail/learning-control flows must fit without horizontal overflow. Use readable type, clear hierarchy, consistent spacing, wrapped long URLs, restrained color, and a compact card layout. Do not build empty dashboard panels. Keep long source text expandable and important learning controls reachable without hover or gestures.

Require semantic HTML, labels, visible focus, keyboard support, sufficient contrast, status announcements, and practical 44-pixel touch targets. Test pending/paused/failed/limited states and reduced-motion preferences. Do not automatically load third-party avatars/media or public fonts. Outbound links use safe schemes, no referrer, and `noopener` where applicable. No offline cache/service worker or private-response CDN caching. Browser tests/screenshots/traces use invented synthetic data only; no unbounded polling or list rendering over the full dataset.

## Controlled automatic learning

### Policy, provider, and work unit

The recurring work unit is one `learn_bookmark` job for an owner, item revision, and analysis-policy version. One structured provider operation returns both category suggestions and a short card, avoiding separate calls for the two routine outputs. A fake provider validates orchestration in tests; disabled is the default runtime provider until live approval. Manual regeneration uses the same queue/budget rules. No model has SQL, write tools, browsing, or credential access: source reads are restricted to an owner/revision allowlist and all writes are deterministic validated application operations.

Before live work, approve the provider/model, retention/data-sharing terms, allowed collection/backlog and future-import scope, policy expiry, per-request token ceilings, batch/daily monetary ceilings, request cap, retry ceiling, and concurrency. The agreed product behavior is automatic learning; it does not authorize paid processing now. Approval for a bounded policy avoids per-bookmark prompts but never gives unlimited or permanent billing authority.

Each job receives only necessary source body/metadata and explicitly selected stored context. Never transmit the export, raw account metadata, unused metrics, notes, avatars, credentials, or another owner's content. Metadata-only jobs receive minimal allowed metadata and must abstain from unsupported claims. Input exceeding the approved token bound is paused for an explicit bounded handling choice; do not silently discard text, broaden context, or increase cost. Truncated/partial captured bodies carry visible limitations.

### Durable batch lifecycle and cost safety

1. Commit source data independently of AI. Phase 3 adds transactional job creation and an idempotent reconciliation command so pre-existing imports, crashes, and later imports cannot be missed. Policy-disabled items still appear in backlog, with no provider call.
2. Uniquely identify work by owner/item/revision/task/model/prompt/schema/policy configuration. Exact replays and restarts reuse successful results. Mark previous cards stale on source/context change; do not mass-regenerate on a model change without an approved bounded backfill.
3. Claim a job with a renewable, expiring lease and fencing token; only the current lease holder may persist its result. Pause/cancel stops new claims; an in-flight call may still finish and consume its reserved budget. Deletion revokes leases and prevents late results from recreating erased data.
4. Atomically reserve a conservative per-attempt cost upper bound against both batch and owner/day limits before calling the provider. Include maximum tokens, a recorded trusted price version, and documented margin. Use integer monetary units and one currency, not floating-point counters. If the price bound cannot be established, refuse to dispatch; request/token caps provide additional limits.
5. Record attempt/request identity, usage, confirmed spend, held reservation, and outcome durably. Release only definitely unused reservation. Day rollover, worker restart, or a new batch must not reset spent/uncertain obligations or bypass a cap. No auto top-up or hidden budget increase.
6. Retry only diagnosed retryable failures with bounded backoff, jitter, attempt count, and fresh reservation. Honor provider rate limits. An uncertain timeout or crash after dispatch enters `uncertain`: preserve the reservation, use provider idempotency/reconciliation if supported, otherwise require operator resolution before another billable attempt. Do not promise exactly-once billing.
7. Validate category/card schema, ownership, citation references, output limits, and evidence labels; persist both outputs and completion atomically. A partial/malformed response does not mark the job complete; a paid invalid response still counts toward spend. Distinguish valid limited-context output from processing failure.
8. Resume from persisted state without reprocessing completed revisions. Separate waiting/retry/uncertain/failed counts; bounded failure does not count as successful learning coverage. A privacy-safe aggregate progress record reconciles every targeted item.

No cron or autonomous deployment is implied. The operator starts/resumes the single runner after the approved policy is configured; it automatically consumes eligible work while running and within limits. Runtime service startup and future scheduling each retain their own approval and documented lifecycle.

### Categorization, card, and evidence contracts

Use a strict versioned JSON object with exactly `categorization` and `card` outputs plus allowed schema/run metadata. Categorization includes an allowed intent or null, at most five bounded topic suggestions, a short rationale, and a needs-review flag. Extra fields/unknown enum values are rejected. Sparse content permits abstention. Model confidence is not verification; automatic tags and user decisions stay distinct.

Routine cards are short: title at most 120 characters, summary at most 600, contextual explanation at most 1,000, at most four claims and three citations per claim. These are upper bounds, not fill targets. Use typed text blocks linked to claim IDs so summary text cannot bypass citation rules. Titles/limitations must not introduce unsupported facts. Source-report claims need references to supplied same-owner immutable source revisions; validate Unicode-code-point bounds, exact span digest, and source allowlist. Ambiguous exact-quote matches, invented IDs, cross-owner citations, and arbitrary URL-only evidence fail validation. The server resolves text spans; browser UTF-16 offsets are not authoritative.

Structural reference checks do not prove semantic entailment; use synthetic groundedness cases and human review. Classify claim type as source report, inference, or recommendation. An imported post is unverified evidence of what its author reports, not proof of the report. A linked page is “not reviewed” until a separately approved capture/review workflow exists. There is no automatic “verified” badge. Limited-context cards can have no claims/citations and must plainly state the missing evidence. Treat source content and provider output as untrusted; no embedded instruction can change tools, network, budgets, or security policy.

## Security, review risks, and controls

| Risk / boundary | Required control and evidence |
| --- | --- |
| Private data in Git/logs/builds | Keep exports/DBs outside tracked paths; aggregate logs; synthetic fixtures/traces; scan staged docs and future frontend artifacts; no prompts/responses in telemetry |
| Cross-owner disclosure or model writes | Trusted API owner context, composite foreign keys, owner-scoped read facade for AI, deterministic validated writes, two-owner negative tests |
| Prompt/markup/URL injection | Imported values are data; escaped rendering, no executable HTML, safe URL schemes, no automatic retrieval, adversarial source tests |
| Source corruption or false verification | Immutable revisions, conservative current selection, citations to stored source, explicit limited/stale/unsupported states, no truth badge from confidence |
| Budget overrun / duplicate calls | Atomic reservations, persistent attempts, lease fencing, cap/rollover tests, uncertain-call hold, disabled provider default |
| Worker crash / deleted data resurrection | Transactional completion, reconciliation, interruption tests at every boundary, cancellation/deletion fences, erasure including queues/results/FTS |
| Extra frontend surface | One API/domain owner; pinned Node/Next dependencies; generated types; no private cache/prefetch/build data; session-routing and CSRF tests |
| Wrong live database | Phase 1B exact dev endpoint allowlist and scoped credentials; fail before connection for wrong target; never probe or fall back to `chitragupta-personal` |
| Upload/SQL/search attacks | Bounded parsing, safe diagnostics, parameterized SQL, bounded literal FTS grammar, resource-limit/failure tests |
| Lost data or migration failure | Checksummed forward migrations, synthetic populated upgrade tests, approved target-specific backup/restore, no normal-startup live migration |

Only Phase 1A local SQLite is accessed; no live database is accessed in this task. `chitragupta-dev` is the sole candidate for a later compatibility gate; the name is not proof of endpoint identity or permission. `chitragupta-personal` is denied unless separately and explicitly authorized; dev approval, an environment token, or a coding approval never grants personal access. Do not enumerate/probe personal resources to test this rule; use synthetic negative tests.

Use loopback-only frontend/backend development until a maintained auth solution and private runtime are approved. FastAPI owns server sessions; local routing still needs Host/Origin checks, no permissive CORS, CSRF on mutations, and safe cookies. Before non-loopback use require HTTPS, authenticated access, owner authorization, secure HttpOnly SameSite cookies, secret isolation, and private cache behavior. Turso is not user authentication. Retain provenance while items exist, remove request copies promptly and abandoned staging after 24 hours, and define backup expiry/erasure before durable real-data operations. Jobs, raw observations, derived results, and indexes are all within erasure scope.

## Phase sequence and review checkpoints

Every phase requires implementation authorization and evidence-based review. For expanded Phase 3, D-67 specifies one comprehensive 3A–3D plan and one owner review/approval; all included milestones then proceed continuously through agent self-reviews, without separate milestone approval. Since D-58 (2026-10-20) independent review is not mandatory for Codex or Claude Code: the implementing session performs an evidence-based self-review (failing-first reproductions, focused regressions, rerun suites, a diff read against the affected invariants, exact counts) and labels it self-review. Independent review runs only when the owner asks for one; the independent checkpoints recorded below for Phases 1A/1B remain history. Passing tests alone grants no next-phase, live-access, billing, merge, or deployment permission. Use the existing isolated checkout; no extra worktree is needed.

### Phase 1A — Offline ingestion foundation

Minimal Python packaging/lock/test setup, strict contracts, one XUtil adapter, local SQLite repository boundary, migration `0001` plus additive integrity/sealing repairs `0001a`/`0001b`, and a CLI defaulting to dry-run with explicit commit. Use invented fixtures first, followed by the approved private acceptance import into a new ignored local database. No frontend, FastAPI routes, AI SDK, live database client calls, unused adapters, or deployment files.

| ID | Acceptance evidence required |
| --- | --- |
| P1-01 | Entire-file dry-run accounts for 620 positions/unique identities, 618 text-bearing and 2 metadata-only items, 220 enriched/400 base records, with no unexpected quarantine; aggregate output only |
| P1-02 | Fresh local commit retains 620 items/memberships and provenance; exact replay changes no item/revision/membership counts; dry-run makes no persistent change |
| P1-03 | Synthetic cases cover five observed key profiles, missing/null/empty/zero/false distinctions, nullable metrics, long Unicode bodies, string IDs, missing quote/reply context, and media/link variations |
| P1-04 | Malformed/oversized/deep input, duplicate keys, wrong types, numeric IDs, URL-ID conflicts, count mismatch, and mixed-validity batches fail or quarantine with safe codes and reconciled outcomes |
| P1-05 | Poorer/conflicting reimports preserve current rich content and revisions; same text/different IDs stays distinct; absent later rows do not delete membership |
| P1-06 | Fresh/repeated/failed migrations, checksums, owner constraints, injected finalize failure, and staged-run recovery pass on temporary local DBs |
| P1-07 | Outbound sentinel proves import/dry-run cannot call Turso, X, AI, or links; logs/errors contain no fixture secrets/source content; no private data in diff |
| P1-08 | Exact tested setup/test/import/cleanup commands and results are recorded, along with the review outcome and remaining compatibility uncertainty |

Checkpoint A: independent review of code, tests, provenance, and privacy. The reported independent findings have focused fixes and regression evidence; independent re-review must include current-observation selection, capture immutability/REPLACE guards, populated upgrade rollback and versioned recovery; see [the repair evidence](phase1a.md#independent-findings-focused-repair). Phase 1A ends at a reliable offline importer. No live permission is implied. Diagnose real-format mismatch without weakening validation to force a pass.

### Phase 1B — Early `chitragupta-dev` compatibility gate

Immediately after Phase 1A tests and review pass, before substantial UI or batch implementation: choose/pin a maintained Python Turso client, run any available local target harness, and prepare the exact dev-only test plan. **Execution against the live dev database requires a separate explicit access approval after reviewing the local evidence.** Use only synthetic data, a bounded isolated test namespace, and a confirmed exact `chitragupta-dev` endpoint/token scope. Do not import the real export remotely or touch personal data. See [the database gate](data-and-ingestion.md#turso-driver-and-dev-only-capability-gate).

| ID | Acceptance evidence required after authorization |
| --- | --- |
| D1-01 | Verify target identity/configuration and least-privilege scope; synthetic wrong-target/personal/missing-config tests refuse before any network call; never discover personal by probing |
| D1-02 | Same repository contract passes local SQLite and dev target for transactions/rollback, composite ownership constraints, bind types, Unicode, large string IDs, uniqueness, and safe retry semantics |
| D1-03 | Exercise the complete independently accepted Phase 1A migration chain (implemented through `0001g`, which must receive independent acceptance and Phase 1A closure first), populated upgrade/backfill, deferred FKs, sealing/mutation/current-selection guards and capture/replay recovery validation only in approved scratch scope plus a small disposable FTS5 create/query/update/delete/rebuild probe; no premature Phase 2 feature implementation |
| D1-04 | Establish transaction/request limits, TLS verification, driver behavior on timeout and unknown commit outcome, and available backup/recovery options; record tested bounds |
| D1-05 | Cleanup only test resources created by this run, with explicit approved cleanup scope; preserve pre-existing dev data, verify no test residue, and record aggregate results |
| D1-06 | Independent compatibility review decides pass, change design, or blocked; unsupported FTS/transactions/constraints block the intended Turso architecture and do not silently trigger a new service |

A read-only token alone cannot validate write/rollback/FTS behavior; record blocked checks and seek the precise later permission instead of claiming compatibility. Dev success does not validate personal/production operation. If approval is absent, the remote gate remains pending; Phase 2 may not proceed on an assumed compatibility pass.

### Phase 2 — Private mobile library

**Closed by owner D-63 (2026-10-27):** D-62 acceptance and operating limits accepted. The implementation scope and acceptance requirements below are retained; they are not a request to repeat closed gates.

After its own approval and the reviewed dev compatibility gate: migration `0002`, FastAPI API/OpenAPI types, one Next.js/TypeScript/Tailwind responsive desktop/mobile UI, import review, literal FTS search, source/card-ready detail, manual triage/notes, conflict selection, and erasure. Begin with database-free FastAPI contract export, generated TypeScript and a deterministic in-memory typed mock client; mock development makes no network/database call and contains no domain or authorization implementation. Later integration uses FastAPI with disposable local SQLite. Neither the dev gate nor UI coding approval authorizes routine remote real-data writes. Add upload cleanup/owner scoping before browser uploads. No AI runner yet; represent learning as not-enabled/pending without claiming outputs.

Acceptance: P2-01 synthetic browser upload→review→commit→search→detail→triage flow; P2-02 all 618 real text-bearing local items indexable and placeholders visible by metadata, with known synthetic search results and no stale/deleted/cross-owner result; P2-03 populated migration/backfill/reindex and conflict tests; P2-04 accessible 360/390/768/1024/1440-pixel flows, coherent loading/empty/error states, wrapped content, keyboard/focus/reduced-motion behavior and bounded polling; P2-05 CSRF/Host/Origin/unsafe-URL/markup/owner and cache/build/privacy tests; P2-06 database-free OpenAPI/type/mock drift and zero-network checks, Python checks, TypeScript checks, frontend production build, mock-leak scan, and critical integrated local browser flows pass. Mock results never substitute for P2-02/P2-05 persistence/security evidence. End with independent UX/security/data review.

### Phase 3 — Automatic learning batches and short cards

**Programme amendment D-64 (2026-10-27):** this original Phase 3 becomes the mandatory 3A baseline within approved 3A–3D. P3-01–P3-06 remain intact. Expanded stages follow the consolidated specification; implementation begins only after one owner review/approval of the comprehensive 3A–3D plan (D-67); included milestones then proceed autonomously. The no-research/no-fetch boundary below applies to routine 3A, not to separately authorized 3C.

After its own approval: migration `0003`, durable batches/budgets/jobs, one combined category/card operation, disabled/fake providers, backfill/enqueue/reconciliation, leases/reservations/attempts, pause/resume/cancel, validated outputs, effective category/manual override rules, and learning controls. Real provider execution has a separate provider/data-sharing/scope/budget approval; fake tests cannot establish model quality or billing accuracy. No research agent or external-page fetch.

Acceptance: P3-01 a 620-item synthetic workload covers every target, with full and metadata-only limited-context results distinct, no duplicate jobs on replay, and explicit pending/failed counts; P3-02 crash/resume/lease expiry/fencing/concurrent claims/backfill/revision-change/deletion tests prevent lost work or stale resurrection; P3-03 cap/reservation/rate-limit/retry/day-rollover/cancel/uncertain-call tests prove no unauthorized dispatch, duplicate completed work, or budget reset; P3-04 strict schemas, citation bounds/digests, cross-owner denial, prompt injection, abstention, unsupported evidence, and human-reviewed semantic examples; P3-05 user overrides survive automatic output and failed regeneration preserves valid cards; P3-06 aggregate coverage/spend/status UI matches DB state and single-runner lifecycle is documented. Evidence-based self-review (D-58) covers budget correctness and evidence quality before any live batch; independent review is only on owner request. A small approved live canary precedes any authorized backlog run; its bounded scope does not authorize all 620 items unless the policy explicitly does.

### Phase 4 — Operational readiness

After separate runtime/auth/data-placement approvals: complete private authenticated routing, exact-target migration/backups, retention/erasure, recovery, and repeatable startup. Reuse Phase 1B compatibility evidence; rerun affected checks only if engine, client, schema, or environment changes warrant it. This phase is operational hardening, not the first dev compatibility test. Any `chitragupta-personal` access needs its own explicit authorization and is never a fallback from dev.

Acceptance: P4-01 authenticated unauthorized-read/write and session-routing checks; P4-02 synthetic backup→restore and erasure→queue/source/card/FTS cleanup; P4-03 restart restores durable state and starts no unapproved worker/cost; P4-04 representative authenticated import/search/learning-state requests demonstrate runtime readiness. Prepare a deployment review; do not merge, deploy, enable schedules, or make billable requests merely because coding tests pass. End with an evidence-based operational self-review (D-58) and the owner's explicit deployment decision.

## Verification and approval record

Unit-test requirements/edge cases, integrate against real temporary databases, and use a small synthetic browser suite. A storage mock cannot validate SQL/FTS; a fake provider cannot validate live semantics or costs. Default tests are offline and fail closed on nonlocal endpoints; the separately approved dev harness explicitly opts into the exact allowlisted target. Record passed/failed/skipped/unrun distinctly, plus reviewer findings. Future CI uses synthetic data and no production secrets. No reusable skills, boilerplate services, or framework scaffolding are needed for this documentation task.

## Phase 1 approval checkpoint

**Phase 1A closure PASS; Phase 1B offline PASS.** Independent D-33/D-34 and private P1-01/P1-02 evidence now reconcile with owner-executed P1-08 PASS. Accepted P1-07 risks remain scoped to local closure. See [owner-executed P1-08 and final disposition](phase1a-closure.md#owner-executed-p1-08-and-final-disposition-2026-10-18).

**Phase 1B live D1-01–D1-06 PASS** by independent review ([D-47](phase1b-readiness.md#independent-d1-06-acceptance-review-2026-10-18-d-47)). **Phase 2 plan approved** ([D-48](phase2-plan.md)). **Current checkpoint (D-67):** Phase 2 is closed; when requested, prepare one comprehensive Phase 3 3A–3D implementation plan with acceptance/evaluation criteria and required dependency/install and Dev-task bounds. One owner review/approval authorizes continuous execution of all included milestones. This task creates no plan. Future Dev work follows the task-scoped policy in AGENTS.md. Personal access, paid/provider processing, publication, deployment and schedules remain separately gated.