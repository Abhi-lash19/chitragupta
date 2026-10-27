# Chitragupta — Consolidated Phase 3 Product & Architecture Specification

**Document status:** Expanded 3A–3D programme **approved (D-64)**; **implementation separately gated**

**Consolidated:** 27 October 2026  
**Applies to:** Approved expanded Phase 3 programme (3A–3D)

**Next gate (D-67):** One comprehensive 3A–3D implementation plan, one owner review/approval, then continuous autonomous execution through its milestones. No plan is created or approved by this workflow update.

> **Read this first:** Chitragupta is a **private personal knowledge, learning and research tool**, not a public SaaS or an unrestricted autonomous agent. This document tells the implementation team **what the owner wants and which architecture boundaries have been agreed**. It does not assert that the listed features, integrations or evaluations are implemented. It does not authorize Phase 3 coding, dependency installation, a live API call, a database migration, deployment, or a new phase.

## 1. Authority, baseline and change record

**Owner alignment decisions (2026-10-27, D-63–D-66):** Phase 2 is closed using D-62 evidence and accepted operating limits. The expanded programme is approved, amending the former exclusion of guided learning, controlled research and planning; no implementation milestone is authorized by this document. Bounded task-scoped `chitragupta-dev` access follows AGENTS.md, and both agents work autonomously within explicitly authorized milestones. The current documentation-only task accesses no DB and implements no features. Original P3-01–P3-06 and Phase 4 remain intact; historical assertions below are not fresh test evidence.

**Workflow amendment D-67:** The owner now requires one comprehensive plan spanning 3A–3D and one approval, followed by autonomous execution through all included milestones. That plan must make acceptance, evaluation/selection criteria, approved dependency pins/install procedures and bounded Dev tasks concrete. Agents handle ordinary technical decisions, approved dependencies, testing, repairs, self-review and progress updates; milestone evidence is not another owner approval gate. Stop conditions are defined in AGENTS.md. D-63–D-66 remain historical decisions; this amendment changes the approval cadence, not product/security scope or Phase 4. The current task authorizes workflow documents and narrowly tested local permission hooks only.

### 1.1 Source of truth and precedence

Codex must read **current repository** `AGENTS.md`, `README.md`, `docs/decisions-and-progress.md`, `docs/mvp1-foundation.md`, `docs/data-and-ingestion.md`, `docs/phase2-plan.md`, relevant code/migrations/tests and the repository-local review skill when applicable. This specification supplies the **newly approved product requirements and architecture direction**; the existing repo documents supply **implementation reality, phase gates and critical pre-existing contracts**. If they conflict, identify the exact conflict and seek an explicit owner-approved amendment; never silently erase an existing invariant.

Source lineage:

- **26 October product handover:** `chitragupta-phase3-product-requirements-and-architecture-handover(1).md` (original expanded 3A–3D product proposal, not necessarily present in repo).
- **27 October conversation decisions:** A, B1–B5, C1–C4, D1–D4 architecture discussion and owner approvals; this document consolidates them for Codex.
- **Original repository Phase 3:** budgeted automatic categorization and short evidence-aware cards, migration `0003` and acceptance checks **P3-01 to P3-06**. These remain mandatory and are *not replaced* by the expansion.
- **Repository snapshot referenced in handover:** GitHub `main` commit `b38a4db645bc9b256bf9f6f3d5a0d59dc25db120` on 26 October; **not evidence of the current local working tree**. The read-only assessment found D-62 self-review PASS with formal closure pending; owner decision D-63 now closes that gate without claiming a new run. The specification was committed at `65f9004`; always inspect current Git state.

**Important later amendment — B4/B5 personalization:** The 26 October handover discouraged automatic persistent skills/personality profiles. The owner subsequently **approved automatic extraction of useful interests, learning preferences and recurring goals**, with inspectable, revisable memory. The approved B5 boundary still **does not allow silently inferring sensitive beliefs, political affiliation, religion, health, or personality traits from bookmarked material**. Explicitly user-provided sensitive preferences may be handled only under appropriate opt-in/disclosure controls. This amended requirement supersedes the earlier blanket restriction for **non-sensitive** inferred memory.

### 1.2 Evidence and authorization labels

| Label | Meaning |
| --- | --- |
| **Approved product behavior** | The owner has approved what Chitragupta should do; **not** permission to implement or call external services. |
| **Approved architecture direction** | The intended boundary/design is chosen; actual library compatibility and code changes may remain unverified. |
| **Preferred candidate** | A researched option, not a selected, installed or proven dependency. |
| **Evaluation pending** | A small targeted comparison or security/integration check is still necessary. |
| **Existing (historically reported)** | Appears in source docs/earlier repo snapshot; Codex must confirm it locally. |
| **Proposed milestone** | An implementation sequence for owner consideration; no coding authority by itself. |

### 1.3 Compact architecture decision register

