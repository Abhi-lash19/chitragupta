# Running Chitragupta with Docker Desktop

Status: implemented on `feat/docker-ghcr` (D-74, 2026-11-02). Local images, your real library (a copy), GitHub
Stars and one real Learn answer are verified on Docker Desktop. GitHub Actions and GHCR publishing run only after
you push and merge (not yet run). Requirements: [chitragupta-docker-cicd-requirements.md](chitragupta-docker-cicd-requirements.md).

## What runs

| Part | Where | Notes |
| --- | --- | --- |
| `frontend` | production Next.js server (`ghcr.io/abhi-lash19/chitragupta-frontend`) | Never the development mock client. Published only at **`http://127.0.0.1:3000`** on this PC. |
| `backend` | the real FastAPI app (`ghcr.io/abhi-lash19/chitragupta-backend`) | Listens only on its private loopback; port 8000 is **not** published. Includes the pinned embedding model (SHA-256 verified at build and again before loading). |
| `chitragupta-data` | named Docker volume | The SQLite library (posts, notes, topics, embeddings, GitHub revisions, Learn history, research sessions and reports). Survives restarts, image updates and container replacement. |
| key files | your existing `.env.chitragupta-ai-local` and `.env.chitragupta-github-local`, plus `.env.chitragupta-tavily-local` for Research web search (D-79) | Mounted **read-only into the backend only** as Compose secrets. Never copied into an image, the frontend, the browser or logs. |
| `tools` | the backend image, on demand | `check`, `backup`, `restore`, `migrate`, `import`, `new-library`. No network. |

How the two containers talk: the frontend shares the backend's network namespace. Next.js reaches FastAPI at
`127.0.0.1:8000` exactly as it does outside Docker. The session, CSRF, Host and Origin checks are therefore
unchanged, and nothing on your network can reach the API.

Hardening:
- Both containers run as non-root users with a read-only filesystem, all Linux capabilities dropped and
  `no-new-privileges`.
- onnxruntime's built-in Microsoft telemetry is switched off (`ORT_DISABLE_TELEMETRY=1`, in code and in the image).
- Hugging Face access is offline.

## First-time setup (once)

Prerequisites:
- Docker Desktop running.
- This repository folder, with your key files at its root: the AI and GitHub files (already there) and the
  Tavily file (see **Web search key** below; it must exist, but may be empty).
- Run the commands below in PowerShell **from the repository folder**.

1. **Choose images.**
   - **Until the first GHCR publish**, build locally and add `-f compose.yaml -f compose.build.yaml` to every
     `docker compose` command below:
     ```powershell
     docker compose -f compose.yaml -f compose.build.yaml build
     ```
   - **After publishing**, use the private GHCR images. Create a GitHub *classic* token with only
     `read:packages`, then sign in once (Docker Desktop keeps the login):
     ```powershell
     docker login ghcr.io -u Abhi-lash19        # paste the token when asked
     docker compose pull
     ```
2. **Bring your existing library in.** Stop the old non-Docker app first. The original file is mounted
   read-only and never changed.
   ```powershell
   docker compose run --rm -v "$env:TEMP\chitragupta-phase3-manual\library.sqlite3:/import/library.sqlite3:ro" tools import
   ```
   The import:
   - refuses if the volume already holds a library;
   - verifies the copy byte for byte (SHA-256), then SQLite integrity and foreign keys;
   - prints counts only.

   If `check` then reports `"schema": "migration_required"`, see **Updating**.
   *(Already done for you on 2026-11-02: `chitragupta-data` holds a verified copy. Skip this step.)*
3. **Start:** `docker compose up -d`
4. **Sign in (D-83):** set a passphrase once, then use it at **http://127.0.0.1:3000/unlock** any time.
   ```powershell
   docker compose run --rm tools set-passphrase      # asks twice; nothing is shown or printed
   ```
   - It needs migration `0017_owner_access` (see **Updating**).
   - Sessions survive container restarts. Setting a new passphrase signs out every session (within a minute
     for a running app).
   - Fallback: the one-time launch token still works. Open Docker Desktop → **Containers** → **chitragupta**
     → **backend** → **Logs**, copy `One-time local launch token: …`, and choose **Use launch token** on the
     unlock page. A new token is printed at every start and works once.

## Automatic explanations for saved items

