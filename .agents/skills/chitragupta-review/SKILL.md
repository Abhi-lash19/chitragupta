---
name: chitragupta-review
description: Review an approved Chitragupta phase against repository requirements, critical security and data-integrity invariants, realistic failures, and current evidence. Use for phase acceptance, regression review, or evidence-gate closure; do not use it to implement an unapproved phase.
---

# Chitragupta Review

Review what is actually present and executable. Prior reports are leads, not proof of the current tree.

## Establish scope

1. Read `AGENTS.md`, `README.md`, the approved phase specification, `docs/decisions-and-progress.md`, and the architecture documents that define the affected boundary.
2. Inspect Git status, the actual diff, untracked files, migrations, and relevant implementation before relying on documented conclusions.
3. Record the exact authorization boundary. A review never grants permission for live access, later phases, publication, destructive cleanup, paid services, or credentials.
4. Map each approved requirement to its invariant, plausible failure, and strongest available evidence. Do not invent extra requirements to make the review look comprehensive.

## Review priorities

Protect these invariants whenever they are in scope:

- owner-scoped identity, reads, writes, replay, and cleanup;
- immutable raw observations, revisions, capture sets, and provenance, including `REPLACE` and delete bypasses;
- checksummed ordered migrations with atomic failure, preserved history, recovery, and replay;
- bounded offline parsing, untrusted-input handling, fixed diagnostics, and no private data or credentials in output or diffs;
- explicit write authority and deterministic validated operations;
- equivalent security intent across supported platforms without weakening one platform to make another pass;
- separation of source claims, generated interpretation, and verified evidence.

Prioritize failures that can expose private data, cross owners, corrupt or silently rewrite evidence, bypass authorization, make recovery ambiguous, or falsely satisfy an acceptance gate.

## Evidence and findings

Prefer, in order: a current reproducible failure or passing execution; direct inspection of the current code/schema/artifact; static reasoning about an unchanged branch; and historical reports. Label historical or static evidence as such.

Classify every material finding as exactly one of:

- **Confirmed defect:** reproducible current behavior contradicts an approved requirement or invariant. Record severity, reproduction, impact, and the narrowest safe correction.
- **Missing verification:** required evidence cannot be produced because a prerequisite, platform, artifact, permission, or private input is unavailable. State the precise prerequisite and do not imply a defect.
- **Accepted risk:** a known limitation was explicitly accepted by the authorized owner with scope and rationale. Never infer acceptance from silence or from a passing test suite.

Use severity only for confirmed defects: critical for credible private-data, credential, cross-owner, or irreversible-integrity compromise; high for invariant or recovery bypass; medium for bounded functional failure; low for limited maintainability or diagnostics. Environment failures and missing evidence are blockers, not severities.

## Testing discipline

- Reproduce a suspected defect before fixing it. Preserve the failing evidence.
- Add a regression only when it protects an approved requirement or a reproduced failure that existing tests do not cover.
- Prefer one behavioral test at the lowest layer that proves the invariant. Avoid permutations, implementation-detail assertions, and speculative edge-case accumulation.
- Never weaken validation, permissions, integrity guards, or acceptance criteria to obtain a pass.
- Run focused checks first, then the proportionate offline suite. Distinguish pass, fail, skip, unrun, and environment error.
- Use invented fixtures. Private acceptance stays local and reports aggregates only.

## Disposition

Assign each acceptance criterion and the overall review one status:

- **PASS:** every required invariant is supported by current evidence, no unresolved confirmed defect remains, and no mandatory verification is missing.
- **FAIL:** at least one confirmed defect violates the criterion. A workaround, skip, or documentation note does not close it.
- **BLOCKED:** no confirmed defect requires FAIL, but required evidence, authority, environment or artifact is missing.

Overall status is FAIL if any criterion fails; otherwise BLOCKED if any mandatory criterion is blocked; otherwise PASS. Passing tests do not override a missing acceptance artifact or approval boundary.

Do not classify every untested scenario as blocking. Explain which documented acceptance requirement makes the missing evidence mandatory. Optional verification should be recorded separately and must not block completion.

Close a confirmed defect only after its original reproduction passes, a necessary nonredundant regression passes, relevant broader tests pass, and the diff is reviewed. Close missing verification only with the exact required run or artifact, including environment/version and aggregate result. Close accepted risk only through explicit owner acceptance recorded in project decisions. Label every verdict self-review unless the owner explicitly asked for an independent reviewer.

## Evidence-based self-review (D-58)

Independent review is not mandatory for Codex or Claude Code. The implementing session reviews its own work, and the same session may review and repair. Self-review is acceptable only when it is evidence-based:

- Reproduce each confirmed defect with a failing test or probe before changing code, and record the red result.
- Add a focused regression at the lowest layer that proves the invariant; rerun the original reproduction, the focused tests and the proportionate broader suite, and record exact commands and counts.
- Review the actual diff (tracked and untracked) against the affected invariants and the realistic failures above, and check that evidence postdates the last change to the files it covers.
- Label the result self-review. A review subagent or second session may add a fresh read of the diff; its verdict is still self-review.
- Self-review never replaces an owner approval boundary: installs, private data, live access, destructive steps, publication and later phases still need explicit owner approval. An independent review runs only when the owner asks for one; earlier independent verdicts stay recorded as history.
- Review small repairs from one milestone together at its gate. Record the exact diff or milestone reviewed.

Once all approved acceptance criteria pass, stop reviewing. Do not introduce new acceptance requirements or request additional tests without a specific, evidence-backed defect or newly approved scope.

## Report

Lead with PASS, FAIL, or BLOCKED. Then report criterion-level dispositions, confirmed defects by severity, missing verification with exact prerequisites, accepted risks, commands/results, and whether Git or external state changed. Keep proposed follow-up finite and tied to open requirements.
