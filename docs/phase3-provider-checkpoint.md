# Phase 3 post-3A provider checkpoint — OpenRouter setup record (plan 10.4–10.5)

**Status (2026-10-29): owner-authorized read-only discovery complete (6 GET requests, no inference);
one ZDR zero-price route found; awaiting owner pin/canary decisions. Groq and Sarvam disabled (owner
chose OpenRouter only).** The key was read only in memory through `load_secret`; it was never displayed,
written or changed. No inference endpoint was called, no account or privacy setting was changed, and no
route is pinned (`PINNED_ROUTE = None`), so OpenRouter cannot be activated yet. Canary inputs are
synthetic only. The copied export, private data and the owner's library database are never canary
inputs.

## What is implemented (offline, synthetic tests only)

| Control | Where | Behaviour |
| --- | --- | --- |
| Local key | [`learning/openrouter.py`](../src/chitragupta/learning/openrouter.py) `load_secret` | Reads only the Git-ignored repository-root `.env.chitragupta-ai-local` (`.env.*` rule). It must be a regular file, not a link or reparse point, and at most 4 KiB. Only `OPENROUTER_API_KEY` becomes an in-memory `Secret`, and `Secret` never renders. `GROQ_API_KEY`/`SARVAM_API_KEY` lines are tolerated but never used. Any other key, duplicates or malformed lines refuse. The shell environment and `.env.chitragupta-dev` are never consulted. Fixed error codes never echo values. |
| Exact route | `Route` / `PINNED_ROUTE` | One exact model ID and one upstream (`only` = `order` = `[slug]`) with `allow_fallbacks:false`, `require_parameters:true`, `data_collection:"deny"`, `zdr:true` and `max_price` zero for prompt, completion, request and image. Router aliases (`openrouter/*`) are refused, as are `models`, `route`, `plugins` and tool keys in any profile. The route is part of the policy `config_hash` (work identity). |
| Price/route evidence | `verify_endpoints`, `zero_price_upstreams` | Accepts only the pinned model served by exactly one pinned upstream. Every price field must be exactly `"0"`, with no time-based overrides. Status must be OK. `max_tokens`/`temperature`/`response_format` must be supported, with enough context and completion room. The SHA-256 snapshot digest excludes live uptime/latency figures. |
| Catalog lookup | `fetch_endpoints` | Exactly one `GET /api/v1/models/{author}/{slug}/endpoints`. No retry, redirect, proxy or compression; at most 512 KiB. |
| Served-route check | `providers.OpenAICompatibleAdapter` | OpenRouter requests send `X-OpenRouter-Metadata: enabled`. The single `selected` upstream in `openrouter_metadata` must equal the pin, there must be at most one upstream attempt, and the served `model` must match. Anything else is `uncertain/route_mismatch`, never success. |
| Activation gate | `openrouter.activate`, CLI `learning-run --provider openrouter` | Order: pin present → usable OpenRouter policy → real AppContainer preflight (`isolation.preflight`) → key file → one catalog lookup → verification. Any failure stops before a chat request. `serve --learning-provider openrouter` only lets a policy name the pinned route; it never reads the key or dispatches. |
| Policy/budget | `jobs._validate_policy`, `budgets` | An OpenRouter policy must be USD with zero prices and zero day/batch/session caps; holds are therefore zero. `day_request_cap` is the request ceiling. Uncertain results keep their hold, with no retry or provider switch. |

