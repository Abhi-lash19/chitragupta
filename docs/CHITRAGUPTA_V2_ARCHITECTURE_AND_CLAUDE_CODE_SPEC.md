# Chitragupta v2 — Architecture, UX, Security & Claude Code Implementation Spec

> **Status:** Implementation blueprint derived from Chitragupta codebase snapshot (`0001`–`0016` migrations) + Owner Discovery Decisions (Dec 2026).
> **Ground rules for Claude Code:**
> - **Verify before modifying:** Before editing any file, inspect the live repo first. Where this doc marks something `VERIFY_IN_REPO` (or references sections omitted from the initial snapshot), read the actual code rather than guessing.
> - **Preserve core invariants:** Source immutability, owner-edit precedence, owner isolation, verbatim quote verification, SSRF/DNS-pinning + OS-isolated extraction, reserve-once/settle-once spend accounting, and fail-closed error handling must remain enforced at **both** database and application layers.
> - **No silent data loss / no unrequested rewrites:** Keep proven domain modules (`ingestion.py`, `planning.py`, `github/`, `research/fetch.py`, `research/extract.py`, `learning/isolation.py`, `research/sandbox_linux.py`, `organize/embedder.py`, `knowledge/chunker.py`, citation verifiers) and migrate infrastructure/DB/auth/UX cleanly behind explicit milestones.
> - **No fabricated secrets, keys, or pricing:** Never hard-code API keys or unverified provider pricing; read provider configuration from env/secrets and validate at startup.

---

## 1. Owner Product Decisions (Locked)

| Decision | Choice | Architectural Consequence |
| --- | --- | --- |
| Audience | Personal tool now; potential open-source / multi-user later | Single-owner UX today, **multi-tenant-isolated schema from day one** (`owner_id` + PostgreSQL RLS). No user can ever read another user's bookmarks, stars, media, embeddings, or spend rows. |
| Access & Hosting | Laptop + mobile from anywhere, kept private; prefers free Cloudflare Tunnel | Cloudflare Tunnel (`cloudflared`) + Cloudflare Access (Zero Trust) for private access **without** exposing FastAPI publicly. Note: hosting on a laptop goes offline when laptop sleeps; Docker Compose config supports either local host OR any always-on VPS with zero code changes. |
| Database | Cloud DB (owner mistakenly thought Firestore was used — **current repo uses SQLite + dev-only Turso/libSQL**) | **Migrate to PostgreSQL + `pgvector`** (single ACID DB for relations, FTS, vectors, RLS, durable job queue, and spend ledger). Deprecate dual SQLite/Turso paths and remove Firestore assumption. |
| Rebuild Strategy | Option C — open to clean architecture/stack changes for simple, fast, productive UX | Keep proven Python domain/security/sandbox core; replace storage, queue, clustering (BERTopic 2,000-doc ceiling), auth, media storage, and frontend IA/UX. |
| AI Providers | Keep **Sarvam** now; add **OpenRouter** adapter for future models/keys | Build one provider-agnostic gateway interface supporting `sarvam` (active) and `openrouter` (pluggable, configurable route/budget rules instead of permanently stuck `PINNED_ROUTE = None`). |
| AI Budget | **₹100 / month** hard cap (adjustable later) | Switch global ledger from lifetime-only ceiling to **monthly rolling cap (`₹100/month` default, integer micro-INR)** with strict cost optimization (local embeddings, deterministic extraction, caching, free/cheap model routing, hard stop). |
| Content & Media | Save more than X + GitHub: web articles, PDFs, notes, and **needed images only** | Add single-URL article/PDF saver + quick notes. Store only essential compressed WebP images/thumbnails (no raw video archiving, no hotlinking `pbs.twimg.com`) in **S3-compatible object storage (Cloudflare R2)** behind auth-gated proxy routes. |
| Client Form | **Desktop-first website** that works smoothly on mobile browser (no native App Store app) | Responsive Next.js App Router web app (sidebar on desktop `>= 768px`, 5-tab bottom bar + bottom sheets on mobile `< 768px`, optional Web App Manifest for pinning). |
| Research Consent | **One-tap "Research this"**; automatic sandbox protection | Keep ALL technical locks ON (SSRF/DNS pinning, TLS >= 1.2, safe redirect validation, social-host blocks, OS-isolated extractor, verbatim quotes). Replace per-URL/per-redirect manual approvals with one-tap session-scoped run approval bounded by budget cap. |
| Year-1 Scale | **>= 5,000 bookmarks/year** (~15k–25k items / ~50k–150k passages in 3–5 years) | Replace `BERTopic` (hard-capped at `12–2 000` docs in `engine_worker.py`) with incremental vector-centroid / streaming clustering over `pgvector`. |
| Phase 3 (`cards/lessons/tutor/memory/drafts`) | Deferred until core workflow shines (owner asked what each is) | Gate behind clear UX modules: **Keep & promote** a lightweight "Study Cards" + "Quick Notes/Summary" feel later; keep `lessons`, `tutor`, `memory`, `drafts` off by default (feature-flagged) in v2.0 MVP so the UI stays social-media simple. |

---

## 2. Target End-to-End Architecture

