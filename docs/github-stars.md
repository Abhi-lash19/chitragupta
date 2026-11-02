# GitHub Stars: starred repositories as first-class library items

Status: implemented on `feat/github-stars-integration` (D-73, 2026-11-02). Offline, real-stack and bounded live
GitHub verification are self-reviewed. Repository Learn has not sent a real Sarvam request (no spending was
authorized for agent testing; ₹0 spent).

## What you get

- **Sync, read-only.** Every public repository you starred on GitHub is imported through GitHub's official REST
  API. For each one, the app stores its identity, metadata, GitHub topics, language, star date, URL and original README.
  - Sync runs by itself when the app starts, then every 6 hours while it runs.
  - **Sync now** on the **Import** page runs it immediately.
  - Nothing is cloned and nothing is ever written to GitHub.
- **Organized like posts.**
  - Every repository appears in the **GitHub** category, in its closest subtopic.
  - It also appears under its technical topic (for example *AI Agents* or *Databases*).
  - Home search finds repositories by words (name, description, topics, README) and by meaning.
  - Review and corrections work exactly as for posts.
- **Repository page** (`/github/{id}`):
  - name, description, language, stars, licence, star date and GitHub topics;
  - the README exactly as saved (rendered as safe text: no HTML, scripts or remote images);
  - the *Topic map* panel;
  - **Learn**.
- **Repository Learn.** A Sarvam conversation per repository, saved like a post's conversation.
  - **Every answer:** the README at its saved revision is sent.
  - **A question about the code** (for example "How does `src/x.py` work?" or "Where is the CLI defined?"):
    - The default branch is resolved to one exact commit.
    - Up to **3** relevant public source files are read at that commit and sent too.
  - **What each answer lists** under *Read for this answer*: the README and every file it was given, as `path @ commit`, linked to that exact file on GitHub.
  - **Model instructions:** never claim to have read anything else. When a file that was not read is needed, the model must say so.
- **Unstarring keeps everything.** A repository you unstar stays in your library, still searchable and still with its conversation and topic places. It is marked *No longer starred*, and starring it again clears the mark.

## One-time setup

1. Create a GitHub token that can read your stars. Either kind works:
   - a fine-grained token with *Public repositories (read-only)* access;
   - a classic token with no scopes.
2. Put it in the Git-ignored file `.env.chitragupta-github-local` in the project folder, as one line:
   ```
   GITHUB_STARS_TOKEN=<your token>
   ```
   The file may contain only this key (comments are allowed). Fixed error codes, never the token, are shown if
   it cannot be read.
3. Apply the migration once: `chitragupta migrate --database <your library>` (adds `0006_github_stars`).
4. Start the app as usual (`chitragupta serve …`). The first sync starts automatically. Progress and results
   are on the **Import** page under *GitHub Stars*.

In Docker Desktop the same file is mounted read-only into the backend container only (see [docker.md](docker.md)).

The token is read only by the server, for each sync or code question. It is sent only to `api.github.com`. It is
never stored in the database, logged, returned by the API, or given to the browser or to Sarvam.

## How syncing works

| Step | What happens |
| --- | --- |
| List | `GET /user/starred` (100 per page, `Accept: application/vnd.github.star+json` for the star date), following the `Link` header. Private repositories are skipped and counted. |
| Identify | One library item per **numeric repository id**, so a rename or transfer updates the same item (its earlier name stays in the revision history). |
| Revisions | Immutable and digest-addressed over stable metadata plus the README. Stars, forks and last push live on the repository row and never create a revision. |
| README | `GET /repos/{name}/readme` only for a new repository, or after a push since the last check, and always with the stored `ETag` (an unchanged README answers `304`, which GitHub does not count against the rate limit). A missing README is recorded as missing; a binary one as not text. READMEs over 200,000 characters keep their first part, marked. |
| Unstars | Recorded only after a **complete** listing: a failed or partial run never marks anything unstarred. Nothing is deleted. |
| Organize | When the run ends, the organizer sorts new and changed repositories (name, description, topics, language and README text; the GitHub link places it under GitHub). |

**Failures** are fixed codes, shown in plain words on the Import page:
- Network errors and 5xx responses retry up to 3 times with backoff; a short secondary rate limit (≤ 60 s) is waited out once.
- When the primary rate limit runs low (≤ 50 left), or GitHub refuses with a rate limit, the run stops. The next automatic run waits for the reset time.
- An invalid token (`401`) stops the run.
- Each run has a hard cap of 3,000 requests.

