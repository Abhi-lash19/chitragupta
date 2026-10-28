# MVP1 ingestion and persistence design

Status (2026-10-27): Phase 1A/1B **PASS**; Phase 2 **CLOSED / PASS (D-63)** on D-62 evidence and accepted limits. Expanded 3A–3D programme **approved (D-64), implementation separately gated**. Future bounded Dev tasks follow D-65/AGENTS.md; this documentation task accesses no database. Historical evidence and migration checksums remain unchanged. [Current decisions](decisions-and-progress.md).

## Source-independent boundaries

Keep the platform identity, capture mechanism, and application owner separate:

| Concept | Example using synthetic identifiers | Meaning |
| --- | --- | --- |
| Application owner | An internal opaque ID | Derived from local configuration or authenticated session, never an imported handle |
| Source namespace | `x` | Stable platform identity, shared by file and future official API adapters |
| External item ID | A decimal **string** | The platform's stable post identity |
| Adapter | `xutil_json`, version `1` | How a record was obtained; not part of the canonical item identity |
| Collection | An internal X-bookmarks collection | Which private library owns membership, independently of ingestion |
| Import run / record | Internal IDs and an ordinal | Observation provenance and diagnostics |

The same X post imported through two adapters resolves to one owner-scoped item. Identical text or a shared linked article does not imply identical posts. Future generic URL import would use a separate `web` namespace and a conservative normalized-URL digest; no cross-source merging without an explicit mapping. Future source adapters are interfaces in this plan, not permission to implement them in Phase 1A.

The flow is: validate envelope → emit source records → normalize independently → show a nonpersistent dry-run summary → explicitly stage/finalize accepted observations transactionally → maintain search → enqueue automatic learning work when Phase 3 exists. A controlled runner processes the durable backlog only within an approved provider/budget policy. Import never waits for a provider call; dry-run never enqueues work. Adapters contain source-specific parsing; domain and storage layers must not depend on XUtil field names.

### Versioned contracts

| Contract | Required information | Rules |
| --- | --- | --- |
| `ImportEnvelope` | Adapter/version, normalized-schema version, collection, file digest, export timestamp if supplied, actual/declared count | Owner comes from trusted application context. Envelope metadata is private and never authentication. |
| `SourceRecord` | Import ID, ordinal, untouched record, adapter metadata | Private raw data; never included in logs or public API errors. |
| `NormalizedItemV1` | Namespace, external ID string, canonical source URL, original body, source metadata, references, quality findings | Typed and versioned; no generated summary or category mixed into source fields. |
| `RecordOutcome` | Ordinal, accepted/partial/quarantined/duplicate/conflict category, fixed issue codes, allowed field paths | Public summary is aggregate-only. Detailed review remains within an authenticated private session. |
| `ImportSummary` | Totals, insert/update/unchanged/conflict counts, placeholder and quarantine counts, status | Every input position accounted for; outcome buckets are exclusive, issue counters may overlap. |

`NormalizedItemV1` contains:

- `identity`: namespace, external ID, canonical URL. Keep raw URL separately. For X status URLs, accept only the exact allowed host family and matching status ID; do not use substring host checks.
- `content`: original body string, optional title, and nullable source language. Preserve Unicode, line breaks, and original wording. Display/search normalization is a derived representation, not a replacement for source text.
- `author`: optional platform ID string, handle, display name, and avatar URL. Preserve changed observations; never merge authors by display name.
- `times`: nullable source-publication time as UTC, export time, and actual local import time as separate facts. Unknown saved/retrieved times remain unknown.
- `relationships`: nullable reply/quote/retweet flags and references; no implied target body. An absent boolean remains null with missingness metadata.
- `metrics`: nullable nonnegative integers captured as observations, not truth or ranking authority.
- `links`: ordered source URL candidates with origin (`structured`, `text_extracted`, `relationship`) and an independently derived comparison key. Keep original spelling, query, and fragment privately. Never rewrite a stored HTTP URL as HTTPS without evidence.
- `media`: ordered URL references with nullable kind; no download, binary storage, OCR, or transcription.
- `quality`: `body_state` (`text_present` or `metadata_only`), extended-metadata coverage, possible-truncation heuristic, issues, explicit field-presence/null information, normalizer version. `text_present` never means verified or complete.

Unknown fields remain in the private raw observation; adding a new key is not silently equivalent to understanding it. Raw exporter `enriched` and `source` are retained as provenance, not promoted to verification or application ownership.

## JSON validation and normalization policy

### Envelope and resource limits

Phase 1A enforces defaults of 10 MiB input, 20,000 records, maximum nesting depth 32, 1,000 elements per known record array, and 256 KiB UTF-8 per body. A bounded reader and lexical nesting check run before JSON decoding; record/array/body checks operate only on that bounded decoded tree. Recursion/decoder failures are redacted. These limits exceed the observed input maxima. Tests cover exact limits and one-over-limit cases. Raise limits only as an explicit product decision, not by truncating data.