| Discussion | Approved direction | Still requires proof/selection |
| --- | --- | --- |
| **A — Provider & security** | Sarvam 105B primary candidate, Groq secondary; single explicit provider interface, strict validation, isolated execution and disclosure controls. | PydanticAI vs any-llm, exact endpoints, current pricing/privacy, dependency isolation. |
| **B1 — Retrieval** | Retain FTS5; add semantic retrieval only if beneficial. | FastEmbed quality, hybrid ranking and Turso/local vector compatibility. |
| **B2 — Organize** | Six broad categories, editable granular topics, separate intents, multi-membership, manual overrides; honest related-item suggestions. | Minimum additive data/index plan. |
| **B3 — Lesson context** | Selected source first; other sources require explicit selection; bounded context and honest source-vs-explanation labels. | Context-builder implementation details. |
| **B4 — Tutor & memory foundation** | Resumable versioned lessons, section progress, conversation history, reuse-first workflow tools; automatic non-sensitive personalization added by owner. | PydanticAI, LangGraph/Pydantic Graph and Mem0 integration roles. |
| **B5 — Memory controls** | Observed/inferred/confirmed memories, automatic useful interest/preference/goal extraction, user correction/clear/disclosure controls, no silent sensitive profiling. | Retention/expiry heuristics, detailed schema and safe model-sharing policy. |
| **C1/C2 — Discovery/fetch** | User-initiated research, exact-URL access approval, separate provider disclosure, safe fetch, reuse HTTPX/Trafilatura. | Search provider and SSRF helper; focused security check. |
| **C3 — Evidence** | Immutable examined-source records, deterministic citation identity checks, four qualified outcomes and source-vs-fact distinction. | Semantic-support evaluation and detailed data contracts. |
| **C4 — Sessions/reports** | Durable research sessions, versioned reports, pause/resume and human draft/accept/revise. | Workflow framework and persistence compatibility. |
| **D1/D3 — Cost/jobs** | Finite daily/batch/research budgets, idempotent jobs, safe retry/uncertainty, one worker initially, X sync deferred. | Exact caps/prices, runner interfaces and any live policy. |
| **D2 — Evaluation** | Focused E1–E5 checks; no redundant generic technology bake-off. | Actual measured results and predeclared pass criteria. |
| **D4 — Operations** | Local-first, isolated AI worker, pinned/audited dependencies, safe logs, recoverability; Phase 4 preserved. | Isolation implementation and tested backup/restore at the correct gate. |

## 2. The product and the user's real workflow

### 2.1 Why this exists

The owner saves useful X posts and links about software engineering, AI, science, public policy, business, economics, careers and other subjects. Over time, saving is easy but **finding, understanding, checking, connecting and applying** the material becomes hard. A post can be incomplete, misleading, metadata-only or a pointer to a paper/video/repository. The owner does not want to read every saved post manually, nor supervise every token of an AI-generated workflow.

**Product journey: Capture → Organize → Understand → Verify → Connect → Apply.**

The initial source is the existing private XUtil JSON bookmark import. The architecture is **source-independent** so that future authorized X API, Reddit, YouTube, GitHub, web-link and other adapters can reuse normalized source identities and provenance. **No additional integration, scraping or API subscription is approved now.** A saved URL does not mean that its destination was fetched.

### 2.2 End-to-end personal use cases

1. **Find a forgotten idea.** Search for an exact library/tool name or ask about a concept. Browse stable categories/topics, see related older posts with an intelligible *why related*, and open the original source.
2. **Understand a technical post.** Open a bookmark about distributed-system retries. See a short source-grounded card; click **Teach Me** for an explanation in simple language, sections, examples and optional questions. Resume from the same section a week later.
3. **Learn from several posts.** Select a topic or one anchor post. Chitragupta **suggests** additional saved sources, but includes them in a deeper lesson only after the user selects them. Conflicts and missing source text remain visible.
4. **Learn the user's preferences.** Over multiple interactions, Chitragupta may infer that short explanations and Python/AWS examples are useful, or that AI agents recur as an interest. It records **observed / inferred / explicitly confirmed** states, links to supporting activity, and lets the user correct, disable or delete them. It does not treat a saved political post as a statement of personal ideology.
5. **Verify a claim.** Select an X claim such as “a database is 70% faster.” Chitragupta proposes the research question and specific external sources. The user authorizes exact URLs; a restricted fetcher reads only those resources. The answer separates the vendor's assertion, measured evidence, independent corroboration and remaining uncertainty.
6. **Continue an investigation.** Return to a paused research session, approve new sources, produce **report v2** without overwriting accepted report v1, and see which findings changed.
7. **Connect and apply.** Notice a connection between saved posts about agents, inference costs and workflow safety. Start an explicit brainstorming session, explore opportunities/trade-offs, then create an **editable** experiment or action plan. Chitragupta does **not** execute purchases, deploy systems or contact people.

**Experience principle:** The app should do ordinary bookkeeping automatically within an approved policy; the user controls costly, external, sensitive and consequential steps. Keep the existing fast Library/Search experience working.

## 3. Non-negotiable product and security rules

