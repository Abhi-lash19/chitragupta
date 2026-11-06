# Knowledge graph, discovery and learning path (D-78 steps 3–6, D-79)

Chitragupta keeps a small, evidence-backed map of what you have saved. It grows by itself as posts,
repository READMEs and research evidence are indexed, and you can confirm, reject or correct any part of it. It
lives in the same SQLite library (migration `0013_knowledge_graph`); there is no graph database and **no AI
call builds it**.

## What is in it

- **Sources:** saved posts, starred repositories' READMEs and saved research evidence, exactly the sources the
  passage index (S2) treats as current.
- **Concepts:** words and short phrases (one to three words) extracted locally and deterministically, up to 24
  per source. A concept counts only when it is in at least 2 sources and in no more than 8 sources or 25% of
  them, whichever is larger (more is too generic). Everyday words are ignored. A shorter concept is hidden
  when a longer one containing it covers as many sources ("readiness" next to "readiness probes"). Each mention
  stores an **exact quote** from its source.
- **Connections (edges)** between two saved items, computed from shared concepts and the existing local
  embeddings (bge-small, the same vectors as search):
  - two or more shared concepts; or
  - one shared concept and meaning similarity ≥ 0.65; or
  - similarity ≥ 0.72 alone (shown as similar in meaning, with no shared concept).

  Each item keeps its 12 strongest edges. An edge's evidence is the shared concepts with **one quote from
  each item**. A pair you confirmed or corrected always stays an edge.

Updates are incremental. The organizer's background pass (the one that indexes passages) reads new or revised
sources in batches of 40, replaces only their mentions, and recomputes only the affected items' edges. A
removed item loses its edges and open discoveries. Your feedback is kept, and a confirmation or correction made
on an older revision is shown as *given on an older version*.

## Your feedback (Confirm / Reject / Correct)

`POST /api/v1/knowledge/feedback` with a target:

| Target | Confirm | Reject | Correct |
| --- | --- | --- | --- |
| `edge` (two items) | kept as a connection, shown first, used as Learn/Ask context | hidden everywhere, never used as context, never proposed again, never sent for relation typing | the relation you choose (`builds_on`, `alternative_to`, `contradicts`, `same_idea`, `uses`, `related`) wins over Prism's |
| `concept` | kept even if a longer phrase would hide it | removed from every item; edges recomputed | your label is shown instead |
| `mention` (concept in one item) | — | that item no longer counts as mentioning it; edges recomputed | — |

`action: null` clears your feedback. Feedback survives graph rebuilds, revisions and item removal. It is
owner-scoped like everything else.

Item **Connections** (`/items/{id}/connections`, S5) now merge graph edges with the existing similarity
neighbours. They show shared concepts with both quotes, who said what the relation is (`relation_origin`:
you or the model), and an **uncertain** flag. A model relation is flagged uncertain when its confidence is
below 0.5, or when it says *unrelated* although the items share two or more concepts or are ≥ 0.72 similar.
Typing (Prism, explicit button, feature `connections`) now also tells Prism which concepts both items
mention, and skips pairs you already judged.

## Graph-aware Learn and Ask

- **Retrieval:** passage search finds candidates as before. Then up to 3 connected items are added: your
  confirmed or corrected connections first, then Prism-typed related pairs, then strong evidence edges (score ≥
  0.78 with two or more shared concepts). Rejected partners are removed even if search found them.
- **Relevance gate unchanged:** added items pass the same Prism relevance check as everything else. Nothing
  reaches Sarvam only because it is connected.
- **Labelling:** each context item sent to Sarvam can carry `connection: {relation, said_by}` (*the owner*,
  *the model* or *the graph*). The answer's context chips show it as `via` (for example
  `alternative_to (owner)`).
- **Your progress:** when you marked concepts that the anchor post mentions, Learn also receives
  `owner_progress` (for example `{"learning": ["readiness probes"]}`). Sarvam is told never to assume anything
  you did not mark.
- **Citation check:** after a complete answer that cites saved excerpts, **one Prism request** asks, for up to
  8 cited sentences, whether the excerpt supports the sentence (`supported`, `contradicted`, `insufficient`).
  It is charged to the same feature (`learn` or `ask`, step `cite_check`). It never blocks or changes the
  answer. The result (`GET /api/v1/answers/{learn|ask}/{message_id}/citation-checks`) is a model judgement,
  shown apart from the answer and never called verified. Clearing a conversation or erasing the library removes
  it.

## Discoveries (proactive, bounded)

When new sources add an edge, the graph pass proposes at most **3 discoveries per pass**, with at most **10
open** at a time. Each one is a strong connection (score ≥ 0.78 with two or more shared concepts), at most one
per new item, and comes with its shared concepts and both quotes. The first build of a large library proposes
3 at the end, not one per batch. Discoveries use no AI and cost nothing.

`POST /api/v1/knowledge/discoveries/{id}`:
- **Useful** confirms the connection.
- **Not useful** rejects it for good: the pair is never proposed, shown or used as context again.
- **Dismiss** only hides that one proposal.

A pair you have judged in any way is never proposed.

## Learning path (explicit progress only)

- **Progress is set only by you:** `PUT /api/v1/learning-path/concepts/{id}` with `learning`, `known`,
  `not_interested` or `null`. Saving, opening, reading, asking or Learn conversations never create or change
  progress (tested).
- **Next concepts:** recommended from what you mark. Concepts that appear in the same sources as your
  *learning* concepts weigh 1.0, as your *known* ones 0.6. They get a 1.3× boost when one of your confirmed
  Learn memories names them. Up to 8 are shown, each with *because* (your concepts behind it) and up to 4
  evidence quotes. With nothing marked, the list comes from what you saved recently (`basis: recent`).
- **Corrections:** *Not relevant* hides a recommendation until you undo it. *Later* hides it for 14 days.
  Marking progress on a concept clears its correction.
- **Experiments and applications:** on your request only (one Sarvam call, feature `learn`, step `suggest`,
  shared allowance). Sarvam receives the concept and up to 4 excerpts that mention it, labelled `S1`…. Every
  suggestion must name one of those labels; any that names none, or an unknown label, is dropped. Results are
  stored and shown as **generated**, with their source excerpts.

## Privacy, cost and safety

- The graph, discoveries and recommendations are local computation: no provider sees your library for them.
- Paid calls happen only where stated above, each reserved and settled on the shared ledger within its
  feature's caps: the citation check (automatic, one per cited answer) and suggestions (explicit).
- Every table is owner-scoped. Other owners get 404. Writes need the CSRF token like every other write.
- **Erasure** (`erase_library`) deletes every graph, discovery, progress, suggestion and citation-check row.
- Migration `0013` rebuilds the two research tables that gained `tavily`, keeping every row, inside the usual
  single-transaction migration with its checksum. Back up first as for any update ([docker.md](docker.md)).

## Limits

- Concept extraction is lexical. Synonyms ("HPA" vs "Horizontal Pod Autoscaler") are separate concepts until
  you correct one. Some everyday words can still slip through; reject them once and they are gone.
- Edges are computed per item when it changes. A concept that becomes generic as the library grows stops
  counting for new edges at once, and for older edges at the next recomputation of those items.
- Recommendations are co-occurrence, not a curriculum. They say why they were suggested, so you can judge.
