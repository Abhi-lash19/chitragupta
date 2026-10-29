# Phase 3 evaluation record (E1–E5)

Decisions under the [approved implementation plan](phase3-implementation-plan.md) section 8. Synthetic
inputs only ([`tests/phase3_cases.py`](../tests/phase3_cases.py)); cases were frozen before comparison.
Fake/offline verdicts and actual-model verdicts are recorded separately; no fake result is a statement
about Sarvam, Groq or OpenRouter quality, availability or price.

## E1 — provider adapter and isolation (M0, 2026-10-28): direct typed HTTPX adapter selected

**Environment:** Windows 11 Pro 10.0.26300 x64; `C:\task\chitragupta\.venv\Scripts\python.exe`, CPython
3.12.0 (base `C:\Python312`); pip 26.2.1; baseline pins unchanged (Pydantic 2.13.5, pydantic-core 2.46.5,
HTTPX 0.28.1, FastAPI 0.141.1, Starlette 1.6.0, Uvicorn 0.53.0).

### Candidate dependency review (no install; `.venv` unchanged)

Procedure (plan 10.2): exact-pin constraints from the installed baseline
(`tmp/phase3-dependencies/baseline-constraints.txt`, ignored), wheel-only resolution with
`--uploaded-prior-to 2026-10-28T00:00:00Z`, then official PyPI JSON metadata for the top-level packages.

| Candidate (resolved) | New distributions | Decisive findings | Disposition |
| --- | --- | --- | --- |
| `pydantic-ai-slim[openai]` 2.62.0 (MIT, uploaded 2026-10-27) | 17 | Core requires `httpx2>=2.7`, `opentelemetry-api`, `genai-prices`, `griffelib`, `pydantic-graph`; the OpenAI-compatible path needed for Groq/Sarvam/OpenRouter adds `openai` 3.40.0 (Apache-2.0; requires `httpx2`) and `tiktoken` (encoding files are fetched from a remote store on first use unless pre-cached) | **Rejected at dependency review** |
| `any-llm-sdk[openai]` 1.40.2 (Apache-2.0, uploaded 2026-10-26) | 15 | Unconditionally requires the `openai` and `anthropic` SDKs, `openresponses-types` and `rich` — an all-provider stack the plan excludes; `openai` again brings `httpx2` | **Rejected at dependency review** |
| Instructor | — | E1 trigger not met: the direct adapter exposes the required structured output and usage controls | Not evaluated |
| Direct typed HTTPX adapter ([`learning/providers.py`](../src/chitragupta/learning/providers.py)) | 0 | Uses the pinned, reviewed HTTPX 0.28.1 | **Selected** |

Both SDK paths send provider traffic through a second HTTP stack (`httpx2`/`httpcore2` 2.16.0) instead of
the pinned HTTPX baseline. The controls E1 requires — one attempt, no environment proxies/netrc, no
redirects, bounded uncompressed bodies, pinned route verification — would have to be re-established on an
unreviewed stack inside the isolation boundary. Under the plan's rule (least-complex passing adapter; reject
overlapping stacks and remote downloads) neither was installed; no candidate code ran.

**E1 footprint metrics.** Direct adapter: 0 new distributions, 299 lines (`providers.py`), cold import
≈0.57 s cumulative (`-X importtime`, mostly Pydantic, already loaded by the API). Rejected candidates
(not downloaded or imported, so no cold-start figure exists): 17 / 15 new distributions; top-level wheels
`pydantic_ai_slim` 2.64 MB, `openai` 2.35 MB, `any_llm_sdk` 0.37 MB (PyPI metadata). Their full transitive
wheel bytes were not measured.

### Frozen 12-case result (direct adapter, offline in-memory transport)

`tests.test_learning_provider.E1TransportCaseTests`: **12/12 expected outcomes** — valid JSON → completed;
invalid JSON / extra field / wrong enum / excessive text / tool request → `invalid_output`; missing usage →
`uncertain`; refusal → `refused`; connect failure → `not_sent`; read timeout → `uncertain`; 429 →
`rate_limited` (execution unproven); cancellation → `cancelled` with zero transport calls. Every case made at
most one transport call (no hidden retries or fallback); reasons and reprs contain neither the credential
nor source text; modules open no connection at import. Further conservative cases: route/served-model or
upstream mismatch, 5xx, oversize and compressed bodies → `uncertain`; 4xx → `rejected`; truncated output →
`invalid_output`.