1. **Preserve sources.** Original observations/revisions are immutable and attributable. Do not overwrite source facts with model output. Retain valid metadata-only items, showing what information is missing.
2. **Source claims are not verified facts.** Distinguish imported assertions, model explanation/inference, externally examined evidence, and the human-reviewed conclusion. Do not invent citations, certainty or material that was never examined.
3. **User actions win.** Manual topics/categories/intents, notes, explicit clears, corrections, preferences and report review decisions override AI suggestions. Never silently restore a rejected memory or label.
4. **Selected context, not whole-library disclosure.** Lessons start with the selected post/revision; deeper context is explicitly selected. Model inputs must be bounded and minimized. Automatically inferred memory can influence answers only under the user-selected permission policy.
5. **External access is gated.** Search-query disclosure, exact external resource fetching, model-provider disclosure and saving structured outputs are distinct permissions. No agent may widen them autonomously.
6. **Durability with honest status.** Pending, paused, cancelled, failed, uncertain, limited-context, stale and completed are different conditions. A crash or timeout must not pretend work finished.
7. **Finite cost.** No model calls by default until explicit provider/data-sharing and finite budget approval; no hidden provider switch, spending increase or retry of an uncertain billable request.
8. **Models cannot administer the app.** Restricted read-only inputs; no direct SQL, filesystem, credentials, arbitrary shell, write tools, unrestricted browser or network. Validate model outputs; the application performs deterministic authorized writes.
9. **One-owner product; owner-safe implementation.** Keep owner-scoped data contracts and adversarial two-owner tests. Do not remove protections merely because the first UI user is one person.
10. **Respect phases.** Original Phase 3 acceptance remains; D-64 approves the expanded 3A–3D programme amendment, while bounded implementation milestones still require explicit approval. Existing Phase 4 remote access/backup/restore/erasure/deployment gates are not silently absorbed into Phase 3. New features must honor local deletion and late-result refusal when introduced; full operational erasure/restore acceptance remains Phase 4.

## 4. Stage 3A — Organize, Cards and Discover (implementation gated)

**Owner-approved outcome:** A hybrid knowledge dashboard + broad category/topic navigation + the existing Library/Search. Short cards and suitable category suggestions can be processed automatically **only under an approved finite AI policy**. Connections are initially lightweight and evidence-linked.

### 4.1 Library, category and topic experience

- Preserve current import, item detail, search, filtering, notes, manual triage and links to original posts. Add a Home/Knowledge Dashboard rather than replacing the Library.
- Initial **six broad categories approved in B2:** **Technology; Science; Business & Economics; Politics & Policy; Career & Learning; Other.** Stable identifiers, editable/multiple memberships, no forced single category. Topics are more detailed and user-editable (for example AI Agents, Database Reliability or Energy Policy); an item may have multiple topics.
- **Intent is separate:** Learn, Research, Try, Opportunity, Reference, or unset. Inbox/in-progress/archived-type workflow state is separate again.
- AI outputs are **suggestions**; effective labels must honor user choices and deliberate clears. Topic/category edits do not change the imported source.
- Dashboard shelves may show recent items, categories, topics, related clusters and worth-revisiting sources **only where supported**. No artificial recommendations to fill empty UI sections.

### 4.2 Routine automatic short card

The existing Phase 3 product contract is the baseline: one controlled `learn_bookmark` operation may return **categorization + short evidence-aware card** for the same owner/item/revision/policy rather than paying for two model calls. Cards explain the post, useful context and limits, with traceable source references. The existing strict versioned JSON/schema, text/claim/citation bounds and P3 criteria remain authoritative; **do not replace them with an unbounded prose answer**.

- If full source text is present, produce a bounded useful card. If text is truncated or metadata-only, provide an honest limited-context outcome or abstain; never invent article/video content from a URL or title.
- Model classification does not verify technical, legal, political or scientific claims.
- A valid imported item remains in Library even while its AI work is queued, failed, paused or unauthorized.
- Preserve the existing strict card limits unless a separate approved amendment changes them: title ≤120 characters, summary ≤600, contextual explanation ≤1,000, at most four claims and three citations per claim; categorization suggestions are also bounded (at most five topics). These are **maximums, not targets**.
- Completed unchanged work is reused. Explicit regeneration is versioned/budgeted; source revision changes can make old results stale without silently erasing provenance.

### 4.3 Find related items

Use existing metadata, explicit topics, citation/source relationships, timing and FTS5 first. The relation must explain **why** the items connect and link back to the originals. Later, test whether local embeddings meaningfully improve conceptual discovery. A graph database or vector service is **not** a default dependency.

**3A acceptance examples:** Multi-category navigation works; manual clear persists after an AI rerun; one metadata-only item is retained honestly; a connection exposes supporting records; batch counts add up; no external source is auto-fetched.

## 5. Stage 3B — Guided Learning, Tutor and Personal Memory (implementation gated)

**Owner-approved B3/B4/B5 outcome:** Selected-source-first lessons, optional topic lessons, resumable tutor chat, versioned lessons, explicit progress and **automatic non-sensitive personalization** with user control. This is a major approved *product amendment* to the October 26 handover.

### 5.1 Three learning depths