```mermaid
flowchart TB
    subgraph Client["User Devices (Laptop Desktop-First + Mobile Browser)"]
        WEB["Next.js App Router (Responsive Web UI)<br/>Desktop sidebar / Mobile 5-tab bar + sheets"]
    end

    subgraph Edge["Private Access Layer (Zero Public DB/API Exposure)"]
        CF["Cloudflare Tunnel (cloudflared)<br/>+ Cloudflare Access (Zero Trust Email/OTP/Passkey)"]
    end

    subgraph App["Docker Compose Stack (Same on Laptop or VPS)"]
        NEXT["Next.js Server<br/>CSP nonce + Auth-aware /api proxy + PWA manifest"]
        API["FastAPI Service (Python)<br/>Auth/Session, REST + SSE/NDJSON streams, RLS context"]
        WRK["Dedicated Background Worker Process<br/>Durable Postgres queue (SKIP LOCKED):<br/>ingest, media, embed, index, graph, organize, github-sync, research"]
        SBX["OS-Isolated Sandbox Subprocesses<br/>HTML/PDF extractor + Heavy clustering worker<br/>(AppContainer on Windows / seccomp on Linux)"]
    end

    subgraph Data["Managed / Self-Hosted Persistent State"]
        PG[("PostgreSQL + pgvector<br/>RLS per owner_id | tsvector FTS | HNSW vectors<br/>Immutable revisions | Monthly spend ledger | Job queue")]
        R2[("Cloudflare R2 (or local S3/MinIO)<br/>Compressed WebP images/thumbnails + PDFs<br/>Key prefix: owners/{owner_id}/...")]
    end

    subgraph Ext["External Services (Strict Allow-lists & Timeouts)"]
        AI["AI Gateway<br/>Sarvam (active) | OpenRouter (pluggable)"]
        SRCH["Research Search<br/>arXiv, Crossref, OpenAlex, Tavily"]
        GH["GitHub REST API (Read-only Stars)"]
    end

    WEB -->|HTTPS| CF --> NEXT --> API
    API -->|SET LOCAL app.owner_id| PG
    API --> R2
    API -->|enqueue job| PG
    WRK -->|poll SKIP LOCKED| PG
    WRK --> SBX
    WRK --> R2
    WRK --> AI
    WRK --> SRCH
    WRK --> GH
    API -->|streamed Learn/Ask| AI
```

### Why PostgreSQL + `pgvector` (and NOT Firestore / SQLite / Turso)
| Criterion | Firestore | SQLite (local) | Turso / libSQL (current dev) | **PostgreSQL + `pgvector`** |
| --- | --- | --- | --- | --- |
| Multi-device sync (phone + laptop) | Yes | No (single machine file) | Yes, but current adapter serializes ALL reads/writes under `write_lock` | **Yes — concurrent multi-device reads & writes** |
| Full-text + vector hybrid search (RRF) | Weak (no native FTS5/BM25 equivalent; extra search vendor needed) | Separate `items_fts` + `knowledge_fts` + Python linear cosine scan | No native full-text+vector pipeline | **Single engine: `tsvector` + GIN + `pgvector` HNSW in SQL** |
| Atomic micro-unit spend ledger (`CHECK (reserved+spent<=cap)`) | Contended doc transactions, weak relational invariants | Single-writer `BEGIN IMMEDIATE` | `remote_commit_unknown` terminal stops; no erasure | **Strict ACID `CHECK` constraints, triggers, row locks** |
| Immutable revisions + FK cascades + triggers | App-code enforced only (no DB triggers/FKs) | Good | Partial/strict round-trip caps | **Native triggers, FKs, strict types** |
| Future multi-user isolation | Complex security rules | Separate DB file per user | Provisioning overhead | **Native Row-Level Security (RLS)** |
| Durable background job queue | Requires separate queue | In-memory daemon threads | Not suitable | **`FOR UPDATE SKIP LOCKED` job table (zero Redis needed)** |
| Migration/portability if open-sourced | Vendor lock-in | Local-only | Niche libSQL lock-in | **Universal standard (Docker / Supabase / Neon / self-host)** |

### Hosting & Access Tradeoff Note (Cloudflare Tunnel)
- **Mode A (₹0/month — Home Laptop + Cloudflare Tunnel):** Run Docker Compose (`postgres` + `api` + `worker` + `web` + `cloudflared`). Protect the hostname with **Cloudflare Access** (allow-list only your email/OTP/passkey). *Limitation:* Phone cannot reach the app when your laptop is asleep or powered off.
- **Mode B (Recommended when ready for 24/7 phone access):** Run the exact same Docker Compose (or managed Postgres + R2) on an always-on low-cost VPS with `cloudflared` + Cloudflare Access. Zero code change required.
- **Never** expose port `8000` (FastAPI) or port `5432` (PostgreSQL) directly to the public internet.

### Authentication & Multi-Tenant Design
1. **Replace single-use `launch_token` deadlock** with dual-mode auth configured by `CHITRAGUPTA_AUTH_MODE`:
   - `cloudflare_access` (private personal mode): Validate the Cloudflare Access JWT header (`Cf-Access-Jwt-Assertion`) against team JWKS (`iss`, `aud`, `exp`, email allow-list) OR fall back to an app-issued **passkey/password + rotating HttpOnly session cookie** stored in PostgreSQL (`sessions` table, revocable, idle + absolute expiry, sliding refresh — **no server restart ever required**).
   - `local` (offline desktop dev mode): Standard session login stored in DB, plus a CLI helper `chitragupta auth mint-session` / rotating short-lived token endpoint over local admin socket if needed — never clearing the sole launch credential permanently.
   - `oidc_multi_user` (future open-source / public mode): Standard OAuth/OIDC/email magic link creating isolated `owners` rows (`owner_id` UUID).