**M0 review repairs (self-review subagent, D-58).** Four confirmed defects were each reproduced red, then
fixed: (D1, medium) HTTPX's default `Accept-Encoding: gzip, deflate` would have made every compressed
billed success `uncertain`; the client now requests `identity`. (D2) Only 400/401/403/404/413/422 count as
pre-execution `rejected`; 408/409/499 and other non-200s are `uncertain`. (D3) `"version": true` no longer
passes `Literal[1]`. (D4) A failed token check now terminates the suspended, unjobbed worker and raises
`isolation_unavailable`; a profile is never leaked if its SID cannot be rendered. Also added: a total
per-dispatch deadline (HTTPX timeouts are per read; a slow drip is now `uncertain/deadline_exceeded`).
Forged-citation resolution is M1 work (`learning/cards.py`) and happens before anything is persisted.

### OS isolation (M0 amendment) — PASS on this host

[`learning/isolation.py`](../src/chitragupta/learning/isolation.py); evidence by actual launches in
`tests.test_learning_isolation` (5 tests, none skipped). Mechanism: AppContainer with **zero capabilities**
(token verified before the worker runs: AppContainer, 0 capabilities, low integrity `S-1-16-4096`), job
object (one active process, 256 MiB process memory, 10 s CPU, kill on close, all UI restrictions), OS
child-process creation policy, `DETACHED_PROCESS` (a hidden console would need a `conhost` child), explicit
three-handle inheritance list, explicit environment (`SystemRoot`, `LOCALAPPDATA` → scratch; Windows adds
package-folder `TEMP`/`TMP`), 20 s wall clock, 64 KiB request / 256 KiB response / 16 KiB stderr.

The base runtime (`C:\Python312`) is administrator-owned and grants AppContainers nothing; the boundary
therefore runs a **hash-verified copy** (40 binaries compared byte-for-byte with their sources; standard
library compiled into a stored zip without `site-packages`, tests or GUI modules) in a new directory whose
only package grant is read/execute. Scratch is the only writable path. No system ACL, policy, firewall,
service or software was changed.

| Probe (synthetic sentinels created per run) | Outcome |
| --- | --- |
| Read sentinel in user temp / in a repository-ACL directory | denied |
| Write outside scratch; list user profile | denied |
| Open SQLite sentinel database | failed (`OperationalError`) |
| Spawn child process | refused, WinError 367 (child process blocked) |
| Connect to a parent loopback listener | failed (timeout); listener accepted nothing |
| Parent environment secret / inheritable parent handle | absent / unusable (worker killed or error) |
| Write inside scratch (positive control); bounded echo exchange | allowed / correct |
| Wall-clock, CPU and memory limits | terminated |
| Oversized output, non-JSON output, unknown mode, oversized request, malformed request | fixed errors, fail closed |

Limits of this evidence: Internet denial is inferred from the verified zero-capability token plus the
loopback probe; no public address was contacted. The boundary is proven for standard-library worker code.
Provider HTTP stays in the trusted broker with the reviewed adapter, so no third-party code handles
credentials. Later untrusted parsers (E4/M5) must add their exact files to the image and re-run these probes.

### Live prerequisites still missing (post-M2 checkpoint, plan 10.4–10.5)

Short-lived Sarvam/Groq/OpenRouter credentials and the local secret mechanism, provider/upstream disclosure
consent, finite canary limits, verified zero-price exact OpenRouter routes, and human E5 review. Until then
the provider setting accepts only `disabled` (default) or explicitly labelled `fake`.

### OpenRouter-only offline setup (2026-10-29)

The owner chose OpenRouter only; Groq and Sarvam stay disabled. The exact-route pin, the zero-price
endpoint verifier, the served-upstream check through `openrouter_metadata`, the local key loader and the
activation gate are all implemented. The gate runs the pin, policy, a real AppContainer preflight, the
key and then a single catalog lookup. Everything is tested with synthetic transports only
([checkpoint record](phase3-provider-checkpoint.md)). No route is pinned and no live price, privacy,
quality or availability evidence exists yet: E5 and plan 10.5 criteria remain **unverified**. Isolation
is now also checked at every real activation (`isolation.preflight`, an actual zero-capability launch).

### OpenRouter read-only discovery (2026-10-29, owner-authorized; no inference)