| Action | Behavior |
| --- | --- |
| **Understand this post** | Quick, source-aware short card (the lightweight 3A result). |
| **Teach Me** | Structured lesson explaining concepts and examples, based first on the chosen source/revision. |
| **Explore a topic** | User selects the topic and the bounded source set; the system can propose additions, but must not silently include them. |

Lessons may include sections, examples, analogies, comparisons, optional exercises and a follow-up tutor chat. No forced quiz, mastery score, streak or gamification. Teaching explanations using general model knowledge must be labeled differently from statements actually supported by the selected sources. No silent external browsing under **Learn**.

### 5.2 Lesson lifecycle

- A lesson has a durable identity tied to **selected source revision(s)**, chosen depth/objective and relevant generation configuration.
- Keep immutable/retained **lesson versions** when the user regenerates; mark prior versions stale if their underlying source changes rather than silently rewriting history.
- Persist each lesson's sections and **explicit** completed/not-completed progress. Reading/scrolling alone does not prove understanding or competence.
- Persist **lesson-specific conversation messages**, bounded summaries/context and the ability to resume after app restart. Do not resend entire history or the entire bookmark collection to a model on each turn.
- Tutor controls: explain more simply, show example, go deeper, practice when requested. Maintain provenance and don't invent source quotes.
- Support user edits/clearing and meaningful deletion rules; coordinate with B5 profile and memory handling.

### 5.3 Automatic personal learning memory — amended B4/B5

The owner **wants the app to learn proactively from use**, not require a manual “Remember this” instruction each time. Examples:

| Information | Example | Allowed handling |
| --- | --- | --- |
| **Observed activity** | “User asked for three beginner-level explanations about databases.” | Store as attributable activity/progress metadata. |
| **Inferred useful preference** | “Short, practical explanations may be preferred.” | Auto-extract as a **hypothesis** with supporting activity, revision/correction and reasonable staleness handling. |
| **Inferred interest or recurring goal** | “AI-agent reliability appears to be a recurring research interest.” | Auto-suggest/update as **inferred**, not confirmed belief, intention or endorsement. |
| **Explicit confirmation/correction** | “Use Python examples”; “That's not my goal.” | User confirmation or correction has highest precedence; inferred alternatives must not silently override it. |
| **Sensitive belief/personality/health/politics** | A saved political article → supposed political affiliation | **No silent inference** from saved content. If the user explicitly provides sensitive preferences, use only under a separately visible opt-in/disclosure setting. |
| **Knowledge/mastery** | Completed distributed-systems lesson | Record the completion; don't automatically assert competence or mastery. |

Profile UI: **My Memory** shows active memory entries, type (observed/inferred/confirmed), source or reason, age, use/disclosure status and edit/delete/disable controls. The user can disable new automatic extraction without automatically wiping old memory; they can also clear existing records. A rejected/deleted memory must not be silently re-created from the same evidence. Separate extraction, storage, use-in-answer and disclosure-to-provider permissions.

The application selects **only relevant, allowed** preferences for a task (e.g. explanation level), not all personal profile data. It may periodically mark inferred memories stale or update them as evidence changes; concrete expiry/confidence heuristics are **not yet chosen**. Existing messages, summaries, memories and retrieval indexes must honor correction and deletion. Ordinary lesson history is retained until user-cleared under an approved data-retention policy; detailed backup/provider-side erasure rules remain a later operational gate.

### 5.4 Memory/framework ownership

**Preferred design:** Chitragupta's current database is authoritative for lessons, section progress, conversation records, durable user/profile facts, provenance and deletion. A reusable AI framework handles model conversation/structured operations; **PydanticAI** is preferred for evaluation, not installed/approved as final. **Mem0** is a serious challenger if it demonstrably saves cross-lesson memory logic without creating unacceptable duplicate persistence. **LangGraph** / **Pydantic Graph** remain workflow candidates where resumable branching/approval is valuable. No default decision to install all of them.

**3B acceptance examples:** Resume a lesson and its questions after restart; regenerate without destroying old version; explicit completion persists; corrections override inferred profile; clearing removes dependent derived memory; no unsupported mastery or sensitive profile inference.

## 6. Stage 3C — User-Controlled Research and Evidence (implementation gated)

**Owner-approved C1–C4 outcome:** User-initiated investigation of a saved claim, topic or question. Discovery and reading are separate; **every external resource requires exact-URL authorization**; evidence and reports are attributable, versioned and human-reviewed.

### 6.1 Discovery, permissions and extraction (C1/C2)

