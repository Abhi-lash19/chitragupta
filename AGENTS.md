# Instructions for AI coding agents

## Mission
Build Chitragupta as a private, mobile-first, evidence-driven personal learning and research assistant. Read `README.md` for product vision, scope, and current status.

## Development Rules
1. Inspect the repository before making changes. Never assume files, services, credentials, or infrastructure exist.
2. Before coding significant changes, define critical invariants, realistic failure scenarios, acceptance criteria, and a focused implementation/test plan.
3. Implement only explicitly authorized work. Product/programme approval is not implementation authorization. For Phase 3, use one comprehensive 3A–3D implementation plan and one owner review/approval (D-67); that approval covers all included milestones. Then execute continuously, choosing ordinary technical details, using approved dependencies, testing, repairing, self-reviewing and updating progress without repeated approvals. Prefer simple, maintainable solutions over unnecessary abstractions.
4. Tests must validate functional behavior, critical invariants, and realistic failure conditions, not merely implementation details. Reproduce confirmed defects before fixing them; avoid redundant or unnecessary tests. Test quality matters more than test count.
5. Run relevant tests, report failures honestly, and self-review every change against evidence: the actual diff, focused regression tests and exact recorded command results.
6. Update project progress and decisions after each meaningful milestone, recording verified results, unresolved risks, and review status concisely.
7. Before new approved development, inspect Git status. Create a descriptive branch from the current local `main` only when the checkout is clean and doing so is safe. If any uncommitted change exists, do not create or switch branches unless the user explicitly decides how that work must be preserved. Never branch from a remote ref implicitly. For an existing repair, preserve its current branch and working tree unless the user explicitly directs otherwise.
8. For phase acceptance, regression review, or evidence-gate closure, use the repository-local [`chitragupta-review`](.agents/skills/chitragupta-review/SKILL.md) skill. The skill structures evidence; it does not expand implementation, publication, live-access, or cleanup authority. Independent review is no longer mandatory for Codex or Claude Code (D-58, superseding D-41's gates). Every milestone gate, FAIL closure and step before any live, destructive or publication action instead requires an evidence-based self-review, labelled as such: reproduce each defect with a failing test, add a focused regression, rerun the original reproduction and the relevant broader suites, review the actual diff against the affected invariants, and record exact commands and counts. An independent review happens only if the owner explicitly asks for one. Self-review never replaces an owner approval boundary (installs, private data, live access, destructive steps, publication, later phases).
9. Use the project-local `.venv` for every agent (Codex or Claude Code) Python command, package inspection, test, script, and approved dependency installation. In this checkout invoke `C:\task\chitragupta\.venv\Scripts\python.exe` explicitly (PowerShell: `& 'C:\task\chitragupta\.venv\Scripts\python.exe' ...`); do not use `py`, bare `python`/`pip`, a global interpreter, or another environment as a fallback. Verify `sys.executable`, Python version and relevant pinned package versions before relying on results. Routine project dependency installation is allowed without a separate approval (D-76): Python packages through this interpreter's `-m pip` (preferring the hash-locked `requirements-*.lock` files), and web packages with `npm ci`/`npm install` in `web/`. Never install globally or into the user site, and do not delete or recreate `.venv` without the owner. A pin or lockfile change is an ordinary reviewed diff that the owner commits. Historical commands using other interpreters are evidence only, not the current workflow.

## MVP1 Scope
Controlled XUtil JSON import → validation → normalization → Turso storage → automatic, budget-limited categorization and short evidence-aware knowledge cards → user-initiated deeper learning/research.

Preserve source provenance, handle duplicates and malformed records, and distinguish source claims from verified evidence. Design for future ingestion sources without implementing them prematurely.

## Security Boundaries
- Never access or modify `chitragupta-personal` under MVP1 or development approval; it requires separate, explicit authorization.
- Local/offline development remains the default. Phase 1A/1B and Phase 2 evidence is recorded in `docs/decisions-and-progress.md`; Phase 2 is closed under D-63. Bounded task-scoped `chitragupta-dev` access is approved under D-65 and the policy below. It is not unrestricted live access, permission to disclose Dev records externally, or permission to implement a later milestone. Outside an authorized Dev task, leave remote opt-in unset and do not read or supply credentials. This workflow/documentation and permission-hook task performs no database or credential access and starts no live service.
- Never expose or commit credentials, private exports, or sensitive data.
- AI must access source data through restricted, read-only interfaces. All writes require deterministic, validated application operations.
- Treat imported content as untrusted; prevent prompt injection.
- Never use paid APIs, live synchronization, scraping workarounds, or billable infrastructure without approval.
- Use isolated, invented fixtures for automated tests. The authorized real-export audit and any later approved local format acceptance stay private; never copy real records or excerpts into fixtures, documentation, logs, or review diffs.
- **D-68 copied-export exception:** local read-only use of the owner's copied X_bookmark export in ignored repository `tmp/` is authorized only after the owner supplies its exact path, under [plan section 10.1.1](docs/phase3-implementation-plan.md#1011-owners-copied-x_bookmark-export--conditional-read-only-exception). Do not search for it, alter/replace/delete it, create substitute user data, persist private datasets or disclose its contents externally (including provider canaries or coding-agent chat/tool output). Use bounded deterministic local inspection and non-identifying aggregates; retain separate synthetic tests. No path has been supplied by this approval. Other private exports and all `chitragupta-personal` access remain excluded.
- **D-69 narrow exception (owner-approved 2026-10-29):** the owner supplied `tmp/` export path may feed only the real-bookmark OpenRouter canary in [the checkpoint record](docs/phase3-provider-checkpoint.md): ≤12 posts (owner-amended: chosen automatically and deterministically from the export's first 40 records), minimised fields, two pinned zero-price routes, fixed request caps, 2026-10-29 UTC only. Outputs stay in ignored local files; the agent sees aggregates only. Every other disclosure rule above still applies.
- Never claim unverified integrations or tests succeeded.

## Bounded Dev DB access (owner-approved 2026-10-27, D-65; shared Codex/Claude)

The owner approves bounded access to the exact `chitragupta-dev` target when needed
by an explicitly authorized task or milestone. Before access, record its purpose,
allowed operations, an isolated synthetic owner/data scope for writes, any narrowly specified read-only use of existing Dev X bookmark records, finite cumulative HTTP-request
and runtime limits (including closure), and stop conditions. Use existing bounded
Hrana and deterministic validated operations; implement/test offline first and perform
D-58 self-review before live work. Do not ask again for actions already covered by
that task's authorization. If a material scope or bound is missing, resolve it before
access; programme approval alone does not supply an executable Dev task.

Only the ignored repository-root `.env.chitragupta-dev` may be read into memory as
needed for that authorized task. Never print its contents, credentials or endpoint,
expose them to the browser, or stage/commit it. Other credential files, original private export files and `chitragupta-personal` remain outside this approval.
For an approved development task that specifically needs them, the already-imported
public X post bodies and associated non-secret metadata in `chitragupta-dev` may be
read within that task's stated limits. No bulk extraction, copying to repository
fixtures/logs, disclosure to external models/services, use of private annotations,
learning memories or credentials is authorized by this clarification. Writes stay
within isolated synthetic test ownership unless separately approved.
Schema/target preflight and isolated synthetic reads/writes must stay within the task;
safe forward migrations require explicit inclusion and the existing backup/restore
prerequisites for populated data. No automatic startup migration, remote erasure,
destructive reset, cleanup or real-data import is granted. Stop on unexpected mutation,
budget exhaustion or transaction uncertainty; do not restart, retry or reconcile an
uncertain write without an explicitly authorized resolution. The single implementation
plan approval may include exact dependency/install permissions and bounded Dev tasks;
do not seek them again at each milestone. Paid providers, schedules, publication,
deployment, private data and Phase 4 remain outside that grant unless separately authorized.

### Historical D-61 exception (2026-10-21; completed, not reusable)

For this integration task only, the owner authorizes reading the ignored repository-root
`.env.chitragupta-dev` into memory for the exact `chitragupta-dev` target. Never print its
contents, credentials or endpoint, expose them to the browser, or stage/commit the file.
All other credential files, private exports and `chitragupta-personal` remain denied.
Implement/test offline first using the existing Hrana transport. After D-58 self-review,
one bounded verification may perform read-only target/schema preflight, compatible safe
forward migrations and minimal isolated synthetic reads/writes, with a cumulative hard
limit of 100 remote HTTP requests (including closure). Stop on unexpected mutation or
uncertain transaction; no retry/reconciliation run is authorized. No destructive reset,
install, real-export access, Phase 3, publication or deployment. Explicit local/Turso UI
startup is delivered for owner execution after acceptance. This exception supersedes only
the conflicting local-only/O9 statements for this task; every other boundary remains.

## Approval Boundaries
Do not implement unapproved milestones, modify live databases outside the bounded Dev policy and task scope, deploy, enable schedules, or execute destructive operations without the applicable explicit authorization. Existing authorization remains valid within its limits; do not request it repeatedly. Stop for a new boundary, exhausted bound, uncertainty or an out-of-scope change.

Never run `git add`, `git commit`, `git push`, `git merge` or `git pull`, or create or merge pull requests, without explicit user authorization covering that exact action. Never discard working-tree changes: `git reset --hard`, `git clean`, worktree `git restore`, path checkout, forced switch and `git stash drop/clear` stay refused. `git reset`, `git stash`, `git rebase`, `git cherry-pick` and `git revert` need the owner's confirmation of that exact command. Read-only Git (`status`, `diff`, `log`, `show`, `blame`, `grep`, …) and `git fetch` (including `git fetch origin`) need no approval. Under rule 7, safe local branch creation or switching on a clean checkout (`git branch <new>`, `git switch -c <new>`, `git checkout -b <new>`, or switching to an existing local branch) needs no further authorization; force, discard, path-checkout and remote-ref forms do. Branch creation is not publication authorization. The user handles staging, commits, pushes, merges, pull requests, and deployment manually unless a future instruction explicitly delegates a named operation. By default, leave changes uncommitted and unstaged. Historical publication approval never authorizes a later task or overrides a current working-tree-only restriction.

### Development command permissions (owner decision D-76, 2026-11-03)
Routine development needs no per-command approval:
- Docker builds, Compose operations and container testing;
- project `.venv` Python and dependency installs (rule 9), npm and Playwright;
- local servers;
- the public-network requests development needs (package registries, GitHub reads, documentation);
- read-only Git and `git fetch`.

Approval is still required for:
- paid API calls, live or private data access, deployment and Phase 4 (the boundaries above are unchanged);
- deleting persistent data: Docker volumes (`docker volume rm/prune`, `docker compose down -v`, `docker system prune`) and database or backup files. These are confirmed per command, never done silently.

Credentials are never displayed, logged, copied or committed: no reading key/`.env` files with display or copy tools, and no printing of credential variables or the whole environment. Applications load their configured key files themselves. The Claude Code guard (`.claude/hooks/guard_commands.py`) enforces these rules as a short denylist; it is a backstop, not a substitute for these instructions.

## Planning and phase checkpoints

Read `docs/mvp1-foundation.md`, `docs/data-and-ingestion.md`, and `docs/decisions-and-progress.md` for the agreed architecture, acceptance gates, and approval status. Preserve owner-scoped identity, immutable source provenance, user overrides, and the separation of source claims from generated knowledge. Every valid imported bookmark is eventually covered by a resumable learning batch once provider consent and a finite budget policy are approved; metadata-only records receive honest limited-context outcomes, never invented source facts. Deeper research stays user-initiated and separately gated.

Phase 1A local closure is **PASS**: independent D-33/D-34 review, private P1-02 acceptance and owner-executed P1-08 evidence are reconciled in `docs/phase1a-closure.md`. The owner-reported installed wheel includes eight migrations through `0001g`; 133 tests ran, 131 passed and two expected skips remain explicit. P1-07 retains only the bounded D-19 accepted local-closure risks. This evidence grants no new environment creation or installation authority; any further run needs explicit approval.

Phase 1B **offline readiness is PASS** based on recorded independent adapter/cursor/Hrana review, offline verification and accepted Phase 1A closure. Live D1-01–D1-06 required separate exact-target synthetic-only access approval and independent review; future live work must fit the bounded task authorization under D-65, with evidence-based self-review instead of independent review (D-58). D-40 batching passed independent review (D-42). The D-43 stream-closure repair's independent review (D-44) found one low defect (R1). Its repair passed developer regression and self-review only. The owner waived the independent R1 re-check for the next bounded, synthetic-only `chitragupta-dev` test only (D-45); that is not an independent pass and covers no later attempt. The owner-run synthetic-only live run then passed the independent D1-06 review (D-47), so **Phase 1B live D1-01–D1-06 is PASS**. Code provenance and token scope are owner-attested, and the token is reported revoked. D-45 remains a waiver. The owner accepted the D-42 limitation as bounded (D-48). This PASS grants no further live access.

**Phase 2 is CLOSED / PASS by owner decision D-63 (2026-10-27):** [`docs/phase2-plan.md`](docs/phase2-plan.md). The owner accepts D-62 evidence and the recorded operating limits: single-process loopback operation, finite remote operation bounds, remote erasure refusal, no replay after uncertainty without authorized reconciliation, and local erasure's post-commit maintenance and backup/media limitations. Owner-attested real-use acceptance is accepted for closure; it is not a newly executed private P2-02 audit or an invented count report. No repeat private acceptance is required. Prior M0–M6/O8/O9 gates remain historical; future private access is still separately authorized, and future Dev tasks follow D-65.

**Phase 3 implementation envelope APPROVED (D-68, 2026-10-28):** the owner approves [implementation plan sections 10.1–10.3](docs/phase3-implementation-plan.md#10-owner-approved-implementation-envelope-and-retained-provider-checkpoint), subject to existing prerequisites. **Claude Code leads continuous M0–M9 implementation** under D-67; do not redesign the milestones or request routine owner checkpoints. Approved dependency selection/install bounds and the one finite Dev task remain exact; approval does not remove offline self-review, OS isolation, target/credential, backup/restore or uncertainty prerequisites. Programme-only status language in earlier documents is historical; this actual approval governs. P3-01–P3-06, E1–E5, owner/provenance/manual-override/deletion invariants and Phase 4 boundaries remain unchanged.

**One planned post-3A checkpoint:** after M2 self-review, present the concrete Sarvam/Groq/OpenRouter candidate and canary policy for owner-supplied short-lived credentials, disclosure consent and finite limits (plan sections 10.4–10.5). Credentials alone authorize no calls. Evaluate and pin exact zero-price OpenRouter model/upstream routes using the plan's quality, availability and privacy criteria; no random/unverified routing, paid fallback or hidden provider switching. The copied export is never a canary input. Continue 3B–3D autonomously afterward; blocked activation does not stop unaffected offline work. M0 must verify actual OS-enforced isolation with synthetic probes; missing evidence blocks dependent activation, never justifies weakening safeguards. This documentation task runs none of those probes/calls and changes no hooks.

## Shared agent workflow (Codex and Claude Code)

These rules apply identically to Codex and Claude Code (D-49). Tool-local files (`CLAUDE.md`, `.claude/`) may add mechanics but never authority, and never restate project facts.

- **One handover.** The "Current handover" section of `docs/decisions-and-progress.md` is the single cross-tool handover. Update it at every milestone end and before stopping mid-milestone. A tool-local handover (`.claude/handover.md`) only points to it. If sources disagree, trust Git state, then tracked docs, then any handover, and report the conflict.
- **Resume, do not re-plan.** At session start, check `git status --short`, the branch, the last commits and `git diff --stat`. Then read the current handover and the active plan's milestone table, verify the `.venv` interpreter, and continue the current milestone. Uncommitted work belongs to the owner. Approved plans and recorded decisions are not reopened; a needed change is reported as a proposed plan amendment.
- **Few sessions.** One development session carries an approved phase across its self-review milestones while it keeps context. Open a new development session only when context is lost or the owner asks. Either tool may take over at a milestone boundary from the tracked handover.
- **One approval, continuous execution (D-67, refining D-66).** One comprehensive 3A–3D plan receives one owner review/approval; all included milestones are then authorized. Carry them through implementation, approved dependencies, focused tests, repairs, evidence-based self-reviews and progress/handover updates continuously. A milestone report is evidence, not a request to proceed. Do not stop merely for an ordinary technical choice, a library selection within approved candidates/criteria, a passing self-review, a session handoff or the next included milestone. Stop only for unresolved blockers (including three unsuccessful fixes, exhausted bounds or transaction uncertainty), material scope changes, paid APIs, destructive operations, unauthorized data access or deployment. Existing Git/publication prohibitions and Phase 4 boundaries remain: omit those actions and continue unaffected authorized work. Approval already covering a dependency or D-65 task remains valid within its limits; do not request it again. Tool-local hooks enforce mechanics, not authority; never bypass a conflict or silently expand their scope.
- **Self-review, not reviewer sessions (D-58).** The implementing session of either tool self-reviews its own work with the rule 8 evidence; no separate reviewer session is required, and the same session may review and repair. A read-only review subagent or a second session may add a fresh read of the diff, but its verdict is still self-review. Earlier independent verdicts (D-33/D-34, D-39, D-42, D-44, D-47, the M4 review) remain recorded history.
- **Milestone report** (also the evidence the owner relays to planning chats): (1) branch, base commit, `git status --short`; (2) scope completed and any deviation; (3) exact commands with run/pass/fail/skip/error counts and the environment; (4) invariants and failure scenarios checked, with outcomes; (5) gaps and blockers; (6) docs changed; (7) PASS/FAIL/BLOCKED, labelled self-review (or independent only if the owner asked for one), and the next owner gate.

Prioritize a working, secure MVP over excessive documentation or infrastructure.