2. **Cookie & CSRF policy:** `HttpOnly; Secure` (in HTTPS prod); `SameSite=Lax` (for clean top-level mobile navigation + Share/link redirects); strict `Origin`/`Fetch-Metadata` checks + `X-CSRF-Token` on all mutating endpoints.
3. **Database RLS enforcement (mandatory):** On every request and worker job, open a transaction and execute:
   ```sql
   SELECT set_config('app.current_owner_id', $1, true);
   ```
   Every tenant table enables `ALTER TABLE ... ENABLE ROW LEVEL SECURITY; FORCE ROW LEVEL SECURITY;` with policy `USING (owner_id = current_setting('app.current_owner_id', true)::uuid)`. The app database role MUST NOT be a superuser or `BYPASSRLS` role.
4. **Update `SecurityMiddleware` & Next.js proxy:**
   - Remove hard-coded `127.0.0.1`-only TCP rejection when `CHITRAGUPTA_TRUST_PROXY=true` (verify traffic arrives only from the internal Docker network / trusted proxy subnet and validate configured `ALLOWED_HOSTS` strictly).
   - Keep FastAPI bound only to the private Compose network (`web` proxies `/api/*` → `http://api:8000` configured via `CHITRAGUPTA_API_ORIGIN`, allowing internal hostname in Docker mode instead of strictly `http://127.0.0.1:<port>`).

---

## 3. PostgreSQL + `pgvector` Target Schema Blueprint

Replace fragmented SQLite migrations (`0001`–`0016` + 12 lettered patches + retired `0003d_plans`) with clean, consolidated v2 Alembic/SQL migrations targeting PostgreSQL 16+ with `pgvector` and `pg_trgm`:

### 3.1 Core Identity & Auth
- `owners(id uuid pk, email text unique, display_name text, auth_subject text unique, monthly_ai_cap_micros bigint default 100000000, created_at timestamptz)` *(note: confirm currency unit scaling across code — e.g., `1 INR = 1_000_000 micros`, so ₹100 = `100_000_000 micros`; keep integer arithmetic everywhere).*
- `sessions(id uuid pk, owner_id uuid fk, token_hash bytea unique, csrf_token text, device_label text, expires_at timestamptz, idle_expires_at timestamptz, revoked_at timestamptz, created_at timestamptz)`

### 3.2 Unified Library Items & Immutable Revisions
- `items(id uuid pk, owner_id uuid fk, kind text check (kind in ('x_bookmark','github_repo','web_article','pdf','note')), external_key text, url text, canonical_url text, author_label text, user_title text, published_at timestamptz, archived_at timestamptz, removed_at timestamptz, current_revision_id uuid, unique(owner_id, kind, external_key))`
- `item_revisions(id uuid pk, owner_id uuid fk, item_id uuid fk, content_digest text, title text, body_text text, raw_meta jsonb, media_summary jsonb, created_at timestamptz)` — **DB trigger forbids `UPDATE` and `DELETE`** (except explicit owner erasure cascade).
- `item_observations(...)`, `import_runs(...)`, `import_records(...)` — preserve XUtil deduplication/promotion/conflict/quarantine semantics (`planning.py`).
- `item_annotations(id uuid pk, owner_id uuid fk, item_id uuid fk, private_note text, intent text, updated_at timestamptz)` — **NEVER indexed into search or sent to Ask/Knowledge.**
- `github_repos`, `github_repo_revisions`, `github_trees`, `github_file_reads`, `github_sync_runs` — scoped by `owner_id`.

### 3.3 Minimal, Privacy-Safe Media Assets
- `media_assets(id uuid pk, owner_id uuid fk, item_id uuid fk, source_url_hash text, object_key text unique, kind text check (kind in ('thumbnail','image','pdf')), mime_type text, width int, height int, bytes int, sha256 text, status text, created_at timestamptz)`
- Storage rule: Store **only** essential display thumbnails/images compressed to WebP (e.g., max width 1280px thumbnail / 400px card preview) and explicitly saved PDFs. **Skip raw video files, decorative tracking pixels, and duplicate SHA-256 blobs.**
- Serve via authenticated `/api/v1/media/{asset_id}` (or short-lived signed R2 URL scoped to verified owner). Remove `pbs.twimg.com` from `next.config.ts` `images.remotePatterns` once local/R2 mirroring is active.

### 3.4 Unified Hybrid Search (Eliminates Dual `items_fts` + `knowledge_fts`)
- `search_documents(id uuid pk, owner_id uuid fk, source_kind text check (source_kind in ('post','readme','article','pdf','note','evidence','report','learn_answer','library_answer')), source_id uuid, revision_id uuid, item_id uuid null, chunk_index int, heading_path text, body_text text, tsv tsvector generated always as (to_tsvector('english', coalesce(heading_path,'') || ' ' || body_text)) stored, embedding vector(384), content_hash text, active bool default true, created_at timestamptz)`
  - Indexes: `GIN (tsv)`, `HNSW (embedding vector_cosine_ops)`, `(owner_id, source_kind, active)`.
  - Rule: Only current non-removed sources, saved research evidence, latest **accepted** report version, and completed answers are `active = true`. Private annotations, credentials, and memory are **never** inserted here.
  - **Optional local reranking:** Retrieve top-N hybrid candidates (SQL `ts_rank_cd` + `embedding <=> query_vec` fused via RRF), then run a small local CPU cross-encoder reranker over top 20–40 chunks **before** calling any paid AI provider.

