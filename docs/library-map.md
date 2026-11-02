# Library map: automatic topic organization and the topic-first Home

Status: implemented on `feat/topic-first-organization` (D-72, 2026-11-02); finished as a ready-to-use Home with
fully automatic organizing on 2026-11-02 (D-72 follow-up). Offline and real-stack verification is self-reviewed. Live
Sarvam decisions have not been run against the real API (no key here; ₹0 spent).

## What the owner sees

- **Navigation:** Home (`/`, the landing page; `/home` redirects there), All posts (`/library`, every saved post with search and filters), Review, then Import and Data. The older offline learning pages (lessons, memory, research, plans) are no longer linked; their routes and data are kept. A post's **Learn** conversation is on the post page.
- **Home** is topic-first:
  - search over topics and posts, matching both exact words and meaning;
  - **Browse by topic**: category cards with post counts and their biggest topics, and a *See all posts* link;
  - a short "Sorting N posts into topics…" line with progress, shown only while organizing runs (no button);
  - a *Review* card when posts need a decision;
  - the Recently added / Continue shelves;
  - your earlier (flat) topics, unchanged.
- **Browse** (`/home/map/{id}`) shows any category, topic or subtopic:
  - a breadcrumb and child topics with counts;
  - posts sorted by newest saved, oldest saved, best match, A to Z or Z to A (by the card heading, which is your title or else the author, then the post text);
  - why each post is there (`Auto (keyword and meaning)`, `Sarvam`, `You`, …);
  - a **Learn** link per post.
  
  On the same page you can rename the node, change its description and keywords, archive it, or add a topic or subtopic inside it.
- **Review** (`/home/review`) lists posts the organizer was not sure about, with up to 3 suggested places and a "choose a place" picker. A second tab lists posts that fit nothing. A collapsed, optional section at the bottom lets you start a capped Sarvam job; it never starts by itself.
- **Post page**: a *Topic map* panel shows where the post sits. You can remove a place, which is remembered, accept a suggestion, or add the post to any topic.

## How organizing works

1. **When it runs.** Automatically, in the server process, with no button or worker command. The background thread starts when `chitragupta serve` starts, when an import commits, when you add, edit or archive a topic, and when Home (any library-map read) finds open or pending work. With no job open, it queues one by itself for posts that are new, changed or never organized (`trigger=import`). After a topic edit it also re-checks posts waiting for review (`trigger=owner`); an edit made during a run is picked up when that run ends. Interrupted jobs resume after a restart. Each batch reads only pending posts, and unchanged posts are never embedded or queued again. A failed automatic run waits 10 minutes before the next try, so a persistent fault cannot loop. The `POST /library-map/organize` endpoint remains for API use but has no button.
2. **Embedding.** Each post's current revision is embedded locally with `BAAI/bge-small-en-v1.5`. Posts longer than one window are averaged over windows of 350 words, at most 4. Topic prototypes are the node's name and description. Vectors are stored per item, revision and model, and an unchanged post is never embedded again.
3. **Keyword evidence** comes from the existing FTS5 index: one `body : ("kw" OR …)` query per node with keywords.
4. **Placement policy** (`organize/classifier.py`, thresholds measured below):
   - A keyword topic is accepted only if it is also among the 3 closest meanings (at most 2 such topics).
   - Otherwise a lead of ≥ 0.05 over the runner-up is accepted on meaning alone.
   - A subtopic follows an accepted topic only on its own keyword.
   - A post that is ≥ 0.85 similar to a post the owner or Sarvam placed follows that placement (correction learning).
   - With best similarity < 0.50 and no keyword, the post is **unsorted**. Anything else goes to **review** with 3 suggestions.
   - Each review post keeps its 8 closest topics as Sarvam's candidates.
5. **GitHub.** A `github.com/owner/repo` link places the post in the dedicated **GitHub** category, in its closest subtopic: Developer Tools, AI/ML, Libraries & Frameworks, Open-Source Projects, DevOps or Learning Resources. The same post is also placed in, or reviewed for, its technical topic. The category's seed key `github` is the anchor for a future GitHub Stars import, which is not built.
6. **The owner wins.**
   - A place you accept is `manual` and is never changed automatically.
   - A place you remove is stored as `rejected` and is never proposed again.
   - Sarvam never overrides either.
   - Archiving a node sends posts that had no other place back to review.

## Model evaluation (2026-11-01, measured; aggregates only)

**Inputs:**
- The owner's copied export (`tmp/x_bookmarks.json`, D-68): 620 posts, read-only, locally. Only counts and ratios were printed; no text left the machine or appeared in logs.
- A 50-post invented labelled set: 25 topics × 2 posts, written mostly without the topic's keywords.

**Library facts:**
- 615 of 620 posts are mainly Latin-script (2 have no letters, 2 use math symbols, 1 is CJK).
- 7 posts mix ≥ 10% other scripts.
- Token lengths: p50 58, p95 217, max 2,349. 10 posts exceed the model's 512 tokens, and 27 exceed 256.
- Multilingual need is negligible, so the second candidate was an English model rather than the 128-token multilingual MiniLM.