1. The user clicks **Verify / Research**. Show the actual research question, local saved-source context, proposed search provider/query, data-disclosure scope and a bounded research budget before proceeding.
2. **Discover candidate resources** through an approved search integration; optionally use relevant already-saved URLs. Return candidate URL/title/summary/reason **without pretending discovery snippets are examined evidence**. Search-query disclosure requires its own explicit authorization; the query must not silently include all bookmarks, private notes or memory.
3. Show **exact URLs** for user review. The user may approve each or explicitly approve a displayed set together. Consent to one URL never grants a whole domain, other pages, embedded links or a redirect destination. Additional URLs require new authorization. Scope approvals to the research session; do not create indefinite blanket crawling permissions.
4. A separate **restricted fetch boundary** checks recorded approval and policy at the moment of request: HTTP(S), allowed ports/destinations, DNS/IP/private-range/SSRF protections, redirect reapproval, size, type, compression, time and resource limits. External HTML/PDF is untrusted data, never model instructions. No generic crawl, authenticated scraping, Javascript-browser automation or paywall workaround by default.
5. Reuse **HTTPX** as transport; **Trafilatura** is preferred for HTML main-text extraction. Evaluate Drawbridge/safe-web-access only as possible safety components; **Alpha/Beta libraries are not security authority simply because installed**. For PDFs, YouTube, social platforms and GitHub, content acquisition may require different explicitly authorized adapters; Trafilatura is **not** a universal extractor.
6. **Page-fetch permission differs from provider-disclosure permission.** Before handing extracted page text plus private saved context to Sarvam/Groq/other AI, apply the separate approved data-sharing scope. Record what was actually examined.

### 6.2 Evidence and verification (C3)

- Store an **immutable retrieved-evidence snapshot or permitted extract** with requested/final URL, retrieval time, content digest, source revision, extraction provenance and usable citation spans. Extend the current source-provenance model; don't create an unrelated source of truth.
- AI can extract claims, compare passages and propose qualified conclusions, but deterministic application validation resolves evidence IDs/revision/span/digest/owner/scope. **A structurally valid citation does not mean its claim is true**; check semantic support separately and allow human review.
- Four assessment outcomes: **Supported by evidence; Partially supported / Qualified; Contradicted by evidence; Insufficient evidence.** These mean “relative to sources actually examined and stated conditions,” not universal truth.
- Distinguish a vendor's reported benchmark from independent proof; repeated publication of the same press release is not independent corroboration. Explain dates, methodology, jurisdiction/version, limitations and conflicts.
- Never invent checked URLs, citation spans, verification percentages, independent support, laws in force, or external facts inferred merely from a post/link. If evidence is insufficient, say so and propose a *new* source for approval.

### 6.3 Research session and report (C4)

- A **research session** stores the question, owner scope, local anchor items, proposed/approved/rejected resources, executed fetches, evidence records, workflow state, review history and bounded costs.
- The **report** is a versioned snapshot of conclusions at a time: concise conditional answer; per-claim assessment; examined sources/links/dates; supporting/conflicting passages; limitations; unknowns/follow-up questions; original bookmark/lesson links.
- Controls: **continue**, **pause**, **cancel**, **finish with current evidence**, **request changes**, **save draft** and **accept report**. A user can correct the question or annotate findings without rewriting sources.
- **Report v2 does not overwrite v1.** Additional research or refreshing an old source requires a new user action, source approvals and bounded cost policy. Incomplete/failed states stay honest; accepted means user-reviewed, **not scientifically certified**.
- Reuse the same app database and model layer. Evaluate **Pydantic Graph vs LangGraph** on **one paused/resumed research flow** rather than installing multiple orchestrators upfront.

**3C acceptance examples:** No network fetch before exact approval; redirected unapproved URL denied; separate provider consent enforced; fabricated evidence ID rejected; conclusion cites actual examined text; pause/restart retains state; two report versions remain traceable.

## 7. Stage 3D — Connect, Brainstorm, Plan & Apply (implementation gated)

**Owner-approved outcome:** Automatic **lightweight** connections; **deep brainstorming and editable action plans only when requested**.

- **Connect:** Combine explicit topics, literal search and (if justified) semantic relevance, history/recency, source references and approved research findings. Display relationship reasons, source links and honest uncertainty. No ungrounded consensus or assumptions that saved content is endorsed.
- **Brainstorm:** For a user-chosen cluster or question, surface plausible uses, intended beneficiaries, alternatives, cost/feasibility, missing evidence and risks. Distinguish speculative ideas from supported findings; challenge assumptions rather than inventing business viability or earnings.
- **Plan:** Create an **editable** user-owned plan with goal, relevant references, assumptions, prerequisites, steps, risks, success criteria and simple status/progress. Versions/edits remain attributable; the user can change, pause, abandon or delete the plan.
- **Apply** here means *supporting the user's reasoning and manual actions*, **not** executing external actions. No auto-created repos, purchases, messages, submissions, deployments or third-party account operations.
- Reuse 3A retrieval, 3B personalization with permitted fields, and 3C examined evidence. A generated plan must link its supporting records and visibly label unverified steps.

**3D acceptance examples:** Connection points to specific bookmarks; a brainstorming idea is labeled speculative; a plan remains editable and survives restart; no action is executed without a newly approved integration and scope.

## 8. Shared technical architecture and reuse-first choices

### 8.1 Existing platform (retain; local code must be inspected)