Require a root object and an array of record objects. XUtil v1 requires integer, nonnegative `count` matching array length; reject booleans as integers. If `generatedAt` is present it must be timezone-aware; missing export time is recorded as unknown, never invented. Owner/folder metadata may be absent or null; unexpected known-field types are envelope errors. This format has no schema version: detect its envelope explicitly and do not guess an adapter for an unrelated JSON file.

Reject malformed JSON, duplicate object keys, non-finite numbers, unsafe parser resource use, invalid envelope types, and count mismatch before item writes. Support a UTF-8 byte-order mark deliberately and test it, although this file has none. Report stable error codes with positions/counts, never decoder excerpts or arbitrary untrusted keys. A bad envelope does not create a successful import run.

### Per-record rules

| Condition | Policy |
| --- | --- |
| Missing/blank/non-string X `id` or non-decimal ID | Quarantine; do not coerce a JSON number, which may already be rounded |
| Missing/invalid post URL with a valid X ID | Derive a known-host status URL from the string ID, mark it derived, preserve the issue and raw input |
| Supplied status URL with a different ID | Quarantine identity conflict; do not silently choose a value |
| Missing/null/empty body | Retain as metadata-only if identity is valid; distinguish raw states; include in learning coverage with AI abstention and a limited-context card, never a fabricated body |
| Wrong known field type | Quarantine that record; do not silently stringify objects, numbers, or arrays |
| Optional fields missing/null | Accept as partial; preserve missingness; absence never becomes an asserted false/zero |
| Invalid/missing publication time | Retain item as partial with null normalized time and an issue; preserve original value privately |
| Metrics null / zero / negative | Preserve null / preserve zero / null normalized value with a validation issue; never count an invalid metric as zero |
| Optional collection with wrong element types | Quarantine incompatible structure; validate each element, not only the first |
| Invalid link/media URL string | Keep raw observation; omit unsafe active link, attach issue; never fetch or execute it |
| Unknown optional key | Accept with a fixed unknown-field issue; do not log the arbitrary key or its value |
| Quote/reply flag or target pointer without attached target body | Preserve reference and add generic plus quote/reply-specific missing-context warnings even for valid pointers or a target also in the export; never imply retrieval, invent, or fetch target content |
| Trailing ellipsis or poor metadata coverage | Record quality findings; no automatic repair or completeness guarantee |

Strict typing means `bool` is not accepted as an integer. Optional arrays have a separate coverage bit; absent, null, and empty remain distinct even when the normalized iterable is empty for callers. Raw data is the final record of exact input distinctions.

Only allow HTTP(S) URL candidates without userinfo, whitespace, or invalid authority. Source-status URL identity has stricter host/path rules. Display HTTP references with an appropriate transport indication. Derived inline URLs are candidates, not evidence of successful resolution: strip only unambiguous surrounding punctuation, preserve raw text, and flag ambiguity. Deduplicate displayed links by a conservative comparison key while retaining all raw occurrences. Do not remove or reorder media because two entries share a type. A media-type length mismatch preserves URLs with unknown kinds and an issue; do not zip arrays and lose entries.

### Identity, revisions, and repeatability

1. Canonical identity is unique on `(owner_id, source_namespace, external_id)`, independent of adapter or collection. Imports into different owners are isolated.
2. Exact file replay within the same owner/collection/adapter and normalizer version returns the prior completed summary and makes no new item, membership, or revision. Failed/incomplete runs have an explicit safe resume/retry path.
3. Different files may observe the same item. Each observation records its origin and metrics; a canonical, versioned content fingerprint excludes import timestamps, engagement metrics, key ordering, and link-capture origin; the last remains observation provenance. Evidence-bearing changes can create a new revision; metrics-only changes do not invalidate cards.
4. Preserve every accepted source observation. The current revision may advance automatically only for a first observation, an identical revision, or a strictly additive revision that fills missing evidence fields without contradicting any existing nonempty values. Sparse later input never erases richer source data.
5. Changed nonempty body, conflicting source fields, or an ambiguous revision stays available as a separate revision with a review flag; the existing current revision stays selected. Length or `enriched=true` alone is not sufficient to choose truth. A person can resolve conflicts in Phase 2.
6. Import is additive. Absence from a later file never means unbookmark, deletion, or revoked membership. Explicit user removal is separate and testable.
7. Current quality, metrics, and capture provenance come from a selected immutable observation of the current evidence revision, not its first historical revision snapshot. Prefer a compatible later observation only when field coverage and per-link capture strength do not regress (structured, then relationship, then text-extracted), reported enrichment is not lost, and same-version warnings do not increase. Newer normalizer rules may correctly add warnings; older rules never displace newer ones for equal evidence. Poorer/conflicting evidence remains retained without replacing the current selection.
8. An imported quote does not become a new saved item automatically. A reference may resolve to an already imported item, but record that relationship without claiming broader context.