| Measure | bge-small-en-v1.5 (Qdrant ONNX-Q) | snowflake-arctic-embed-s |
| --- | --- | --- |
| Invented set, top-1 / top-3 (query-instructed posts) | 0.48 / **0.80** | 0.50 / 0.70 |
| Invented set, category accuracy | 0.62 | 0.62 |
| Real export: keyword topic in embedding top-1 / top-3 (165 single-keyword posts) | 0.46 / 0.73 | 0.56 / 0.74 |
| CPU time per post (laptop, batch, length-sorted) | 52 ms | 41 ms |
| Peak working set while embedding 620 posts | 563 MiB | 773 MiB |
| Download | 66 MB | 133 MB |

**Chosen model:** bge-small, for the better top-3 recall (what suggestions and Sarvam rely on), lower memory and half the size.

**Variants measured and rejected:**
- Passage vectors without the instruction: worse margin calibration (0.73 precision at margin 0.05).
- Library-mean centring: no reliable gain.
- Refining prototypes with confirmed examples: it hurt (0.48 → 0.28 top-1). Same-topic invented posts are no closer than different-topic ones (median 0.55 against a different-topic 99th percentile of 0.63), so correction learning uses only near-duplicates (≥ 0.85, above the 0.70 maximum seen between different-topic posts).

**Thresholds** (invented set):
- Top-K recall: 1 → 0.48, 3 → 0.80, 5 → 0.88, 8 → 0.96.
- Margin cut and the resulting precision/coverage: 0.03 → 0.84 / 38%, 0.04 → 0.92 / 24%, **0.05 → 1.00 / 14%**.
- The floor of 0.50 sits below the 25th percentile of correct best-similarities (0.56) and near the real export's 10th percentile (0.52).

**The shipped organizer on a temporary copy of the export** (deleted afterwards, aggregates only):
- 620 posts in 71 s (114 ms each including FTS5 and writes); peak working set 513 MiB.
- 383 placed (62%), 199 for review (32%), 38 unsorted (6%).
- 24 placed in GitHub.
- Accepted rows by reason: keyword and meaning 485, clear meaning 37, GitHub link 24, subtopic keyword 24.

The precision of the automatic placements on real posts is **not** measured: there are no owner labels, and private content is not inspected. The review inbox and corrections are the safety net.

## Privacy, cost and limits

- **Local only.**
  - Embedding, keyword evidence, placements and search run on this computer.
  - The model loads offline from `tmp/phase3-models` after its SHA-256 files match the pinned revision `aa8f8b06…`.
  - Vectors are never sent anywhere or shown.
- **Sarvam decisions** run only when you start them, for up to 200 review posts per job and within your chosen spending limit. They are drawn from the **shared ₹100 Learn allowance** and its 400-request cap (same ledger: reserved at worst case, settled once; tagged `organize_decide`).
- **What Sarvam receives** per request, for up to 8 posts:
  - each post's text cut to 1,000 characters;
  - its link domains;
  - its 8 candidate topic names.
  
  Posts are marked as untrusted data, and the reply is parsed as strict JSON restricted to each post's own candidates; anything else is ignored. One full request's worst case is shown before you start.
- **Erasing the library** stops the organizer and deletes nodes, placements, vectors, state and jobs. The spend ledger and its tags are permanent.
- **Limits:**
  - Local backend only (Turso returns `library_map_unavailable`).
  - Organizing peaks at about 0.5 GiB of memory.
  - Re-checks after topic edits cover only review and unsorted posts. Placed posts keep their places even after you add topics; use Review or the post page for those.
  - Finding pending work is a full scan of the library's current posts and their organize state (milliseconds for 620 posts; linear in library size). It runs on each Home read only while the organizer is idle. 5,000–6,000 posts were not measured: embedding cost is about 52 ms per post (≈ 5 minutes for 6,000) and runs once per post revision.
  - The topic-edit re-check request is held in memory: if the server stops before it runs, the re-check is skipped (waiting posts stay in Review).

## Setup and owner testing

1. Dependencies are already installed in `.venv` from `requirements-phase3.lock` (hash-locked wheels; owner approval 2026-11-01). On a fresh checkout:
   - `python -m pip download --require-hashes --no-deps --only-binary=:all: -d tmp/phase3-dependencies -r requirements-phase3.lock`
   - then `python -m pip install --require-hashes --no-deps --only-binary=:all: --no-index --find-links tmp/phase3-dependencies -r requirements-phase3.lock`
2. The model is already downloaded to `tmp/phase3-models` (201 MB for both evaluated candidates; only bge-small is used). On a fresh checkout, the first FastEmbed load with `cache_dir=tmp/phase3-models` downloads it. Without it, Home shows "model is not downloaded yet" and nothing breaks.
3. Apply the migration once: `chitragupta migrate --database <your library>`. This adds `0005_library_map`.
4. Start the app as usual (`chitragupta serve …`). Learn and Sarvam decisions use the same key file and the default `--learn sarvam`.
5. Open the app: Home is the landing page. Organizing starts by itself (already at server start); a short progress line shows while it runs. About a minute for 620 posts.
6. Browse a category, open a topic and try the sort options, including A to Z and Z to A. Open a post, check its *Topic map* panel and remove a place.
7. Open **Review** from the navigation. Accept a suggestion or choose a place. Then, optionally, open the collapsed Sarvam section at the bottom, decide 8 posts and check the cost against the allowance.
8. Search on Home with a word and with a phrasing that is not in the post.
