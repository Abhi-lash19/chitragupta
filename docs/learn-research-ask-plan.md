# Learn, Research and Ask My Library: implementation plan (revision 2 approved; S0 results recorded)

> **Owner decision D-77 (2026-11-04):**
> - Revision 2's direction is approved.
> - Only **S0** is authorized; S1 and later stages are not.
> - [S0 results (section 16)](#16-s0-results-2026-11-04-claude-code-self-review) change the following:
>   - the source extractor is **readability-lxml**, not trafilatura;
>   - the **reranker is dropped**;
>   - the **Prism relevance gate is adopted**;
>   - Prism source ranking failed gate G2;
>   - structured research steps use V1 with `reasoning_effort: null`.
> - Sections 1, 6 and 9 are annotated where S0 changed them.

**Status:**
- Proposal for owner review, revised 2026-11-04 by Claude Code after owner feedback on revision 1.
  **S1–S7 were implemented on 2026-11-05 (owner-authorized); results in section 17.** The lines below describe
  the proposal as written.
- Research, code inspection and documentation only. Nothing was implemented, installed or called: no
  Sarvam, Prism, search-API or GitHub requests, no database access, and no change to the running application.
- Implementing any stage needs a new owner decision in [decisions-and-progress.md](decisions-and-progress.md).
  The decisions it cites (D-71 to D-76) and AGENTS.md remain binding.

**Baseline:**
- `main` at `2562202` (PR #19, D-75 Real AI Research merged), clean working tree.
- The test suites were **not rerun** for this plan. The last recorded results (handover, 2026-11-03) are
  Python 477 run / 474 pass / 3 skip, and the mock UI suite 385 pass / 191 skip / 80 stale failures.

**Fixed inputs (owner):**
- Product goals: Learn, Research, Ask My Library, and a natural, rich response experience.
- Models: **Sarvam 105B** and **Sarvam Prism**.
- Everything else (frameworks, containers, libraries) was selected here on evidence.

**What changed from revision 1:**
- GPT Researcher and LangGraph are **no longer assumed**. They were compared against mature alternatives,
  and neither is recommended (sections 3–4).
- The separate investigator container is **no longer needed** (section 5.3).
- Existing orchestration is **kept and consolidated**, not replaced (section 4).
- Mature open-source components are adopted where they beat own code: react-markdown, remark-gfm,
  rehype-sanitize, remend, lowlight, dagre, a FastEmbed reranker, trafilatura or readability-lxml, and
  pypdf (section 6).

## Evidence labels

| Label | Meaning |
| --- | --- |
| **[code]** | Verified in this repository's current code, migrations or recorded evidence (file cited). |
| **[doc]** | Verified on 2026-11-04 in official documentation, PyPI or npm metadata, or upstream source (URL cited). Not exercised here. |
| **[A]** | Assumption or estimate. Must be measured before it is relied on. |
| **[Q]** | Unresolved question, with the spike that resolves it. |

---

## 1. Decisions in brief

| Question | Recommendation | Main reason |
| --- | --- | --- |
| Research engine | **App-owned research loop** (plan → search → read → extract → reflect → synthesize → verify) using Sarvam 105B structured JSON. No research framework | Every packaged option fails on dependencies, abandonment, its own network access, or missing citation verification (3.3). The app already owns the hard parts: safe fetching, sandboxed extraction, immutable evidence, word-for-word citation checking and the INR ledger |
| Workflow orchestration | **Keep the existing in-process runners**, extracted into one small shared runner helper, with research run stages and a waiting-for-approval state. **No LangGraph migration** | Every durable engine checked re-runs an interrupted step, which conflicts with "never replay an uncertain paid call". LangGraph would also add a second store, `langchain-core`/`langsmith`/`httpx2` and a "demo"-grade SQLite checkpointer (4.3) |
| Separate container | **Not needed.** The loop runs in the backend; search clients are plain HTTPX; page reading stays in the existing sandboxed worker | The container in revision 1 existed only to contain GPT Researcher's dependencies and its own web access |
| Prism | Relevance gating (Learn and Ask), source ranking and type labels (Research), relationship typing (connections), a claim-support second check (Research), each **adopted only after a measured gain**. **S0 results:**<br>• G1 relevance gate **passed**: precision@5 0.687 → 0.812, and it abstained correctly on all 6 unanswerable questions;<br>• G3 claim check **passed**: 33/36 agreement;<br>• G2 source ranking **failed**: +0.021 nDCG@3 over local bge similarity, against a +0.15 target. Research ranks sources locally and uses Prism's primary-source label and claim check | ₹4 per million input tokens; returns calibrated probabilities; writes no text |
| Search | **Free official scholarly APIs** (OpenAlex, arXiv, Crossref) plus the saved post's links and GitHub; **one official general web search API** chosen by the owner (Tavily or Brave) | Scraping-based search (SearXNG, `ddgs`, Serper) conflicts with AGENTS.md; Bing's API is retired and Google's closes 2027-01-01 |
| Source reading | **S0 decision:** **readability-lxml** inside the existing sandbox, with the stdlib extractor as fallback (empty or short output, `text/plain`, hostile markup). **pypdf** for PDFs, with its own size, page and CPU bounds. trafilatura is **not** adopted | Measured on 62 public pages (16.2): readability-lxml found 36/36 citation quotes and leaked 16.5% of boilerplate; trafilatura found 35/36 and leaked 44.6%, for 19 extra packages instead of 4 |
| Retrieval | Keep FTS5, the exact NumPy scan and RRF. Add passage-level indexing. **S0: the MiniLM reranker is dropped** (no nDCG gain on R1, about 1.4 s per query on CPU). The **Prism relevance gate** replaces it | 16.3 |
| Connections | **kNN graph** over existing embeddings, plus Prism typing, plus an on-demand Sarvam explanation | GraphRAG, LightRAG and BERTopic are disproportionate in cost and dependencies |
| Rendering | **react-markdown 10 + remark-gfm + rehype-sanitize + remend**, **lowlight** (class-based highlighting), an own citation plugin, an own JSON diagram spec laid out by **@dagrejs/dagre** as React SVG. No Mermaid, streamdown, Shiki or KaTeX for now | Keeps the strict CSP (`style-src 'self'`) and the no-raw-HTML rule; lazily loaded to respect the 180 KiB first-load budget |

**Build order:**

| Stage | Scope |
| --- | --- |
| S0 | Offline spikes and evaluation sets |
| S1 | Response experience |
| S2 | Knowledge index and reranker |
| S3 | Shared runner helper, Prism and budgets |
| S4 | Learn with saved context |
| S5 | Ask My Library and connections |
| S6 | Research loop |
| S7 | Hardening and acceptance |

Section 9 gives the reasons for this order.

---

## 2. Current baseline: what exists, how it runs

### 2.1 Features [code]

| Area | Exists today | Gap for the goals |
| --- | --- | --- |
| Sarvam client | [`learn/sarvam.py`](../src/chitragupta/learn/sarvam.py): V1 `/chat/completions`, `sarvam-105b`, streamed, one attempt, fixed error codes, key file with a zero-retention confirmation | No Prism client and no structured-output mode. Continuations send `"none"`, while V1 disables reasoning with JSON `null` [doc]. No training-opt-out confirmation |
| Ledger | `learn_spend`, shared ₹100 and 400-request caps in code ([`conversations.py:34`](../src/chitragupta/learn/conversations.py)); worst case reserved, settled once; `provider_spend_tags` | One cap for every feature; no per-feature or per-run limit |
| Learn | One conversation per item (`learn_conversations UNIQUE(owner_id,item_id)`), post or README text only, continuation, restart recovery, quote check | No related saved context, no citations to saved items |
| Search and vectors | FTS5 `items_fts` (posts only); repositories word-matched in Python (`organize/views.py::_repo_words`); `item_vectors`, one 384-d `bge-small` vector per item for posts and repositories (`github/store.py:244`); exact NumPy scan; RRF fusion | Item-level vectors only (long READMEs are averaged); no passages, no reranking; research evidence, reports and Learn answers are not searchable |
| Connections | [`connections.py`](../src/chitragupta/connections.py) / [`retrieval.py`](../src/chitragupta/retrieval.py): shared topic or same author only, with durable dismissals | No meaning-based or link-based relationships, no relationship types or explanations |
| Research | Sessions, permissions, SSRF-safe exact-URL fetcher ([`research/fetch.py`](../src/chitragupta/research/fetch.py)), seccomp (Linux) or AppContainer (Windows) extraction, immutable evidence, assessments, append-only reports, `research_runs` (`kind IN ('suggest','report')`), whitespace-tolerant quote matching ([`research/assist.py`](../src/chitragupta/research/assist.py)) | No search, no multi-step investigation, no ranking, no PDF reading; extraction is stdlib-only; many manual approval steps |
| Rendering | [`markdown-text.tsx`](../web/src/components/markdown-text.tsx): safe, hand-written, React elements only; tables as `<pre>`; URLs as plain text; CSP `style-src 'self'` ([`web/src/proxy.ts`](../web/src/proxy.ts)) | No real tables, highlighting, copy button, citation chips or diagrams |

### 2.2 Orchestration today [code]

There are **two generations** of background execution.

**1. Phase 3 M0–M9 engine** (`learning/jobs.py`, 675 lines; `learning/workflows.py`, 249 lines):
- Transactional CAS claim with lease and monotonic fence.
- A worst-case hold plus dispatch marker committed before contact.
- A fenced finalize; uncertain dispatches are never resent.
- Serves cards, lessons, tutor, memory and drafts.
- Runs **only through the `learning-run` CLI command** (decisions-and-progress.md, M5–M7 notes).
- D-71 records why it was set aside: the build "passed its tests but was not usable … all model work waited
  for a terminal `learning-run` command".
- Its tables and code remain; the current UI does not use them.

**2. In-process runners from D-71 onward**, started by the API service:

| Runner | File | Lines | Work |
| --- | --- | --- | --- |
| `LearnRunner` | [`learn/runner.py`](../src/chitragupta/learn/runner.py) | 369 | Learn answers |
| `Organizer` | [`organize/runner.py`](../src/chitragupta/organize/runner.py) | 415 | Library organizing |
| `ResearchAI` | [`research/assist.py`](../src/chitragupta/research/assist.py) | 670, including prompts | Research steps |
| `GitHubSync` | [`github/sync.py`](../src/chitragupta/github/sync.py) | 313 | Repository sync |

Each runner has its own:
- thread and active-run registry;
- cancel event and `stop_all()`;
- `_write` helper that retries under the service write lock;
- restart recovery.

Recovery differs by runner:
- Learn marks answers interrupted and charges open holds in full;
- research runs left running become `interrupted/app_restarted`;
- the organizer and GitHub sync resume from saved progress.

All paid calls share one ledger. The service wires recovery and shutdown centrally (`api/service.py` around
lines 644–660 and 782–785).

**Observed duplication:** four copies of the thread-registry, cancel, stop and write-retry pattern. There
are no shared stage definitions, so a multi-stage research run currently means one run per step.

---

## 3. Research engine: comparison and selection

### 3.1 What the research feature needs (product requirements)

1. **Investigate.** Break a question into sub-questions, search, read, notice gaps and search again, within
   a hard cap.
2. **Verifiable evidence.** Every claim in the report is backed by a word-for-word quote of a page the app
   itself fetched and saved.
3. **Finite cost.** Every paid call is reserved and settled in INR; there are no hidden retries.
4. **Safe reading.** Only public addresses, through the existing SSRF-safe fetcher and sandboxed extractor.
5. **Restart honesty.** An interrupted step is reported as such, and a paid call with an uncertain outcome
   is never replayed.
6. **Simple to use.** One "Research this" action, progress shown, a clear report.

### 3.2 Sarvam facts that shape the design [doc]

| Fact | Source |
| --- | --- |
| V2 `/v2/chat/completions` is "the OpenAI-compatible API": function tools, `response_format` `json_object` or `json_schema` (`strict` optional); tool-call arguments arrive as **strings** and must be validated | https://docs.sarvam.ai/api-reference/chat/chat-completions-v2 · https://docs.sarvam.ai/api/api-guides-tutorials/chat-completion/overview |
| Whether `sarvam-105b` itself supports tools on V2 is not stated explicitly **[Q]** | same |
| `sarvam-105b`: 128K context; per-call `max_tokens` caps by plan (Starter 4,096 / Pro 16,384 / Business 128,000); reasoning counts toward `max_tokens`; V1 reasoning is disabled with `null` | https://docs.sarvam.ai/api/token-factory/models/sarvam-105b |
| Price: ₹15 input / ₹5 cached input / ₹60 output per 1M tokens; 60 requests per minute on Pay-as-you-go | https://docs.sarvam.ai/api/getting-started/pricing |
| No embeddings, rerank or web-search endpoint | https://docs.sarvam.ai/api-reference/llms.txt |
| **Prism**: `POST /v2/systemone`, model `sarvam-prism`, typed `noul`/`choice`/`score` questions, calibrated probabilities, no text; ₹4 per 1M input, ₹0 output; 32,768 tokens per question; 60 s per request; the state is counted once per request | https://docs.sarvam.ai/api-reference/decisions/systemone |
| Retention is indefinite until the workspace Owner sets it; "No retention" is available for Model APIs | https://docs.sarvam.ai/api/platform/data-retention |
| Privacy policy (2026-07-29): content may be used for training "unless you explicitly opt-out" | https://sarvam.ai/privacy-policy |

### 3.3 Candidates compared [doc]

Sources: the PyPI JSON and repository source for each package, read 2026-11-04. They are listed in the
research record of this revision and summarised here.

| Candidate | Status | Mandatory dependencies that matter | Own network access / caller-supplied search and fetch | Citation verification / cost control | Verdict |
| --- | --- | --- | --- | --- | --- |
| **GPT Researcher** 0.16.1 (2026-09-26) | Active; MIT metadata vs Apache-2.0 LICENSE | About 150, including LangChain, `litellm`, `openai`, `unstructured`, PyMuPDF (AGPL); **`numpy<2.5`** conflicts with the pinned 2.5.4 | Fetches result URLs itself; an initial web search runs even in document mode; an unknown retriever silently falls back to Tavily | Prompt-only citations; up to 10 attempts per completion | **Reject** |
| **open_deep_research** (LangChain) | **Archived 2026-08-21** | LangGraph and many LangChain provider packages, Tavily, Supabase, Azure | Tavily by default | RACE 0.434 (published by its authors) | Reject |
| **STORM / Co-STORM** (`knowledge-storm` 1.1.1, 2025-09) | Stale for 13 months | `dspy_ai==2.4.9` (old `openai<2`), sentence-transformers (torch), `litellm`, qdrant-client | Its retrievers fetch pages themselves | Papers (NAACL'24, EMNLP'24); no budget hooks | Reject |
| **smolagents** 1.26.0 | Active, Apache-2.0 | huggingface-hub, requests, rich, pillow | Tools can be caller-supplied | `max_steps`; 3 rate-limit retries; CodeAgent **executes model-written Python** by default; no citations | Reject (only its ToolCallingAgent would be acceptable; HF reports it scores lower) |
| **DSPy** 3.4.1 | Very active | **`openai` and `litellm` mandatory**; disk cache on by default | Caller-supplied possible | — | Reject: `litellm` had a credential-stealing PyPI compromise (1.82.7–1.82.8, 2026-03-24) |
| **Haystack** 3.4.1 | Active | **`openai>=2.6` mandatory**, telemetry by default | Caller-supplied possible | `max_agent_steps` | Reject |
| **PydanticAI** (`pydantic-ai-slim` 2.66.0, released 2026-11-04) | Very active, MIT | `httpx2` (a second HTTP stack), `opentelemetry-api`, `genai-prices`, `pydantic-graph`; no `openai` in core | A custom `Model` on plain HTTPX is possible | `UsageLimits` (requests, tokens, USD cost) | Best framework, but adds a second HTTP stack and weekly churn for typed tool plumbing the loop does not need. E1 rejected it on the same grounds ([phase3-evaluations.md](phase3-evaluations.md)). **Revisit trigger:** the app needs many model-driven tools |
| **llama-index-workflows** 2.26.1 | Active, small | `llama-index-instrumentation`, pydantic | n/a (orchestration only) | — | Redundant with the existing runners |
| **App-owned loop** on Sarvam 105B structured JSON | — | **None new** | Search and fetch are the app's own code | The existing ledger and verifier | **Selected** |

**Quality evidence caveat.** No published benchmark (RACE/DeepResearch Bench, GAIA, the STORM papers) used
`sarvam-105b`, so none transfers to this app. Quality is measured on our own evaluation set in S0 and S6.

### 3.4 Selected design: an app-driven loop, not model-driven tool calling

The app runs each step and the model only returns JSON. This does not depend on native tool calling (an
open question for `sarvam-105b` on V2), it keeps every network action in app code, and each step is one
budgeted call.

| Step | Model output (JSON, validated with Pydantic) | App action |
| --- | --- | --- |
| Plan | `{sub_questions[≤4], queries[≤6], source_kinds}` | Store the plan |
| Search | — | Call the approved search providers (≤ N queries); deduplicate URLs; Prism ranks candidates by title and snippet |
| Read | — | Fetch the top-ranked URLs (≤ M pages) with the existing fetcher and extractor; save immutable evidence |
| Extract | `{learnings:[{text, quotes:[{source,quote}]}]}` per batch of pages | Verify quotes word for word (existing `_find_quote`); drop unmatched quotes |
| Reflect | `{gaps[], next_queries[≤3], done}` | Stop when `done`, on no new queries, or at the round, call, ₹ or page cap; otherwise another round (≤ 2 rounds) |
| Synthesize | The existing report schema, plus a `plain_summary` | The existing `validate_report`, then a new append-only version |
| Verify | Prism `choice` per finding and quote: supported / qualified / contradicted / insufficient | Disagreement downgrades the label and is shown |

- **Algorithm sources** (reference only, not code): dzhng/deep-research (breadth and depth recursion),
  local-deep-researcher (reflect-and-gap loop), node-DeepResearch (token-budget bound).
- **Size:** about 300–500 lines of loop and prompts beside the existing research code [A]. JSON comes from
  `response_format: json_schema` if S0 confirms it for `sarvam-105b`; otherwise from today's tolerant
  `_json_object` parsing plus Pydantic validation.

---

## 4. Orchestration: existing runners vs LangGraph and alternatives

### 4.1 Why LangGraph was not used earlier (documented, not inferred) [code]

- **Consolidated specification §8.4:** "LangGraph is not rejected", to be compared with Pydantic Graph on one
  synthetic flow. "The generic framework checkpoint is **not** the authorization/budget ledger."
- **Implementation plan E3**
  ([phase3-implementation-plan.md](phase3-implementation-plan.md), E3 row, and section 10.2 "Workflow/memory"):
  - adopt a framework only if it "reduces workflow glue by ≥20% or removes a demonstrated transition defect
    without >25% checkpoint size growth";
  - no second authoritative store;
  - no mandatory telemetry or daemon.
- **E3 result, 2026-10-29** ([phase3-evaluations.md](phase3-evaluations.md#e3--workflow-and-memory-frameworks-m3m6-2026-10-29-app-native-state-machine-retained)):
  - Pydantic Graph, LangGraph and Mem0 "are not installed or locked … so no framework comparison was run".
  - The app-native engine met every E3 invariant (no duplicate dispatch, uncertain dispatch never resent,
    app-owned permissions, restart and resume) using one authoritative store.
  - Decision: "keep the small explicit state machine".
- **E1 precedent, 2026-10-28** (same file): framework SDKs were rejected because they route traffic through
  `httpx2` instead of the reviewed HTTPX pin.
- **D-71, 2026-11-01:** usability required in-process runners with no worker command. They were written in the
  same app-native style.

**In short:** LangGraph was never compared. It was set aside by the E3 adoption rule and by the
single-authoritative-store invariant.

### 4.2 Comparison now (verified 2026-11-04) [doc]

| Option | Dependencies | Server | Persistence | Crash mid-step | Human pause | Budget atomic with app state |
| --- | --- | --- | --- | --- | --- | --- |
| **Existing runners** | none added | none | the app's own SQLite tables under checksummed migrations | **marked interrupted, never replayed** | add a `waiting_approval` state | **yes** (same transaction) |
| LangGraph 1.2.19 | `langchain-core`, `langsmith` → `httpx2`, `xxhash`, `ormsgpack`; SQLite saver needs `aiosqlite` and `sqlite-vec` | none | separate checkpointer; SQLite saver "meant for … demos and small projects"; `setup()` forces WAL and runs its own ALTER | **node re-runs** on resume or interrupt; default durability `async` can lose the last step | `interrupt()` | no (separate connection and transaction) |
| pydantic-graph 2.66.0 | small (anyio, logfire-api shim) | none | **none: persistence removed in V2** | n/a | in memory only | n/a |
| DBOS 3.4.0 | `sqlalchemy`, `psycopg[binary]` even for SQLite | none | own schema; "Postgres recommended for production" | **step re-run** (at least once) | `recv`/events | only for `@DBOS.transaction` steps; the paid HTTP call is still a replayable step |
| Apache Burr 0.43.0 | none | optional UI | stdlib `sqlite3` persister; `save()` calls `commit()` on the shared connection | re-runs the interrupted action [A] | `halt_before`/`halt_after` | conflicts with app transaction control; telemetry on by default |
| llama-index-workflows 2.26.1 | small | none | manual snapshots | step "rewound and runs again from the top" | events | no |
| Prefect / Temporal / Hatchet / Restate | large | **server required** | server | retries or replay | yes | no |

**Sources:**
- LangGraph: https://pypi.org/pypi/langgraph/json ·
  https://raw.githubusercontent.com/langchain-ai/langgraph/main/libs/checkpoint-sqlite/langgraph/checkpoint/sqlite/__init__.py ·
  https://docs.langchain.com/oss/python/langgraph/interrupts ·
  https://github.com/langchain-ai/langgraph/security/advisories (eight advisories since 2025; strict msgpack is opt-in).
- pydantic-graph: https://pydantic.dev/docs/ai/graph/builder/
- DBOS: https://docs.dbos.dev/python/tutorials/workflow-tutorial · https://pypi.org/pypi/dbos/json
- Burr: https://raw.githubusercontent.com/apache/burr/main/burr/core/persistence.py ·
  https://burr.apache.org/reference/telemetry
- llama-index-workflows: https://developers.llamaindex.ai/python/workflows/durable_workflows/

### 4.3 Decision: retain, consolidate, do not migrate

**The case against migrating to LangGraph now:**
- Its main benefits are resume after interrupt, time travel and graph visualisation. These either conflict
  with the no-replay rule or are cosmetic for a short pipeline.
- Its costs are a second authoritative store, about 20 new locked packages including a second HTTP stack, a
  deserialization history, and rewriting four working runners and their restart tests.
- It meets neither E3 criterion: it would not cut glue code by ≥20% (every paid call must still be wrapped in
  the app's reservation) and it fixes no demonstrated defect.

| Component | Action |
| --- | --- |
| In-process runners (Learn, Organizer, ResearchAI, GitHubSync) | **Retain.** Extract a shared `BackgroundRuns` helper (thread registry, cancel and stop, write retry under the service lock, recover hook, ledger reserve and settle). Each runner keeps its own recovery semantics. Acceptance: all existing runner and restart tests pass unchanged; duplicated lines fall by ≥ 30% [A] |
| Research runs | **Extend:** `research_runs` v2 with `stage`, `round`, per-run caps and a `waiting_approval` state (additive migration; the CHECK constraint needs a new table) |
| Ledger (`learn_spend`) | **Retain** as the single cost authority. Add per-feature and per-run caps |
| Phase 3 M0–M9 engine (`learning/jobs.py`, `workflows.py`) | **Retain untouched** (not used by the current UI). Removal is "obsolete Phase 3 cleanup", which needs its own owner approval (D-71) |
| LangGraph, Pydantic Graph, DBOS, Burr | **Do not adopt now** |

**Triggers to reconsider:**
- DBOS: multiple processes or hosts on Postgres, or durable timers and queues.
- Burr (telemetry off): the research graph grows real branching and fan-out that needs a declarative state
  machine and trace UI.
- LangGraph: the owner later needs model-driven multi-agent graphs, and the E3 rule passes on a measured
  comparison.

---

## 5. Architecture

### 5.1 Components (single backend, no new service)

```text
 Browser (Next.js; CSP unchanged; react-markdown renderer, lazily loaded)
   │ same-origin /api (existing loopback proxy)
   ▼
 backend (FastAPI, one process; the only authority: DB, ledger, permissions, evidence, keys)
   ├─ BackgroundRuns helper ── LearnRunner · AskRunner (new) · ResearchRunner (extended) · Organizer · GitHubSync
   ├─ Sarvam client (105B chat; V1 streaming; V2 structured JSON if S0 passes) ─┐
   ├─ Prism client (new) ──────────────────────────────────────────────────────┤─ api.sarvam.ai
   ├─ Knowledge index: passages, FTS5, bge-small vectors, MiniLM reranker (local)
   ├─ Search providers (new, HTTPX): OpenAlex · arXiv · Crossref · one web API ─┤─ approved APIs
   └─ Research fetcher (existing) → sandboxed extractor (trafilatura or readability, pypdf) ─ public pages
```

### 5.2 Tool responsibilities

| Tool | Does | Never does |
| --- | --- | --- |
| **Sarvam 105B** | Learn and Ask answers, research plan, extract and reflect JSON, the report and its plain-language summary, connection explanations | Fetches, saves, approves or charges anything |
| **Sarvam Prism** | Relevance gate, source ranking and type, relationship type, claim-support check, each behind a measured adoption gate | Writes text; its probability is never shown as "verified" |
| **Backend** | All persistence, budgets, permissions, search calls, fetching, extraction, evidence, citation verification, erasure | Runs a third-party agent or lets a model execute code |
| **Search providers** | Return URLs, titles and snippets for an app-built query | Supply evidence: pages are always fetched and saved by the app |

### 5.3 Is a separate container needed? No.

**Revision 1 needed it only to isolate:**
- GPT Researcher's dependency tree (and its `numpy<2.5` conflict);
- its own scraping, retries and telemetry.

**With an app-owned loop:**
- **Search** is a few HTTPX calls, the same stack and pattern as the Sarvam and GitHub clients.
- **Untrusted page parsing** already runs in an isolated worker: seccomp on Linux, AppContainer on Windows.
  New parsers (trafilatura or readability-lxml, pypdf) run **inside that worker**, imported before the filter
  is applied, so the container's isolation goal is already met for the only risky code path.
- **The backend container is already hardened:** read-only, no capabilities, `no-new-privileges`, non-root.

**What would change this:** adopting a tool that executes model-written code, needs a headless browser, or
cannot have its network access constrained. None is proposed.

### 5.4 Research run (after S6)

1. **Research this.** One dialog shows what will be shared (question, saved item, search queries) and the
   run's caps: searches, pages, rounds, ₹. Confirming grants an `investigate` permission for this run.
2. The steps of 3.4 run as stages of one research run. The page shows one progress line ("Searching…",
   "Reading 7 pages…", "Writing…").
3. **Optional pause before writing.** Behind a "Review sources first" checkbox, the run enters
   `waiting_approval` and the owner can add or remove sources.
4. **Report:** a plain summary on top, findings with quoted evidence, limitations, sources. Details (queries,
   scores, calls, cost) sit behind **Details**.
5. **Restart:** the current stage becomes `interrupted`, holds are settled, and the owner can start again.
   Evidence already saved is reused, not refetched (the fetch is idempotent by URL and session).

The existing manual exact-URL flow stays available ("Add a specific page").

---

## 6. Component evaluation (reuse before building)

### 6.1 Source reading [doc]

> **Superseded by S0 measurements (16.2):** the selection is readability-lxml plus the stdlib fallback, plus pypdf.
> The table below is the pre-S0 desk evaluation.

| Tool | Version / licence | Quality (trafilatura's evaluation, 990 documents, F-score) | Fit |
| --- | --- | --- | --- |
| **trafilatura** | 2.3.1, Apache-2.0; lxml, justext, htmldate (dateparser), courlan (babel, tld) | **0.926** | Best quality. **[Q]** dateparser and tld may load data files on first use after the seccomp filter. S0 probe: import and warm up before the filter, or disable metadata extraction |
| **readability-lxml** | 0.9, Apache-2.0; lxml, chardet, cssselect | 0.853 | Fallback if trafilatura fails the probe |
| resiliparse | 2.0.0 (released 2026-11-02) | 0.811 (earlier version) | Too new |
| markitdown, docling | — | — | markitdown pulls an ONNX file-type model into core; docling pulls torch. Reject |
| **pypdf** | 6.21.4, BSD-3, pure Python | — | **PDF text.** PyMuPDF is AGPL: reject |
| Jina Reader | hosted | — | Third-party fetching and disclosure: reject |

Sources: https://trafilatura.readthedocs.io/en/latest/evaluation.html · https://pypi.org/pypi/trafilatura/json ·
https://pypi.org/pypi/readability-lxml/json · https://pypi.org/pypi/pypdf/json

The current stdlib extractor remains the final fallback. The extractor choice is decided by an S0 benchmark
on a fixed set of 30 public pages and PDFs (boilerplate removal, code-block preservation, table text), run
in the sandbox.

### 6.2 Search [doc]

| Service | Terms | Free | Price | Notes |
| --- | --- | --- | --- | --- |
| **OpenAlex** | official | free key, about 1,000 searches per day | — | Papers, abstracts |
| **arXiv API** | official; 1 request per 3 s | free | — | Preprints |
| **Crossref** | official; polite pool | free | — | DOIs, metadata |
| Semantic Scholar | licence agreement, attribution required | free, 1 request per second | — | Optional |
| **Tavily** | official | 1,000 credits per month | $0.008 per credit (≈ ₹0.7 per basic search [A: ₹88/$]) | Full-page option; **may use queries to train or improve** and forward them to third-party indexes |
| **Brave Search API** | official | $5 monthly credit (≈ 1,000 queries) | $5 per 1k | **No training on results** in its terms, but **storing results is banned**: the app would store only URLs plus its own fetched text (legal reading [Q]) |
| Exa | official | $10 per month in credits | $4–7 per 1k | Trains on queries; zero retention is Enterprise only |
| Google Custom Search | closed to new customers; ends 2027-01-01 | — | — | Reject |
| Bing Web Search | retired 2025-08-11 | — | — | Reject |
| SearXNG, `ddgs`, Serper | scraping-based | — | — | **Reject** (AGENTS.md: no scraping workarounds) |

Sources: https://www.tavily.com/pricing · https://www.tavily.com/privacy · https://brave.com/search/api/ ·
https://api-dashboard.search.brave.com/terms-of-service · https://exa.ai/pricing ·
https://help.openalex.org/how-to-use-the-api/rate-limits-and-authentication · https://info.arxiv.org/help/api/tou.html ·
https://www.crossref.org/documentation/retrieve-metadata/rest-api/access-and-authentication/ ·
https://developers.google.com/custom-search/v1/overview ·
https://learn.microsoft.com/en-us/lifecycle/announcements/bing-search-api-retirement ·
https://github.com/searxng/searxng/blob/master/searx/engines/google.py

**Recommendation:**
- Ship the scholarly providers, the saved post's links and GitHub (existing) first, at ₹0.
- Add one general web API by owner decision O4. Brave is the stronger privacy choice (no training); Tavily is
  easier to store results from.
- Only the query leaves the machine; pages are always fetched by the app.

### 6.3 Retrieval [doc]

> **Superseded by S0 measurements (16.3):**
> - The reranker row is withdrawn: no gain on R1, and 1.4 s per query on CPU.
> - Relevance gating uses Prism (gate G1 passed).

| Component | Decision | Evidence |
| --- | --- | --- |
| FTS5 + exact NumPy scan + RRF | **Keep** | At about 10k × 384 float32 (≈ 15 MB) an exact scan takes milliseconds [A] |
| Passage chunking | **Own chunker** (heading- and paragraph-aware, about 1,200 characters, spans kept); `semchunk` 4.1.1 (MIT, `tqdm` only) is the fallback | `langchain-text-splitters` needs `langchain-core`; `chonkie` pulls extra dependencies |
| Reranker | **Add** FastEmbed `TextCrossEncoder` with `Xenova/ms-marco-MiniLM-L-6-v2` (0.08 GB, Apache-2.0); alternative `jina-reranker-v1-turbo-en` (0.15 GB, Apache-2.0). Pinned revision and SHA-256 like bge-small | Already supported by the installed FastEmbed 0.9.1: no new package. Avoid `jina-reranker-v2` (CC-BY-NC) |
| sqlite-vec, vector databases | **Reject** | sqlite-vec 0.1.9 is pre-1.0 with a "TODO readme"; a native extension adds risk |
| Sparse or late-interaction models | **Reject** | Redundant with FTS5; storage grows |

Sources: https://qdrant.github.io/fastembed/examples/Supported_Models/ · https://pypi.org/pypi/sqlite-vec/0.1.9/json ·
https://pypi.org/pypi/semchunk/json

### 6.4 Knowledge connections [doc]

| Approach | Decision |
| --- | --- |
| **kNN graph**: 5–10 neighbours per item, mutual edges above a measured similarity threshold; plus shared links or repositories and explicit topics; own connected-components pass, or `networkx` 3.7 (BSD) if communities are needed | **Selected.** Local, incremental, ₹0 |
| Prism `choice` relationship type (`builds_on`, `alternative_to`, `contradicts`, `same_idea`, `uses`, `unrelated`) | Only when the owner opens connections for an item |
| Sarvam one-sentence explanation | Only when a connection is expanded; stored as generated text, separate from source claims |
| BERTopic (torch, umap), GraphRAG (Azure SDKs, spaCy, per-chunk LLM extraction), LightRAG (google-genai, pandas, runtime installs) | **Reject:** disproportionate cost and dependencies |

Sources: https://pypi.org/pypi/networkx/json · https://pypi.org/pypi/bertopic/json · https://pypi.org/pypi/graphrag/json ·
https://pypi.org/pypi/lightrag-hku/json

### 6.5 Rich response rendering [doc]

**The constraint that decides most choices.** `style-src 'self'` blocks `<style>` elements and `style="…"`
in markup. It does **not** block CSSOM writes (`el.style.x = …`), which is how React applies style props on
the client. Server-rendered or prerendered style props become blocked attributes. Source:
https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Content-Security-Policy/style-src ·
https://raw.githubusercontent.com/facebook/react/main/packages/react-dom-bindings/src/client/CSSPropertyOperations.js

| Need | Selected | Rejected and why |
| --- | --- | --- |
| Markdown core | **react-markdown 10.1.0** (MIT, about 34 KB gzip), with `skipHtml`, an `allowedElements` allowlist, no `rehype-raw`, a custom `urlTransform` (internal routes and `https:` only) | The current hand-written renderer: kept only as the fallback |
| Tables, task lists, strikethrough | **remark-gfm 4.0.1** (about 10 KB gzip). Override `th`/`td` to turn alignment (`tableCellAlignToStyle` emits `style`) into Tailwind classes. Tables scroll inside a wrapper | — |
| Second safety layer | **rehype-sanitize 6.0.0** with the default GitHub schema (no `style`, `svg`, `math` or `script`) | — |
| Streaming partial Markdown | **remend 1.4.0** (Apache-2.0, no dependencies) closes unfinished bold, links and code before each parse; rendering is throttled to about every 50 ms | **streamdown 2.7.1**: about 154 KB gzip, uses `rehype-raw`, couples to Tailwind and shadcn, and its Mermaid plugin pins 11.x |
| Syntax highlighting | **lowlight 3.3.0** with about 10 registered highlight.js grammars: **class-based** output, a self-hosted theme CSS, lazily imported, only on finished fences; language label and copy button | **Shiki 4.6.0**: emits `style` attributes, even in dual-theme mode. **prism-react-renderer**: inline style props |
| Citations | **Own remark plugin** (about 40 lines): `[L1]`/`[S2]` become a chip that links only to a citation in the answer's own source list; unknown labels stay text | No maintained library does this mapping |
| Diagrams | **Own fenced `graph` JSON spec** (≤ 50 nodes, ≤ 100 edges, labels ≤ 80 characters, kinds flow, architecture and sequence), strictly validated; **@dagrejs/dagre 3.1.3** (MIT, about 16 KB gzip) lays out flow and architecture; sequence diagrams use a fixed column and row layout; drawn as React SVG with geometry and `className` only | **Mermaid 12.3.0**: injects `<style>` and uses `innerHTML` (blocked by the CSP); about 159 KB gzip; ten advisories in 2025–2026 including a critical XSS. **elkjs**: EPL/GPL and 447 KB. **React Flow**: an editor, more than needed |
| Math | **Deferred.** If needed later: KaTeX client-only with self-hosted CSS and fonts | KaTeX server-rendered markup emits `style` attributes |
| Images in answers | **Not allowed** (`img` excluded from the allowlist) | Allowed image hosts could act as tracking beacons |

Sources: https://registry.npmjs.org/react-markdown/latest · https://github.com/remarkjs/react-markdown/blob/main/readme.md ·
https://raw.githubusercontent.com/syntax-tree/hast-util-sanitize/main/lib/schema.js ·
https://raw.githubusercontent.com/syntax-tree/hast-util-to-jsx-runtime/main/readme.md ·
https://github.com/vercel/streamdown/tree/main/packages/remend · https://registry.npmjs.org/lowlight/latest ·
https://shiki.style/guide/dual-themes · https://registry.npmjs.org/@dagrejs/dagre/latest ·
https://raw.githubusercontent.com/mermaid-js/mermaid/develop/packages/mermaid/src/mermaidAPI.ts ·
https://github.com/mermaid-js/mermaid/security/advisories · https://nextjs.org/docs/app/guides/lazy-loading

**Bundle.** react-markdown plus remark-gfm (about 44 KB gzip) on top of today's 145.7 KiB first load would
likely exceed the 180 KiB budget (D-57) if loaded eagerly. The renderer is therefore loaded with
`next/dynamic` from a client component, and the current renderer shows meanwhile. Highlighting and diagram
layout are separate lazy chunks.

**Prompt conventions** (shared constant):
- answer first, in short paragraphs;
- one example when it helps;
- tables only to compare 3 or more items;
- code only when asked or essential;
- a `graph` block only for processes or architectures with 4–30 parts;
- always cite saved items or evidence by label.

---

## 7. Feature designs

### 7.1 Learn: natural conversation with relevant saved context

- **Retrieval.** The question plus the anchor item go into passage hybrid search: about 30 candidates are
  reranked by MiniLM, and the top 10 are kept. Candidates come from the same owner, are live, exclude the
  anchor, and exclude notes, titles and triage (decision O2).
- **Prism relevance gate.**
  - One request: the state is the question and anchor summary; one `noul` question per candidate.
  - Keep at most 5 candidates and about 6 KB.
  - **Adoption gate G1:** Prism is used only if it improves context precision@5 by ≥ 10 points over the
    reranker threshold at equal recall. Otherwise the reranker threshold is used and Prism stays off for Learn.
- **Prompt.** The existing untrusted-data JSON block gains `saved_context:[{label:"L1", kind, title, excerpt}]`.
  The instructions ask for a simple explanation first, an example, labels ("The post says…", "[L2] says…",
  general knowledge) and the 6.5 conventions.
- **Provenance.** A new `learn_message_context` table (answer → item, revision, passage, label) drives the
  chips. Quote checking extends to the excerpts.
- **One-tap follow-ups:** *Explain more simply*, *Give an example*, *Show as a diagram*, *Research this*.
- **Unchanged:** continuation, restart, answer states, per-item conversations.

### 7.2 Ask My Library

- **Data.** `library_conversations` and `library_messages` mirror Learn's states, continuation and
  provenance. `AskRunner` is the Learn runner parameterised on the `BackgroundRuns` helper.
- **Retrieval.**
  - About 60 passage candidates are reranked.
  - They are diversified: at most 2 passages per item, at least 3 items when available.
  - The optional Prism gate (G1) applies, and the top 8–12 passages go to Sarvam as `[L…]`.
- **Answer.**
  - A cited synthesis, with "How these connect" when 2 or more items are used.
  - An explicit "Nothing saved covers this" when retrieval is empty. General knowledge is labelled and never
    presented as library content.
- **Validation.** Unknown labels are stripped and counted; quotes are checked against the cited excerpt.
- **Connections.** As in 6.4. They are shown on item pages and in a Home section, with existing dismissals.

### 7.3 Research

Sections 3.4 and 5.4. Plain-language summary first; findings and evidence below; technical detail behind
**Details**.

---

## 8. Data model, cost, memory

### 8.1 Migrations (additive, checksummed, forward-only; local backend only, as for the library map)

| Migration | Adds | Erasure |
| --- | --- | --- |
| `0008_knowledge_index` | `knowledge_passages` (kind ∈ post, readme, evidence, report, learn_answer, library_answer; source and revision; span; text ≤ 2 KB), `knowledge_fts` (FTS5, **never notes**), `passage_vectors` (model tag) | With the source; FTS `optimize` on erasure (D-59 F1 lesson) |
| `0009_ai_platform` | `ai_budgets` (per feature and per run, owner-set, enforced in code), feature and run tags on spend rows | Ledger permanent (existing rule) |
| `0009a_learn_context` | `learn_message_context` | With the conversation |
| `0010_library_ask` | `library_conversations`, `library_messages`, `library_message_context`, `connection_edges`, `connection_judgements` | With the library |
| `0011_research_investigation` | `research_runs_v2` (stages, round, caps, `waiting_approval`; old rows copied, old table kept read-only), `research_queries`, evidence `provenance` (`owner_fetch` or `investigation`), source scores | Session delete or library erasure |

### 8.2 Spend estimates [A] (prices [doc]; volumes to be measured)

| Action | Calls | Estimate |
| --- | --- | --- |
| Learn answer with saved context | 1 × 105B (+ 1 Prism if G1 passes) | ₹0.05–0.25 (today ₹0.01–0.05; about 3–6k more input tokens) |
| Ask My Library answer | 1 × 105B (+ 1 Prism) | ₹0.10–0.40 |
| Connection typing per item opened | 1 Prism | about ₹0.02 |
| Research run, standard (≤ 2 rounds, ≤ 6 searches, ≤ 12 pages) | 5–7 × 105B + 2–3 Prism | ₹1.5–4 (D-75 live report calls cost ₹0.19–0.74 each) |
| Web search, if O4 is approved | ≤ 6 per run | Within free tiers up to about 160 runs per month; then about ₹0.4–0.7 per query [A] |

**Allowance:**
- ₹5.12 of the shared ₹100 is used (handover, 2026-11-03), and the 400-request cap is shared.
- Research at this rate would use the remainder in roughly 25–60 runs.
- Limits are for the owner to set (O1).

### 8.3 Memory and CPU

- **Machine:** 15.7 GiB RAM, 12 logical CPUs; 2.4 GiB was free at inspection (2026-11-04, desktop load).
- **No new container.** Backend additions:
  - the MiniLM reranker, about 80 MB on disk and about 0.2 GiB resident while loaded [A];
  - passage vectors, about 8–15 MB [A];
  - trafilatura or readability inside the extraction worker, already capped at 512 MiB.
- Organizing currently peaks at about 0.5 GiB (library-map.md). The target for the backend peak with all
  features is ≤ 1.0 GiB, measured in S7.

**Latency targets (measured in S7):**
- Learn: time to first token ≤ today's + 1.5 s.
- Ask My Library: first token ≤ 6 s.
- Standard research run: ≤ 5 min.
- Reranking 30–60 passages: ≤ 300 ms on CPU [A].

---

## 9. Implementation stages and measurable outcomes

Every stage follows AGENTS.md: invariants and failure scenarios first, a failing-first reproduction of each
defect, focused then full suites, a D-58 self-review, and a docs and handover update.

**Why this order:**
- S1 and S2 are ₹0 and need no owner policy, and every later feature depends on them.
- S3 gates all new paid paths.
- S4 upgrades the feature already in daily use.
- S6 has the most moving parts (providers, extraction, loop) and the most owner decisions, so it comes last
  without blocking the rest.

### S0: offline spikes and evaluation sets (₹0)

- **Dependency and lock dry runs.**
  - Python: resolve trafilatura or readability-lxml plus pypdf against the existing locks (`pip lock`, no
    install).
  - Web: resolve react-markdown, remark-gfm, rehype-sanitize, remend, lowlight, highlight.js and dagre
    (`npm` dry run).
  - Record the closure, licences and sizes. Installation itself is an ordinary D-76 step when the stage starts.
- **Sandbox probe.** Run each extractor inside the Linux seccomp worker and the Windows AppContainer on
  synthetic pages: any `open()` or socket after the filter fails the probe.
- **Extraction benchmark.** 30 public pages and PDFs (documentation, blogs, papers, GitHub Pages) with
  hand-checked expected text.
- **Evaluation sets (invented content):**
  - **R1:** 40 Learn and Ask questions over a 300-item synthetic library with labelled relevant passages.
  - **R2:** 30 connection pairs with labelled types.
  - **R3:** 12 research questions with labelled good and bad sources and claims.
- **Renderer bundle measurement** on a throwaway build.
- **Live checks (later, owner-approved):**
  - a Prism canary on R1 and R3;
  - 105B V2 `json_schema` and V1 `reasoning_effort: null`;
  - invented content only;
  - a cap the owner sets.

### S1: response experience (frontend, ₹0)

- **Prerequisites:**
  - Repair the 80 stale D-71/D-72 mock UI specs and baselines so UI regressions are caught.
  - Fix the date-dependent Python test found by S0 (16.6).
- **Build:** the 6.5 renderer (lazy), citation chips, `graph` diagrams, Details disclosure, prompt-convention
  constants, adversarial fixtures.

**User-facing outcomes:**
- Comparisons appear as real, scrollable tables.
- Code shows its language, highlighting and a working copy button.
- Process answers can show a diagram.
- Citations open the cited item.
- Cost and tokens are one tap away rather than in the answer.

**Acceptance:**
- **Safety:** adversarial fixtures (`javascript:` links, raw `<script>` and `<img onerror>`, `style`
  injection, unclosed fences, oversized graph specs) render as text, and `renderToStaticMarkup` contains no
  `style=`, `<script` or `on*=`.
- **Policy and budget:** Playwright reports 0 CSP violations, and first-load JS stays ≤ 180 KiB.
- **Accessibility and layout:** axe reports 0 violations on the new components, and there is no page-level
  horizontal scroll at 320 or 360 px.
- **Owner check:** the owner reviews a seeded gallery page.

### S2: knowledge index and reranker (local, ₹0)

- **Build:** `0008`, the chunker, indexing hooks (import, repository sync, evidence save, report accept, answer
  complete), a backfill through the organizer thread, the reranker (pinned model), passage hybrid search,
  erasure.

**User-facing outcome:** Home search finds the relevant paragraph inside long READMEs, saved research and
earlier answers, not only whole posts.

**Acceptance:**

| Check | Target |
| --- | --- |
| Recall | R1 recall@10 ≥ 0.80 (S0 baseline 0.805 item-level). Passage indexing must not regress it, and must give paragraph-level hits for READMEs and evidence |
| Reranker | Withdrawn by S0 (16.3); revisit only with a measured candidate that beats RRF by ≥ 0.05 nDCG@5 at ≤ 300 ms |
| Isolation | 0 results from another owner, removed items or notes |
| Erasure | Leaves no passage text in the database file |
| Backfill | 1,300 items with peak ≤ 0.7 GiB |
| Speed | Search p95 ≤ 150 ms on 6k synthetic items |

### S3: platform layer

- **Build:**
  - the `BackgroundRuns` helper with the four runners moved onto it;
  - the Prism client (fixed errors, input-only pricing);
  - `ai_budgets` with per-feature and per-run caps;
  - a `SARVAM_TRAINING=opted_out` key-file confirmation (refuse without it, as for retention);
  - the V2 structured-output path and the reasoning `null` fix if S0 confirmed them.
- **Acceptance:**
  - all existing runner, restart and recovery tests pass unchanged, and duplicated runner code falls by
    ≥ 30% [A];
  - over-cap, missing-confirmation and setup errors refuse before any network access (asserted at the
    transport);
  - the ledger equals reported usage on fakes.

### S4: Learn with saved context

**User-facing outcome:** asking about one post brings in what else you saved on the subject, explained
simply, with chips showing exactly which items were used.

**Acceptance:**

| Check | Target |
| --- | --- |
| Context precision@5 (R1) | ≥ 0.8 |
| Disclosure (transport-level test) | Only allowed fields are sent; notes never |
| Citations | 100% of chips map to sent items |
| Regression | Existing Learn continuation and restart tests pass |
| Owner check | 10 real questions, with cost and latency recorded |

### S5: Ask My Library and connections

**User-facing outcome:** one question across the whole library gives a cited answer, says honestly when
nothing relevant is saved, and explains how the items relate.

**Acceptance:**

| Check | Target |
| --- | --- |
| Answerable questions (R1) | Cite ≥ 1 labelled-relevant item in ≥ 90% |
| Unanswerable questions (R1) | Say so in ≥ 90% |
| Relationship types (R2) | Accuracy ≥ 0.7, with "unrelated" precision ≥ 0.9 (no false strong relationships) |
| Spend | 0 connection-typing calls without an owner action |
| Restart | Mid-answer recovery is the same as Learn |

### S6: Research loop

- **Build:**
  - search providers (scholarly first, then the web API if approved);
  - the extraction upgrade and pypdf in the sandbox;
  - `0011`;
  - the stages of 3.4;
  - Prism ranking and verify (gates G2 and G3 below);
  - the plain summary;
  - the "Research this" dialog and progress UI;
  - erasure.
- **Prism adoption gates:**
  - **G2:** source ranking nDCG@5 at least 0.15 better than snippet-reranker order on R3.
  - **G3:** Prism's claim-support check agrees with labelled claims ≥ 0.8.

**User-facing outcome:** one action produces, in minutes, a report whose every finding shows the quoted text
of a page Chitragupta itself read, with a plain-language summary, without approving pages one by one.

**Acceptance:**

| Check | Target |
| --- | --- |
| Source recall (R3) | ≥ 70% of labelled-good sources found in a standard run |
| Evidence provenance | 100% from the app fetcher |
| Quotes | 100% of displayed quotes match their span |
| Caps | 0 calls or fetches over the run's caps |
| Restart (kill mid-stage) | Interrupted, 0 duplicate paid calls, holds settled, saved evidence reused |
| Owner check | 3 real research questions within the agreed cap |

### S7: hardening and acceptance

- **Suites:** full Python, mock UI and integrated suites, plus the Linux image suite run on its own for
  memory.
- **Soak:** a 2-hour mixed synthetic soak with backend peak ≤ 1.0 GiB.
- **Backup and restore:** with the new tables.
- **Docs:** learn.md, research.md, a new ask.md, docker.md, README.
- **Owner acceptance.**

---

## 10. Security and data-integrity invariants

1. **One authority.** The backend is the only writer and key holder. Models get no tools that act, no
   database and no network.
2. **Allowlisted disclosure** per feature. Notes, annotations, memories and private titles are never sent
   unless O2 allows it. Each answer records what was sent.
3. **Untrusted content.** Imported, fetched and retrieved text sits in delimited JSON blocks; output is
   rendered as allowlisted React elements only; no raw HTML, no images, no external links except listed
   sources.
4. **Finite cost.** Worst-case reservation, settled once, never refunded, with per-feature and per-run caps
   and no retry after uncertainty.
5. **Safe reading.** Only the existing fetcher. New parsers run only inside the sandboxed worker; there is no
   in-process fallback.
6. **Immutable evidence and append-only reports.** Prism and model labels are model-authored, never
   "verified".
7. **Complete erasure.** Every new table, FTS index and vector is covered; the ledger stays.
8. **No telemetry.** No egress beyond `api.sarvam.ai`, the approved search APIs and approved public reads.
9. **Invented fixtures only.** Live checks need owner approval with a ₹ cap.

## 11. Risks

| Risk | Likelihood / impact | Mitigation |
| --- | --- | --- |
| Own research loop quality lower than a mature agent | Medium / medium | Measured on R3 (source recall, finding accuracy); algorithm taken from published designs; prompts versioned |
| `sarvam-105b` JSON reliability without native structured output | Medium / medium | S0 check of `json_schema`; tolerant parse plus Pydantic validation; one corrective retry counted in the ledger (owner-visible) |
| Reasoning consumes small output limits | High / medium | Per-call floors learnt in D-75; continuation as in Research |
| trafilatura data loads after the seccomp filter | Medium / low | S0 probe; readability-lxml fallback; stdlib final fallback |
| Search API terms (Brave no-storage, Tavily training) | — | Owner decision O4; store only URLs and own fetched text |
| Prism poorly calibrated on English technical text | Unknown | Adopted only through gates G1–G3; deterministic fallbacks |
| Bundle growth | Medium / low | Lazy chunks; budget test |
| Stale UI tests hide regressions | Present | Repaired first in S1 |
| Training on API content if the opt-out is not set | Owner-dependent / high | S3 refuses without a recorded confirmation |

## 12. Decisions requiring owner input

| ID | Decision | Recommendation |
| --- | --- | --- |
| O1 | Spending limits: total allowance, request cap, per-feature and per-research-run caps | The owner will set these after review (as stated) |
| O2 | What Learn and Ask may send to Sarvam: other saved posts and repository excerpts, research evidence, accepted reports, earlier answers; notes? | Saved source text, evidence and reports yes; notes, titles and triage no |
| O3 | Research autonomy: a per-run `investigate` grant lets the app search and read up to N pages without per-page approval | Yes: ≤ 6 searches, ≤ 12 pages, ≤ 2 rounds per run; manual flow kept |
| O4 | General web search API: Brave (no training, no result storage) vs Tavily (training possible), or scholarly-only at first | Start scholarly-only; add Brave if general web search is wanted |
| O5 | Confirm replacing the earlier tool picks: **no GPT Researcher, no LangGraph**, app-owned loop on retained runners | Accept (sections 3–4) |
| O6 | Live checks: S0 Prism and V2 checks; per-stage owner runs | After O1 |
| O7 | Sarvam account: training opt-out set and zero retention still on | Required before S3 ships |

## 13. Open technical questions

1. Does `sarvam-105b` support `json_schema` and tools on V2, with usage parity in streaming? Does V1 `null`
   reasoning work? (S0 live)
2. Prism accuracy on English technical text; its rate limit; retention coverage. (S0 live)
3. Do trafilatura's metadata modules load data after the filter? (S0 probe)
4. Is Brave's no-storage clause compatible with storing own fetched page text cited from search results?
   (Owner or legal reading before O4)
5. Actual reranker latency and memory on this PC. (S2)
6. First-load and chunk sizes of the renderer stack under Next 16. (S0 and S1)
7. Best passage size for R1 recall versus prompt size. (S2)

## 14. Not in scope

Deployment or public access, Turso for the new features, X sync, lesson or memory revival, autonomous
actions, multi-agent or "deep research" fan-out, any provider besides Sarvam, removal of the Phase 3 M0–M9
engine and tables.

## 15. Next implementation step

After the owner reviews this revision and answers O5 (and O1 for any live check), the first step is **S0
offline**:
- the dependency and lock dry runs;
- the sandbox probe and extraction benchmark;
- the R1–R3 evaluation sets;
- the renderer bundle measurement.

It needs no spending and no live access. S1 (rendering, after repairing the stale UI tests) can start in
parallel because it depends on none of the open questions.

---

## 16. S0 results (2026-11-04, Claude Code; self-review)

**Verdict: PASS.**
- Every S0 item was run and recorded. One planned gate failed (G2); that is a measured result, not a defect.
- **Not done:** the general web-search provider (O4) stays open, so no web search was called.
- **Branch:** `main`, unstaged. Rule 7 forbids a new branch over the existing uncommitted planning docs.

**Data boundaries kept:**
- No library, Dev, personal or private data was read.
- The running app, `web/`, `.venv`, Docker volumes and backups were unchanged.

**Probes stayed in ignored throwaway locations under `tmp/s0/`:**
- the target directories `linux-site` and `win-site`;
- a copy of `web/`;
- the model cache;
- the page cache;
- the ledger.

A throwaway probe image was built and then deleted.

### 16.1 Dependency compatibility (`pip lock`, resolve only)

| Check | Result |
| --- | --- |
| trafilatura 2.3.1 + readability-lxml 0.9 + pypdf 6.21.4 against the current exact pins (`--uploaded-prior-to 2026-11-01`, wheels only) | Resolves. **No existing pin moves** |
| Packages added | 19 in total. readability-lxml needs only `lxml` 6.1.3, `lxml-html-clean`, `chardet` and `cssselect`; pypdf adds itself. trafilatura adds 14 more: babel (30 MB), dateparser, regex, htmldate, courlan, justext, tld, tzlocal, pytz, tzdata, python-dateutil, six, and others |
| Wheels | cp312 wheels exist for Windows and manylinux x86-64 |
| Web stack in a throwaway copy of `web/` | react-markdown 10.1.0, remark-gfm 4.0.1, rehype-sanitize 6.0.0, rehype-highlight 7.0.2, lowlight 3.3.0 (highlight.js 11.11.2), remend 1.4.0, @dagrejs/dagre 3.1.3: **106 lock entries** (103 MIT, 1 ISC, 1 BSD-3-Clause, 1 Apache-2.0), **no install scripts** |

### 16.2 Source extraction: sandboxes and quality

**Sandbox probes** (`scripts/s0/extract_probe*.py`):
- Each probe ran one page per worker process, as in production, on invented pages: an article, a docs page, a 1.5 MB page, a 3,000-deep hostile page, `text/plain` and a PDF.
- Python audit hooks recorded what ran after the sandbox was armed.

| Sandbox | Result |
| --- | --- |
| Linux seccomp (backend image, `--network none`, read-only, `cap_drop ALL`) | Proof `Seccomp 2`, `NoNewPrivs 1`, network and write denied. lxml, readability, trafilatura and pypdf import before the filter. **0** writes, sockets or process creations after arming; only `encodings.ascii` imported. Peak RSS ≤ 102 MiB of 512 |
| Windows zero-capability AppContainer (packages copied into the read/execute-only image) | AppContainer token, 0 capabilities, low integrity; all four load (lxml `.pyd` included), the same outputs, 9.0 s for all pages |

**Findings that change the design:**
1. **No third-party packages in the worker by default.** The Linux worker runs `python -I -S -B` (no site-packages), and the Windows image is stdlib-only by construction. S6 must add a pinned, hash-verified package directory: an explicit `sys.path` entry on Linux, and an extension of `create_runtime_image` on Windows.
2. **The seccomp filter refuses directory listings.** The `O_TMPFILE` mask contains `O_DIRECTORY`. trafilatura's justext fallback lists its stoplist directory lazily, so it fails post-filter unless `jt_stoplist_init()` runs before arming. Read-only file opens are allowed.
3. **lxml-based extractors return empty text** on the 3,000-level hostile page; stdlib extracts it. trafilatura returns empty for `text/plain`. The stdlib extractor therefore remains the fallback.
4. **Per-page cost** (Docker, precompiled, warm):
   - imports: lxml + readability about 0.6–1.2 s, trafilatura + stoplists +0.7–1.7 s, pypdf +0.2–0.5 s (stdlib worker 0.09 s);
   - a 1.5 MB page: stdlib 0.17 s, readability 0.47 s, trafilatura 1.7 s.

**Quality** (`scripts/s0/extract_benchmark.py`):
- The 72 R3 sources (68 unique URLs) were fetched once through the **app's own SSRF-safe fetcher**: 62 HTML pages, all fetched, one after a redirect hop. The 6 PDFs were fetched by a capped direct GET, because the app refuses PDFs today.

| Extractor | Quotes found (36) | Main content kept | Boilerplate leaked | Code blocks kept | Empty pages | p50 / max ms |
| --- | --- | --- | --- | --- | --- | --- |
| stdlib (current) | 35 | 0.943 | 0.944 | 0.899 | **2** | 16 / 176 |
| trafilatura (and `fast`, `favor_recall`: same or worse) | 35 | 0.886 | 0.446 | 0.996 | 0 | 62 / 1,108 |
| **readability-lxml** | **36** | 0.762 | **0.165** | 0.985 | 0 | 39 / 679 |

- **pypdf on 6 arXiv PDFs:**
  - it found 9 of 13 abstract-page quotes in the PDF text (line breaks, hyphenation and ligatures cause the misses);
  - it took 2.3 s p50 and up to 9.6–17.4 s on the host, which is close to the sandbox's 20 s CPU limit;
  - **2 of 6 PDFs exceed the fetcher's 2 MiB cap** (2.2 and 2.6 MB).
- **PDF support therefore needs** its own size cap, a page cap and a CPU budget (S6).

**Decision:** readability-lxml is the primary extractor. It has the best citation fidelity and the least boilerplate for 4 packages. The stdlib extractor is the fallback when readability's output is empty or much shorter than the stdlib main text, for `text/plain` and for hostile markup. trafilatura's extra coverage (0.886 vs 0.762) does not justify 15 more packages, 1–2 s more per page and the stoplist workaround. S6 measures whether the coverage gap loses findings on R3.

**Production defect found:**
- The current stdlib extractor returns **empty text** for W3C/WHATWG-style specification pages (2 of 62 here: CSP3, both copies).
- Cause: `extract_worker.py` treats `<head>` as a skipped region and waits for an explicit `</head>`, which HTML allows authors to omit.
- Today, Research saves empty evidence for such pages.
- Not fixed in S0, because it is production code outside the S0 authorization. The proposed repair ends the head region at the first body-content tag, with a failing-first regression test.
- **Repaired 2026-11-05 (owner-requested, PR #20):**
  - The head now ends implicitly at the first body tag or non-whitespace text, as HTML specifies.
  - `EXTRACTOR_VERSION` is now 2.
  - The stdlib extractor now has 0 empty pages and 36/36 quotes on the same 62 pages, with the other metrics unchanged.

### 16.3 Retrieval baseline (R1, offline, `scripts/s0/retrieval_eval.py`)

The setup is 300 invented items (439 passages) and 40 questions. The lexical leg ORs the question's words; the app's literal search ANDs them, which returns nothing for most natural-language questions. That gap is relevant to S2.

| Setup | recall@10 | precision@5 (capped) | nDCG@5 |
| --- | --- | --- | --- |
| Item vectors (bge-small) + FTS5, RRF: today's shape | **0.805** | 0.685 | 0.717 |
| Passage vectors + FTS5, RRF | 0.783 | 0.675 | 0.699 |
| Passage RRF top 30 + MiniLM reranker (`Xenova/ms-marco-MiniLM-L-6-v2`, revision `a0914435…`, 91 MB) | 0.793 | 0.687 | 0.717 |

- **Reranker:** no gain, and **1.4 s p50 per query** (30 pairs, 2 CPU threads). Its scores cannot separate unanswerable questions: one unanswerable question scored 1.59, above 24 of the 34 answerable ones. **The reranker is dropped.**
- **Pool and cost:** the top-15 pool contains 83.2% of the relevant items. Embedding all 736 texts took 93 s.

### 16.4 Live Sarvam and Prism checks (`scripts/s0/sarvam_checks.py`, hard ₹5 combined cap)

| Check | Result | Cost |
| --- | --- | --- |
| Local setup | Key present; `SARVAM_DATA_RETENTION=none` recorded (the app's loader accepts it). The workspace setting itself is visible only in Sarvam's dashboard. The owner confirms the training opt-out (D-77). No `SARVAM_PLAN` is stated, so Learn uses Starter's 4,096-token default | ₹0 |
| V1 `reasoning_effort: null` | Accepted; **0 reasoning tokens**. Learn's continuation `"none"` should become `null` (S3) | ₹0.0024 |
| V2 `json_schema` strict, non-streamed | Valid, schema-conforming JSON; 764 of 869 output tokens were reasoning ("low") | ₹0.0530 |
| V2 `json_schema`, streamed with `include_usage` | Valid JSON; a final usage chunk arrives; reasoning text is not streamed; automatic prompt caching seen (32 cached tokens) | ₹0.0614 |
| **V1 `null` reasoning + `json_schema`** | Valid JSON, **0 reasoning tokens, about 6× cheaper** than with reasoning. Adopted for the research loop's plan, extract and reflect steps | ₹0.0083 |
| Prism R1 relevance gate (40 requests, 15 candidates each) | Gate **G1 PASS**: precision@5 0.687 → **0.812**, nDCG@5 0.717 → **0.863**. At P ≥ 0.5: kept-set precision 0.832, recall 0.816, **6/6 unanswerable questions kept nothing** | ₹0.2628 |
| Prism R3 (12 requests: 72 source scores, 72 primary-source labels, 36 claim checks) | Source nDCG@3 **0.885** vs local bge 0.864 and MiniLM 0.840: gate **G2 FAIL** (+0.021 vs +0.15). Primary-source label precision 0.846, recall 0.917. Claim support **33/36 = 0.917**, gate **G3 PASS** (all 3 errors were supported → insufficient, the conservative direction) | ₹0.1994 |

**Spending:**
- **₹0.5872 of ₹5**: 56 calls, 0 open reservations, no refusals or retries.
- Prism averaged about ₹0.0066 per Learn/Ask gate and ₹0.017 per research question.
- This spend is recorded in the S0 ledger only, not in the app's `learn_spend` ledger.

### 16.5 Rendering (throwaway copy of `web/`, production build, Chromium, the app's real nonce CSP)

| Check | Result |
| --- | --- |
| First-load JS for `/` (renderer not loaded) | **150.9 KiB** transfer (budget 180) |
| Renderer route | 143.3 KiB first load plus **one lazy chunk of 115.7 KiB** (387 KiB decoded: Markdown, GFM, sanitize, 6 highlight.js grammars, dagre) |
| CSP violations | **0** |
| Hostile content in the answer | 0 `style` attributes, 0 scripts, 0 images, 0 `javascript:` links, 0 `on*` attributes |
| Tables | Alignment converted to classes (6 of 6 cells); no horizontal scroll at 320 px |
| Code | Class-based highlighting; language label and copy button on both blocks |
| Diagram | 4-node JSON flow drawn as SVG with geometry and classes only |
| Citations | `[L1]`/`[S2]` became links to their listed sources; an unknown `[L9]` stayed text |

**S1 notes:**
- Split highlighting and the diagram layout into their own lazy chunks.
- Pass the citation label as `data-label` (React's attribute name), the one bug the spike found.

### 16.6 Test suite and other findings

- **Full offline suite** (`unittest discover -q`, `.venv` CPython 3.12.0): **481 run / 477 pass / 3 skip / 1 error.**
  - The 4 new tests are `tests/test_eval_sets.py`; all pass.
- **The error is a pre-existing date-dependent test**, `test_learning_jobs.CardIntegrityTests.test_selecting_another_revision_stales_the_card_and_queues_the_new_revision`:
  - Its fixed clock (T0 = 2026-10-28 12:00 UTC) gives the policy a 7-day expiry. Revision selection queues through `learning/jobs.py`, which uses the wall clock, so since **2026-11-04 12:00 UTC** nothing is queued.
  - Proven by rerunning the test with `jobs.utcnow` pinned to T0 + 1 h, where it passes.
  - S0 did not cause it. Proposed test-only fix: inject the test clock into the library's learning sync, or derive the policy expiry from the wall clock in that test.
  - **Repaired 2026-11-05 (test harness only):** the shared `LearningCase` routes `jobs.utcnow` to the test clock. A new regression proves that expiry still blocks queuing on the repository path; it fails when expiry is disabled, and passes with the wall clock set to 2099.
- **Guard false positives:** the guard denied two Bash heredocs as an "environment dump" and a "non-project interpreter". One wrote a scoring script that reads no environment; the other appended this documentation. Both were written with the file tools instead. Nothing was bypassed and no credential was read or printed.
- **Unrelated working-tree change:** a `.gitignore` edit not made by this session (Spec Kit / `.agents/skills/speckit-*` entries, written 20:23) is preserved untouched.

### 16.7 Plan changes and artefacts

**Changes** (sections 1, 6 and 9 annotated):
- readability-lxml is the extractor, not trafilatura;
- the reranker is dropped;
- the Prism relevance gate is adopted for Learn and Ask (re-checked on the real index in S2 and S4);
- Research ranks sources by local similarity and uses Prism's primary-source label and claim check;
- the research loop's JSON steps use V1 with `reasoning_effort: null` and `json_schema`;
- S1 also fixes the date-dependent test;
- S6 must:
  - add pinned packages to both sandboxes;
  - preload anything that lists directories;
  - repair the stdlib `<head>` defect;
  - bound PDFs separately.

**Tracked artefacts:**
- `tests/eval/`: the R1 library (invented), R1 questions, R2 pairs, R3 public sources;
- `tests/test_eval_sets.py`;
- `scripts/s0/`: probes, benchmark, retrieval evaluation, the live checks with their ledger, scoring.

**Ignored artefacts:** `tmp/s0/` (packages, page cache, model cache, ledger, raw outputs, web copy).

**S1 readiness:** S1 has no open technical blocker. The renderer stack is proven under the CSP and the bundle budget. Its prerequisites are the stale UI specs and the date-dependent test. S1 is **not authorized**: the next gate is the owner's decision to approve S1.

## 17. S1–S7 results (2026-11-05, Claude Code; self-review)

Owner-authorized continuous S1–S7 (D-77 decisions; ₹5 for S0–S7). Spend: **₹2.7585 of ₹5** (S0 ₹0.5872, live
check ₹1.2375, production-path evaluation ₹0.9338), 0 open holds; ledger `tmp/s7/spend.json`. Evidence, commands
and owner items: "Current handover" in [decisions-and-progress.md](decisions-and-progress.md).

| Stage | Verdict | Evidence | Not met / pending |
| --- | --- | --- | --- |
| S1 | PASS | Adversarial fixtures, 0 CSP violations, axe 0, `/` 151.6 KiB ≤ 180, mock suite green | Owner reviews `/gallery` |
| S2 | PASS | R1 recall@10 0.803; search p95 128.9 ms on 6k items; isolation and erasure tests; backfill 1,300 items at peak 567 MiB ≤ 716.8 MiB | Reranker withdrawn by S0 (16.3) |
| S3 | FAIL (one criterion) | Caps and missing confirmations refuse before the transport; ledger = usage on fakes; `SARVAM_TRAINING` confirmation; `json_schema` + `reasoning_effort: null` | The four existing runners were not moved onto the shared helper, so the ≥ 30% duplication cut is not met |
| S4 | PASS | Context precision@5 **0.845** (≥ 0.8); transport-level disclosure test; chips only for sent items (unknown labels removed); Learn suite unchanged and green | Owner: 10 real questions |
| S5 | FAIL | R2 accuracy **0.70** (≥ 0.7); 0 typing calls without an owner action; restart test; unanswerable said so 2/2 (R1 abstention 6/6) | R2 "unrelated" precision **0.75** < 0.9; Ask ≥ 90% citation **not demonstrated** (2/2 measured) |
| S6 | BLOCKED (one criterion) | Live run: 4 pages read, 4/4 quotes match their span; provenance only from the app fetcher; caps, restart and erasure tests; G3 0.917 (S0) | R3 source recall needs general web search (O4 open); owner: 3 real questions |
| S7 | PASS except the soak (waived) | Python 524 run / 521 pass / 3 skip; integrated **115/115**; mock affected specs 353/0 failed after the last web changes (full run 516/0 before them); Prism isolation regression; backup/restore keeps the new tables; docs updated | 2-hour soak with answers waived by the owner (run 1: 120 min, peak 442 MiB, answers refused after the allowance; run 2: 17 min clean) |