- **Backend:** Python 3.12, FastAPI, Pydantic; restricted owner-scoped API/domain operations.
- **Frontend:** Next.js / TypeScript mobile-first Library, Search and detail UI; extend existing interface rather than replace it.
- **Persistence:** local SQLite and the explicitly bounded `chitragupta-dev` Turso/libSQL Hrana path; current checksummed forward migrations and existing source/revision/annotation/search contract.
- **Retrieval:** existing owner-scoped **FTS5** remains the literal search leg. Never silently replace it with a new database or unsafe SQL text search.
- **Authority:** database/application owns sources, sessions, progress, approvals, derived versions, spend, manual choices and deletion. Frameworks do not get autonomous write/database/network powers.

### 8.2 AI/provider and data boundary (Decision A)

- **Sarvam 105B** is the owner's **primary model candidate**; **Groq** a secondary provider candidate. DeepSeek, Hugging Face Inference Providers and others may be researched later, but **are not approved automatic fallbacks**. Exact model endpoint support, pricing, limits and privacy terms must be reverified before real use.
- **One provider abstraction** with explicit provider/model selection, strict Pydantic output schema, usage metadata and no invisible switching/retry. **PydanticAI core** is the preferred tool *to evaluate* against **any-llm** and, if relevant, **Instructor**. Select one coherent integration; do not stack overlapping SDKs.
- **Security:** run provider-related dependencies in a suitably **isolated, unprivileged environment**, restricted filesystem/network, no unrestricted DB credentials. OS/container isolation is required; virtualenv alone is not a sandbox. Prefer minimal feature sets, exact pins/hashes, audited dependencies and removable adapters. Test on synthetic content first.
- Before real inputs, approve data-sharing/retention settings (including Sarvam training opt-out / minimal retention as applicable, Groq ZDR where applicable), exact provider/model, input scope and budget. Never paste secrets into code, docs, prompts or logs. Provider-side retention is distinct from local deletion.

### 8.3 Retrieval/embeddings (B1/B2)

- Keep FTS5; measure whether adding **local FastEmbed** embeddings improves meaning-based search and item-to-item suggestions on reviewed examples. **Sentence Transformers** is a heavier fallback if quality warrants.
- **First storage candidates:** existing DB + simple exact vector scan at hundreds/thousands of items; then native Turso/libSQL vector SQL **only if the exact classic-libSQL/Hrana combination supports it**. `sqlite-vec` is a local fallback to evaluate if needed. No Qdrant, LanceDB or graph DB by default.
- Measure quality, false relationships, latency, resource footprint, Windows behavior and SQLite/Turso consistency; do not claim hybrid wins before results.

### 8.4 Conversation/workflow/memory framework (B4/C4)

- Store app-owned lesson versions/progress, research evidence/reports, explicit and inferred memories in the existing relational source of truth; choose a reusable model interface for typed conversational calls.
- **LangGraph is not rejected.** It is a serious option for human approval pauses, durable research branching and resumption. Compare with **Pydantic Graph** on one representative synthetic flow, including integration complexity and Turso persistence. The generic framework checkpoint is **not** the authorization/budget ledger.
- **Mem0 is not rejected.** Compare its cross-session extraction/retrieval benefits against app-native memory with correction, provenance, deletion and owner isolation. Avoid introducing a second authoritative memory database absent a measured benefit. Letta/Graphiti/Temporal/full RAG platforms are **not initial defaults**.
- One SQL-backed batch worker is the starting design for 3A categorization/cards. Pydantic Graph/LangGraph may manage genuinely branching flows later. No automatic worker service/cron activation.

### 8.5 External research (C1/C2/C3)

- Reuse established HTTP/client and extraction code, subject to application-enforced permissions and a focused SSRF test. The exact search provider/API is **not finalized**. Discovery may use a low-cost/free provider only if privacy, terms, returned URLs and costs meet requirements.
- Trafilatura is preferred, **not a general social-platform/YouTube transcript API**. New source adapters remain independently gated.
- Existing provenance + additive evidence records + deterministic citation validation; no separate agent truth database.

### 8.6 Development, evaluation and operations (D2/D4)

- **pytest** for deterministic behavior/security/data integrity; **Inspect AI** preferred for curated AI behavior tests; optional promptfoo/garak only if they find distinct failure classes. **OpenTelemetry** metadata-only by default; no hosted tracing requirement.
- **pip-audit**, approved pins/hashes and optionally CycloneDX SBOM. Favor reviewed maintained OSS. Extra optional agent/web/MCP dependencies do not get installed by default.
- Backups must be consistent, protected and restored in a test before the system is relied on long-term; full remote operational readiness remains the **Phase 4** gate. Programme approval does not authorize remote production access, deployment or scheduled sync. Dev operations require an explicitly authorized bounded task under D-65/AGENTS.md, including existing backup prerequisites where applicable.

## 9. D1 + D3 — Costs, background processing and source sync

### 9.1 Finite model spending