### 3.5 Topics, Clustering (Scalable Beyond 2,000 Docs) & Knowledge Graph
- `topics(id uuid pk, owner_id uuid fk, parent_id uuid null, name text, aliases text[], centroid vector(384), item_count int, archived_at timestamptz)`
- `item_topics(owner_id uuid fk, item_id uuid fk, topic_id uuid fk, origin text check (origin in ('manual','ai','auto')), rejected bool default false, confidence real, primary key(owner_id, item_id, topic_id))` — preserve owner-wins precedence (`manual` never overwritten by `auto`/`ai`).
- `topic_clusters` (replaces BERTopic 2,000-doc full refit): Streaming/incremental **mini-batch centroid + neighbor clustering** over `item_vectors` in PostgreSQL (`pgvector` k-NN), supporting 5,000 → 100,000+ items with deterministic cluster IDs and zero 16M-char JSON stdin/stdout subprocess bloat. Keep heavy optional discovery jobs isolated inside the OS sandbox.
- `graph_concepts`, `graph_mentions` (with exact quote offsets), `graph_edges` (semantic + shared-concept + owner feedback), `knowledge_explanations` (input-fingerprinted cache so repeated opens cost ₹0).
- `save_briefs(owner_id, item_id, revision_id, opening_text, quickstart_text, attribution, created_at)` — deterministic ₹0 extraction.

### 3.6 Unified AI Gateway & Monthly Spend Ledger (Replaces Dual `learn_spend` + `budgets/reservations`)
- `ai_providers(id uuid pk, owner_id uuid fk, provider text check (provider in ('sarvam','openrouter','local')), enabled bool, config jsonb, encrypted_api_key bytea null)`
- `ai_budget_policies(owner_id uuid fk, period text check (period in ('monthly','daily')), feature text, cap_micros bigint, max_calls int, per_run_cap_micros bigint, primary key(owner_id, period, feature))`
  - Default global monthly policy: `feature = 'global'`, `period = 'monthly'`, `cap_micros = 100_000_000` (₹100/month), overridable anytime in Settings UI.
- `ai_spend_ledger(id uuid pk, owner_id uuid fk, billing_month date, feature text, run_id uuid, step text, provider text, model text, input_tokens int, output_tokens int, reserved_micros bigint, settled_micros bigint null, status text check (status in ('reserved','settled','uncertain','released')), idempotency_key text unique, created_at timestamptz, settled_at timestamptz)`
  - Triggers enforce: **no delete**, **settle once** (except explicit owner resolution of `uncertain` rows via audited admin action writing a reason!), and transactional balance check `SUM(coalesce(settled_micros, reserved_micros)) <= cap_micros` for `(owner_id, billing_month, feature)` and `'global'`.
- `ai_run_decisions` / `organize_decide_attempts(job_id uuid, item_id uuid, revision_id uuid, outcome text, primary key(job_id, item_id))` — **fixes in-memory decide-job forgetting!**

### 3.7 Durable Background Queue (Replaces In-Memory Daemon Threads)
- `background_jobs(id uuid pk, owner_id uuid fk, job_type text, idempotency_key text, payload jsonb, state text check (state in ('queued','leased','dispatching','retry_wait','completed','failed','uncertain','paused','cancelled')), attempts int default 0, max_attempts int default 3, fence_token bigint default 0, lease_until timestamptz, run_after timestamptz default now(), last_error_code text, created_at timestamptz, updated_at timestamptz)`
- Claim query uses `SELECT ... FROM background_jobs WHERE state IN ('queued','retry_wait') AND run_after <= now() ORDER BY created_at FOR UPDATE SKIP LOCKED LIMIT 1`.
- Graceful shutdown drains current step; expired leases after dispatch move to `uncertain` (never silently double-billed).
- Expose a clean owner recovery endpoint (`POST /api/v1/jobs/{id}/resolve`) for `uncertain` and `paused` runs so the owner can release holds, mark failed, or retry individually without wiping the library.

### 3.8 Conversations, One-Tap Research & Deferred Phase 3 Tables
- `conversations(id uuid pk, owner_id uuid fk, scope text check (scope in ('learn','ask','tutor')), item_id uuid null, title text, created_at timestamptz)` + `messages(...)` + `message_context(...)` + `answer_citation_checks(...)`.
- `research_sessions(id uuid pk, owner_id uuid fk, question text, status text, max_cost_micros bigint, selected_source_ids uuid[], auto_approved bool default true, created_at timestamptz)` + `research_evidence(...)` + `research_reports(...)` (append-only versioned, immutable quotes) + `web_search_usage(owner_id, period, count)`.
- Keep optional Phase 3 tables (`study_cards`, `lessons`, `tutor_turns`, `memory_entries`, `research_drafts`) isolated behind feature flags (`feature_flags` column on `owners`, off by default in MVP).

