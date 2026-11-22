# Research with Sarvam (D-75)

> **D-82 working-tree implementation, 21 November 2026.** Knowledge can now create
> an editable draft carrying selected saves. Local desktop/mobile and controlled
> investigation checks passed. D-82's overall quality self-review remains FAIL;
> nothing is deployed. [Evidence and limits](d82-verification.md).

## From Knowledge (D-82)

Select a connection in Knowledge, inspect both passages, edit **Question for
Research**, then choose **Create Research draft**. The draft lists the selected
library sources in order as K1, K2, with their saved revisions. They are background
from your library, not external verification. You can edit the question again on
the Research page. Opening the draft performs no investigation, fetch or paid call.

Choose **Research this…** separately and use its existing permissions and limits.
Selected references are rechecked before model dispatch. If one changed or was
removed, the page identifies it and investigation is blocked; review the evidence
and create a fresh draft. Retry clicks reuse the original operation identity.
The API accepts up to eight ordered references; the current connection inspector
selects two. Old sessions and the single-item Research entry still work.

The planner and writer receive the selected library background with provenance.
Report citations must still refer to actual saved, examined Research evidence.
Local D-82 verification used controlled model/fetch transports for a full report;
it did not repeat a full live investigation. The older live results below retain
their original scope and date.

Research turns a question about a saved post or starred repository into an evidence-backed report. Sarvam
(`sarvam-105b`, the same client and allowance as [Learn](learn.md)) proposes sources and writes the report. It
never fetches, approves or saves anything on its own: you approve every page, every disclosure and every save.

## Using it

1. **Start.** Open a saved post (`/items/…`) or repository (`/github/…`), write a question under **Research**
   and choose **Start research**. Starting only records the question. Earlier research about that item is
   listed there too, and every session is under **Research** in the navigation.
2. **Suggest sources.** On the session page, choose **Suggest sources**. Chitragupta lists:
   - the saved post's own links;
   - for a repository, up to 4 public files relevant to the question, as exact, commit-pinned
     `raw.githubusercontent.com` addresses (2 GitHub requests at most: the commit and the file list, which is kept);
   - only after you allow *Share the question and its saved item with Sarvam*: up to 6 public pages Sarvam
     proposes. Before that, Sarvam is not asked at all.

   Suggestions are proposals. None has been opened or checked. **Add address** adds one as an exact address;
   adding fetches nothing.
3. **Read sources.** For each address, allow *Fetch this exact URL* and *Save this page's text as evidence*,
   then **Fetch**. Text is extracted in an isolated worker (below) and saved as immutable evidence.
4. **Write the report.** Allow *Send this page's saved text to Sarvam* for the pages Sarvam may read, and
   *Save report versions*. Then choose **Write report with Sarvam**. A background step (one Sarvam call) writes:
   - an answer;
   - findings, each labelled supported, qualified, contradicted or insufficient, with exact quotes;
   - limitations, uncertainties and follow-up questions;
   - the list of sources examined.

   The page shows its progress and result; you can leave and come back.
5. **Review.** The report is a new version authored by the model. Accept it or request changes. Run it again
   after adding evidence: a new version is added and earlier versions never change.

## Research this: one approval, a whole investigation (S6)

On a research session, **Research this** runs the investigation for you instead of page-by-page approvals
(decision O3). Before it starts, the dialog shows the caps (searches 0–12, default 6; pages 1–20, default 12;
rounds 1–3, default 2; and the ₹ cap, default and maximum the research run limit, ₹1.5) and what will be
shared. Starting it grants, for this run only (purpose `investigation`): sharing the question and search queries,
fetching and saving the pages the run selects, and saving the report.

The app runs every step; Sarvam only returns structured JSON (reasoning off, `json_schema`, verified in S0):

1. **Plan:** sub-questions, scholarly search queries and pages Sarvam believes hold evidence.
2. **Search:** the saved post's links, the starred repository's files, the free official APIs of arXiv,
   Crossref and OpenAlex and, when its key is configured, **general web search with Tavily** (D-79, below).
   With Tavily the first query goes to the web and the rest rotate through arXiv, OpenAlex and Crossref;
   without it they rotate through the three scholarly providers.
3. **Rank:** by local meaning similarity to the question, with small priors for your own saved links and a
   small source-quality adjustment: official documentation, standards, `.gov`/`.edu` and primary sites rank a
   little higher; video, social, Q&A and blog-platform pages a little lower. No more than two pages from one
   site are read before other sites get a turn.
4. **Read:** each selected page is fetched by the SSRF-safe fetcher and extracted in the sandbox (below) into
   immutable evidence; a page already read in the session is reused. **Search results (titles and snippets)
   are never evidence**: only text the app fetched and saved can be quoted or cited.