- Start **disabled/fake-provider**. A real model call requires a specifically approved provider and disclosure scope, token/request limits, per-call bound, **daily and batch caps**, and for research a **session budget** and maximum source/fetch bounds.
- Before dispatch: check approval, trusted current price/model rules and **atomically reserve** a conservative maximum cost. Persist one durable logical work ID plus attempt identity. Record confirmed usage and release only definitely unused reservation. Finite budgets must not be reset by day rollover/crash.
- Stable identity for routine automatic work includes owner, item, source revision, operation and relevant analysis/model/prompt/schema/policy configuration. Repeating a completed identical operation is a no-op; explicit regeneration is a new approved operation.
- If a provider might have received a request before timeout, **local dedup alone cannot prove whether the remote side billed**. Mark the attempt **uncertain**, retain reservation and do not silently redispatch. Use provider-side idempotency/reconciliation *if documented and validated* or require explicit resolution.
- No automatic top-ups, paid retries, model switching or hidden large context. Free credits are still finite/uncertain and do not waive consent.

### 9.2 Background lifecycle

- Import/source persistence is independent of model availability. Automatically reconcile eligible backlog against approved job policies. A single bounded worker processes eligible items while explicitly running.
- Visible states: queued, running, retry-waiting, budget/approval-paused, uncertain, failed, completed, completed-with-limited-context, cancelled/stale where applicable. UI counts and reserved/spent metrics must reflect DB records.
- Pause/cancel stops **new** work; in-flight requests may finish and count toward the budget. Crash/restart, lease/fencing, concurrent claims and item deletion must not cause duplicate completion or stale resurrection. Preserve the original P3-01–P3-06 behavior.
- Use small retry helpers such as **Tenacity/Stamina** only for diagnosed safe retry cases. They must never override billable-call uncertainty rules.
- **Future official X API sync is not part of this permission.** When later authorized, sync new/changed/unavailable sources using the current source-independent identities; don't automatically erase Chitragupta's archived copy on X unbookmark. Explicit Chitragupta deletion is a separate operation and erasure gate. Likewise other source platforms remain future adapters.

## 10. D2 — Minimum evidence before architecture freeze

**Do not turn every standard dependency into a benchmark.** Adopt mature single-purpose libraries provisionally with focused integration checks. Keep the small number of tests that can change a significant architecture/security decision:

| Gate | Minimal evidence | Decision |
| --- | --- | --- |
| **E1 Provider SDK** | Fake Sarvam/Groq-like outputs: correct/invalid schema, provider metadata, dispatch ambiguity, dependency footprint and isolation boundary; review real endpoint compatibility separately before use. | PydanticAI vs any-llm (Instructor only if still a contender). |
| **E2 Retrieval** | Reviewed queries and related-item pairs; compare FTS, FTS+topics, hybrid embeddings using ranking relevance/false positives plus latency. Use synthetic/public cases first and private export only with separate owner approval. | Embedding model and storage approach; reject unnecessary vector infrastructure. |
| **E3 Tutor/memory/workflow** | Lesson history survives restart, versions/progress persist, inferred memory corrected/deleted, controlled research approval pauses then resumes; compare code and persistence complexity. | App-native vs Mem0 benefit; Pydantic Graph vs LangGraph role. |
| **E4 Research security** | Offline malicious HTTP/DNS fixtures for private-IP/redirect/rebinding, oversized/decompression/timeouts and missing source/provider approvals. | Safe fetch boundary and optional safety library. |
| **E5 AI quality/evidence** | Human-reviewed representative cases for categories/cards/teaching, missing source context, false claims, conflicting evidence, invented citation IDs, prompt injection. Use Inspect AI where useful. | Evidence-grounded output and safe failures. |

Critical permission/isolation/citation/budget invariants require no known violation. AI semantic quality and retrieval gains require **predeclared** human-reviewed examples/criteria rather than post-hoc favorable demos. Evaluation results are **not available yet**; no PASS is implied. Offline fake providers prove orchestration, **not** actual Sarvam/Groq accuracy, costs or reliability. Any real-data or paid canary needs a separate limited authorization.

## 11. Development sequence and acceptance gates — proposal only

This is an **implementation-order proposal**, not repository authorization:

| Stage | Build target | Mandatory review before advancement |
| --- | --- | --- |
| **3A** | Provider boundary/fake mode, categories + short cards, durable batch/budget/coverage jobs, manual override/FTS sync, lightweight dashboard relations | Existing **P3-01–P3-06**, including synthetic 620-item accounting, metadata-only behavior, leases/crash/uncertainty, schema/evidence/owner security and truthful UI. |
| **3B** | Lesson versions/sections, selected-context tutor, conversations/progress, auto non-sensitive personal memory and My Memory controls | Resume/revision and deletion correctness; human-authoritative memory/labels; no unsupported mastery/inference; bounded disclosure. |
| **3C** | Search proposal/permissions, secure retrieval/extraction, evidence ledger, claim assessment, versioned research reports and human review | Exact-URL and separate provider disclosure gates, SSRF and citation attacks, interrupted research resume, report-version correctness. |
| **3D** | Relationship discovery, user-initiated brainstorming, editable plans | Every connection explains itself; unsupported proposals stay labeled; edits survive; no unauthorized actions. |