---

## 4. Stretching ₹100 / Month AI Budget (Optimization Playbook)

| Layer | Strategy | AI Cost |
| --- | --- | --- |
| Embeddings | Local `BAAI/bge-small-en-v1.5` (384-dim ONNX, offline, SHA-256 checked) | **₹0** |
| Topic placement | Local vector similarity against topic centroids + keyword rules; call AI only when owner explicitly taps **"Help sort tricky items"** | **₹0** (default) |
| Briefs & Key terms | Deterministic extractive opening + quick-start (`briefs.read`) + regex/exact-quote term extraction (`graph.extract`) | **₹0** |
| Learning path | Graph association scoring from owner `learning`/`known` marks | **₹0** |
| Hybrid retrieval + rerank | PostgreSQL `tsvector` + `pgvector` RRF + small local CPU cross-encoder reranker | **₹0** |
| Caching | Input-fingerprinted cache on explanations, connection classifications, and identical Ask queries (`item_revision_id` keyed) | **₹0** on hits |
| Empty Ask answers | Fail-closed relevance check returns `"Nothing saved in your library covers this."` without calling generator model | **₹0** |
| Paid routing | Hard pre-reserve cap + strict context truncation (top relevant chunks only, not full 60k-char posts) + OpenRouter plugin option to route lightweight tasks (e.g., classification/drafts/cards) to low-cost or zero-cost models while keeping Sarvam for primary synthesis | Controlled strictly under **₹100/month** |
| Visibility | Persistent subtle **Budget Pill** in UI header/profile (`₹18.40 / ₹100 used this month`) + pre-action cost hint (`~₹0.20–₹0.60`) + auto-downgrade warning at 80% & clean pause at 100% | Zero surprise bills |

---

## 5. UX Architecture — Desktop-First, Social-Media-Simple on Mobile

### 5.1 Responsive Navigation Shell
- **Desktop (`>= 768px`):** Calm left sidebar (`Home`, `Library`, `Ask`, `Review [badge]`, `Research`, `Map`, plus bottom `Quick Add +` and `Settings / Budget`), wide split-pane reading workspace (source left ~60ch, AI/citations right).
- **Mobile browser (`< 768px`):** Same exact URLs, zero clutter:
  - Fixed **5-tab bottom bar**: `Home` · `Ask` · `+ Add` · `Review [dot]` · `Settings` (tucks `Map`, `GitHub Sync`, `Limits & Health`, `Optional Study Tools`, `Backups`).
  - **Bottom sheets** (not hard page reloads) for citation highlights, topic pickers, and quick-add forms.
  - **Safe-area padding** (`env(safe-area-inset-bottom)`), minimum `44px` tap targets, light & dark themes, WCAG AA contrast, zero inline runtime styles (CSP compliant).

### 5.2 Core End-to-End User Flows
1. **Home Feed (`/`)** — Vertical, airy feed cards combining X bookmarks, GitHub repos, web articles, PDFs, and notes. Shows clean WebP thumbnail (if saved), crisp title, 1–2 line Brief summary, source chip, and two buttons: **Open** and **Ask/Learn**. Swipeable horizontal topic/type filter pills at top.
2. **Quick Add (`+`)** — One modal/sheet with 4 tabs: **Paste URL** (article/PDF extracted safely in background), **Quick Note**, **Upload X Export**, and **GitHub Stars Sync status**.
3. **Review Inbox (`/review`)** — Card-by-card triage (single card focus on mobile, keyboard `j/k/1/2/3/x` on desktop). Shows 3 suggested topic pills + Skip + Custom Topic. Tapping immediately files and advances.
4. **Ask & Learn (`/ask`, `/items/[id]`)** — Clean chat bubbles with live streaming progress (`Finding passages → Checking relevance → Drafting → Verifying quotes`).
   - Clicking `[L1]` / `[S1]` citation chips **scrolls & highlights the exact verbatim sentence** in the split pane (desktop) or opens a slide-up **Quote Sheet** (mobile).
   - If `"Nothing saved in your library covers this."` appears (₹0), render one primary button: **"Research this online"** pre-filled with the exact question.
5. **One-Tap Web Research (`/research`)** —
   - User enters a question (optionally attaching up to 8 saved library items as background reading — **now explicitly wired into planner & writer prompts**!).
   - One single button: **"Research this (≤ ₹1.50)"**.
   - **Behind the scenes (100% automatic safety):** SSRF/DNS pinning (reject non-global IPs), TLS >= 1.2, strict redirect validation (follow up to 3 verified HTTPS hops automatically instead of asking the user), social-host filter, Tavily quota guard (40/day, 800/month), arXiv 3.1 s spacing, OS-isolated HTML/PDF extractor, verbatim quote enforcement (`8–600` chars), citation verification.
   - Report renders with **"In short"** expanded and **"Explained"**, **"Findings & verified quotes"**, and **"Skipped pages"** as clean collapsibles. Accepted version is auto-indexed into Search.