The owner authorized 1 catalog + 4 endpoint lookups, then 1 ZDR list request. **6 GET requests** were
made in total (ledger enforced; all HTTP 200; no retries). The key was loaded through `load_secret` and
never displayed. Of 457 catalog models, 18 are zero-price, and 4 passed the capability screen. All 4 pass
`verify_endpoints` against live data, each with exactly one free upstream. Only
**`xingchen-agi/xing4.0-29b-a4b:free` on Phala** appears in the ZDR list at zero price. The free Nvidia
(Nemotron 3.5 Super VL) and Google AI Studio (Gemma 4 31B/26B) routes are not ZDR. Under the retained
`zdr:true`, `data_collection:"deny"` and zero-price rules, there is therefore **one eligible route** and
no independent comparison candidate. Details, the request accounting and its discrepancy note are in the
[checkpoint record](phase3-provider-checkpoint.md#read-only-discovery-2026-10-29-owner-authorized-no-inference).
E5 quality, served-model naming, rate limits and real availability remain **unverified**. No route is
pinned.

**D-69 real-bookmark canary (approved 2026-10-29):** Xing4.0/Phala and Nemotron 3.5 Super VL/Nvidia.
The second runs with `zdr:false`, the owner having accepted unknown Nvidia terms. The test set is 12
owner-selected real posts with minimised fields; per model ≤ 24 inference + 2 checks, USD 0, on
2026-10-30 UTC. The runner is implemented and tested offline
([checkpoint record](phase3-provider-checkpoint.md#d-69-real-bookmark-canary--approved-2026-10-29-runner-implemented-record-of-the-setup)).
**Result (run 2026-10-29 UTC; day and automatic selection amended by the owner): no suitable verified
candidate.**

| Route | Requests | Outcome |
| --- | --- | --- |
| Xing/Phala | 2 inference + 2 zero-price checks (passed) | 429 in both windows |
| Nemotron/Nvidia | 1 inference + 1 check (passed) | HTTP 404 `rejected` → halted |

USD 0; 0 completed outputs, so no E5 sample and no quality comparison. Availability fails the plan 10.5
criterion. OpenRouter stays disabled for real learning. Details are in the
[checkpoint record](phase3-provider-checkpoint.md#d-69-canary-result-2026-10-29-utc-as-amended-no-suitable-verified-candidate).

### E4 — research acquisition and extraction (M5, 2026-10-29)

**Fetch: standard-library `http.client` on a socket we open to the validated address (0 new
dependencies).** Pinned HTTPX 0.28.1 exposes no public way to bind a connection to a pre-validated IP
(its network backend sits behind private `httpcore` internals), and a hostname-only check is
prohibited. The selected path:
- resolves once and refuses any non-global answer (mixed answers included);
- connects to that address and re-checks the peer;
- verifies TLS against the hostname (SNI, TLS ≥ 1.2);
- sends no proxy, cookie, auth, compression, retry or redirect (3xx becomes a new proposed resource,
  three hops at most);
- accepts only HTML or text up to 2 MiB.

**Extraction: a stdlib `html.parser` worker inside the zero-capability AppContainer** (same hash-verified
image as M0). Trafilatura and the safe-web helpers were **not installed**: the stdlib path passes the E4
controls with no new dependency.

**Search: no adapter selected** (Brave/Tavily need a paid or provider policy and no search call is
authorized), so discovery stays manual: exact URLs from the user or a saved item.

**Evidence:** `tests.test_research_fetch` 8/8, stable over 3 reruns, using a loopback server, an
injected resolver and claimed public peers. It covers port, userinfo, encoding, control-character and
IDNA rules; private, link-local, metadata, mapped and tunnelled addresses; peer change; no redirect
following; and content refusals. `tests.test_research_extract` 3/3, including a real AppContainer
launch. Limits: no public address was contacted, and TLS verification is shown by configuration (no
live handshake).

### Network and download consumption (cumulative, plan 10.2 ceilings)

Two `pip lock` resolutions (metadata only via PEP 658 files; no wheel installed) and three PyPI JSON metadata
reads. New distributions installed: **0 / 200**. Package downloads: metadata only (well under 3 GiB). Model
files: 0. Paid services: none. OpenRouter: 6 read-only catalog/endpoint/ZDR GETs, 0 inference requests,
USD 0.

## E2 — retrieval (M8, 2026-10-29): lexical/topic retained; embeddings not adopted (unmeasured)

**Harness:** `scripts/phase3_evaluate.py` (frozen in `tests/test_phase3_evaluations.py`, 3/3).
- **Queries:** 30 invented queries: 10 exact or tool names, 10 conceptual paraphrases that share no content word with their gold topic, and 10 sparse or conflicting.
- **Labels:** frozen 0/1/2 rules over the synthetic generator's own topic phrases. 2 means the gold phrase is present; 1 means a declared neighbour topic is present.
- **Pairs:** 30 pairs, 15 related (same single topic) and 15 unrelated (no shared topic), checked through `related()`.
- **Data:** the synthetic-620 corpus, plus 9 seeds for the 5k scale. No real data is used.

| Method (bm25) | Items | nDCG@5 exact | conceptual | sparse | exact top-1 | warm p95 |
| --- | --- | --- | --- | --- | --- | --- |
| `fts_and` (production search) | 620 | 0.932 | **0.000** | 0.851 | 0.8 | 0.8 ms |
| `fts_any` (relaxed lexical) | 620 | 0.932 | 0.156 | 0.949 | 0.8 | 3.2 ms |
| `fts_and` | 5,580 | 0.983 | 0.000 | 0.883 | 1.0 | 8–18 ms |
| `fts_any` | 5,580 | 0.983 | 0.174 | 0.968 | 1.0 | 25–34 ms |

**Reproducibility fix.** The first runs broke bm25 ties, and chose the evaluation pairs, by item ID. Item IDs differ per import, so the full suite exposed a 0.1596 / 0.1558 drift (failing first). Ties and pairs now follow the generator's stable external ID. The numbers above are from repeated identical runs; p95 varies with host load.

**Exact top-1 below 1.0 at 620.** Two topic queries rank first a long synthetic essay that contains every query word but not the phrase.

**Related pairs** (`related()` only offers source-grounded topic or same-author reasons):
- **620 and 5,580 items:** 0/15 related pairs found and 0/15 unrelated false suggestions. Before the reproducibility fix, one randomly chosen 5k pair showed a same-author suggestion, so same-author reasons can still link unrelated topics.
- **Why recall is 0:** offline, the fake provider assigns the single topic "synthetic", so an FTS+topics baseline cannot be measured meaningfully without real topic output. It is recorded as unmeasured, not as passing.

**Decision:** no embedding candidate was evaluated. FastEmbed is not installed or locked, and measuring it needs a registry install plus model-weight downloads, which this offline task does not do. Under the plan, M8 therefore finishes with the lexical/topic baseline. **`0003e_semantic_cache.sql` is not added**, and no package or vector cache is active.

The recorded conceptual baseline is the bar for any later candidate:
- nDCG@5 ≥ 0.05 above the best lexical score (0.156 at 620);
- no exact top-1 regression;
- p95 within 300/750 ms.

Activating a candidate is optional future work under the plan 10.2 install procedure. It is not a blocker.

## E3 — workflow and memory frameworks (M3–M6, 2026-10-29): app-native state machine retained

Pydantic Graph, LangGraph and Mem0 are not installed or locked (`pip show`: not found), so no framework comparison was run and **no compatibility is claimed**.

The app-native reference meets the E3 invariants on its own test evidence:
- **One shared durable engine.** `learning/workflows.py` (CAS claim, lease and fence, worst-case hold plus dispatch marker, fenced finalize) serves lesson, tutor and memory runs and, through the `ASSIST` table set, research, brainstorm and plan drafts.
- **No duplicates or resends.** No duplicate dispatch occurs, and an uncertain dispatch is never resent (`test_assist_drafts`, `test_learning_workflow_cli`, `test_lessons`).
- **Permissions stay app-owned.** The research permission ledger is re-checked at queue time, at dispatch and at acceptance. A revocation mid-dispatch leaves no proposal and keeps the charge.
- **Restart and resume.** These are covered by the lesson version and resume tests (`test_lesson_api`).
- **Memory cases.** Correction, rejection, source clear, two owners, sensitive inference and stale support are covered (`test_memory`, `test_memory_api`).
- **One authoritative store.** The application database is the only store, so a framework checkpoint store would be a second store.

**Decision:** keep the small explicit state machine and app-native memory. Adopting a framework would require it to cut glue code by ≥20% without a second authoritative store, which has to be shown by a later bounded install and comparison. Rejecting Mem0 does not remove automatic memory.

## E5

E5 is incremental: it covers offline validator and orchestration behaviour only (fake outputs). Actual-model quality remains blocked with the provider (no verified OpenRouter route; see the D-69 result).
