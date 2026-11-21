# Knowledge graph, discovery and learning path (D-78 steps 3–6, D-79)

> **D-82 working-tree implementation, 21 November 2026.** The focused source view,
> BERTopic groups and GraphRAG retrieval are implemented. **Overall self-review is
> FAIL:** the frozen useful-link comparison was 6/10 versus 8/10 previously. This has
> not been accepted, committed or deployed. See [verification and limits](d82-verification.md).

## Focused source view (D-82)

Open **Knowledge → Graph** to start from a current explained connection when one
is available (your decisions first), choose a suggested topic or enter through **Explore
connections** on a saved post/repository. The view starts with at most five neighboring
saves and expands to twelve. Circles are posts and rectangles are repositories.
Lines and the accessible connection list use the same stored relationship data.
Similarity-only candidates are listed separately; they are not asserted connections.

Select a connection to see what each save contributes, both original passages and
links to the saved and original sources. Desktop uses an adjacent inspector; phones
use a dismissible sheet. **Reject connection** removes the pair from this view and
graph context. Existing Confirm/Correct controls remain on item Connections; your
decisions override model interpretations. A changed source invalidates the model
explanation. A model interpretation is not independent verification.

**Check connection · paid** explicitly asks the configured model for a specific
relation and checks its evidence. Reopening a current result makes no new model
call. Repeated clicks/tabs cannot redispatch a claimed job; an uncertain result
requires the existing resolution policy. Insufficient evidence produces no line.
The normal configured allowance applies; D-82's ₹8 is only the implementation cap.