6. **Knowledge Map (`/map`)** — Explicit top toggle: **`Cards`** (default on mobile: semantic connection cards using `links.py` embeddings + topics + feedback buttons) | **`Concept Web`** (full interactive graph — no longer hidden behind `?concept=` URL parameter!).
7. **Unified Limits & Health (`/settings/health`)** — Shows monthly AI spend (`₹X / ₹100`), Tavily quota (`daily / 40`, `monthly / 800`), GitHub sync status & rate limit, sandbox self-test status (AppContainer/seccomp), database & backup health, stuck/paused job resolver, and Sarvam/OpenRouter toggles.

### 5.3 Deferred / Optional Learning Tools (Plain-English Roles, Hidden Behind Feature Flag)
Keep hidden under `Settings → Optional Learning Tools` until core Home + Review + Ask + Research + Map feel effortless:
- **Cards:** Auto-generated flashcards/cheat-sheet summaries for each saved item (4 short blocks max, tied to exact quotes).
- **Lessons:** Guided mini-course combining 1–8 saved items on one topic.
- **Tutor:** Interactive chat teacher on a lesson (`Explain simply`, `Show example`, `Go deeper`, `Practice`).
- **Memory:** Opt-in interest profile learned from tutor activity (off by default; inspect/delete anytime).
- **Drafts:** Rough research summary proposals built strictly from saved evidence (never auto-published).

---

## 6. Complete Audit-to-Fix Mapping Table

| # | Phase 1 Audit Issue | Root Cause in Current Code | Exact Fix in v2 Build | Milestone |
| --- | --- | --- | --- | --- |
| 1 | Re-sign-in deadlock | Single-use `launch_token = None`, no reissue | DB-backed `sessions` table + Cloudflare Access JWT / passkey login + silent refresh; zero restarts | M1 |
| 2 | Non-persistent decide-job progress | Tried-item set in Python memory | Persist `organize_decide_attempts` table keyed by `(job_id, item_id)` | M2 |
| 3 | Unresolvable `approval_paused` / `uncertain` holds | No API/UI resolution action | Add `POST /api/v1/jobs/{id}/resolve` (`release_hold` / `mark_failed` / `retry`) + Settings UI panel | M2 |
| 4 | Research ignores attached `K`-sources in prompts | `PLAN_INSTRUCTIONS` & `WRITE_INSTRUCTIONS` omit `K` refs | Explicitly document `K1..K8` background-only role (steer search, never cite directly; cite only fetched web evidence) | M1 |
| 5 | Swallowed `learn_training_unconfirmed` error | Missing from `organize/runner.KNOWN_ERRORS` | Add to `KNOWN_ERRORS` + audit all feature runner error allow-lists | M1 |
| 6 | OpenAPI `ErrorCode` drift | Missing `web_search_not_configured`, `web_search_key_invalid` | Add both + add CI test asserting `ErrorCode == set(errors.STATUS.keys())` | M1 |
| 7 | CLI `import --commit` silently migrates | Contradicts `serve` verify-only rule | Align: require explicit `migrate` step OR create automated backup before migrating | M1 |
| 8 | Stale docstring in `research/sessions.py` | Says no search adapter configured | Update docstring to match live `search.py` / `investigate.py` | M1 |
| 9 | Dead components `TeachMe`, `SourceSelector` | Unused in `web/src` | Delete (or wire cleanly if selected into deferred Learning module) | M1 |
| 10 | **CRITICAL:** Unisolated `knowledge/engine_worker.py` | No OS sandbox; processes ≤16M chars | Wrap heavy clustering/discovery worker in AppContainer (Win) / seccomp (Linux) **and** replace BERTopic 2k-doc full-refit with incremental `pgvector` clustering | M2/M3 |
| 11 | **HIGH:** Split `safeHref` sanitizers | `safe-href.ts` (`https:`) vs `format.ts` (`http:`+`https:`) | Unify into single strict `safe-href.ts` with unit tests; show legacy `http:` bookmarks as copyable text or explicit warning | M1 |
| 12 | **HIGH:** OpenRouter stuck `PINNED_ROUTE = None` | Unverified route + HTTP call outside sandbox | Build configurable `ai_providers` registry + policy guard; keep SSRF/redirect/timeout/no-retry protections and optional strict zero-data route toggle | M3 |
| 13 | Ungraceful daemon thread shutdown | Only `github` & `research_ai` stopped on shutdown | Replace daemon threads with dedicated worker process pulling from Postgres `background_jobs` (`SKIP LOCKED`) with graceful SIGTERM drain | M2 |
| 14 | Loopback-only middleware blocks mobile | Hard-coded `127.0.0.1` + `CHITRAGUPTA_API_ORIGIN` | Add `CHITRAGUPTA_TRUST_PROXY` + `ALLOWED_HOSTS` + Docker internal proxy (`http://api:8000`) + Cloudflare Access JWT | M2 |
| 15 | External media hotlinking (`pbs.twimg.com`) | No local/cloud media cache | Download needed images during ingest, re-encode WebP thumbnails, store in R2, serve auth-gated `/api/v1/media/{id}`; drop `pbs.twimg.com` allow-list | M3 |
| 16 | Protocol / body-size mismatches | `fetch.py` allows `http:` vs `search.py` `https:`; `65536` vs `256 KiB` body cap | Enforce explicit policy constants from one shared settings module; upgrade `http:` only when validated & safely flagged | M1 |
| 17 | Dual search indexes (`items_fts` vs `knowledge_fts`) | Separate SQLite FTS5 tables + app-code sync | Unify into single PostgreSQL `search_documents` (`tsvector` + `pgvector` HNSW) | M2 |
| 18 | Dual spend ledgers (`learn_spend` vs Phase 3 `budgets`) | Separate migrations `0003` vs `0004/0009` | Unify into single `ai_spend_ledger` + monthly `ai_budget_policies` (`₹100/month` default) | M2 |
| 19 | `npm run dev` stuck on `MockApiClient` | Hard-coded check on `NODE_ENV` | Opt-in env flag (`NEXT_PUBLIC_USE_REAL_API=true` in dev) while keeping prod bundle scan ensuring mocks never ship | M1 |
| 20 | Hidden Concept Graph (`?concept=`) | Conditional render in `/knowledge` | Explicit `Cards | Concept Web` toggle with legend, filters & mobile card default | M4 |
| 21 | Inconsistent `related()` vs `links.py` | `related()` ignores embeddings/FTS | Route all related recommendations through unified `pgvector` + topic + graph ranker | M4 |
| 22 | Thin Dashboard (`dashboard()`) | Static shelves, no briefs/feed | Upgrade Home to brief-powered scrollable feed with swipeable filters + quick actions | M4 |
| 23 | Tedious Research approvals on mobile | Per-URL/per-redirect manual approval | One-tap `"Research this (≤ ₹1.50)"` with automatic DNS-pinned SSRF, validated `<= 3` redirects, and sandboxed extraction | M4 |
| 24 | Missing reranker after hybrid RRF | No cross-encoder over top RRF candidates | Add small local CPU ONNX cross-encoder reranker over top 20–40 candidates before Prism/Sarvam | M3 |
| 25 | `next` 120s proxy timeout vs long streams | Unknown idle vs total timeout behavior | Stream SSE/NDJSON with explicit keep-alive pings (every 5s) + separate idle timeout vs total cap + reconnectable cursor | M4 |
| 26 | CSP blocks inline styles in prod | `src/proxy.ts` strict nonce CSP | Ensure UI components, charts, and animations use pure CSS classes / nonce-safe styling; verify in Playwright prod build | M4 |