Repeated IDs within one file are not observed in this export, but must be tested. Identical repeated rows count as duplicates; conflicting repeated rows preserve observations and require revision review. Input positions still reconcile exactly with the import summary.

## Turso-oriented logical model

Use a small relational model with private JSON for source-specific details. Store opaque internal IDs and external IDs as `TEXT`; UTC timestamps have one documented textual representation. Avoid SQL depending on Python-only functions, extensions not available on the selected Turso engine, or SQLite row IDs as durable API identifiers. JSON is serialized/deserialized in application code unless engine support is explicitly verified.

| Table | Principal fields | Invariants / lifecycle |
| --- | --- | --- |
| `schema_migrations` | version, migration checksum, applied-at | Immutable applied version/checksum; no private payload |
| `collections` | id, owner_id, namespace, source_account_key, private label, created-at | Unique owner-scoped collection identity; source account key optional, distinct from authentication |
| `import_runs` | id, owner_id, collection_id, adapter/version, normalizer version, file digest, private envelope JSON, status, counts, timestamps | Replay key unique per owner/collection/adapter versions/file; explicit staged/committing/completed/failed states |
| `import_capture_seals` | owner_id, run_id, record_count | Immutable per-run seal with validated count and contiguous ordinals; prevents record insertion/deletion after capture; deleted only by explicit parent-run cleanup/erasure cascade |
| `items` | id, owner_id, namespace, external_id, current_revision_id, first-seen-at | Unique owner/namespace/external ID; current revision must belong to this item and owner |
| `item_revisions` | id, owner_id, item_id, versioned content digest, original_text, content JSON, quality JSON, created-at | Immutable historical snapshot; unique owner/item/content-digest; content JSON includes links/media/relationships; current quality/provenance uses the selected observation |
| `current_item_observations` | owner_id, item_id, revision_id, import_record_id | One selected immutable observation per current item; composite FKs bind owner/item/selected revision/record; selection changes atomically with finalization; source-row erasure removes the pointer |
| `import_records` | id, owner_id, run_id, ordinal, item_id?, revision_id?, raw JSON, normalized JSON, outcome, issue codes | Unique owner/run/ordinal; raw/normalized capture immutable from staging; completed results immutable; retained observation including quarantined data; nullable identity for rejected rows |
| `collection_items` | owner_id, collection_id, item_id, first/last-seen-at, user-removed-at? | Unique collection/item, owner-scoped; user removal cannot be undone by replay without an explicit rule/action |
| `item_annotations` | owner_id, item_id, user title, primary intent?, topics JSON, explicit override fields, workflow state, private note, updated-at | User data separate from suggestions; an explicit cleared intent/empty topics suppresses automatic labels, distinct from no override |
| `learning_batches` | id, owner_id, collection_id, policy/config hash, target scope/expiry, state, batch budget reference, timestamps | Approved finite scope and durable pause/resume/backfill; does not itself authorize provider use; deleted items leave coverage with a recorded reason |
| `learning_budgets` | id, owner_id, scope kind/key, period, currency, approved limit, spent/reserved integer units, request/token caps | Distinct batch and owner/day limits checked atomically; approved ceilings never silently increase; uncertain holds survive restart/rollover |
| `analysis_runs` | id, owner_id, batch_id, item_id, input_revision_id, task, provider/model, prompt/schema/policy versions, input/config hash, generation, status, bounded attempt ledger, lease/fencing data, usage/cost/failure metadata | Durable per-item job, unique work key; combined category/card output; reservation and attempt history never contain prompts or raw content |
| `classification_suggestions` | id, owner_id, run_id, item_id, input_revision_id, intent?, topics JSON, needs-review, reviewed-at | Generated, validated suggestion; does not replace user annotations; unknown is permitted |
| `knowledge_cards` | id, owner_id, item_id, input_revision_id, run_id, title, typed summary/explanation blocks JSON, limitations, state, created-at | Versioned derived artifact; blocks refer to claim IDs; never overwrites source; marked stale when selected source/context changes |
| `card_claims` | id, owner_id, card_id, ordinal, claim type/text, evidence state | User-visible assertions tracked separately; source-only/insufficient/unsupported states never imply verification |
| `claim_citations` | id, owner_id, claim_id, ordinal, source_revision_id, start/end offsets, cited-span digest, relationship | Citation resolves to same-owner stored text; bounds, digest, and relation validated before saving |
| `items_fts` (virtual index) | Internal search document ID; unindexed owner/item/revision IDs; current revision body, author label, user title and effective topics | Derived from authorized current items only; manual tags override valid AI suggestions with provenance retained; reconstructable and updated transactionally |

These are logical fields: Phase 1A implements the ledger, six import/source/membership tables, current-observation selection and capture seals; closed Phase 2 adds annotations, revision selections, library projection and FTS. Learning tables remain unimplemented and need explicit milestone approval under D-64. Migrations are introduced by their owning phase below. The two small learning-control tables support budgets and resumability without a separate queue platform. Keep links/media in versioned content JSON; add relation tables only when a demonstrated query/capture feature needs them. No vector index, graph store, generalized event bus, separate TypeScript ORM, or crawler. Python alone owns this schema; Next.js uses typed FastAPI contracts, never direct database access.

