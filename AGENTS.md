# Instructions for AI coding agents

## Mission
Build Chitragupta as a small, secure, evidence-driven personal learning and research assistant. Read `README.md` first; it is the source of truth for project goals, scope, and current status.

## Workflow
1. Inspect the repository before proposing changes. Do not assume files, credentials, services, or infrastructure exist.
2. Before significant implementation, provide a focused plan with scope, assumptions, risks, tests, and any decisions requiring approval.
3. Implement only the explicitly approved phase, in small reviewable changes. Prefer simple Python modules and clear interfaces.
4. Use mocks, synthetic fixtures, and unit tests by default. Run relevant tests and report what passed or could not be run.
5. Document consequential design decisions and unresolved questions. Never claim unverified integration success.
6. Prepare changes for review; do not merge, deploy, or enable schedules without authorization.

## Hard boundaries
- Never access paid X or AI APIs, incur charges, purchase credits, or trigger live sync without explicit user approval.
- Never request, expose, print, or commit API credentials, OAuth tokens, cookies, private bookmark exports, or user data.
- Do not use unofficial session-cookie scraping as an unapproved fallback.
- Do not introduce vector databases, agent frameworks, Kubernetes, complex microservices, or cloud infrastructure without demonstrated need.
- Preserve source provenance and distinguish unverified social posts from verified evidence.
- Keep X bookmarks as the first ingestion target; future timeline feeds are separately scoped and require feasibility/cost checks.

## Initial task boundary
Until the user approves implementation, work only on repository review, feasibility planning, and mocked ingestion test design. The first engineering milestone is a small, controlled proof that official X bookmark access works securely and affordably.