Use images containing migration `0016_save_briefs`. Follow the **Updating** procedure below
for an existing library. Configure Learn with its Sarvam key and zero-retention consent.
In **AI Spending**, set the Learn feature's cost and request limits. Automatic briefs share
those limits with Learn. Enabling this feature permits sending extracts from a save to
Sarvam when its detail page opens. In PowerShell, before starting the stack, run:

```powershell
$env:CHITRAGUPTA_SAVE_BRIEFS = "enabled"
docker compose up -d
```

For local images, include `-f compose.yaml -f compose.build.yaml` as in the build
instructions. For the local app, set the same variable in the server process and enable
its existing Sarvam Learn provider. Open a saved post or starred repo. **Understand this
save** shows its source extract immediately and adds an explanation when the request
finishes. Other tabs and later visits reuse the result for that revision. A new revision
is eligible for a fresh brief. Set the variable to `disabled` and recreate the backend
to stop automatic generation. Already generated briefs remain available.

## Web search key (Tavily, D-79)

Research can search the general web with Tavily's **free tier only** (no paid plan, no paid fallback). The key
has its own file, never mixed into the strictly validated AI key file:

- **File:** `.env.chitragupta-tavily-local` at the repository root. It is Git-ignored (`.env.*`) and never enters
  an image (`.dockerignore` excludes `**/.env*`).
- **Content:** exactly one line, `TAVILY_API_KEY=tvly-…` (the key from your Tavily dashboard, starting
  `tvly-`). Blank lines and `#` comments are allowed; any other line makes the app refuse the file
  (`web_search_key_invalid`) without reading further.
- **Off:** an **empty** file keeps web search off (`web_search_not_configured`); Research then uses the
  scholarly sources only. Compose needs the file to exist, so create an empty one if you do not use Tavily:
  `New-Item -ItemType File .env.chitragupta-tavily-local` (only if it does not exist yet).
- **Docker:** `compose.yaml` mounts it read-only at `/run/secrets/chitragupta_tavily` in the backend only and
  sets `CHITRAGUPTA_TAVILY_ENV_FILE` to that path. Another location: set `CHITRAGUPTA_TAVILY_KEYS_FILE` before
  `docker compose up`. Outside Docker the app reads the repository-root file directly.
- **After creating or replacing it:** `docker compose up -d --force-recreate backend`. The app reads the file
  at each search, but Compose binds it when the container is created, and an editor that replaces the file
  breaks that binding.
- **Checking it:** `GET /api/v1/web-search` (shown on the Research page) reports only `configured`, a fixed
  issue code and the local usage counters, never the key.
- **Limits:** the app counts every request before sending it: at most 40 a day and 800 a month (Tavily's free
  tier is 1,000 credits a month; one basic search is one credit). A 402/432/433 answer from Tavily stops web
  search with `web_search_quota_exhausted`; nothing paid is ever tried.

## Everyday use (no terminal needed)

- **Start, stop and restart** the whole stack from Docker Desktop → **Containers** → **chitragupta**.
  - The backend starts first. The frontend waits until the backend is healthy, and restarts with it.
  - Both restart automatically with Docker Desktop (`restart: unless-stopped`).
- **Unlock** at http://127.0.0.1:3000/unlock with your passphrase (D-83). You stay signed in for up to 8 hours
  (30 minutes without activity), also across restarts. The one-time launch token in the backend's **Logs** tab
  remains a fallback.
- **Background work runs by itself:** organizing, and GitHub Stars sync at start and every 6 hours. There are no
  workers or commands to run.

From a terminal the equivalents are `docker compose up -d`, `docker compose stop`, `docker compose restart` and
`docker compose logs backend`.

## Updating

1. Take a backup: `docker compose run --rm tools backup`.
2. Pull the new images and recreate the containers. The volume, and so the library, is kept.
   ```powershell
   docker compose pull
   docker compose up -d
   ```
   To pin a version, choose an image tag (for example `$env:CHITRAGUPTA_TAG="sha-1a2b3c4"`) before `pull` and `up`.
   The default tag is `main`.
3. If the backend does not become healthy and its log says *needs attention … migration_required*, the new
   version brings a database migration. The app never migrates by itself. Run:
   ```powershell
   docker compose stop
   docker compose run --rm tools migrate     # takes its own backup first, then applies only the pending migrations
   docker compose up -d
   ```
4. **First update after D-83 (passphrase sign-in, monthly allowance):** step 3 applies `0017_owner_access`.
   Then set your passphrase once (see **First-time setup**, step 4):
   ```powershell
   docker compose run --rm tools set-passphrase
   ```
   Before the change is merged to `main`, there is no published image yet: build it locally with
   `docker compose -f compose.yaml -f compose.build.yaml build`, and add the same two `-f` options to the
   commands above.

