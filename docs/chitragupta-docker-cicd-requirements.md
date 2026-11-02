# Chitragupta — Docker and Private CI/CD Requirements

**Purpose:** Make the existing Chitragupta application easy to build, run and update on Docker Desktop now, with reusable images for a possible cloud VM deployment later. This is a requirements document, not an implementation design.

## 1. Agreed scope

- Keep Chitragupta as one private, self-hosted application with its existing Next.js frontend, FastAPI backend and current product features.
- Use Docker Compose to run the frontend and backend together on the owner's Windows computer through Docker Desktop.
- Use a private GitHub repository, GitHub Actions for CI/CD and **private GitHub Container Registry (GHCR)** images for the frontend and backend.
- Use **SQLite initially**, with persistent storage that survives container restarts, image updates and replacement. Do not migrate to Turso in this task.
- Mobile access, public internet access, cloud VM deployment, Research features and other product feature work are **not included**.

## 2. Expected development and delivery workflow

1. A pull request runs relevant automated checks and verifies that the application can build, without using real personal records or production API keys.
2. Once the owner merges approved changes to `main`, GitHub Actions builds the production frontend and backend images and publishes versioned images privately to GHCR.
3. Docker Desktop can pull the approved images and start the complete application through Docker Compose. The owner should not need to run Python, npm or background workers manually during normal use.
4. Rebuilding or replacing images must not replace or erase the library or stored learning history.
5. The same images and Compose approach should remain reusable on a VM later, without implementing VM deployment now.

## 3. Running the application

- Run the real production Next.js frontend, never its development mock data, and the real FastAPI backend.
- Make the existing frontend-to-backend connection work inside Docker networking. Preserve the application's authentication, session, CSRF, Host and Origin protections; do not disable checks just to make containers communicate.
- For this local task, the application should be reachable from **this PC only**, at an easy-to-open browser address. Do not expose the backend directly or make the library publicly reachable.
- Provide a usable sign-in/unlock experience in Docker Desktop without requiring users to run terminal commands every time. Keep the underlying access protection.
- Start, stop and restart the whole application together. Handle service startup order, readiness, errors and clean shutdown.
- Existing features must remain usable: X bookmark library and search, automatic organization and topics, GitHub Stars and READMEs, real Learn and saved conversations, and notes already supported by the application.

## 4. Database and other persistent information

- Use persistent SQLite storage outside the replaceable container filesystem. Do not run a separate database server for SQLite.
- Preserve the owner's existing local library. Provide a clear, safe one-time procedure to back it up, select the correct existing database and make it usable in Docker. Never silently start a fresh empty library instead.
- Keep generated knowledge, topic placements, stored embeddings, GitHub revisions and Learn conversation history across restarts and upgrades.
- Provide a tested backup and restore procedure. Do not run destructive database actions or make unverified automatic migrations.
- Make the existing local embedding model available in the deployed backend without unexpected downloads on every startup; preserve its existing version and integrity verification.

## 5. Credentials and privacy

- Preserve support for the existing `SARVAM_API_KEY`, `SARVAM_DATA_RETENTION`, optional `SARVAM_PLAN`, and `GITHUB_STARS_TOKEN` configuration.
- Keep runtime credentials outside committed files and Docker images. Supply them only to the backend at runtime through a suitable protected, read-only mechanism. Do not expose them to the browser, frontend image, build logs or image metadata.
- The current local files `.env.chitragupta-ai-local` and `.env.chitragupta-github-local` must be accounted for in setup/migration instructions. Do not copy their contents into tracked files or images.
- GitHub Actions may use its job-scoped `GITHUB_TOKEN` to publish packages to GHCR. CI builds and synthetic tests should **not require** the owner's Sarvam or GitHub Stars keys.
- Keep the GHCR images private, with minimal CI permissions. The owner must be able to authenticate Docker Desktop to pull them. A private source repository alone must not be assumed to make every published package private.
- Protect real library contents and secrets from unnecessary coding-agent, CI and build access. Never put real private records in workflow artifacts or logs.

## 6. Owner acceptance checks

- A pull request runs checks; approved `main` can produce identifiable, private backend and frontend images in GHCR.
- Docker Desktop can start the complete application from those images; the frontend uses the real API, not mocks.
- Existing personal library data appears correctly, without duplicate imports or a replacement database.
- Home, search, topics, GitHub Stars, repository READMEs and existing Learn conversations still work.
- Stopping, restarting and updating containers preserves all persistent data. Backup and restore are demonstrated safely.
- Frontend access stays local; FastAPI is not publicly exposed. Authentication and write protections still work.
- Secret values do not appear in images, CI output, browser responses or tracked files.
- Clear instructions document initial setup, pull/update, start, stop, troubleshooting, backup/restore and recovery.

## 7. Approval checkpoint and execution

Before making implementation changes, inspect the current code, the actual working tree and `AGENTS.md`, and present **one consolidated, actionable approval checklist** to the owner. State precisely which operations require approval, their scope and any expected external access or cost. Include, if needed: dependency installation/downloads, Docker image pulls/builds, local Docker execution, GHCR publication, access to personal database files, access to runtime credentials, and any host configuration changes.

Wait for the owner to review and approve each required action. The checklist is not blanket permission: follow actual agent permission hooks, do not bypass denied guards, and stop if an essential new approval is needed. After the approved prerequisites are complete, implement and verify this agreed milestone continuously without unnecessary intermediate planning checkpoints.

Use synthetic data for routine automated tests; use real personal data or paid provider requests only within explicit, applicable owner approval. Preserve uncommitted work and existing records. Record what is **code-inspected**, **tested**, **owner-verified**, **blocked** or **unknown**. Update the relevant deployment documentation and handover.

Do not commit, push, merge, publish manually, deploy to a VM or discard work unless that exact action is separately authorized. A workflow that publishes GHCR images after an owner-approved merge must still have the necessary GitHub permissions and an explicit owner-reviewed CI/CD configuration.