### Learning jobs, budgets, and derived-output invariants

- One automatic job is unique on owner/item/revision/task/policy-config hash with generation zero; the hash includes provider/model/prompt/output-schema/context configuration. A manual regeneration explicitly increments generation under an approved budget, never as a side effect of file replay. Model upgrades do not silently enqueue a paid full-library backfill.
- Phase 3 atomically creates jobs for newly committed items and provides idempotent reconciliation for all earlier imports and interrupted enqueue. Any source commit without a job remains discoverable as backlog. No job becomes runnable without an active, scoped, unexpired provider/data-sharing/budget policy. Queue writes are local deterministic operations; provider dispatch is a separately gated action.
- `analysis_runs` is the durable queue; no separate broker/jobs service is needed. States include queued, approval-paused, budget-paused, leased, retry-wait, uncertain, completed, completed-limited, failed/needs-attention, cancelled, and superseded. Persist attempt identity, dispatch marker, provider request/idempotency ID if supported, costs/reservations, timing, fixed error code, and the active lease/fencing token. Keep the per-job attempt ledger bounded by policy; never store prompts or unrestricted responses in it.
- Claim/reserve/update actions are transactional compare-and-set operations. A lease is renewable and expires after interruption; only its current fencing token can persist output. A potentially dispatched call cannot be reissued merely because the lease expired. It becomes uncertain pending safe provider reconciliation or operator resolution. Exactly-once provider billing is not assumed.
- Each attempt reserves a conservative maximum cost against both its finite batch budget and owner/day budget before dispatch, with approved token/request caps and known price version. Store currency and monetary integers, not floats. Incremental confirmed spend replaces reservation after the response; invalid paid output is still spend. If the safe bound is unknown, pause. Keep unresolved obligations charged to the original ledgers and included in applicable aggregate caps across day rollover; a new batch/period cannot hide them. Reconcile counters against the persisted attempt ledger.
- Both outputs and job completion commit together after schema, owner, citation, and evidence-label validation. A metadata-only input may yield unset intent and a short limited-context card with no claims; count it as completed-limited, not substantive learning. Deterministic waiting placeholders, processing errors, and retry exhaustion never count as AI completion. All valid bookmarks remain in coverage; none are permanently skipped for lacking body text.
- Automatic labels remain distinguishable from manual annotations. Compute effective labels as a user override if present, otherwise a valid current automatic suggestion; never overwrite notes/user choices. Explicit override-field presence distinguishes deliberately cleared intent/empty topics from no user decision, so reruns cannot restore unwanted labels. Publish or withdraw automatic labels with the corresponding FTS update in the same transaction. Results from an old source revision stay immutable/stale and cannot silently replace current labels.
- Source revision change, cancellation, and item/account erasure revoke affected work; late responses cannot recreate deleted data or reselect stale revisions. Retain only approved non-sensitive aggregate cost bookkeeping where legally/operationally required; purge source-bearing job/output data with the item. Define provider-side erasure/retention before live processing.