---

## 7. Phased Implementation Plan for Claude Code

Execute milestones sequentially. Do **not** skip verification gates between milestones.

### Milestone 1 — Quick Fixes & Hygiene on Current Repo (Zero Schema Break)
**Goal:** Eliminate immediate drift, bugs, security inconsistencies, and dev friction before migrating storage.
1. Merge `safeHref` into single strict `src/lib/safe-href.ts`; update `item-panels.tsx`; add unit tests (`javascript:`, `data:`, `vbscript:`, `//evil.com`, control chars, legacy `http:`).
2. Add `web_search_not_configured` and `web_search_key_invalid` to `api/schemas.ErrorCode`; re-export `web/openapi.json` → `schema.gen.ts`; add CI unit test asserting `set(ErrorCode) == set(errors.STATUS)`.
3. Add `learn_training_unconfirmed` to `organize/runner.KNOWN_ERRORS`.
4. Update `research/investigate.py` `PLAN_INSTRUCTIONS` and `WRITE_INSTRUCTIONS` to instruct how `selected_library_sources` (`K1..K8`) guide searches without substituting for fetched evidence citations.
5. Update stale docstring in `research/sessions.py`.
6. Align CLI `import --commit` with `verify()` / backup-first policy.
7. Delete unused `TeachMe` and `SourceSelector` (verify with grep across `web/src` first).
8. Add opt-in dev flag allowing `npm run dev` to hit live FastAPI without breaking prod bundle-scan check.
9. Reconcile `65536` vs `256 KiB` body limit in `SecurityMiddleware` / `contracts.Limits`.
- **Gate:** Full offline Python test suite + `web` lint/typecheck/build/bundle-scan/OpenAPI drift check pass.

### Milestone 2 — PostgreSQL + `pgvector`, RLS, Unified Ledger, Auth & Durable Worker
**Goal:** Multi-device cloud DB, tenant isolation, no restart sign-ins, zero daemon thread fragility.
1. Add `postgres` (`pgvector/pgvector:pg16`), `api`, `worker`, `web`, and optional `cloudflared` profile to `compose.yaml`.
2. Create consolidated SQL migration set implementing Section 3 schema **with `FORCE ROW LEVEL SECURITY`**, immutable revision triggers, `ai_spend_ledger` triggers (monthly ₹100 default, no-delete, settle-once, explicit uncertain resolution), `organize_decide_attempts`, and `background_jobs` (`SKIP LOCKED`).
3. Write a one-shot verified migration script `scripts/migrate_sqlite_to_pg.py` (reads existing SQLite library read-only, copies items/revisions/annotations/topics/GitHub repos/evidence/reports/answers, verifies row counts + SHA-256 digests). Keep old SQLite file untouched as cold backup.
4. Implement Repository abstraction over Postgres (`psycopg` v3 async or sync pooled + `SET LOCAL app.current_owner_id`) and remove Turso dev code once parity passes.
5. Replace single-use `launch_token` with DB-backed `sessions` + Cloudflare Access JWT verification (`CHITRAGUPTA_AUTH_MODE=cloudflare_access|local|oidc`) + non-restart refresh.
6. Update `SecurityMiddleware` (`CHITRAGUPTA_TRUST_PROXY`, `ALLOWED_HOSTS`, internal Docker proxy `http://api:8000`, `SameSite=Lax`).
7. Move `organize`, `github-sync`, `index`, `graph`, `media`, and `investigate` off daemon threads into dedicated `worker` process polling `background_jobs`. Add `POST /api/v1/jobs/{id}/resolve`.
8. Write **automated RLS cross-tenant isolation tests**: create Owner A and Owner B, assert Owner B gets 0 rows / 404 on every endpoint, search query, vector query, media fetch, and job status check.
- **Gate:** SQLite→PG parity verified + RLS isolation tests pass + killing/restarting `worker` or `api` never double-charges or loses jobs.