Cross-cutting security and evaluation should be added *with the owning milestone*; don't front-load a full infrastructure stack. Preserve existing app behavior and original acceptance criteria. D-67 requires one comprehensive plan and one owner approval for all 3A–3D milestones. The table's mandatory reviews are evidence-based agent self-reviews; passing them leads directly to the next included milestone, without repeated owner approval. Select ordinary technical/library details within the approved plan's candidates, criteria and dependency permissions; report measured results rather than reopening settled product decisions. Plan approval does not authorize paid APIs, unauthorized data access, destructive operations, deployment or Phase 4.

## 12. Implementation boundaries and known unknowns

### 12.1 Historically reported existing code — Codex must verify

- Initial XUtil importer, normalized immutable observations/revisions and source provenance; source-independent identifiers.
- Owner-scoped FastAPI routes, Library/Search/manual notes/intents/topics, FTS5, local SQLite and bounded Turso Dev Hrana compatibility.
- Next.js mobile-first Library/Search UI and a Learning placeholder reportedly saying `not_enabled`.
- Historical migration ledger ending at `0002b_evidence_rowid_guards`; original `0003_derived_knowledge` is in design docs, **not proven implemented** in current checkout.
- D-62 records October 26 acceptance self-review and owner testimony; D-63 records the October 27 formal Phase 2 closure and acceptance of operating limits. Earlier handovers remain historical. The local repository is authoritative for current files, not proof by itself of tests rerun today.

### 12.2 Explicitly not decided or authorized

- Exact final PydanticAI/any-llm/Instructor versions, provider endpoints, model prices, hashes, retention agreements or live credentials.
- Exact embedding model, hybrid scoring, persistence/index and quality threshold until E2; exact LangGraph/Mem0 adoption until E3.
- Exact web search provider, SSRF helper, per-fetch ceilings and PDF/social adapter until scoped implementation design. HTML extraction using Trafilatura is preferred but not evidence every website can be read.
- Database DDL/schema names, migrations after original `0003`, background deployment/runtime specifics and final memory retention/backup expiry; Codex must inspect before proposing.
- Paid/real-provider calls, original private-export processing in evaluation, `chitragupta-personal`, X API, new source account access, schedules, non-loopback runtime access, deployment or production operations. Dev access is approved only within explicitly authorized bounded tasks under D-65/AGENTS.md; those tasks may expressly permit read-only use of already-imported public X post content and non-secret metadata, but not bulk export or disclosure to external providers. No such operation is performed in this documentation task.
- Autonomous tool execution, scraping workarounds, general purpose agent swarms, a new vector/graph DB or heavy research SaaS stack without distinct owner approval.

### 12.3 Permission and repository rules

`AGENTS.md` governs both agents. The initial assessment was read-only; the D-63–D-66 documentation task inspected hooks without editing them. The subsequent D-67 task explicitly authorizes necessary workflow documents and local permission-hook alignment with narrow offline tests. It creates no implementation plan and implements no Phase 3 feature. No package installation, database/credential access, staging, commits, pushes, merges, deployment or live services in this task. After a future comprehensive plan is approved once, included milestones proceed continuously. Tool-local mechanics cannot expand authority or be bypassed.

## 13. Initial assessment and current next gate

The initial read-only assessment used the actual repository path `docs/chitragupta-phase3-consolidated-specification.md` and covered the following questions. Its implementation-readiness verdict was BLOCKED on scope/closure/design gates, not a reproduced feature defect. D-63/D-64 now resolve closure and programme approval; implementation remains gated:

1. Confirm current branch, local commit, working-tree state, existing docs and module/test/migration facts. Note historical-versus-current discrepancies.
2. For each 3A–3D capability, map **existing reusable code → missing pieces → candidate libraries → data/migration impacts → critical invariants**. Name concrete file/module evidence, not speculative filenames.
3. Identify the minimum approval/document amendments required to reconcile expanded 3A–3D with the original Phase 3 and the unchanged Phase 4 gate.
4. Review E1–E5 and classify **essential experiment, ordinary integration check or unnecessary evaluation**; don't automatically install anything.
5. Propose a bounded implementation order, acceptance gates, stage-specific blockers, and what will require fresh permission (especially provider/data/Dev operations).
6. End with an **evidence-backed PASS / FAIL / BLOCKED for readiness to begin an approved scoped implementation**, and list unresolved gaps. No claim of tests/results not performed.

**Current next gate (D-67):** when requested, prepare one repository-specific implementation plan for all 3A–3D, including focused evaluations, predeclared acceptance/selection criteria and dependency/access bounds; obtain one owner review/approval, then execute continuously through its milestones. E1–E5 have no measured PASS yet; candidates remain unresolved until the approved selection work. No separate approval is required for each stage or ordinary technical decision inside that plan. Programme approval and D-65 policy do not substitute for the one implementation-plan approval. This task does not create that plan.

---

**Final intent:** Build a personal tool that **remembers what mattered, helps the owner learn, checks claims before treating them as facts, makes useful connections and turns ideas into editable next steps**—using mature focused software where possible, while keeping user authority, source provenance, costs and durable records in Chitragupta's control.