## Backup and restore

| Action | Command | Behaviour |
| --- | --- | --- |
| Check | `docker compose run --rm tools check` | Integrity, migration status and counts only |
| Backup | `docker compose run --rm tools backup` | An online SQLite backup (safe while the app runs), integrity-checked, written to `backups\chitragupta-<UTC time>.sqlite3` in this folder (Git-ignored; set `CHITRAGUPTA_BACKUP_DIR` to use another folder) |
| Restore | `docker compose stop`, then `docker compose run --rm tools restore chitragupta-<UTC time>.sqlite3`, then `docker compose up -d` | Verifies the backup first. The library it replaces is **kept** in the volume as `library.sqlite3.before-restore-<time>`. Refused while the app is running |

Nothing in these tools deletes a library or a backup.

Copy important backups somewhere else too. The `backups` folder and the Docker volume both live on this PC.

## Troubleshooting

| Symptom | Cause and fix |
| --- | --- |
| backend keeps restarting; log: *No library in the data volume* | The volume is empty, so nothing was created. Import or restore (First-time setup, step 2) |
| backend log: *needs attention … migration_required* | Run `tools migrate` (see Updating) |
| backend log: *unfinished SQLite transaction journal* | The app stopped mid-write. Start the previous version once so SQLite can roll the journal back, or restore a backup. Do not delete files in the volume by hand |
| tools say `library_in_use` | The app is running. `docker compose stop` first (backup works while running) |
| backup says `backup_folder_not_writable` | Only on a Linux host (for example a future VM): Docker created the missing backups folder owned by root. Create it for the containers' user first: `sudo install -d -o 10001 -g 10001 -m 0700 backups`. Docker Desktop on Windows is not affected |
| `Learn: not set up (…)` in the backend log | The AI key file is missing or incomplete; see [learn.md](learn.md). Nothing is sent |
| GitHub Stars shows *not set up* | See [github-stars.md](github-stars.md) for the token file |
| "port is already allocated" | Something else uses 3000. Set `$env:CHITRAGUPTA_PORT="3100"` and open `http://127.0.0.1:3100` |
| `docker compose pull` says *denied* | Sign in again with `docker login ghcr.io` (the token needs `read:packages`) |
| backend or frontend shows exit code 143 after a stop | Normal: they shut down gracefully on Docker's stop signal (a forced kill would be 137) |

**Recovery:** the volume is `chitragupta-data`. `docker compose down` (without `-v`) keeps it.
- Never run `docker compose down -v` or `docker volume rm chitragupta-data` unless you have a verified backup
  and mean to delete the library.
- To start over on a clean volume, restore from a backup file (`tools restore`).

## CI/CD (GitHub Actions and private GHCR)

| Workflow | When | What |
| --- | --- | --- |
| `.github/workflows/ci.yml` | every pull request (and on demand) | Offline Python suite on Linux; web lint, build, typecheck and API type drift; both images built (not published). A smoke test then: refuses an empty volume; starts a new **synthetic** library with **empty** key files; checks the unlock page, API health, 401 without a session, Host refusal (421), that FastAPI is unreachable from the host and that Learn is not set up; then backup, restore refused while running, containers replaced with the volume kept, restore, restart and an integrity/schema check. No owner keys, real records or repository secrets |
| `.github/workflows/publish.yml` | push to `main` (your merge), or on demand from `main` | Builds both images and pushes `ghcr.io/abhi-lash19/chitragupta-backend` and `-frontend` with tags `main` and `sha-<commit>`, using only the job-scoped `GITHUB_TOKEN` (`packages: write` in this job only). Before pushing, it **refuses** if a package is anonymously readable (public). After pushing, it **fails** if the images are anonymously readable. Old versions are never deleted |

Security and pinning:
- Every third-party action is pinned to a verified commit SHA (its release tag noted beside it).
- Both base images are pinned by digest.
- Python wheels are hash-locked (`requirements-docker.lock`: the same versions as `requirements-phase3.lock`, with
  Linux wheel hashes).
- npm uses `npm ci --ignore-scripts` from the lock file.

**Your one-time checks after the first publish:**
1. On GitHub → your profile → **Packages**, open `chitragupta-backend` and `chitragupta-frontend`.
2. Confirm both are **Private** and linked to the repository.
3. Keep the Packages spending limit at **$0** (Settings → Billing), so going over the free quota fails instead of
   charging you.