### Milestone 3 — R2 Media Storage, Unified AI Gateway, Scalable Clustering, Reranker & Sandbox Parity
**Goal:** Handle 5,000+ bookmarks/year cleanly, plug in OpenRouter alongside Sarvam, eliminate BERTopic ceiling & `engine_worker.py` isolation gap, cache needed images.
1. Add S3/R2 storage adapter (`media/store.py`) + image compression pipeline (WebP thumbnail + bounded display size, SHA-256 dedupe, skip videos/tracking pixels). Serve via auth-gated `/api/v1/media/{id}`; remove `pbs.twimg.com` from `next.config.ts`.
2. Add single-URL **Web Article / PDF Saver** + **Quick Note** endpoints reusing `research/fetch.py` + sandboxed `extract_worker.py`.
3. Replace BERTopic 2,000-doc full-refit with incremental `pgvector` centroid/k-NN clustering in Python; wrap any remaining heavy parser/discovery worker in the **existing AppContainer (Windows) / seccomp (Linux) sandbox**. Hash-lock all worker dependencies.
4. Add lightweight local CPU ONNX cross-encoder reranker over top 20–40 hybrid (`tsvector` + `pgvector`) RRF candidates before calling Prism/Sarvam.
5. Refactor AI calls behind `ai/gateway.py` supporting `sarvam` (default) and `openrouter` (configurable model/routing/zero-data policy per owner, no longer hard-locked to `PINNED_ROUTE = None`), all routed through monthly `ai_spend_ledger`.
6. Build golden retrieval evaluation script (`tests/eval_retrieval.py`) measuring Recall@10, MRR, and `"Nothing saved"` precision before finalizing similarity thresholds.
- **Gate:** Load test with 10,000 synthetic bookmarks (no 2,000-doc ceiling failure, fast sub-second hybrid search) + sandbox self-test green + R2 auth isolation verified.

### Milestone 4 — Desktop-First + Mobile-Simple UX & One-Tap Research
**Goal:** Social-media-simple experience across laptop and mobile browsers.
1. Responsive shell: Desktop left sidebar (`>= 768px`), mobile 5-tab bottom bar (`< 768px`), slide-up bottom sheets, `env(safe-area-inset-bottom)`, `44px` tap targets, Web App Manifest (`manifest.webmanifest`) for home-screen install.
2. Redesign `/` Home into clean vertical Brief + WebP thumbnail feed with horizontal filter pills.
3. Add Quick Add (`+`) sheet (Paste URL, Note, X Export, GitHub status).
4. Streamline `/review` into single-card swipe/tap triage with 3 topic pills & desktop keyboard shortcuts (`j/k/1/2/3/x`).
5. Upgrade `/ask` & `/items/[id]`: split-pane reading on desktop, Quote bottom sheet on mobile, live multi-stage streaming indicator, click-to-highlight verbatim quotes, and one-click **"Research this online"** CTA on ₹0 empty Ask results.
6. Upgrade `/research` to **one-tap `"Research this (≤ ₹1.50)"`** flow (automatic validated redirects `<= 3` hops, automatic sandboxed extraction, collapsible report sections, `K1..K8` background context clearly labelled).
7. Add `/map` explicit **`Cards | Concept Web`** toggle; unify `related()` onto semantic `pgvector` + topic + graph ranking.
8. Add `/settings/health` unified Limits & Health page (₹100 monthly spend bar, Tavily daily/monthly, GitHub sync, sandbox status, stuck-job resolver, provider keys, optional Phase 3 feature flags).
9. Fix streaming proxy keep-alive pings & verify zero CSP inline-style violations across desktop + mobile viewports in Playwright.
- **Gate:** Playwright E2E across `390x844` mobile & `1440x900` desktop, light + dark themes, zero console/CSP errors, full Ask → Research → Index → Read round-trip green.

---

## 8. Paste-Ready Prompt to Kick Off Claude Code

```text
Read CHITRAGUPTA_V2_ARCHITECTURE_AND_CLAUDE_CODE_SPEC.md completely.
Before editing any file:
1. Inspect the live repo and verify every item listed under Milestone 1 (report any mismatch between the spec and actual code instead of guessing).
2. Confirm all existing Python tests and web checks pass baseline (or list pre-existing failures).
3. Propose your minimal file-by-file plan for Milestone 1 ONLY.
4. Wait for my approval before starting Milestone 2 (PostgreSQL + pgvector migration).
Do NOT remove or weaken: source immutability, owner isolation, verbatim quote checks, DNS-pinning/SSRF guards, OS-isolated extractors, or reserve/settle-once spend accounting.
```