Edit **Question for Research** and choose **Create Research draft** to carry both
selected revisions into Research. Draft creation does not investigate, fetch or
charge. See [Research handoff](research.md#from-knowledge-d-82).

Saved post and repository pages now open with attributed source extracts and a
**Continue Learn** link. A missing README says limited context; repository metadata
is never presented as README text. These extracts do not claim the repository code
was inspected. Automatic paid brief enrichment has not been enabled.

Actual BERTopic suggestions reuse the existing local embeddings. Libraries below
12 eligible saves remain usable without clustering; fits currently cover at most
2,000 saves. A failed refresh keeps the last published generation. Manual categories,
topics and feedback are retained. GraphRAG uses the selected sources, validated
relationships and revision-linked text units for Learn/Ask context, behind existing
relevance and citation checks. No graph database or hosted GraphRAG provider is added.

**Concepts, Discoveries and Path** remain available, as do old concept deep links.
The sections below describe that retained concept graph and its APIs. Its local
construction remains free; explicit D-82 model relation checks are paid.

### Local engine dependencies

Docker installs the hash-locked execution subset automatically. For this Windows
checkout, the proven full isolated dependency group can be installed with:

```powershell
& 'C:\task\chitragupta\.venv\Scripts\python.exe' -m pip install --target .venv/d82-packages --require-hashes --no-deps --only-binary=:all: -r requirements-knowledge.lock
```

Keep that group out of the API process's import path; the application invokes its
worker itself. It reuses the installed local embedding model. Missing optional
engines leave source extracts and the older retrieval path usable. Apply migration
0015 explicitly with the existing backup-before-upgrade workflow; server startup
does not migrate a library. Recovery and measured resource costs are recorded in
[the D-82 verification](d82-verification.md).

Chitragupta keeps a small, evidence-backed map of what you have saved. It grows by itself as posts,
repository READMEs and research evidence are indexed, and you can confirm, reject or correct any part of it. It
lives in the same SQLite library (migration `0013_knowledge_graph`); there is no graph database and **no AI
call builds it**.

## What is in it

- **Sources:** saved posts, starred repositories' READMEs and saved research evidence, exactly the sources the
  passage index (S2) treats as current.
- **Concepts:** words and short phrases (one to three words) extracted locally and deterministically, up to 24
  per source. A concept counts only when it is in at least 2 sources and in no more than 8 sources or 8% of
  them, whichever is larger (D-80; was 25%). A shorter concept is hidden when a longer one containing it covers
  as many sources ("readiness" next to "readiness probes"). Each mention stores an **exact quote** from its
  source. What can never be a concept is listed under [quality rules](#quality-rules-d-80).
- **Connections (edges)** between two saved items, from shared concepts and the existing local embeddings
  (bge-small, the same vectors as search). Each connection has a **strength** (strong, moderate, weak), a
  **kind** (what it rests on) and a plain-English **why** built from the stored evidence, with no model. See
  [quality rules](#quality-rules-d-80) for the thresholds. Each item keeps its 8 best edges (12 before D-80).
  An edge's evidence is the shared concepts with **one quote from each item**, with no repeated quote. A pair
  you confirmed or corrected always stays an edge.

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
mention, and skips pairs you already judged. Since D-80, every connection also carries `strength`, `kind` and
`why`. A neighbour found only through the same author or the same library-map topic is `weak` and says so. It
is not sent for typing, because nothing in the texts could be judged.

## Graph-aware Learn and Ask

- **Retrieval:** passage search finds candidates as before. Then up to 3 connected items are added: your
  confirmed or corrected connections first, then Prism-typed related pairs, then **strong** connections that
  rest on shared concepts (D-80; never similar wording, the same topic or a repost). Rejected partners are
  removed even if search found them.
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

## Quality rules (D-80)

The owner's library showed weak connections, generic concepts and repeated evidence. These rules came from that
library (a read-only copy, D-80) and are tested on invented posts in `tests/test_knowledge_quality.py`.

**What is never a concept**
- Links, domains and file names (`github.com/...`, `install.sh`), numbers (`0.2`) and contractions (`it's`,
  `don't`, including curly apostrophes).
- README and post boilerplate (install, license, environment and URL settings, click, bookmark, thread…), platform
  names (Windows, macOS, PowerShell, CPU) and phrases such as "api key", "open source" or "getting started".
- **A single ordinary English word**, unless it is written as a name (Linux, GPT-4, IAM, CamelCase or
  capitalised mid-sentence). "Ordinary" means a whole word in the embedding model's own vocabulary
  (`knowledge/common_words.txt`, regenerated by `scripts/kq/common_words.py`). So "budget", "default",
  "harness" or "token" alone never connect two posts. Phrases still count ("system design", "remote job",
  "token limits").
- Single words that only name a broad area (code, system, design, agents, data, project…). They still count
  inside a phrase.
- A capital at the start of a sentence, or anywhere in text written in CAPITALS, is not taken as a name. The
  label of such a concept is shown in ordinary case.

**How a connection is judged.** The *evidence* of a pair is the sum of its shared concepts' specificity: inverse
document frequency, measured as if the library had at least 50 sources. A phrase counts 1.5×, and a broad topic
(in more than 3% of sources, at least 6) counts 0.25×. A concept already contained in a longer shared phrase is
not counted twice.

| Kind | Rule | Strength |
| --- | --- | --- |
| `duplicate` | meaning similarity ≥ 0.93 and ≥ 60% of the two items' terms in common | strong, never a discovery |
| `shared_concepts` | evidence ≥ 2.4 and similarity ≥ 0.55 (or no vectors) | strong |
| `shared_concepts` | evidence ≥ 1.2 and similarity ≥ 0.65 | strong when similarity ≥ 0.68, else moderate |
| `shared_concepts` | evidence ≥ 0.6 and similarity ≥ 0.70 | moderate |
| `same_topic` | evidence ≥ 0.1 (a broad topic) and similarity ≥ 0.72 | weak: "the same subject, not necessarily a direct link" |
| `similar` | similarity ≥ 0.80 alone | weak: "a possible link rather than an established relationship" |

The `why` sentence states the terms, how rare they are in your library and the similarity. For example: *Both
discuss "exponential backoff", "jitter", which only 2 of your saved sources mention (meaning similarity 0.83).*

## Discoveries (proactive, bounded)

When new sources add an edge, the graph pass proposes at most **3 discoveries per pass**, with at most **10
open** at a time. Discoveries use no AI and cost nothing.
- Only a **strong `shared_concepts`** connection qualifies. A repost or a weak link never does.
- A post and a starred repository rank higher than two posts. Two posts by the same author rank lower.
- At most one open discovery per item, so the list does not repeat one item.
- Each discovery has its `why`, its `terms` and both quotes.
- An open discovery whose connection no longer qualifies is not shown (rules, sources or feedback changed). It
  is not deleted.
- The first build of a large library proposes 3 at the end, not one per batch.

`POST /api/v1/knowledge/discoveries/{id}`:
- **Useful** confirms the connection.
- **Not useful** rejects it for good: the pair is never proposed, shown or used as context again.
- **Dismiss** only hides that one proposal.

A pair you have judged in any way is never proposed.

## Learning path (explicit progress only)

- **Progress is set only by you:** `PUT /api/v1/learning-path/concepts/{id}` with `learning`, `known`,
  `not_interested` or `null`. Saving, opening, reading, asking or Learn conversations never create or change
  progress (tested).
- **Next concepts (D-80):**
  - **Candidates:** a candidate must be in at least two saved items. Broad single-word topics ("Linux", "GitHub")
    are not next steps.
  - **With marks:** candidates are scored by how strongly they go with your *learning* (1.0) and *known* (0.6)
    concepts: the cosine of the sources they share, so a concept found everywhere does not win by size.
  - **Push-down:** *Not interested* marks (0.8) and *not relevant* corrections (0.5) push their close
    neighbours down.
  - **With nothing marked:** the list is what you saved most about (`basis: library`). It replaced
    `basis: recent`, which was ordered by processing time, not by when you saved anything.
  - **Repetition:** a concept that only restates one you marked ("learn system design" next to "system design")
    is skipped. So is one that shares half its items with a recommendation already chosen.
  - **Boost:** a confirmed Learn memory naming the concept gives 1.3×.
- **Each recommendation says:**
  - `why`: for example *"kubectl" keeps appearing next to "kubernetes" (you are learning); it is in 4 of your
    saved items from 4 different authors, including 3 starred repositories.*
  - `evidence` counts: items, authors and repositories.
  - `next_step`: try a starred repository that uses it, or read the clearest saved post.
  - `explained`: whether an explanation is stored.
  - Up to 3 evidence quotes from different authors where possible.
- **Corrections:** *Not relevant* hides a recommendation until you undo it. *Later* hides it for 14 days.
  Marking progress on a concept clears its correction.
- **Experiments and applications:** on your request only (one Sarvam call, feature `learn`, step `suggest`,
  shared allowance). Sarvam receives the concept and up to 4 excerpts that mention it, labelled `S1`…. Every
  suggestion must name one of those labels; any that names none, or an unknown label, is dropped. Results are
  stored and shown as **generated**, with their source excerpts.

## Explanations (D-80, on request, cached)

- `POST /api/v1/knowledge/concepts/{id}/explanation` (feature `learn`, step `explain_concept`) returns:
  - `meaning`: the general idea (labelled interpretation);
  - `in_your_library`: 1–3 points on what your saved excerpts say, each citing `S1`…;
  - `why_it_matters` and `next_step`.
- `POST /api/v1/knowledge/pairs/{a}/{b}/explanation` (feature `connections`, step `explain_pair`) returns:
  - `relationship`: the model may answer `weak` or `unrelated`, and is told not to invent a link;
  - `summary`;
  - `points`: each citing `A` and/or `B`;
  - `why_it_matters` and `explore_next`.

  It also fills the short explanation on the item's Connections. A pair you rejected is never sent.
- **Cost:** one Sarvam 105B call (reasoning off, at most 1,200 output tokens), reserved and settled on the
  shared ledger within the feature's caps. The model sees only the same excerpts as suggestions, or the two
  items' texts with their shared terms and any relation label. Notes, annotations and memories are never sent.
- **Grounding:** a point that cites no listed label, or an unknown one, is dropped. An explanation with no
  grounded point left is refused (`ai_provider_failed`), and its charge settles.
- **Cache:**
  - Results are stored in `knowledge_explanations` with a fingerprint of exactly what the model saw.
  - Asking again while nothing changed returns the stored result (`cached: true`) with **no call**.
  - When a source changes, the result is shown as `outdated` and one new call may be made. `GET` on the same
    paths never calls a model.
  - Erasure deletes every row.

## What runs where (D-80 trace)

| Operation | Runs | Trigger |
| --- | --- | --- |
| Concepts, connections, strengths, why, discoveries, recommendations | local (SQLite, stored bge-small vectors) | background pass, owner reads |
| Item embeddings, passage search | local bge-small (ONNX) | background pass, every search |
| Connection typing | Prism (`connections/relation`) | owner button |
| Learn/Ask relevance gate; citation check | Prism (`relevance`, `cite_check`) | each Learn/Ask answer |
| Learn/Ask answers | Sarvam 105B | owner question |
| Short connection explanation | Sarvam 105B (`connections/explain`) | owner button |
| Concept and pair explanations | Sarvam 105B (`explain_concept`, `explain_pair`) | owner request; cached |
| Experiments and applications | Sarvam 105B (`learn/suggest`) | owner request |
| Research web search | Tavily (free tier, local caps 40/day, 800/month) | owner-started research |

Configuration is checked without exposing keys: the Learn setup reports an issue code or none, and
`GET /api/v1/web-search` reports whether a well-formed Tavily key is set up and its local usage.

## Privacy, cost and safety

- The graph, discoveries and recommendations are local computation: no provider sees your library for them.
- Paid calls happen only where stated above. Each is reserved and settled on the shared ledger within its
  feature's caps: the citation check (automatic, one per cited answer), and suggestions and explanations
  (explicit).
- Every table is owner-scoped. Other owners get 404. Writes need the CSRF token like every other write.
- **Erasure** (`erase_library`) deletes every graph, discovery, progress, suggestion, explanation and
  citation-check row.
- **Migration `0014_knowledge_quality`** clears only the derived graph rows (sources read, mentions and edges)
  and resets concept counts. The background pass rebuilds them with the D-80 rules, with no provider involved.
  Concept rows and their ids are kept, so feedback, progress, corrections and suggestions stay attached.
  Discoveries and connection judgements are untouched. Back up first as for any update ([docker.md](docker.md)).
- **Migration checksums (D-80 fix):** migrations are read as UTF-8 on every platform. Before, Windows read them
  as cp1252, so a library migrated in Docker could not be opened by the Windows app
  (`migration_checksum_mismatch` on 0009–0012). Libraries already migrated on Windows keep opening: their
  older checksum is accepted, and any other difference still fails as tampering.

## Limits

- Concept extraction is lexical. Synonyms ("HPA" vs "Horizontal Pod Autoscaler") are separate concepts until
  you correct one. A different word form ("vibe coded" vs "vibe coding") is a different concept.
- Product and model names ("ChatGPT Pro", "Claude Opus") are specific words. Two unrelated posts that mention
  the same product can still be called strongly connected; reject those pairs.
- Moderate connections are plausible, not established: about two in three were meaningful on a fresh sample of
  the owner's library (D-80 handover).
- Edges are computed per item when it changes. A concept that becomes generic as the library grows stops
  counting for new edges at once, and for older edges at the next recomputation of those items.
- The Knowledge page asks for up to 400 concepts (`GET /api/v1/knowledge?limit=400`; 1–400, default 40 for
  Home). Measured 2026-11-12 on an invented 400-post library (389 concepts): 52 ms median and 87 KB for the full
  map with 542 links, against 41 ms and 11 KB at the default. Links are capped at three per concept (120–1,200).
  A library with more than 400 active concepts shows its 400 best-supported ones.
- Recommendations are co-occurrence, not a curriculum. They say why they were suggested, so you can judge.
- Explanations are model text. They are grounded in cited excerpts but can still be wrong; they are always
  labelled generated.