**Costs (GitHub Free):**
- **Actions minutes:** private repositories have a monthly allowance (2,000 Linux minutes). A pull request run is
  estimated at 15–20 minutes and a publish at 15–25.
- **Private package storage** is small on Free (500 MB at the time of writing). The images measured on
  2026-11-02:

  | Image | Local size | Compressed (gzip estimate) |
  | --- | --- | --- |
  | backend | 427 MB | ~185 MB |
  | frontend | 295 MB | ~103 MB |

  The first version needs about 290 MB. Later versions mostly add only their changed top layers (the
  dependency and model layers are reused), but storage still grows. Delete old versions in the package settings
  when needed (not automated, by your choice).
- **Downloads** to Docker Desktop count toward the monthly transfer allowance.
- Check current figures on GitHub's billing page.

## Verification (2026-11-02, self-review)

| Check | Result |
| --- | --- |
| Images | Both built locally from pinned bases. The embedding model loads offline on a read-only, capability-free container. A scan of both images found no key files, databases or credential values (the only match is help text `GITHUB_STARS_TOKEN=…`), and nothing secret in environment, labels or build history |
| Your library | Copied into `chitragupta-data`. The copy's SHA-256 equals the original's, and the original is unchanged. Integrity and foreign keys ok, 22 migrations, schema current (no migration needed). Counts: 1,240 X items, 60 repositories, 4 Learn conversations (18 messages), 2,593 placements, 1,300 embeddings, 2 notes |
| Running app (through `127.0.0.1:3000`) | 1,240 posts; topic map 1,300 items; search; GitHub status 60 repositories with READMEs; repository page README; the 4 saved conversations with their exact message counts |
| Security | FastAPI is not reachable from the host or the LAN address; the frontend is not reachable on the LAN address. 401 without a session; a forged Host gets 421; unlock from a wrong Origin gets 403; a reused token gets 401; a write without CSRF gets 403; a non-default port keeps the exact-Origin check. No secret patterns in 19 scanned responses |
| GitHub Stars (real) | Sync now: 61 seen, 1 new repository added with README, 14 READMEs unchanged (`304`), 16 requests. Incremental: 1 request |
| Learn (real, one Sarvam request) | One question about a saved repository, through the real UI → API → Sarvam path. A hard cap allowed at most 3 requests, enforced before sending and dry-run first; **1 used**. The answer completed and was saved with its README reference; ₹0.23 as reported |
| Persistence | Counts identical after `restart`, after `up --force-recreate` (container replacement), after the Learn run and after restore |
| Backup/restore | Online backup integrity-checked. Restore refused while running (`library_in_use`). After stop, restore put the backup in place, kept the replaced library, and the app restarted with identical counts |
| Empty volume | Refused with a clear message; nothing created. The explicit `new-library` path then works (synthetic project on port 3300, removed afterwards) |
| Python suite | Windows and Linux: see the milestone report in [decisions-and-progress.md](decisions-and-progress.md) |

## Limits

- The workflows have not run on GitHub yet: they run after you push. Their YAML, permissions and pins were checked
  statically, and their commands were run locally.
- Research (D-75) works in Docker: page text is extracted in a seccomp-sandboxed worker inside the backend, and
  fetching is on by default (`CHITRAGUPTA_RESEARCH_FETCH=enabled`; set it to `disabled` before `up` to turn it
  off). See [research.md](research.md).
- **Learn/Research/Ask update (S1–S7):**
  - The image now carries readability-lxml, pypdf and their closure (hash-locked in `requirements-docker.lock`).
    They are imported only inside the sandboxed extraction worker, before its seccomp filter is armed; the
    extraction tests pass in the image with `--network none`, a read-only filesystem and `cap_drop ALL`.
  - The library needs migrations `0008`–`0012` (passage index, AI spending limits, Learn context, Ask and
    connections, research investigations). Run the image's `migrate` tool after updating; it backs up first.
  - The key file needs `SARVAM_TRAINING=opted_out` ([learn.md](learn.md#one-time-setup)); without it Learn, Ask
    and Research refuse to send anything. Add the line only after the new image is running: older images reject
    unknown lines.
- One app instance per volume; SQLite stays single-process, as before.
- `linux/amd64` images only.
- The launch token is printed in the backend log, which is visible to anyone who can open Docker Desktop on this PC.
  With a passphrase set you do not need it; it still works once per start.