5. **Extract** learnings with quotes; a quote not found word for word in the saved text is dropped.
6. **Reflect:** gaps and follow-up queries; another round while rounds, searches, pages and ₹ remain.
7. **Review (optional):** with *Pause before writing*, the run waits so you can exclude sources.
8. **Write:** the report starts with **In short** in plain language, then **Explained** (a longer
   explanation in Sarvam's words, marked as such, written only from the read sources and citing them as
   `[S1]`…; any label for a source that was not read is removed), then findings that quote evidence (up to 8),
   and **Pages that could not be read** with the reason for each (blocked, timed out, not text, too large…),
   stating that nothing in the report relies on them.
9. **Verify:** one Prism request checks each cited quote against its claim and labels primary sources. A
   disagreement lowers the finding's label and says why. These are model judgements, never "verified".

Every call is reserved on the shared ledger (feature `research`, this run's ₹ cap) and settled once; a
failure is not retried. **Stop** ends the run before its next step. A restart leaves it `interrupted` (not
resumed); its evidence stays.

## Web search with Tavily (D-79, free tier only)

- **Setup:** one Git-ignored key file, `.env.chitragupta-tavily-local` at the repository root, holding exactly
  `TAVILY_API_KEY=tvly-…`. Docker mounts it read-only as its own secret; see
  [docker.md](docker.md#web-search-key-tavily-d-79). It is separate from the strictly validated Sarvam key file
  on purpose. The app loads it internally and never returns, logs or prints it.
- **What Tavily receives:** only short search phrases: the plan's sub-questions (whole questions Sarvam writes
  from your question and, for **Research this**, the clipped public post being researched) with their leading
  question words dropped, at most 8 words and 120 characters; follow-up rounds use the plan's follow-up
  queries, shortened the same way. Live check (2026-11-06, 8 free searches): with Tavily's `basic` depth, long
  questions and keyword lists drifted to a single word (dictionary pages for "standard"), while short phrases
  found relevant engineering pages; only the 2-credit `advanced` depth handled the long question, so the app
  stays on `basic` with short phrases. Copies of one page (same site and title, such as `?printable=` or
  `?oldid=` variants) are kept once. Never your notes, other saved items or library content. Requests ask for
  titles, URLs and short snippets only (no generated answer, raw content or images).
- **Bounds:** every request is counted before it is sent: at most 40 a day and 800 a month (the free tier
  is 1,000 credits a month). A request that fails still counts. At the cap a search is recorded as
  `web_search_cap_reached` and the run continues with the other providers. If Tavily answers 402/432/433
  (credits used up), the search stops with `web_search_quota_exhausted`; there is no paid fallback.
- **Status:** `GET /api/v1/web-search` returns `configured`, a fixed issue code (`web_search_not_configured`,
  `web_search_key_invalid`) and today's and this month's counts.

**Live check (2026-11-05, invented question, `scripts/s7/live_check.py`):** 3 searches, 4 pages read
(arXiv and a page Sarvam proposed), 5 findings (1 supported, 2 qualified, 2 insufficient), 4 of 4 citation
spans exactly matching their evidence, ₹0.31 for the run. That run predates the provider rotation fix, so
all 3 searches went to arXiv.

## What Sarvam sees

| Step | Sent to Sarvam | Needs |
| --- | --- | --- |
| Suggest sources | The question and the saved post (author, URL, date, text, links) or repository (name, description, topics, README excerpt), clipped to 6,000 characters | *Share the question…* |
| Write report | The same, plus the saved text of each page you allowed, up to 8 pages, 12,000 characters each and 36,000 in total (a shortened page is marked as partial) | *Share the question…*, *Save report versions*, and *Send this page's saved text…* per page |

Nothing else from your library is sent. Page text and saved content go inside a JSON block they cannot close,
and the instructions tell Sarvam to treat them as untrusted data. Every call uses Learn's key file, its
zero-retention confirmation and its finite allowance (worst case reserved before the call, settled once). Setup
problems (no key, retention not confirmed) refuse before anything is sent, with the same messages as Learn.

## How citations are checked

Sarvam must quote the extracts word for word. Each quote is searched for in the saved extract it names. Every
character must match except whitespace: a quote of code or Markdown that crosses lines or indentation usually comes
back with single spaces, so line breaks and runs of spaces may differ. The citation records the exact span of the
extract, original whitespace included.

- a quote that is not found, or that names a source Sarvam was not given, is removed;
- a finding left with no matching quote is saved as **insufficient** with a note saying so, never as supported;
- matched quotes become ordinary citations (evidence id and character offsets), checked again by the same code
  that checks your own assessments.

The report states how many citations were removed. Labels are relative to the examined sources only. They are
not independent verification, and a vendor's own claim is not treated as independent proof.

## Steps, failures and restarts

- Each step is one Sarvam call. A reply cut off at the plan's per-call output limit is continued automatically,
  like a long Learn answer, with up to 3 calls in all. It continues only while a call adds visible text: a call
  spent entirely on reasoning is not repeated. Every call is charged on its own ledger row, and the step's summary
  records its call count and output/reasoning tokens.
- Research uses "low" reasoning effort, the lowest this account accepts (it rejects "none"; reasoning cannot be
  switched off). Reasoning counts toward each call's output limit, and one live report call reasoned for 8,803
  tokens. Research therefore asks for at least 12,288 output tokens per call, more than Learn's Starter default
  of 4,096 (a larger stated plan raises it, up to 16,384). Only the tokens actually used are charged. The larger
  limit raises only the worst case reserved before the call (about ₹1.36 for a full report). Sarvam is asked for
  a compact reply (at most 6 findings).
- Sarvam streams about 380 bytes per token, reasoning included. The stream guard therefore allows 1 KiB per
  requested token (at least 2 MiB). Before this fix a fixed 2 MiB guard broke long-reasoning calls.
- One step at a time per session, at most 2 at once. The session page polls while a step runs.
- Failures are shown with a fixed reason: Sarvam error, cut-off answer, unreadable output, lost connection,
  allowance used, or a permission revoked before the call. A failed step saves nothing; its call is still charged
  honestly.
- Sessions, evidence, suggestions, steps and report versions are stored in the SQLite library. They survive
  restarts and `docker compose down`/`up`.
- A step cut short by a restart is shown as *Interrupted*. Its hold on the allowance is settled at the next start.
  Start the step again.
- Erasing the library, or deleting a session, removes its steps and suggestions with everything else.

## Reading pages safely

Research reads only exact `https`/`http` addresses you approved, once per fetch. The SSRF-safe fetcher from
Phase 3C is unchanged except for PDFs: public addresses only; HTML or plain text up to 2 MiB, or a PDF up to
8 MiB. A redirect is never followed automatically; its target becomes a new address that needs its own approval.
Page text is extracted in an isolated worker, never in the server process:

- **HTML:** readability-lxml keeps the main content (S0: every citation quote found, least boilerplate). The
  standard-library parser is the fallback when readability fails, returns nothing or much less than the page's
  own text (deeply nested, hostile markup), and for plain text.
- **PDF:** pypdf, at most 60 pages and about 12 s of extraction; the rest is marked truncated.
- Evidence records which one produced it (`chitragupta-readability`, `chitragupta-stdlib-html` or
  `chitragupta-pypdf`, with versions).
- The packages are hash-locked (`requirements-phase3.lock`, `requirements-docker.lock`) and loaded inside the
  sandbox only.

Where the worker runs:

- **Windows:** a zero-capability AppContainer. Its image now also carries the extractor packages: pure-Python
  ones are compiled into one zip, and lxml's run-time files are copied, each hash-compared.
- **Linux/Docker (x86-64):** a separate `python -I -S -B` process. Before it reads a byte of the page it
  imports everything it needs (including the extractors, run once on invented input), then:
  - lowers its own limits: 20 s CPU, 512 MiB memory, 4 MiB output, 32 files, no core dumps;
  - sets `no_new_privs`;
  - installs a seccomp filter that allows only memory, read and signal system calls, lets files open read-only,
    and refuses sockets, `exec`, `fork`/`clone`, `kill`/`ptrace`, and any file creation, write, rename or delete.

  The worker proves the filter is active (the kernel's `Seccomp: 2` and `NoNewPrivs: 1`, and a refused socket
  and file write). The server refuses its output without that proof. If the sandbox cannot be set up, extraction
  refuses with `isolation_unavailable`; there is no in-process fallback. Other platforms refuse the same way.

In Docker this runs inside the already-hardened backend: non-root, read-only filesystem, no capabilities,
`no-new-privileges`. Fetching is on by default in Compose (`CHITRAGUPTA_RESEARCH_FETCH=enabled`). Set it to
`disabled` and restart to turn it off. Fetches then refuse with `research_fetch_disabled`.

## Live verification (2026-11-03)

On the owner's real library in Docker, with local images, migration `0007` applied (with its own backup first)
and Sarvam requests hard-capped at 3:

| Check | Result |
| --- | --- |
| Repository file suggestions (real GitHub API) | Pass: commit-pinned files. The first ranking proposed test helpers because the repository's own name matched them; fixed, and it then proposed the batching code, batch entry point, KV cache and the continuous-batching chapter. |
| Fetch and extraction (real public sites) | Pass: 3 `raw.githubusercontent.com` files and 1 GitHub Pages HTML page fetched (HTTP 200) and extracted in the Linux sandbox, with no markup or script left over. |
| Sarvam source suggestions | Not verified live. Call 1 was cut off by a 1,500-token limit (fixed: full limit). Call 2 was refused because the account rejects reasoning effort "none" (not charged; fixed: "low"). |
| Sarvam report | **Not verified live.** Call 3 (the last approved) was cut off at 4,096 tokens and nothing was saved. Fixed afterwards with automatic continuation and a more compact reply; tested offline only. |
| Failures shown honestly | Pass: cut-off, rejected and cap-refused steps show fixed reasons; nothing was saved for them. Cost: the two cut-off calls were charged at the worst case (₹0.23 and ₹0.82; the fix now charges the usage Sarvam reports after a cut, as Learn does); the rejected and cap-refused calls cost ₹0. Total for this check ₹1.05; the shared allowance has used ₹2.44 of ₹100. |
| Persistence | Pass: sessions, addresses, evidence, suggestions and steps were kept across 3 container recreations (new images) and a restart. |
| Browser (real app) | Pass: unlock, the Research nav link, the repository page's Research card and its earlier sessions, and the session page (anchor, suggestions, evidence, steps, failure messages). No console errors. |

### Report generation (owner-approved additional spend of at most ₹4)

A verification-only launcher refused any Sarvam request once the ledger's committed spend since the baseline
(settled charges plus open worst-case reservations, this call's included) would pass ₹3.95. The ₹0.05 margin
covered four tiny diagnostic requests outside the ledger. The same session was used, with 4 approved extracts.

| Step | Result |
| --- | --- |
| Report at 4,096 tokens | Failed `answer_cut_off`: 4,095 of 4,096 tokens were reasoning and no text was produced. Charged its reported usage, ₹0.39. |
| Diagnosis (tiny calls) | `reasoning_effort` "none" was rejected with HTTP 400 ("low", "medium" or "high" only). Omitting it still reasons. A call with `max_tokens` 16,384 was accepted. Streaming measured about 380 bytes per token. |
| Report at 12,288 tokens | Failed `provider_bad_response`: the fixed 2 MiB stream guard broke the call mid-reasoning (defect, reproduced offline and fixed). Charged the worst case, ₹1.36, because no usage arrived. |
| Report v1 | **Pass.** One call, 8,803 reasoning and 1,060 visible tokens, ₹0.74. Six findings (5 supported, 1 insufficient), 4 sources. Five quotes were removed: all surviving quotes came from the HTML page and none from the code or Markdown files. Cause: exact matching failed on line breaks and indentation (fixed). |
| Report v2 (fixed matching and file names) | **Pass.** Appended as version 2; version 1 is kept. One call, ₹0.19. Four findings (2 supported, 2 insufficient), 2 quotes removed. Raw GitHub sources now show their file names instead of "Untitled". |
| Continuation | Not needed live: both successful calls finished normally. Covered offline (a reply cut off at the limit is continued into one report). |
| Persistence | Pass: version 1 was kept through a backend recreation (new image) and 2 restarts; version 2 through 2 restarts and the final switch back to the normal stack. |
| Rendering in Chitragupta | Pass (real browser, desktop 1280 px and phone 360 px): section headings (Answer, Findings, Limitations, Uncertainties, Follow-up questions, Sources examined) and one sub-heading per finding are real headings. Quotes are block quotes with their source, labels are bold, sources are a list, and no raw Markdown characters show. The version picker switches between v1 and v2. No console errors. At 360 px the page scrolled sideways by 16 px: the phone header's third link (Research) pushed out "Data". Fixed and rechecked on the rebuilt image: seven pages fit exactly at 360 and 320 px. Header links are 44 px tall and 8 px apart, and below 360 px only the brand mark shows. |
| Spend | ₹2.68 of ₹4 charged through the ledger, plus under ₹0.01 of diagnostic calls. The cap then refused further report calls. The shared allowance has used ₹5.12 of ₹100. |

## Limits

- Sarvam's suggestions can be wrong or out of date; that is why they are only proposals. Suggested URLs are
  checked for form and scheme, not for existence, until you fetch them.
- Reports cover only the pages read. **Research this** searches arXiv, Crossref, OpenAlex and (when
  configured) Tavily. Web search quality depends on Tavily's ranking; the source-quality adjustment is a
  heuristic, not a judgement of truth. OpenAlex may rate-limit anonymous use (seen as HTTP 429 in S0
  testing); such a search is recorded with its outcome and the run continues.
- The citation check proves that a quote appears in the source, not that the claim follows from it. That
  judgement is yours when you review.
- Repository file suggestions need the GitHub Stars token ([github-stars.md](github-stars.md)). Without one,
  the step says so and still lists the other suggestions.
- The Linux sandbox supports x86-64 only (the Docker images are amd64).
- The earlier offline "model draft" panel is no longer shown on research sessions. Its API and stored drafts are
  unchanged.