**Restart recovery:** a run interrupted by a restart resumes when the server starts. It lists again from page 1 (cheap) and skips READMEs that were already checked.

## Repository Learn: source inspection

- **When files are read:** only when the question looks like a question about the code (words such as code, function, class, file, install, architecture, how does … work, or a file path).
- **How files are chosen** (deterministic, at most 3, each at most 100 KB):
  1. Files the question names. When any are named, only those are read.
  2. Otherwise, files whose path words match the question.
  3. Otherwise, the manifest (`pyproject.toml`, `package.json`, …) and shallow entry points (`main`, `index`, `app`, `cli`, …).
- **What is skipped:** vendored, built, minified and lock files.
- **Requests per question:** at most 5 (commit, file list, up to 3 files). The file list and each file are kept per commit, so asking again about the same files at the same commit costs one request.
- **What is sent:** up to 12 KB of the README and 8 KB per file.
- **If GitHub cannot be reached,** the answer uses the README only, and its *Read for this answer* line lists only the README.
- **Provenance:** every read is stored with path, commit, blob sha and time (`github_file_reads`), and every answer's references are stored in `learn_message_sources`, so a later Research engine can cite exactly what was read.

## Storage (migration `0006_github_stars`, additive)

- **`items`:** a repository is an item with namespace `github` and `current_revision_id` NULL. The X import, search, reindex and Phase 3 learning projections therefore never see repositories, while Learn conversations and topic placements attach to the item as they do for posts.
- **New tables:**
  - `github_repos`: identity, current details, star state, README check state;
  - `github_repo_revisions`: immutable revisions;
  - `github_sync_runs`;
  - `github_file_reads`, `github_trees`;
  - `learn_message_sources`.
- **Erasing the library** removes all of them; the Learn spend ledger stays, as before.

## Verification (2026-11-02)

| Check | Result |
| --- | --- |
| `tests.test_github_stars` (scripted api.github.com, invented repositories, sockets blocked) | 6/6, three consecutive runs. Covers: paging, private skip, README-first storage, organizing into GitHub and technical topics, search, X untouched, token never stored; incremental run with no downloads, rename (same item), 304, README change, unstar kept and restar; transient retry, partial listing never unstars, rate-limit stop and wait-for-reset, invalid token; resume after restart; setup refusals and erasure; repository Learn reads only the named file at the exact commit, lists README and file references, reuses cached reads and reads nothing for general questions |
| Integrated browser (real `serve` and Next, loopback GitHub and Sarvam stand-ins) `79-github` | pass: automatic sync at start, Sync now, Home search to a repository card, README page, topic panel, axe and target size, Learn with `path @ commit` link, reload persistence, no-README page |
| **Live, owner's token, real app on a disposable database** (Learn disabled, so no Sarvam request was possible) | Sync at start: 60 public stars, 1 page, 60 READMEs, **61 requests**. Organized: 60 in GitHub, 59 also in a technical topic, 1 for review. Stored README equals the API's. Sync now: **2 requests**, 0 READMEs downloaded, 1 README checked and unchanged (`304`). Source inspection: **5 requests**, 3 files at one commit with blob shas, and the built Learn context holds exactly the README and those files. Token absent from the database; Sarvam requests: 0 |

## Limits

- **Real Sarvam answers about repositories were not run** (no agent spending authorized). The prompt and context were verified; the first real answer is your test step below.
- **Notes, titles and triage** (the post page's *Your triage* form) are not available on repositories yet.
- **Private starred repositories** are skipped by design.
- **README rendering** shows Markdown as safe text: raw HTML in a README is shown as text, and images are not loaded.
- **All posts** (`/library`) lists X posts only. Repositories are browsed through topics, Home search and the GitHub category.
- **A failed README download** for a brand-new repository leaves it out of the library until the next run retries it.
- **Choosing files is a heuristic** (no model call). Name a path in your question to read exactly that file.

## Owner testing

1. Add the token file (setup step 2), run `chitragupta migrate --database <your library>`, start the app.
2. Open **Import**: *GitHub Stars* shows the first sync running, then its counts.
3. Press **Sync now**: it finishes quickly with "0 new, 0 READMEs saved" unless something changed.
4. On **Home**, open the **GitHub** category, or search for a repository you starred. Open it and check the README.
5. In **Learn** on that page, ask "How is the code organized?" or name a file ("What does `src/main.py` do?"). Check the *Read for this answer* line and open a file link. **This spends from your Sarvam allowance.**
6. Unstar a repository on GitHub, press **Sync now**: it stays in the library, marked *No longer starred*.
