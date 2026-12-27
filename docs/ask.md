# Ask My Library and connections (S5)

**Ask** (a main navigation tab: the sidebar on desktop, the tabs on tablets, the bottom bar on phones) answers one question across everything you saved: posts, starred GitHub
repositories (their READMEs), research evidence and accepted reports, and earlier Learn and Ask answers. The
answer cites the saved things it used as chips (L1, L2 …) and, when it uses two or more, ends with **How these
connect**. When nothing you saved covers the question, it says so plainly instead of guessing.

Item pages also show **Connections**: other saved items that are close in meaning or share a topic or author,
and, on request, how they relate.

Plan: [learn-research-ask-plan.md](learn-research-ask-plan.md) sections 6.4, 7.2 and S5. Decisions: D-77
(O2: saved library information may be shared with Sarvam when useful) and the S1–S7 record in
[decisions-and-progress.md](decisions-and-progress.md).

## Setup

Ask uses the same Sarvam key file and the same confirmations as [Learn](learn.md#one-time-setup), including
the `SARVAM_TRAINING=opted_out` line (the training opt-out, D-77 O7). Ask refuses to send anything until every
confirmation is present, and the page names the missing step.

The library must be indexed: the local organizer indexes new and changed posts, READMEs, evidence, accepted
reports and finished answers by itself (plan S2). With the local embedding model set up, search uses meaning
as well as words; without it, words only.

## How an answer is made

1. **Find candidates (local, free).** Your question goes through the passage index: full-text search, passage
   meaning and item meaning, fused by rank. Up to 20 passages, at most 2 per item, become candidates.
2. **Relevance check (Sarvam Prism, one request).** Prism judges each candidate: "would this genuinely help
   answer the question?" Candidates with probability ≥ 0.5 are kept, at most 10 and about 12,000 characters.
3. **Nothing kept → no model call.** The answer is the fixed text *"Nothing saved in your library covers
   this."* at ₹0, with **Answer from general knowledge** next to it. A general answer starts with "In
   general," and has no chips or citations.
4. **Something kept → Sarvam 105B answers** from the labelled excerpts. Statements that use a saved item carry
   its label. Labels the answer was not given are removed and counted (shown as a warning). Quotes are checked
   against the excerpts sent.
5. **If the relevance check cannot run** (Prism unavailable, cap reached), Ask refuses with *search
   unavailable* rather than claiming nothing is saved.

Continuation, stopping, restarts and answer states work exactly as in Learn (answers checkpoint every 3 s; an
answer interrupted by a restart can be continued).

## What is sent to Sarvam

| Sent (India) | Never sent |
| --- | --- |
| Your question and this conversation's earlier turns | Typed titles, topics, triage state |
| The kept excerpts (labelled, with kind and title) and your note on that item (≤ 500 characters, O2) | Anything Prism did not keep |
| Fixed instructions | Other owners' data, IDs, keys |

The relevance check sends the question and each candidate's excerpt to Prism. Everything sent is wrapped as
untrusted data the model is told never to follow.

## Connections

- **Reading is free.** The list comes from local vectors (similarity ≥ 0.60, up to 8) plus exact reasons
  (shared topic, same author). It says "similar in meaning", never a relationship, until you ask.
- **Type these connections** (one Prism request, owner action) labels up to 8 of them: builds on, alternative
  to, contradicts, same idea, uses, unrelated. Labels are model judgements and shown as such; they are marked
  *outdated* when either item changes.
- **Explain** (one short Sarvam call, owner action) writes one or two plain sentences on how two items relate, or says they are not meaningfully related.
- A Sarvam or Prism failure during these actions shows *AI provider failed* (HTTP 502); its charge is settled
  like any other call.

## Cost and limits

All calls share one ledger with Learn, Research and the organizer (₹100 / 400 requests shared allowance per
UTC calendar month, D-71/D-83; per-feature limits are monthly too). Spending limits per feature and per run are set on the **AI spending** page
(`GET/PUT /api/v1/ai/spending`): Ask's default per-answer cap is ₹1.5. A reservation that would cross any limit
is refused before anything is sent.

## Deleting

Deleting an Ask conversation deletes its messages, the context it recorded and its indexed answer passages.
Library erasure deletes all Ask data and the whole passage index.