See [controlled learning](mvp1-foundation.md#controlled-automatic-learning) for the full lifecycle, UI outcomes, and cost limits. The combined operation is `learn_bookmark`; deep research is not a routine automatic job type or a 3A migration requirement. D-64 includes user-controlled research in 3C, with its own approved implementation scope, evidence/permission contracts and additive migrations; it never runs as an import side effect.

### Constraints and query behavior

- Every private relation carries `owner_id`. Parent tables expose unique `(owner_id, id)` keys; composite foreign keys prevent cross-owner records, selected revisions, citations, and memberships. Current revision additionally references the matching item. A consistent creation sequence inserts an item with a null selection, adds the revision, then selects it in the same transaction.
- Check invariants for enumerations, integer counts, nonnegative ordinals, budget/reservation units, and lease/job state. Enforce unique replay, record-position, item identity, revision-content, membership, citation-position, and learning-work keys. Owner-scoped composite references also cover batches, budgets, jobs, and derived outputs. Application validation covers JSON shape and citation bounds; database constraints enforce relational identity.
- Every query uses trusted owner context and bound parameters. Test item detail, mutation, import status, search, card access, and deletion with a second synthetic owner. A single-user UI does not justify unscoped queries.
- Index owner/item identity, run/ordinal, collection membership, recent publication/import time, and per-item revisions/analysis. Use keyset pagination with a stable timestamp plus ID; unknown publication dates have an explicit last-seen ordering.
- FTS uses parameterized queries with a bounded, deliberately escaped literal-search grammar; malformed operators are handled safely. Join candidates back to authorized current items and memberships. Do not expose raw FTS markup as trusted HTML. SQL `LIKE` is not silently represented as equivalent full-text search.
- Enable and verify foreign-key enforcement on local connections. Use transactions and local WAL only where supported; do not send filesystem-oriented PRAGMAs or assume row-level security on Turso.

### Transaction and failure semantics

Dry-run parses and normalizes without persistent writes or network activity. A commit captures all record outcomes and seals their complete set within one private staging transaction. Before sealing and again under the finalize write lock, validate declared/sealed/actual/input counts, ordinals `0..N-1`, envelope metadata, adapter/normalizer versions, file digest and raw/normalized observations (including initial source issues). Quarantined positions count; zero is a valid sealed count. Sealed rows cannot be appended, individually deleted or have capture rewritten; only the committing phase may update operational links/results. An inconsistent capture returns `staged_capture_mismatch` without publishing items. A vanished run returns `staged_capture_missing`, permitting a fresh explicit retry. No staging is currently batched across transactions; no item/search membership becomes visible until a bounded finalize transaction commits accepted observations and marks the run completed. Quarantined rows are accounted for, not silently discarded. Committing a partial batch requires an explicit option and clear summary; the default refuses writes if any record is quarantined. Metadata-only and partial-but-valid items are not quarantined.

Transaction-size and request limits must be verified for the selected driver before remote use. If a file exceeds the tested atomic bound, refuse commit and require an explicit chunk/resume design; do not silently turn atomic import into partial writes. On a remote timeout, query the run's replay key/state before retrying. A crash before finalize leaves only a recoverable staged run. A finalize failure rolls back visible item changes. Test each failure boundary locally with injected failures.

Raw observations and normalized payloads stay private. Phase 1A preserves unknown decimal values without binary-float rounding and provides explicit local cleanup for unfinished staging older than 24 hours; no schedule is enabled. Proposed default: retain provenance while its imported items remain; delete abandoned staged/failed uploads after 24 hours once diagnostics are no longer needed. Remove request-only copies in a `finally` path. Account/library erasure revokes work and removes raw observations, item data, source-bearing job history, derived cards, labels, and FTS entries; restore archives have a separately disclosed expiry. Do not retain a whole file merely to preserve its digest. Future item-level erasure must explicitly reconcile multi-record captures and remove unnecessary private envelope metadata under a separately reviewed erasure design. Current Phase 1A preserves whole-run explicit deletion/cascade and owner-scoped expired-staging cleanup; individual deletion/unsealing is blocked. It does not implement a full item eraser. No late job may repopulate erased data.

### Trusted-write and replay boundary (D-33/D-34; approved Phase 1A repairs)

The minimal trust boundary is the deterministic Python repository/domain layer. Source adapters may parse and normalize into the versioned ingestion contract, but they do not receive a database connection. The browser, model-facing read facade, typed UI mocks and future X API client likewise receive no SQL surface or database credential. A trusted `owner_id`, collection and policy enter only from application/session configuration, never from imported values. Database constraints and triggers remain mandatory defense-in-depth for ordinary alternate writers, including connections with foreign keys disabled; this proposal removes none of them.

A `completed` status alone is not replay evidence. Before either `commit_export` path returns a stored run as `replayed`, it now runs the existing bounded sealed-capture comparison against the supplied same-version envelope: replay identity, metadata, versions, digest, count, ordinals, seal, raw observations, normalized observations and initial issues. For completed normalized records, initial issues come from immutable normalized quality because `issues_json` also contains finalization warnings; quarantine retains its unchanged source issues. A mismatch returns one fixed safe integrity code, publishes no item change and never returns the stored summary. A genuine zero-record capture still has a zero-count seal and matching zero-record envelope, so it replays normally. A mismatched completed run is not auto-deleted or silently repaired; recovery requires explicit evidence review and approved cleanup/restoration.

This is application-authenticated replay, not a cryptographic attestation. It deliberately avoids a signing-key store, rotation/recovery rules and different SQLite/libSQL implementations. A privileged operator able to replace both schema and data remains outside this integrity claim, as already documented for dropped guards. OS-private local files, exact remote credentials, a trusted package/migration bundle and restricted application operations remain the security boundary.

Conservative revision selection remains source-independent. Automatic import may select a first revision or a strictly additive richer revision; sparse or conflicting evidence cannot displace the current revision. Implemented `0001g_current_revision_required` refuses a non-NULL current revision being changed to NULL while import records still reference that owner/item, even when foreign keys are disabled. The migration inspects existing state and rolls back atomically with `current_revision_required` if that invalid condition already exists; it must not guess a revision or rewrite history. Initial item creation remains NULL→revision, and owner-wide erasure remains possible by deleting the owning runs/evidence before clearing and removing revisions/items. The separately gated Phase 2 proposal is that user revision choice creates an append-only owner/item/revision selection record and pins the item; later automatic observations remain retained and visible but do not override that pin.

Future official X API ingestion is another adapter to this boundary, not a second storage path. Canonical item identity remains `(owner_id, namespace, external_id)` across adapters. The future adapter must supply an opaque deterministic capture fingerprint, immutable request/response observations and adapter/version metadata so at-least-once retry uses the same replay verification; X account fields remain untrusted source metadata rather than application identity. The current `file_digest` is the XUtil adapter's capture fingerprint and is not renamed in Phase 1A/1B. Any generalized schema naming is a later additive migration. Before an X request, separately approve and verify OAuth user authorization, scopes, endpoint/terms, pagination and cursor recovery, token rotation, rate limits, retention, current pricing and a finite cost bound. No session-cookie scraping or authenticated browser automation is a fallback.

## Migration sequence and validation

| Migration | Owning phase | Content and proof required |
| --- | --- | --- |
| `0001_import_foundation` | Phase 1A, checked in dev only after Phase 1B access approval | Migration ledger; collections, import runs/records, items/revisions, memberships; identity, provenance, and owner constraints. Fresh/repeat/failure tests and replay locally first; synthetic isolated dev validation second. |
| `0001a_observation_integrity` | Phase 1A repair; dev validation separately gated | Add current-observation selection and immutable capture/completed-result guards, including REPLACE bypass prevention; transactionally backfill from compatible completed history without rewriting source rows. Preserve original `0001` checksum. |
| `0001b_capture_sealing` | Phase 1A staged-capture repair; publication explicitly authorized after review | Add immutable per-run capture seals and set/result guards. Validate count/ordinal shape before backfilling seals; reject inconsistent legacy sets and roll back the entire upgrade. No source-row rewrite or previous checksum edit. Recovery additionally compares the supplied same-version export. |
| `0001c_run_status_transitions` | Phase 1A repair of independent-review P1-06 (2026-10-18), accepted in final local closure | One additive trigger: run status changes only `staged`→`committing`→`completed` (or to `failed`). Completion requires a summary and completion time, an effect on every record, and an existing revision for every captured item. No rewrite of existing rows or of earlier checksums. |
| `0001d_run_completion_evidence` | Phase 1A repair of the re-review's P1-06 residual (2026-10-18), accepted in final local closure | One additive trigger: completion also requires each record that carries a normalized item to link to its own item identity and to a revision with its schema version and the same content apart from link `origin` (exactly what the content digest covers). Stale or foreign revision links cannot complete a run. `0001c` and earlier checksums are unchanged. |
| `0001e_current_selection_binding` | Phase 1A repair of the current-selection binding (2026-10-18), accepted in final local closure | Additive triggers that hold without `PRAGMA foreign_keys`: item identity (owner, id, namespace, external ID) is immutable; a current revision must be one of the same owner/item's revisions; a selected observation must be that owner's record of the item's current revision. Same-item revision selection remains possible. `0001`–`0001d` checksums are unchanged. |
| `0001f_insert_delete_guards` | Phase 1A repair of the final closure review's two defects (2026-10-18), accepted in final local closure | Additive triggers for the INSERT, REPLACE and DELETE paths that `0001c`–`0001e` (update-only) left open; they hold without `PRAGMA foreign_keys`. A run can only be inserted as `staged` with no summary or completion time. An item cannot be inserted over an existing id or owner/namespace/external ID, so `INSERT OR REPLACE` cannot rebind identity. An item still referenced by revisions, records, observations or memberships cannot be deleted. A revision that is current or referenced by a record or observation cannot be deleted. Whole-run deletion stays the explicit cleanup/erasure boundary. `0001`–`0001e` are unchanged. |
| `0001g_current_revision_required` | **Independent review PASS (2026-10-18)** | Adds a trigger that refuses non-NULL→NULL current-revision changes while import records reference the same owner/item, independent of the FK pragma. A transactional migration hook rejects pre-existing affected state without selecting or rewriting evidence. Preserve valid initial creation, promotion/conflict behavior and the documented run-first owner erasure order. `0001`–`0001f` stay unchanged. |
| `0002_library_search` | Phase 2 M3 implemented locally; independent M4 review closed after the R1b repair (D-56) | Versioned annotations, revision-selection pins, derived projection and FTS index with atomic synchronization/backfill. Fresh/populated upgrades, rollback, evidence preservation and repeat migration preserving notes pass. `LibraryRepository` explicitly enables `0002` in the same ledger; the Phase 1B compatibility repository stays on eight migrations. Remote use requires O9. [M3/M4 evidence](phase2-m34-verification.md). |
| `0002a_revision_rowid_guard` | Phase 2 D-57 repair; self-review PASS | Additive library-only trigger: an explicit-rowid `INSERT OR REPLACE` can no longer delete an `item_revisions` row, with foreign keys on or off. Accepted `0001*`/`0002` files and ledger rows unchanged. [M5 evidence](phase2-m5-verification.md). |
| `0002b_evidence_rowid_guards` | Phase 2 M6 F2 repair (D-59); self-review PASS | Additive library-only triggers with the `0002a` shape on `import_records`, `import_capture_seals`, `items` and `import_runs`: an explicit-rowid `INSERT OR REPLACE` can no longer delete a sealed record, a seal, an item or a run. Whole-run `DELETE` stays the erasure path. The Phase 1B compatibility repository stays on eight migrations and keeps the gap. [M6 repair evidence](phase2-m5-verification.md#m6-review-findings-and-repairs-d-58d-59-2026-10-20). |
| `0003_derived_knowledge` | Phase 3 | Learning batches/budgets and analysis jobs, suggestions, cards, claims, citations; idempotent backfill, budget reservations/attempts/leases, revision-bound reuse/staleness. Pre-AI source data remains unchanged. |

Use one ordered, checksummed, forward-only Python-owned migration ledger rather than competing Python/TypeScript histories. Phase 1A currently uses the original [foundation migration](../src/chitragupta/migrations/0001_import_foundation.sql) and additive [integrity repair](../src/chitragupta/migrations/0001a_observation_integrity.sql) / [capture sealing](../src/chitragupta/migrations/0001b_capture_sealing.sql) / [run-status transitions](../src/chitragupta/migrations/0001c_run_status_transitions.sql) / [run-completion evidence](../src/chitragupta/migrations/0001d_run_completion_evidence.sql) / [current-selection binding](../src/chitragupta/migrations/0001e_current_selection_binding.sql) / [insert/delete guards](../src/chitragupta/migrations/0001f_insert_delete_guards.sql) / [current-revision requirement](../src/chitragupta/migrations/0001g_current_revision_required.sql) through a small runner. `0001g` is independently accepted under D-34; final Phase 1A closure now PASS with owner-executed P1-08; local Phase 2 `0002` is now implemented under D-52 through `LibraryRepository`, while `0003` remains a specification without implementation permission. Apply each migration transactionally where supported. Fail on checksum change, history gap or unknown future version; validate populated legacy state before recording a new ledger row. Never auto-migrate a live database during HTTP or worker startup. A Phase 1B FTS capability probe is disposable test SQL, not early implementation of migration `0002`.

Validate upgrades with synthetic populated snapshots, not production dumps. Serialize migration execution; no concurrent import/migration writers. Before an approved remote migration, verify the exact target/engine and inspect scope. Changes that could affect existing data require an independently restorable backup first; new disposable dev scratch resources require verified isolation and explicitly approved cleanup instead. Prefer additive migration and explicit backfill; destructive changes need their own review. Recovery of existing data is restoration from a verified backup, not an untested automatic down migration. Test backup restoration with local synthetic data first.

### Turso driver and dev-only capability gate

Sequence: Phase 1A local ingestion tests and independent review → explicit Phase 1B dev-access checkpoint → bounded synthetic compatibility validation of `chitragupta-dev` → independent compatibility review → Phase 2 UI/library. Do not defer first compatibility evidence to operational hardening.

That sequence is complete. The owner executed one bounded, synthetic-only run on `chitragupta-dev`. It used 165 of 397 HTTP requests across 11 passing sessions and reached `cleaned` with zero owner and scratch residue (D-46). A fresh independent session then returned **D1-06 PASS** ([D-47](phase1b-readiness.md#independent-d1-06-acceptance-review-2026-10-18-d-47)). No agent accessed Turso or read a credential, and no real bookmark data went to any remote database. Code provenance and the `chitragupta-dev`-only token scope are owner-attested, not hash-proven, and the owner reports the token revoked. Not live-tested: timeout, unknown-commit, deferred-FK at COMMIT, the reconcile path, the 5 s transaction limit at scale and the D-44 coverage gaps. D-45 remains a waiver. D-42 (a much smaller remote re-import fails closed and never finalizes) is accepted as a bounded limitation (D-48); revisit it before any remote real-data import, O9 or Phase 4. This PASS grants no further live access.

The trusted dashboard confirms classic libSQL for `chitragupta-dev`, so the
local adapter pins `libsql==0.1.11`; the Turso Database client is not selected.
The dependency is optional and is now verified installed at exactly 0.1.11 in
the mandatory project `.venv` (Python 3.12.0, setuptools 80.9.0). This review
installed nothing. A literal in-memory native-client probe found that its
cursor is not iterable; the adapter now iterates through `fetchone()` inside
its redacted/deadline boundary, and a native in-memory regression covering
migration, repeat, commit, replay and ledger checksums passes. This is local
SQL/cursor compatibility only, pending independent re-review. SDK result shapes remain behind the
`Repository`/transaction adapter. The four original adapter defects were
reproduced and repaired locally: uncertain transactions are terminal, SQL
budgets reserve a termination slot, and client/cursor failures are redacted.
Offline fakes verify these behaviors, late-result refusal, all three
migrations, commit and replay. They cannot establish enforceable native
deadlines, response-size limits or HTTP request counts, so the native client
was first gated shut; injected doubles remain restricted to `.invalid` test
targets. Loopback probes of the installed client then proved the gap concretely: no transport
deadline or cancellation, no response cap, 2–3 HTTP requests per SQL dispatch,
and a server-supplied Hrana `base_url` that moves token-bearing requests to
another host. TLS verification is on and HTTP redirects are refused. The
remote path is therefore an in-repo stdlib Hrana 3 HTTP transport (D-25):

- one stream per session to the exact host, with verified TLS;
- a total deadline, an exact request budget and size caps;
- fail-closed baton and `base_url` handling, and terminal uncertain commits.

It matches a native local run on loopback tests. On `chitragupta-dev` it then
passed the synthetic-only D1-01–D1-06 checks above. Remote paths not induced
live remain offline-proven only. Exact
configuration, remaining synthetic scope and cleanup are in
[Phase 1B readiness](phase1b-readiness.md).

Before any live connection, obtain explicit dev-only access approval defining endpoint, permitted operations, scratch scope, bounded runtime/cost, and cleanup. Inspect credential names/presence only; keep the exact endpoint and scoped token in server-side settings, never browser code, `NEXT_PUBLIC_*`, repository files, or logs. Verify the endpoint-to-`chitragupta-dev` mapping from trusted configuration, not an imported label or guessed hostname. Require an exact approved endpoint allowlist and fail closed on missing/mismatched configuration. `chitragupta-personal` is denied without separate explicit authorization; no fallback, enumeration, probe, or test connection to personal is permitted. Negative target tests use fakes/offline configuration only.

Use synthetic data exclusively and preserve pre-existing dev state. Prefer an approved isolated test schema/namespace if supported, otherwise an explicitly approved, unique run-specific table/index prefix. If the engine cannot safely isolate migration names/metadata, stop and approve a disposable dev target/workspace rather than repurposing existing tables. Do not create extra cloud resources or apply application migrations globally without that approval. Recovery/backup requirements are proportional: a new disposable scratch scope must have verified isolation and cleanup; modifying any existing dev schema additionally requires a restorable backup first.

Test transaction/rollback (including deferred selection constraints), immutable-capture/REPLACE guards, composite foreign keys, uniqueness/upserts, binds, Unicode, string IDs, introspection, all three Phase 1A migrations including sealed-stage recovery validation, and a small FTS5 create/query/update/delete/rebuild probe. Check TLS, client error behavior, transaction/request bounds, unknown-commit recovery, and available backup options. A read-only token leaves write/rollback/index tests unrun; say so. Clean up only resources created by the test, using an approved plan; preserve existing data. Never use real bookmark content remotely under this gate.

Record target identity, engine/client versions, scope, actual aggregate outcomes, cleanup evidence, and the evidence-based self-review (D-58; independent review only if the owner asks); do not publish endpoints/tokens/data. An unsupported required capability blocks this design until reviewed; do not silently replace FTS with unrelated search infrastructure or claim full compatibility. Later schema/client/engine changes rerun affected checks on the dev target with appropriate permission. Real remote library data placement, later migrations, personal access, and deployment each remain separate decisions.


### A5 / D-61 Dev library integration exception (2026-10-21)

The owner approved the bounded Dev integration in [Phase 2 A5](phase2-plan.md#21-amendment-a5-d-61-approved-dev-db-integration-2026-10-21).
It supersedes the historical local-only/O9 restriction only for that exact task.
The shared library uses the same eleven checksummed migrations over Hrana; no
accepted migration changed. Preflight refuses unknown schema and populated pending
upgrades without a backup. Remote erasure is disabled. The D-42 smaller-reimport
response limit is repaired in the Dev library subclass by measuring stored sizes;
the original Phase 1B class remains historical. Exact evidence and residual limits
are in [the Dev integration record](dev-db-integration.md).

### Current programme and access policy (2026-10-27, D-63–D-66)

Phase 2 closure accepts D-62 evidence and operating limits. The original `0003` learning model and P3-01–P3-06 remain the 3A baseline; 3B–3D need additive designs for lessons/memory, research/evidence and plans within the comprehensive 3A–3D implementation plan. D-67 requires one owner review/approval of that plan, then continuous autonomous execution through its milestones. No such schema is implemented by this update. Source provenance, owner scoping, manual overrides, checksummed forward migrations, explicit upgrades and Phase 4 backup/restore/erasure boundaries remain mandatory.

D-65 replaces blanket future-Dev prohibitions only within explicitly authorized, bounded exact-target tasks. Synthetic isolation remains mandatory for writes; a task may explicitly permit read-only examination of existing imported public X posts and non-secret source metadata in Dev, with no bulk export or external-provider disclosure. Preserve the existing populated-migration backup prerequisites, stop-on-uncertainty behavior and remote-erasure refusal. Do not reuse the D-61 verification receipt or unused allowance. D-67 refines D-66 to one comprehensive plan approval covering its included milestones, dependency permissions and bounded Dev tasks; ordinary decisions and execution require no repeated approvals. These data/security boundaries remain.