Evidence: `tests/test_openrouter.py` and the extended `tests/test_learning_provider.py` /
`tests/test_learning_isolation.py` cover changed price, removed/wrong upstream, model mismatch,
fallback injection (two attempts / two selected upstreams), missing metadata, 429, redirect, oversize,
compressed and malformed catalogs, missing isolation and unpinned activation (zero requests, key unread),
and a zero-price worker run that spends 0 and stops at the request cap. Results are in the
[Current handover](decisions-and-progress.md#current-handover-2026-10-28).

## Official documentation findings (public pages read 2026-10-29; most pages are undated)

- **Routing:** `provider.only`/`order`/`allow_fallbacks`/`require_parameters`/`data_collection`/`zdr`/
  `max_price` (USD per million tokens; "will prevent your request from running if the price is not
  available"). The `models` array is a fallback list that can bill a paid model, so it is refused here.
- **Served upstream:** the chat response has no top-level provider field. It is reported only in
  `openrouter_metadata.endpoints.available[].{provider, selected}` when the request opts in via
  `X-OpenRouter-Metadata: enabled`.
- **Endpoints API:** bearer authentication. Its 403 text mentions management keys, so a normal key may
  be refused; if so, activation fails closed with `route_lookup_failed`. Pricing is given as USD-per-token
  strings with optional `overrides`. The schema has **no training/retention fields**.
- **Privacy:** by default OpenRouter stores metadata (token counts, latency) but not prompts/outputs.
  Prompt logging and OpenRouter's own training use are opt-in. Upstream training is governed by separate
  account settings for **paid and free** models. `zdr:true` routes only to ZDR endpoints (list:
  `GET /api/v1/endpoints/zdr`). The ZDR page notes CSAM screening of all traffic from 2026-10-27.
  **Free-endpoint training/retention terms are not documented publicly: still UNKNOWN.**
- **Free variants:** no charge for the `:free` model itself; rate limits differ (earlier record: 20/min,
  50/day under 10 purchased credits).

## Read-only discovery (2026-10-29, owner-authorized; no inference)

**Request accounting.** Authorizations were exact: (a) at most 1 catalog + 4 model endpoint lookups,
then (b) exactly 1 authenticated `GET /api/v1/endpoints/zdr`. A local ledger was incremented before each
request and refused anything over budget. Final ledger: catalog **1/1**, endpoints **4/4**, ZDR **1/1**,
for **6 requests in total**, all HTTP 200, with no retry, redirect, proxy or compression. The owner's
second instruction refers to a "one-request discovery overrun". The ledger shows each authorization was
used exactly, with no extra request; 5 requests (1 + 4) were made before the ZDR authorization. That
exceeds only the earlier *proposed* "≤ 3 discovery catalog requests" in the limits table below. That
figure was a proposal, which the owner's explicit 1 + 4 authorization replaced. This discrepancy is
recorded here; no further request was made to resolve it. The responses are public catalog data held
outside the repository. No key, header or credential was saved.

**Catalog (`GET /models`, unauthenticated):** 457 models; 18 zero-price, excluding the `openrouter/free`
alias, which is refused by design. The earlier shortlist (`gpt-oss-20b:free`, `gpt-oss-120b:free`,
`llama-3.3-70b-instruct:free`) is **no longer listed**. Excluded: no `response_format` (Inkling ×2,
Nemotron Lightning/Ultra, Nemotron Omni, Laguna ×2, North-mini-code, content-safety); not text
generation (Lyria ×2); mandatory reasoning (Flint, LFM2.5 2.6B); preview expiring 2026-12-31 (Dots3-Note).

**Endpoint lookups (4 candidates):** each has exactly one zero-price upstream. Every one has
`status` 0, prices exactly `"0"` with no overrides, and supports `max_tokens`/`temperature`/
`response_format`. All pass the repository's `verify_endpoints`, and `data.id` keeps the `:free` suffix.
The endpoint schema has no ZDR or training fields.

| Model | Free upstream (tag) | In the ZDR list? |
| --- | --- | --- |
| `nvidia/nemotron-3.5-super-vl:free` | Nvidia (`nvidia`) | **No.** Only paid upstreams of this model are ZDR. |
| `google/gemma-4-31b-it:free` | Google AI Studio (`google-ai-studio`) | **No.** Only paid upstreams are ZDR. |
| `google/gemma-4-26b-a4b-it:free` | Google AI Studio (`google-ai-studio`) | **No.** Only paid upstreams are ZDR. |
| `xingchen-agi/xing4.0-29b-a4b:free` | Phala (`phala`) | **Yes.** Zero price, status 0. |

**ZDR list (`GET /endpoints/zdr`, 1,087 entries):** only 3 entries are zero-price. Of those, only
`xingchen-agi/xing4.0-29b-a4b:free` on Phala is a text chat model; the other two are a reranker with
status −2 and an audio model. Neither the `nvidia` nor the `google-ai-studio` tag appears anywhere in the
list. None of the other 14 zero-price catalog models has a ZDR zero-price endpoint.

**ZDR-compatible shortlist under `zdr:true` + `data_collection:"deny"` + zero price: one route.**

| Field | Value (verified 2026-10-29) |
| --- | --- |
| Model / upstream | `xingchen-agi/xing4.0-29b-a4b:free` / slug `phala`, name `Phala` |
| Model | Open-weight MoE, 29B total / 4B active (TeleAI, China Telecom); text only |
| Context / max output | 262,144 / 235,929 tokens |
| Parameters | `response_format`, `structured_outputs`, `max_tokens`, `temperature`, `seed`, `reasoning` (optional, **enabled by default**); `tool_choice` function/required unsupported (not used) |
| Last 30 min snapshot | p50 latency 0.48 s, p90 3.6 s; 1-day uptime 99.86 % |

**Remaining uncertainties:**
- **Reasoning tokens:** reasoning is on by default and would consume the 1,500-token output cap. The
  route currently cannot send a reasoning setting (`Route.profile` sets only `provider`), so a small,
  reviewed code change is needed before a canary.
- **Served model name:** whether the response `model` keeps `:free` is unverified (a mismatch fails
  closed).
- **Phala's own terms:** these were not read. ZDR status rests on OpenRouter's list.
- **Quality, rate limits and availability:** unknown until a canary runs. Only one route qualifies, so
  there is no independent second candidate for E5 comparison.
- **Free Nvidia/Google routes:** these could be used only by relaxing ZDR, which the agent will not do.

## Owner configuration steps (the owner does these; never paste a key into chat)

1. **OpenRouter account:** in privacy settings, disable training for both paid and free models and keep
   prompt logging off. Enable ZDR enforcement if you want it account-wide (requests already send
   `zdr:true`). Purchase no credits; a negative balance can block even free calls.
2. **Short-lived key:** create a dedicated key named e.g. `chitragupta-canary`, with the lowest credit
   limit allowed. Note its expiry/revocation date (proposed below).
3. **Local file:** create `C:\task\chitragupta\.env.chitragupta-ai-local` in your own editor, containing
   one line `OPENROUTER_API_KEY=<key>`. Check it is ignored with `git check-ignore -v .env.chitragupta-ai-local`,
   which should report the `.env.*` rule. Do not reuse `.env.chitragupta-dev`.
4. **Revocation:** after the canary expires, delete the key in OpenRouter and delete the local file.
5. **Consent message:** reply with the decisions below (or your changes to them).

## Proposed finite canary limits (owner to approve or amend)

| Limit | Proposed value | Enforced by |
| --- | --- | --- |
| Expiry | One UTC day of your choice; policy `expires_at` = end of that day; key revoked afterwards | policy expiry (code); key revocation (owner) |
| Discovery | **Done:** 6 read-only requests (1 catalog, 4 endpoint lookups, 1 ZDR list); no more proposed | ledger (see discovery) |
| Candidates | **1** ZDR zero-price route (Xing4.0 on Phala); the pin is a reviewed code change | `PINNED_ROUTE` |
| Inference | 24 synthetic card requests in two windows ≥ 1 h apart (12 + 12), including failures | `day_request_cap = 24` (one-day policy); `--max-jobs 12` per run |
| Catalog per run | 2 (one per run activation) | one lookup per `learning-run` |
| Total further requests | 24 + 2 = **26** | sum of the above; no automatic retry anywhere |
| Tokens per request | `max_input_tokens` 4,000 (UTF-8-byte bound), `max_output_tokens` 1,500 | policy; route `max_output_tokens` |
| Tokens total | input ≤ 96,000, output ≤ 36,000 (worst case, 24 requests) | per-request ceilings × request cap |
| Time | 30 s per request (adapter deadline); `--max-seconds 600` per run; ≤ 2 h total | adapter/worker |
| Concurrency | 1 | single worker |
| Money | **USD 0** for price, day, batch and session caps; `max_price` 0; no credits/top-up/paid fallback | policy validation + request preferences |
| Rate limit / uncertainty | 429 → `rate_limited`, held, end the window; timeout/mismatch → `uncertain`, no retry | adapter + jobs |
| Disclosure | Synthetic post text, synthetic author handle/title/language, body-state/truncation flags, sent to OpenRouter and the one pinned upstream (Phala) | card context DTO |
| Persistence | Cards and category suggestions stored in a **disposable local synthetic database** only | policy `persist_cards`/`persist_categories` |
| Human E5 review | You score all completed outputs (≥ 24) with the plan 10.5 rubric | owner |

Procedural rather than code-enforced: the discovery and catalog-request counts, and the number of
`learning-run` invocations. Code counts dispatched requests per policy day, not catalog lookups.

## Decisions requested from the owner (once)

1. Approve or amend the limits above, and name the canary day.
2. Disclosure consent for the synthetic fields listed, to OpenRouter and Phala.
3. Confirm the account settings in step 1 (the key file exists: discovery loaded it).
4. ZDR policy: kept as `zdr:true` (owner, 2026-10-29). Decide whether Xing4.0-on-Phala is acceptable as
   the **only** candidate (from a lesser-known model family, with a single upstream and no ZDR
   alternative), or end with "no suitable verified candidate".
5. Approve pinning `PINNED_ROUTE = Route("xingchen-agi/xing4.0-29b-a4b:free", "phala", "Phala")` and a
   reviewed change that sends a reasoning-off setting for this route. That change needs focused tests;
   whether the route rejects the setting is checked only at the canary.
6. Groq and Sarvam: remain disabled (current choice).

## D-69 canary RESULT (2026-10-29 UTC, as amended): no suitable verified candidate

**What ran.** As amended by the owner, the selection was automatic and deterministic (`canary select`)
from the export's first 40 records: 12 text posts, all within the input bound, IDs only in the ignored
selection file. The local `check` passed before any request. The day was moved to 2026-10-29.

| Model / upstream | Endpoint zero-price checks | Inference | Outcome |
| --- | --- | --- | --- |
| `xingchen-agi/xing4.0-29b-a4b:free` / Phala | 2 (both passed; snapshot digest unchanged from discovery) | 2 (window 1 at 10:08Z, window 2 at 11:40Z) | **429 rate-limited on the first request of each window**; each window ended, with no retry |
| `nvidia/nemotron-3.5-super-vl:free` / Nvidia | 1 (passed) | 1 (10:08Z) | **HTTP 404 → `rejected`; model halted** (no window 2) |

**Totals:** 6 OpenRouter requests (3 checks + 3 inference) out of the 52 allowed. USD 0. No completed
output, so no post text was answered or persisted and no card exists. The runner reads no error bodies,
so the 404 cause is not observed. It matches the anticipated case in which OpenRouter refuses the Nvidia
free route under the account's training-off setting; that inference is unverified. The repeated 429 on
the first Phala request suggests a free-tier or upstream rate limit unrelated to our request volume
(one request per window).

**Decision under plan 10.5:** availability 0/24 per model (criterion ≥ 95 %) and no E5 sample, so the
result is **no suitable verified candidate**. Real-provider learning stays disabled (`PINNED_ROUTE =
None`), and card quality could not be compared. The D-69 budget for 2026-10-29 is spent as recorded;
the ledger refuses any further run. Offline M3–M9 work continues unaffected.

## D-70 OpenRouter diagnostics (2026-10-30 IST; 19:11Z on 2026-10-29): causes of the D-69 429/404

**Logging:** opt-in structured JSON-lines diagnostics ([`learning/diagnostics.py`](../src/chitragupta/learning/diagnostics.py)). It is enabled by `learning-run --diagnostic-log tmp/<name>.jsonl` and by the probe runner. It covers:
- route selection;
- the catalog lookup;
- the request lifecycle (start/end, latency, token counts);
- HTTP errors with a **fixed error category** derived from the provider message (the text is never stored);
- the upstream as pinned name or `other`;
- integer rate-limit headers, account limits and the validation outcome.

Field names come from an allowlist, and values must be numbers, booleans or short tokens without spaces. A prompt, bookmark text, raw response, provider message or key cannot pass. Offline tests: `tests/test_openrouter_diagnostics.py` 11/11.

**Live probes** ([`learning/openrouter_diagnose.py`](../src/chitragupta/learning/openrouter_diagnose.py)):
- **Ledger:** `tmp/openrouter-diagnostics-2026-10-30.json`, charged before each request and run once.
- **Content:** one invented sentence as a card request.
- **Routes:** each pinned to one upstream, with fallbacks off and `max_price` 0, after an endpoints check that verified zero price.
- **Retries:** none.

**Requests: 7 of 20 authorized.**

| Probe | Result |
| --- | --- |
| Account before / after (`GET /key`) | Free tier; usage **0 → 0**, daily usage 0 → **USD 0 spent** |
| Xing / Phala endpoints, then chat | Zero price verified; chat **HTTP 200 on the first request**, 7.2 s, 467 in / 310 out tokens, cost 0, served model and upstream matched. **The card output failed the strict contract (`schema_violation`).** |
| Nemotron / Nvidia endpoints, then chat | Zero price verified; chat **404, category `data_policy_training`** |
| Nemotron with request `data_collection: allow` (synthetic text only) | **404, `data_policy_training` again** |

**Causes:**
- **Nvidia 404: identified.** The account's privacy setting that disables free-model training excludes Nvidia's free endpoint. Changing the request's `data_collection` makes no difference. The route can only work if the owner allows free-model training in the account settings, which this record does not recommend.
- **Phala 429: not reproduced.** The account was not near a quota (free tier, usage 0, no rate-limit headers returned), and the identical route answered on the first request today. The D-69 429s therefore point to transient upstream (Phala) rate limiting, but no error body was captured at the time, so this is the best supported explanation, not a confirmation.

**New blocker for activation:** Xing's real output does not meet the card contract. The content is not inspected (by design), so which constraint fails is unknown. No route is pinned (`PINNED_ROUTE = None`).

## D-69 real-bookmark canary — APPROVED 2026-10-29; runner implemented (record of the setup)

**Owner approval (D-69):** Xing4.0 on Phala (ZDR) and Nemotron 3.5 Super VL on Nvidia (`zdr:false`;
the owner explicitly accepts unknown Nvidia retention/training terms; no further privacy research).
`data_collection:"deny"` and account training-off/prompt-logging-off are retained. Per model: 12
selected posts, ≤ 24 inference + 2 endpoint zero-price checks, USD 0, no fallback or retries, on
2026-10-30 UTC only. Because OpenRouter applies the account's training-off setting, it may refuse
the Nvidia route if it marks Nvidia as "may train". That refusal (HTTP 4xx → `rejected`) halts the
Nvidia model after one request and is reported, not worked around.

**Implemented (offline, synthetic tests only):**
- [`learning/canary.py`](../src/chitragupta/learning/canary.py), run as
  `python -m chitragupta.learning.canary check | run {xing|nemotron} {1|2} | summary | review`.
- Before any request, the runner does the 10.1.1 path checks (inside `tmp`, regular file, no link or
  reparse point), reads the selection (1–12 unique numeric IDs) and parses the export with the existing
  bounded importer. It sends only `text`/`body_state`/`truncated`/`language`; `author_handle` and
  `title` are null.
- A durable ledger in `tmp/` is charged **before** each request and never reset. It allows two
  windows, the second ≥ 1 h after the first, ≤ 2 checks and ≤ 24 inferences per model, and refuses any
  day other than 2026-10-30 UTC.
- Each window is one real AppContainer preflight plus one endpoint check through `openrouter.activate`,
  then ≤ 12 card requests in selection order, with 30 s per request and a 600 s window.
- Posts whose input estimate exceeds 4,000 UTF-8 bytes are not sent.
- Stop rules: uncertain, rejected or not-sent outcomes, or a failed endpoint check, **halt** the model
  (no second window); 429 ends only the window.
- Outputs are validated with the card contract and the exact citation resolver, then written to
  `tmp/canary-openrouter/` (ignored). `summary` prints only aggregates. `review` writes a local
  side-by-side page for the owner, which the agent never reads.
- **Adapter guards (all OpenRouter traffic):**
  - any `usage.cost` other than an explicit numeric 0 is `uncertain/nonzero_cost`;
  - the served `model` may equal the pinned ID or its catalog canonical slug (with or without `:free`)
    and nothing else;
  - `Route.reasoning_off` sends `reasoning:{"enabled":false}`, and the endpoint check then also
    requires `reasoning` support.

  The aliases and reasoning setting are part of the work identity. `PINNED_ROUTE` stays `None`, so
  there is no general activation.

**Evidence:**

| Check | Result |
| --- | --- |
| `tests.test_canary` | 9/9 |
| Affected suites (`tests.test_canary tests.test_openrouter tests.test_learning_provider tests.test_learning_isolation tests.test_learning_jobs`) | 58/58 |
| Full offline suite | **322 run / 321 pass / 1 expected skip / 0 fail** |
| Local `check` of the real export (no network) | it parses: 620 records, 620 valid; **the selection file `tmp/canary-selection.txt` does not exist yet** |

**Owner runbook for 2026-10-30 UTC** (the agent may run these in a session that day):

1. Write `tmp/canary-selection.txt` with your 12 post IDs, one per line. Do not paste them into chat.
2. `check`: it must report `"selection":"ok"`, `"selected":12` and `over_input_bound` 0, or you
   accept that some posts will not be sent.
3. Window 1: `run xing 1`, then `run nemotron 1`. Window 2 (≥ 1 h later): `run xing 2`, then
   `run nemotron 2`.
4. `summary` gives the automated comparison (the agent compares these aggregates). `review` writes
   `tmp/canary-openrouter/review.html`: score each card with the 10.5 rubric (usefulness/clarity 0–3;
   flag any invented quote, wrong citation or sensitive-profile statement) and report only the scores.
5. Afterwards: revoke the key, and delete the selection file, results folder and ledger when you no
   longer need them.

Commands use `& 'C:\task\chitragupta\.venv\Scripts\python.exe' -B -m chitragupta.learning.canary …`
with `PYTHONPATH=src`.

## Draft for D-69 (superseded by the approval above; kept for the record)

**Owner request (2026-10-29):** evaluate OpenRouter with a small, owner-selected set of real bookmarks
from the copied export instead of synthetic cases. ZDR becomes optional; training and prompt logging stay
**off**. Plan 10.1.1 and 10.4 currently **forbid** sending any copied-export content to OpenRouter or any
other external service, so this is a material scope change and needs an explicit owner amendment.
**Nothing below has been done.** The export has not been opened, inspected, listed or checked, and no
real data has been uploaded or shown to the coding agent.

### Upstream terms checked before disclosure (public pages only, 2026-10-29; no API requests)

| Pair (zero-price, passes `verify_endpoints`) | Training / retention evidence | Eligible with training OFF? |
| --- | --- | --- |
| `xingchen-agi/xing4.0-29b-a4b:free` / Phala | Listed in OpenRouter's authenticated ZDR list (API, 2026-10-29), so zero retention as OpenRouter enforces it. Phala/RedPill publish ZDR and TEE claims but no formal retention policy was found. | **Yes**, and it also meets ZDR |
| `nvidia/nemotron-3.5-super-vl:free` / Nvidia | Not in the ZDR list. The primary NVIDIA API Trial Terms PDF (created 2025-10-07) could not be decoded locally. Secondary summaries **disagree**: one says no storage after the session but use of content to improve products, including models; another says "not stated". | **Unresolved.** It is likely "may train", which `data_collection:"deny"` would refuse. The owner can resolve it from OpenRouter's model page while logged in. |
| `google/gemma-4-31b-it:free` (and `26b-a4b`) / Google AI Studio | Gemini API Additional Terms (last updated 2026-04-28), *Unpaid Services*: content is used to improve products and ML; human reviewers may read it; "do not submit sensitive, confidential, or personal information". Not in the ZDR list. | **No.** It trains, and personal data is disallowed by the upstream's own terms. |

The other 14 zero-price models were already excluded on capability grounds (see discovery). **Under
training OFF, only one pair is confirmed eligible**, so a three-way comparison is not possible. A second
pair needs the Nvidia question resolved in its favour; Google is excluded. OpenRouter itself stores
request metadata (token counts, latency) but not prompts or outputs unless prompt logging is enabled,
and logging stays off.

### Proposed exact data-sharing scope (for owner approval or amendment)

| Item | Proposal |
| --- | --- |
| Source | Only the owner-supplied copied export in ignored `tmp/` (exact path given by the owner in chat; not recorded here per 10.1.1). Run the 10.1.1 path checks first: inside `tmp`, regular file, no reparse traversal, Git-ignored. Read-only, local, in memory. |
| Selection | **≤ 12 posts chosen by the owner**, listed by their post IDs, one per line, in an ignored local file `tmp/canary-selection.txt` that the owner writes. The agent never browses, samples or chooses items. Unknown or duplicate IDs, a missing file or more than 12 lines refuse the run before any request. The owner should pick posts without third-party personal or sensitive information. |
| Fields sent | `source.text` (the post body), `body_state`, `truncated`, `language`. **Not sent:** author handle, display name, title, URLs/expanded links, media, timestamps, IDs, folder/collection names, owner notes, metrics, other posts. Post text is sent verbatim, with no redaction, so any @mention or link inside the text is disclosed. That is why selection is the control. |
| Recipients | OpenRouter, plus exactly one pinned upstream per run: Phala, and Nvidia only if decision R3 approves it. No other upstream, model, fallback or router. |
| Purpose | E5 quality and availability evaluation of card and categorization output only. No lessons, tutor, research, memory or backlog. |
| Request controls | Every request keeps the existing pin (`only`/`order` = one slug), `allow_fallbacks:false`, `require_parameters:true`, `data_collection:"deny"`, `max_price` 0 and the served-upstream check. `zdr:true` for Phala; `zdr:false` would apply only to an approved non-ZDR pair. |
| Output handling | Raw provider outputs are **not** written. Validated card JSON goes to one ignored local file under `tmp/` (no app or Dev database, no persistent import), for owner E5 review. The agent reports only aggregate counts (schema-valid, abstained, latency, outcome codes) and never prints source text, outputs or IDs. The owner deletes the file after review. |
| Excluded | `chitragupta-personal`, Dev DB, the owner library DB, other exports, URL fetching, Groq/Sarvam, paid routes, any reuse after expiry. |

### Proposed bounded canary (per approved pair, evaluated one at a time)

| Limit | Value |
| --- | --- |
| Expiry | One owner-named UTC day; afterwards the key is revoked and the selection file and results deleted by the owner |
| Inference | 24 requests: the same ≤ 12 posts in two windows ≥ 1 h apart; failures count; no retry |
| Endpoint re-verification | 2 (one per window, before any inference) |
| Total | **26 per pair**; 26 with Phala only, **52** if Nvidia is also approved; 0 further discovery |
| Tokens | Input ≤ 4,000 UTF-8-byte bound per request (posts over it are refused, not truncated); output ≤ 1,500; total input ≤ 96,000 and output ≤ 36,000 per pair |
| Time / concurrency | 30 s per request; ≤ 600 s per window; concurrency 1 |
| Money | USD 0 everywhere; no credits or top-up |
| Stop | Route/price/model mismatch, 429, uncertainty or an exhausted cap end the window; no retry or provider switch |
| Human review | The owner scores all completed outputs with the plan 10.5 E5 rubric |

### Offline work needed before any inference (synthetic tests only, no network)

1. A narrow canary runner that applies the 10.1.1 path checks, reads the selection file, parses only the
   selected posts in memory, sends the minimal fields above, enforces the caps and writes the local
   results file. It reuses `openrouter.activate`, budget/policy validation, the AppContainer preflight
   and the adapter.
2. A field-minimised card context: currently `card_request` also sends `author_handle` and `title`.
3. A route option to send a reasoning-off setting (Xing4.0 has reasoning on by default).
4. The pin itself.
5. Export format compatibility is **unknown** until the approved local read. A parse failure stops the
   run before any request.

### Decisions requested (amendment)

- **R1** Approve or amend this D-68 amendment: real-bookmark disclosure of the fields above, to OpenRouter
  and the named upstream(s) only, for this canary only.
- **R2** Confirm the source (the export path you gave) and that you will write `tmp/canary-selection.txt`
  with ≤ 12 post IDs.
- **R3** Nvidia: check its free endpoint's data policy on OpenRouter (logged in). Approve it as a second
  pair only if it shows no training, or leave it excluded. Google AI Studio stays excluded.
- **R4** Approve the offline work items 1–4 (implementation, then D-58 self-review) and the canary limits
  above, and name the canary day. Confirm that your OpenRouter account has training (paid and free) and
  prompt logging **off**.
