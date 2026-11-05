// Deterministic in-memory research sessions, brainstorms, plans, connections and model drafts for the mock
// client (Phase 3 M5-M7). Development and tests only: no network, no storage, no provider and no worker.
// A mock "fetch" never leaves the browser: it records invented page text, visibly labelled as mock output.
// Queued drafts stay queued (only the owner's `learning-run --work drafts` makes proposals); the seeded
// proposals are fake fixture output. Validation and codes follow research/, action_plans.py and assist.py
// closely enough for UI evidence only. "draft-stale" makes the first adoption meet a concurrent change.
import { ApiError } from "@/lib/api/client";
import type {
  Adopted, Assessment, AssessmentCreate, Brainstorm, BrainstormBody, BrainstormCreate, BrainstormList,Connection, Draft, DraftCreate,
  DraftKind, DraftRun, EvidenceSummary, PermissionAction, PermissionUpdate, Plan, PlanAction, PlanBody, PlanBodyOut,
  PlanCreate, PlanSummary, PlanVersion, Report, ReportReviewIn, ReportVersion, ResearchCreate, ResearchEvidence,
  ResearchFetch, ResearchPermission, ResearchResource, ResearchRun, ResearchSession, ResearchSuggestion, ResearchSummary,
  ResourceCreate, StepStatus, InvestigationReview, InvestigationSource, InvestigationStart,
} from "@/lib/api/types";
import type { MockEntry } from "./mock-client";
import type { MockAi } from "./mock-ai";
import { hexId } from "./mock-knowledge";
import { aiIssue, type Scenario } from "./scenarios";

const SEEDED = "2026-10-19T09:00:00Z";
const EXPIRES = "2026-10-20T09:00:00Z";
const OPERATION = /^[A-Za-z0-9_-]{8,64}$/;
const HEX = /^[0-9a-f]{32}$/;
const ACTIONS: readonly PermissionAction[] = ["disclose_search_query", "fetch_exact_url", "disclose_evidence_to_model", "save_evidence", "save_report"];
const RESOURCE_ACTIONS: readonly PermissionAction[] = ["fetch_exact_url", "disclose_evidence_to_model", "save_evidence"];
const LABELS = ["supported", "qualified", "contradicted", "insufficient"];
const STEP_STATUSES: readonly StepStatus[] = ["todo", "doing", "done", "skipped"];
const CANCELLABLE = ["queued", "budget_paused", "approval_paused", "retry_wait"];
const EVIDENCE_TEXT = "Invented mock page text. Indexes let a database find rows without scanning every row. "
  + "They cost extra writes and storage. This text is synthetic and was not fetched from any network.";

interface MockSession {
  id: string; question: string; question_version: number; permission_version: number; state: "open" | "closed";
  anchor_item_id: string | null; created_at: string; updated_at: string; operation: string;
  resources: ResearchResource[]; permissions: ResearchPermission[]; fetches: ResearchFetch[];
  evidence: (ResearchEvidence & { fetch_id: string })[]; assessments: Assessment[]; report: ReportVersion[];
  runs: ResearchRun[]; suggestions: Omit<ResearchSuggestion, "added">[];
  investigation?: ResearchSession["investigation"];
}
interface MockBrainstorm { id: string; question: string; created_at: string; items: string[]; operation: string; versions: Brainstorm["versions"] }
interface MockPlan {
  id: string; state: Plan["state"]; version: number; brainstorm_id: string | null; created_at: string; updated_at: string;
  operation: string; versions: (PlanVersion & { body: PlanBodyOut })[];
}
interface MockDraft extends Draft { operation: string; digest: string }

function now(): string {
  return new Date().toISOString();
}

function text(value: unknown, max: number): string {
  if (typeof value !== "string" || !value.trim() || value.length > max) throw new ApiError("invalid_request");
  return value.trim();
}

function lines(values: unknown): string[] {
  if (values === undefined) return [];
  if (!Array.isArray(values) || values.length > 10) throw new ApiError("invalid_request");
  return values.map((v) => text(v, 300));
}

export class MockResearch {
  private readonly sessions = new Map<string, MockSession>();
  private readonly brainstorms = new Map<string, MockBrainstorm>();
  private readonly plans = new Map<string, MockPlan>();
  private readonly drafts: MockDraft[] = [];
  private readonly dismissed = new Set<string>();
  private connections: Connection[] = [];
  private counter = 0;
  private staleOnce = false;
  private readonly ticks = new Map<string, number>();

  constructor(private readonly entries: Map<string, MockEntry>, private readonly scenario: Scenario, private readonly canQueue: () => boolean,
              private readonly ai?: MockAi) {
    if (scenario === "empty") return;
    this.seed();
  }

  private next(kind: string): string {
    this.counter += 1;
    return hexId(kind, "new", String(this.counter));
  }

  // ---- seed ------------------------------------------------------------------

  private seed() {
    const live = [...this.entries.values()].filter((e) => !e.detail.removed && e.detail.quality.body_state === "text_present").slice(0, 4);
    const session: MockSession = {
      id: hexId("research", "seed-1"), question: "How do the saved synthetic posts describe database indexes?", question_version: 1,
      permission_version: 3, state: "open", anchor_item_id: null, created_at: SEEDED, updated_at: SEEDED, operation: "seed-research-0001",
      resources: [], permissions: [], fetches: [], evidence: [], assessments: [], report: [], runs: [], suggestions: [],
    };
    const first = this.resource(session, "https://example.org/synthetic/indexes", SEEDED);
    this.resource(session, "https://example.com/synthetic/storage-notes", SEEDED);
    for (const action of ["fetch_exact_url", "save_evidence", "disclose_evidence_to_model"] as const) this.permit(session, action, first.id, SEEDED);
    const fetch: ResearchFetch = { id: hexId("fetch", "seed-1"), resource_id: first.id, outcome: "completed", reason: "ok", status: 200,
      content_type: "text/html", body_digest: "a".repeat(64), started_at: SEEDED, finished_at: SEEDED };
    session.fetches.push(fetch);
    const evidence = this.addEvidence(session, first, fetch.id, SEEDED);
    session.assessments.push({ id: hexId("assessment", "seed-1"), claim_key: hexId("claim", "seed-1"), version: 1,
      claim: "Indexes avoid scanning every row.", label: "supported", note: null, author: "user", fake: false, created_at: SEEDED,
      citations: [{ evidence_id: evidence.id, start: 30, end: 86, quote_digest: "b".repeat(64) }], independent_extracts: 1, weakened: false });
    this.sessions.set(session.id, session);
    const quote = Array.from(EVIDENCE_TEXT).slice(86, 128).join("");
    this.drafts.push(this.seedDraft("research_draft", session.id, "seed-1", {
      version: 1, outcome: "qualified", answer: "Fake draft answer (offline test output): indexes speed up reads but add write cost.",
      claims: [{ text: "Indexes add write and storage cost.", label: "supported", citations: [{ evidence_id: evidence.id, start: 86, end: 128, quote }] }],
      limitations: ["Only one invented page was examined."], follow_ups: ["Compare with a second source."],
    }));

    const closed: MockSession = { ...session, id: hexId("research", "seed-2"), question: "An earlier synthetic question that is now closed.",
      state: "closed", operation: "seed-research-0002", permission_version: 0, created_at: "2026-10-17T09:00:00Z", updated_at: "2026-10-17T10:00:00Z",
      resources: [], permissions: [], fetches: [], evidence: [], assessments: [], report: [], runs: [], suggestions: [] };
    this.sessions.set(closed.id, closed);

    if (live.length < 2) return;
    const brainstorm: MockBrainstorm = { id: hexId("brainstorm", "seed-1"), question: "How could these saved posts help me plan a small indexing study?",
      created_at: SEEDED, items: live.slice(0, 2).map((e) => e.detail.id), operation: "seed-brainstorm-0001", versions: [{
        id: hexId("brainstorm-version", "seed-1", "1"), number: 1, author: "user", fake: false, created_at: SEEDED,
        uses: ["Compare how each post explains indexes."], alternatives: ["Read a textbook chapter instead."],
        assumptions: ["The posts describe the same kind of database."], missing_evidence: ["No measurements are cited."], risks: ["The posts may be outdated."],
      }] };
    this.brainstorms.set(brainstorm.id, brainstorm);
    this.drafts.push(this.seedDraft("brainstorm", brainstorm.id, "seed-1", {
      version: 1, uses: ["Fake idea (offline test output): turn each post into one question."], alternatives: [], assumptions: [],
      missing_evidence: ["Fake gap: no benchmark is cited."], risks: [],
    }));

    const plan: MockPlan = { id: hexId("plan", "seed-1"), state: "active", version: 2, brainstorm_id: brainstorm.id, created_at: SEEDED,
      updated_at: "2026-10-19T10:00:00Z", operation: "seed-plan-0001", versions: [] };
    const steps = [["Collect the saved posts", "Gather the two posts selected in the brainstorm."], ["Write one question per post", ""],
      ["Compare the answers", "Note where they agree."]].map(([title, detail], n) => ({ id: hexId("step", "seed-1", String(n)), title: title!, detail: detail!, status: "todo" as StepStatus }));
    const body: PlanBodyOut = { goal: "Understand database indexes from my saved posts", references: brainstorm.items, assumptions: ["An hour a week is enough."],
      prerequisites: [], risks: ["Posts may disagree."], success_criteria: ["I can explain an index in one paragraph."], steps };
    plan.versions.push({ id: hexId("plan-version", plan.id, "1"), number: 1, author: "user", fake: false, created_at: SEEDED, body });
    const second = structuredClone(body);
    second.steps[0]!.status = "done";
    plan.versions.push({ id: hexId("plan-version", plan.id, "2"), number: 2, author: "user", fake: false, created_at: "2026-10-19T10:00:00Z", body: second });
    this.plans.set(plan.id, plan);
    this.drafts.push(this.seedDraft("plan", plan.id, "seed-1", {
      version: 1, goal: "Fake draft goal (offline test output): learn indexes in two weeks", assumptions: [], prerequisites: ["Pick one database."],
      risks: [], success_criteria: ["Explain one index type."], steps: [{ title: "Fake step: read both posts", detail: "" }, { title: "Fake step: summarise", detail: "One paragraph." }],
    }));

    if (live.length >= 4) {
      const [a, b, c, d] = live.map((e) => e.detail.id) as [string, string, string, string];
      this.connections = [
        { item_a: a, item_b: b, method: "shared_topic_or_author", reason_digest: "c".repeat(64), reasons: [{ kind: "shared_topic", topic: "databases", author_handle: null }] },
        { item_a: c, item_b: d, method: "shared_topic_or_author", reason_digest: "d".repeat(64),
          reasons: [{ kind: "same_author", topic: null, author_handle: "synthetic_author" }, { kind: "shared_topic", topic: "learning", author_handle: null }] },
      ];
    }
  }

  private seedDraft(kind: DraftKind, parent: string, key: string, body: NonNullable<Draft["proposal"]>["body"]): MockDraft {
    return { run_id: hexId("draft", kind, key), kind, parent_id: parent, state: "completed", reason: null, created_at: SEEDED,
      updated_at: SEEDED, proposal: { state: "proposed", author: "model", fake: true, body }, operation: `seed-draft-${kind}`, digest: `${kind}:${parent}` };
  }

  private resource(session: MockSession, url: string, at: string): ResearchResource {
    const resource: ResearchResource = { id: hexId("resource", session.id, String(session.resources.length)), url, origin: "user",
      parent_id: null, hop: 0, version: 1, created_at: at };
    session.resources.push(resource);
    return resource;
  }

  private permit(session: MockSession, action: PermissionAction, resourceId: string | null, at: string, purpose = "research") {
    session.permissions.push({ id: hexId("permission", session.id, String(session.permissions.length)), action, resource_id: resourceId,
      question_version: session.question_version, resource_version: resourceId ? 1 : null, purpose, granted_at: at,
      expires_at: EXPIRES, revoked_at: null, active: true });
  }

  private addEvidence(session: MockSession, resource: ResearchResource, fetchId: string, at: string) {
    const evidence = { id: hexId("evidence", session.id, String(session.evidence.length)), resource_id: resource.id, fetch_id: fetchId,
      requested_url: resource.url, retrieved_at: at, body_digest: "e".repeat(64), title: "Invented page about indexes (mock)",
      text: EVIDENCE_TEXT, text_digest: "f".repeat(64), truncated: false, extractor: "mock/1" };
    session.evidence.push(evidence);
    return evidence;
  }

  // ---- research ----------------------------------------------------------------

  private session(id: string, open = false): MockSession {
    const session = this.sessions.get(id);
    if (!session) throw new ApiError("not_found");
    if (open && session.state !== "open") throw new ApiError("session_closed");
    return session;
  }

  private active(session: MockSession, action: PermissionAction, resourceId: string | null = null): boolean {
    return this.outSession(session).permissions.some((p) => p.active && p.action === action && p.resource_id === resourceId);
  }

  private outSession(session: MockSession): ResearchSession {
    const at = now();
    const open = session.state === "open" && EXPIRES > at;
    const evidence: EvidenceSummary[] = session.evidence.map((e) => ({ id: e.id, resource_id: e.resource_id, fetch_id: e.fetch_id,
      requested_url: e.requested_url, retrieved_at: e.retrieved_at, title: e.title, text_digest: e.text_digest, truncated: e.truncated,
      chars: Array.from(e.text).length, extractor: e.extractor }));
    return structuredClone({
      id: session.id, question: session.question, anchor_item_id: session.anchor_item_id, question_version: session.question_version,
      permission_version: session.permission_version, state: open ? "open" : "closed", expires_at: EXPIRES, created_at: session.created_at,
      updated_at: session.updated_at, resources: session.resources, fetches: session.fetches, evidence,
      anchor: this.anchor(session.anchor_item_id), runs: [...session.runs].reverse(),
      suggestions: session.suggestions.map((s) => ({ ...s, added: session.resources.some((r) => r.url === s.url) })),
      permissions: session.permissions.map((p) => ({ ...p, active: open && p.revoked_at === null && p.expires_at > at
        && p.question_version === session.question_version })),
      investigation: session.investigation ?? null,
    });
  }

  listResearch(anchorItemId?: string): { sessions: ResearchSummary[] } {
    const all = [...this.sessions.values()].filter((s) => !anchorItemId || s.anchor_item_id === anchorItemId)
      .sort((a, b) => (a.updated_at < b.updated_at ? 1 : -1));
    return { sessions: all.map((s) => ({ id: s.id, question: s.question, state: s.state, updated_at: s.updated_at,
      anchor_item_id: s.anchor_item_id })) };
  }

  private anchor(id: string | null): ResearchSession["anchor"] {
    const entry = id ? this.entries.get(id) : undefined;
    if (!entry) return null;
    return { id: entry.summary.id, source: entry.summary.source === "github" ? "github" : "x",
      label: entry.summary.author_label ?? entry.summary.excerpt.slice(0, 80) };
  }

  /** Mock "Suggest sources": no Sarvam here. The saved post's own links, plus one invented page while sharing is on. */
  suggest(id: string): ResearchSession {
    const session = this.session(id, true);
    if (session.runs.some((r) => r.state === "running")) throw new ApiError("run_in_progress");
    const at = now();
    const run: ResearchRun = { id: hexId("run", session.id, String(session.runs.length)), kind: "suggest", state: "done", error: null,
      summary: { saved_links: 0, github_files: 0, web: 0 }, created_at: at, finished_at: at };
    const add = (kind: ResearchSuggestion["kind"], url: string, title: string | null, reason: string) => {
      if (session.suggestions.some((s) => s.url === url) || session.resources.some((r) => r.url === url)) return;
      session.suggestions.push({ id: hexId("suggestion", session.id, url), kind, url, title, reason, created_at: at });
      const key = kind === "saved_link" ? "saved_links" : kind === "github_file" ? "github_files" : "web";
      run.summary[key] = Number(run.summary[key] ?? 0) + 1;
    };
    const entry = session.anchor_item_id ? this.entries.get(session.anchor_item_id) : undefined;
    for (const link of entry?.detail.links ?? []) add("saved_link", link.url, null, "A link in the saved post.");
    if (this.active(session, "disclose_search_query")) {
      add("web", "https://example.org/synthetic/suggested-page", "Invented suggestion (mock)", "Mock output: not from Sarvam.");
    } else {
      run.summary.web_skipped = "not_shared";
    }
    session.runs.push(run);
    session.updated_at = at;
    return this.outSession(session);
  }

  /** Mock "Write report with Sarvam": refuses as a server without Sarvam would, after the same permission checks. */
  writeReport(id: string): ResearchSession {
    const session = this.session(id, true);
    if (!this.active(session, "disclose_search_query") || !this.active(session, "save_report")) throw new ApiError("permission_required");
    if (!session.evidence.some((e) => this.active(session, "disclose_evidence_to_model", e.resource_id))) throw new ApiError("no_shareable_evidence");
    throw new ApiError("learn_disabled");
  }

  // ---- Research this (S6): a bounded investigation that advances one step per status read ----------------

  startInvestigation(id: string, body: InvestigationStart): ResearchSession {
    const session = this.session(id, true);
    const issue = aiIssue(this.scenario);
    if (issue) throw new ApiError(issue);
    if (this.scenario === "research-fetch-off") throw new ApiError("research_fetch_disabled");
    const current = session.investigation;
    if (current && (current.state === "running" || current.state === "waiting_approval")) throw new ApiError("run_in_progress");
    const caps = body.caps ?? { searches: 6, pages: 12, rounds: 2 };
    const top = this.ai?.runCap("research") ?? 1_500_000;
    const bounded = (value: unknown, low: number, high: number, fallback: number) => {
      const v = value === undefined || value === null ? fallback : value;
      if (typeof v !== "number" || !Number.isInteger(v) || v < low || v > high) throw new ApiError("invalid_request");
      return v;
    };
    const limits = { searches: bounded(caps.searches, 0, 12, 6), pages: bounded(caps.pages, 1, 20, 12), rounds: bounded(caps.rounds, 1, 3, 2),
      micros: bounded(caps.micros, 50_000, Math.max(top, 50_000), Math.min(top, 1_500_000)) };
    const at = now();
    session.investigation = { id: this.next("investigation"), state: "running", stage: "plan", round: 0, error: null,
      review_sources: Boolean(body.review_sources), caps: limits, progress: {}, plan: null, report_number: null, spent_micros: 0,
      learnings: 0, created_at: at, finished_at: null, queries: [], sources: [] };
    this.ticks.set(session.id, 0);
    // The single approval: share the question and save the report, for this session (purpose "investigation").
    this.permit(session, "disclose_search_query", null, at, "investigation");
    this.permit(session, "save_report", null, at, "investigation");
    Object.assign(session, { permission_version: session.permission_version + 1, updated_at: at });
    return this.outSession(session);
  }

  private advance(session: MockSession) {
    const run = session.investigation;
    if (!run || run.state !== "running") return;
    const tick = (this.ticks.get(session.id) ?? 0) + 1;
    this.ticks.set(session.id, tick);
    if (run.stage === "write") { this.finishInvestigation(session, run); return; }
    const at = now();
    if (tick === 1) {
      const found: [InvestigationSource["origin"], string, string | null][] = [
        ["arxiv", "https://example.org/synthetic/arxiv-cache-survey", "Invented survey of caching (mock)"],
        ["crossref", "https://example.org/synthetic/memoization-paper", "Invented paper on memoization (mock)"],
        ["openalex", "https://example.org/synthetic/unreachable", null]];
      Object.assign(run, { stage: "search", round: 1, spent_micros: 20_000, progress: { searches: 2 },
        plan: { sub_questions: ["What does a cache keep?"], queries: ["cache invalidation survey", "memoization trade-offs"], urls: [] },
        queries: [{ provider: "arxiv", query: "cache invalidation survey", outcome: "ok", results: 3, round: 1 },
          { provider: "crossref", query: "memoization trade-offs", outcome: "ok", results: 2, round: 1 }],
        sources: found.map(([origin, url, title], n): InvestigationSource => ({ id: hexId("candidate", run.id, String(n)), url, title, origin,
          round: 1, score: [0.81, 0.74, 0.52][n]!, primary_source: null, status: "found", reason: null, evidence_id: null })) });
      return;
    }
    if (tick === 2) {
      if (this.scenario === "ai-failing") {
        Object.assign(run, { state: "failed", error: "run_budget_exhausted", finished_at: at });
        return;
      }
      run.sources.forEach((source, n) => {
        if (n === 2) { Object.assign(source, { status: "failed", reason: "http_status" }); return; }
        const resource = this.resource(session, source.url, at);
        const fetchId = hexId("fetch", run.id, String(n));
        session.fetches.push({ id: fetchId, resource_id: resource.id, outcome: "completed", reason: "ok", status: 200, content_type: "text/html",
          body_digest: "a".repeat(64), started_at: at, finished_at: at });
        const evidence = this.addEvidence(session, resource, fetchId, at);
        Object.assign(source, { status: "read", evidence_id: evidence.id, primary_source: [0.78, 0.35][n]! });
      });
      Object.assign(run, { stage: "extract", learnings: 3, spent_micros: 140_000, progress: { searches: 2, pages_read: 2, learnings: 3 } });
      return;
    }
    if (run.review_sources) Object.assign(run, { state: "waiting_approval", stage: "review" });
    else this.finishInvestigation(session, run);
  }

  private finishInvestigation(session: MockSession, run: NonNullable<MockSession["investigation"]>) {
    const used = run.sources.filter((s) => s.status === "read");
    if (!used.length) {
      Object.assign(run, { state: "failed", error: "no_shareable_evidence", finished_at: now() });
      return;
    }
    const body = ["## In short", "", "Invented mock summary (offline test output): the pages read say a cache keeps recent results close, "
      + "which is faster but uses memory.", "", "## Answer", "", "Caching trades memory for speed.", "", "## Findings", "",
      "### 1. Caches trade memory for speed.", "", "**Supported** · Sources: S1", "", "> “They cost extra writes and storage.”", "> — S1, invented page", "",
      "## Limitations", "", "- Only invented pages were read.", "", "## Sources examined", "",
      ...used.map((s, n) => `- **S${n + 1}** ${s.title ?? s.url} — ${s.url}`), "", "---", "",
      `Written by the offline mock from ${used.length} source(s). Not real model output.`].join("\n");
    this.saveReport(session.id, body, session.report.length, "model", true);
    try { this.ai?.charge("research", 310_000); } catch { /* the mock ledger only feeds the spending page */ }
    Object.assign(run, { state: "done", stage: "done", report_number: session.report.length, spent_micros: 310_000, finished_at: now(),
      progress: { ...run.progress, findings: 1, supported: 1 } });
  }

  private investigation(session: MockSession, runId: string) {
    const run = session.investigation;
    if (!run || run.id !== runId) throw new ApiError("not_found");
    return run;
  }

  stopInvestigation(id: string, runId: string): ResearchSession {
    const session = this.session(id);
    const run = this.investigation(session, runId);
    if (run.state === "running" || run.state === "waiting_approval") {
      Object.assign(run, { state: "stopped", error: "stopped_by_you", finished_at: now() });
    }
    return this.outSession(session);
  }

  reviewInvestigation(id: string, runId: string, body: InvestigationReview): ResearchSession {
    const session = this.session(id, true);
    const run = this.investigation(session, runId);
    if (run.state !== "waiting_approval") throw new ApiError("invalid_state");
    const exclude = body.exclude ?? [];
    if (!Array.isArray(exclude) || exclude.length > 40) throw new ApiError("invalid_request");
    for (const source of run.sources) {
      if (exclude.includes(source.id) && source.status === "read") Object.assign(source, { status: "excluded", reason: "excluded_by_you" });
    }
    if (body.proceed) Object.assign(run, { state: "running", stage: "write" });
    return this.outSession(session);
  }

  createResearch(body: ResearchCreate): ResearchSession {
    const question = text(body.question, 1000);
    if (!OPERATION.test(body.client_operation_id)) throw new ApiError("invalid_request");
    const prior = [...this.sessions.values()].find((s) => s.operation === body.client_operation_id);
    if (prior) {
      if (prior.question !== question) throw new ApiError("idempotency_conflict");
      return this.outSession(prior);
    }
    const at = now();
    const session: MockSession = { id: hexId("research", body.client_operation_id), question, question_version: 1, permission_version: 0,
      state: "open", anchor_item_id: body.anchor_item_id ?? null, created_at: at, updated_at: at, operation: body.client_operation_id,
      resources: [], permissions: [], fetches: [], evidence: [], assessments: [], report: [], runs: [], suggestions: [] };
    this.sessions.set(session.id, session);
    return this.outSession(session);
  }

  /** `advance`: a status read moves a running investigation one step on, standing in for the server thread. */
  getResearch(id: string, advance = false): ResearchSession {
    const session = this.session(id);
    if (advance) this.advance(session);
    return this.outSession(session);
  }

  updateQuestion(id: string, question: string, expected: number): ResearchSession {
    const session = this.session(id, true);
    const value = text(question, 1000);
    if (session.question_version !== expected) throw new ApiError("version_mismatch");
    Object.assign(session, { question: value, question_version: expected + 1, updated_at: now() });
    return this.outSession(session);
  }

  closeResearch(id: string): ResearchSession {
    const session = this.session(id, true);
    Object.assign(session, { state: "closed", updated_at: now() });
    return this.outSession(session);
  }

  deleteResearch(id: string) {
    this.session(id);
    this.sessions.delete(id);
    for (let i = this.drafts.length - 1; i >= 0; i--) if (this.drafts[i]!.parent_id === id) this.drafts.splice(i, 1);
  }

  addResource(id: string, body: ResourceCreate): ResearchResource {
    const session = this.session(id, true);
    const url = text(body.url, 2048);
    if (!/^https?:\/\/[^\s/]+\.[^\s/]+/i.test(url)) throw new ApiError("url_invalid");
    if (session.resources.length >= 20) throw new ApiError("too_many_resources");
    return structuredClone(this.resource(session, url, now()));
  }

  setPermissions(id: string, body: PermissionUpdate, expected: number): ResearchSession {
    const session = this.session(id, true);
    if (session.permission_version !== expected) throw new ApiError("version_mismatch");
    const grant = body.grant ?? [];
    const revoke = body.revoke ?? [];
    for (const entry of grant) {
      if (!ACTIONS.includes(entry.action) || RESOURCE_ACTIONS.includes(entry.action) !== (entry.resource_id != null)) throw new ApiError("invalid_request");
      if (entry.resource_id && !session.resources.some((r) => r.id === entry.resource_id)) throw new ApiError("not_found");
    }
    if (revoke.some((pid) => !session.permissions.some((p) => p.id === pid))) throw new ApiError("not_found");
    const at = now();
    for (const entry of grant) this.permit(session, entry.action, entry.resource_id ?? null, at, body.purpose ?? "research");
    for (const pid of revoke) {
      const permission = session.permissions.find((p) => p.id === pid)!;
      permission.revoked_at ??= at;
    }
    Object.assign(session, { permission_version: expected + 1, updated_at: at });
    return this.outSession(session);
  }

  fetch(id: string, resourceIds: string[]): { fetches: ResearchFetch[] } {
    if (this.scenario === "research-fetch-off") throw new ApiError("research_fetch_disabled");
    if (!Array.isArray(resourceIds) || resourceIds.length < 1 || resourceIds.length > 3) throw new ApiError("invalid_request");
    const session = this.session(id, true);
    const results: ResearchFetch[] = [];
    for (const resourceId of resourceIds) {
      const resource = session.resources.find((r) => r.id === resourceId);
      if (!resource) throw new ApiError("not_found");
      if (!this.active(session, "fetch_exact_url", resource.id)) throw new ApiError("permission_required");
      const at = now();
      const save = this.active(session, "save_evidence", resource.id);
      const fetch: ResearchFetch = { id: hexId("fetch", session.id, String(session.fetches.length)), resource_id: resource.id, outcome: "completed",
        reason: save ? "ok" : "save_not_permitted", status: 200, content_type: "text/html", body_digest: "9".repeat(64), started_at: at, finished_at: at };
      session.fetches.push(fetch);
      if (save) this.addEvidence(session, resource, fetch.id, at);
      results.push(structuredClone(fetch));
    }
    return { fetches: results };
  }

  evidence(id: string, evidenceId: string): ResearchEvidence {
    const found = this.session(id).evidence.find((e) => e.id === evidenceId);
    if (!found) throw new ApiError("not_found");
    const { fetch_id: _fetch, ...evidence } = found;
    void _fetch;
    return structuredClone(evidence);
  }

  deleteEvidence(id: string, evidenceId: string) {
    const session = this.session(id);
    if (!session.evidence.some((e) => e.id === evidenceId)) throw new ApiError("not_found");
    session.evidence = session.evidence.filter((e) => e.id !== evidenceId);
    for (const a of session.assessments) {
      const kept = a.citations.filter((c) => c.evidence_id !== evidenceId);
      if (kept.length !== a.citations.length) Object.assign(a, { citations: kept, weakened: true, independent_extracts: kept.length });
    }
  }

  assessments(id: string): { assessments: Assessment[] } {
    return { assessments: structuredClone(this.session(id).assessments) };
  }

  assess(id: string, body: AssessmentCreate): Assessment {
    const session = this.session(id);
    const claim = text(body.claim, 500);
    const citations = body.citations ?? [];
    if (!LABELS.includes(body.label) || citations.length > 8 || (body.label !== "insufficient" && !citations.length)) throw new ApiError("invalid_request");
    for (const c of citations) {
      const evidence = session.evidence.find((e) => e.id === c.evidence_id);
      const points = evidence ? Array.from(evidence.text) : [];
      if (!evidence || !(c.start >= 0 && c.start < c.end && c.end <= points.length) || points.slice(c.start, c.end).join("") !== c.quote) {
        throw new ApiError("citation_mismatch");
      }
    }
    let key = this.next("claim"), version = 1;
    if (body.claim_key) {
      const prior = session.assessments.find((a) => a.claim_key === body.claim_key);
      if (!prior) throw new ApiError("not_found");
      if (prior.version !== body.expected_version) throw new ApiError("version_mismatch");
      key = prior.claim_key;
      version = prior.version + 1;
      session.assessments = session.assessments.filter((a) => a !== prior);
    }
    const assessment: Assessment = { id: this.next("assessment"), claim_key: key, version, claim, label: body.label, note: body.note ?? null,
      author: "user", fake: false, created_at: now(), independent_extracts: new Set(citations.map((c) => c.evidence_id)).size, weakened: false,
      citations: citations.map((c) => ({ evidence_id: c.evidence_id, start: c.start, end: c.end, quote_digest: "0".repeat(64) })) };
    session.assessments.push(assessment);
    return structuredClone(assessment);
  }

  report(id: string): Report {
    const session = this.session(id);
    return structuredClone({ session_id: session.id, versions: session.report });
  }

  saveReport(id: string, body: string, expected: number, author: "user" | "model" = "user", fake = false): Report {
    const value = text(body, 20000);
    const session = this.session(id, true);
    if (!this.active(session, "save_report")) throw new ApiError("permission_required");
    if (session.report.length !== expected) throw new ApiError("version_mismatch");
    session.report.push({ id: this.next("report-version"), number: expected + 1, author, fake, body: value, manifest_digest: "1".repeat(64),
      created_at: now(), stale: false, review: null });
    return this.report(id);
  }

  review(id: string, versionId: string, body: ReportReviewIn): Report {
    const session = this.session(id);
    const version = session.report.find((v) => v.id === versionId);
    if (!version) throw new ApiError("not_found");
    if (!["accepted", "changes_requested"].includes(body.decision)) throw new ApiError("invalid_request");
    if (version.review) throw new ApiError("invalid_state");
    version.review = { decision: body.decision, note: body.note ?? null, created_at: now() };
    return this.report(id);
  }

  // ---- brainstorms -------------------------------------------------------------

  private brainstorm(id: string): MockBrainstorm {
    const found = this.brainstorms.get(id);
    if (!found) throw new ApiError("not_found");
    return found;
  }

  private available(ids: string[]) {
    return ids.map((item_id) => ({ item_id, available: Boolean(this.entries.get(item_id) && !this.entries.get(item_id)!.detail.removed) }));
  }

  private outBrainstorm(b: MockBrainstorm): Brainstorm {
    return structuredClone({ id: b.id, question: b.question, created_at: b.created_at, speculative: true as const, items: this.available(b.items), versions: b.versions });
  }

  createBrainstorm(body: BrainstormCreate): Brainstorm {
    const question = text(body.question, 500);
    const ids = body.item_ids;
    if (!Array.isArray(ids) || ids.length < 1 || ids.length > 8 || new Set(ids).size !== ids.length || !OPERATION.test(body.client_operation_id)) {
      throw new ApiError("invalid_request");
    }
    const prior = [...this.brainstorms.values()].find((b) => b.operation === body.client_operation_id);
    if (prior) {
      if (prior.question !== question || JSON.stringify(prior.items) !== JSON.stringify(ids)) throw new ApiError("idempotency_conflict");
      return this.outBrainstorm(prior);
    }
    if (this.available(ids).some((a) => !a.available)) throw new ApiError("not_found");
    const created: MockBrainstorm = { id: hexId("brainstorm", body.client_operation_id), question, created_at: now(), items: [...ids], operation: body.client_operation_id, versions: [] };
    this.brainstorms.set(created.id, created);
    return this.outBrainstorm(created);
  }

  listBrainstorms(): BrainstormList {
    return { brainstorms: [...this.brainstorms.values()]
      .sort((a, b) => b.created_at.localeCompare(a.created_at) || a.id.localeCompare(b.id))
      .map((b) => ({ id: b.id, question: b.question, created_at: b.created_at, versions: b.versions.length })) };
  }

  getBrainstorm(id: string): Brainstorm {
    return this.outBrainstorm(this.brainstorm(id));
  }

  addBrainstormVersion(id: string, body: BrainstormBody, expected: number, author: "user" | "model" = "user", fake = false): Brainstorm {
    const b = this.brainstorm(id);
    const clean = { uses: lines(body.uses), alternatives: lines(body.alternatives), assumptions: lines(body.assumptions),
      missing_evidence: lines(body.missing_evidence), risks: lines(body.risks) };
    if (b.versions.length !== expected) throw new ApiError("version_mismatch");
    b.versions.push({ id: this.next("brainstorm-version"), number: expected + 1, author, fake, created_at: now(), ...clean });
    return this.outBrainstorm(b);
  }

  deleteBrainstorm(id: string) {
    this.brainstorm(id);
    this.brainstorms.delete(id);
    for (const plan of this.plans.values()) if (plan.brainstorm_id === id) plan.brainstorm_id = null;
  }

  // ---- plans -------------------------------------------------------------------

  private plan(id: string): MockPlan {
    const found = this.plans.get(id);
    if (!found) throw new ApiError("not_found");
    return found;
  }

  private current(plan: MockPlan): PlanBodyOut {
    return plan.versions[plan.versions.length - 1]!.body;
  }

  private outPlan(plan: MockPlan): Plan {
    const body = this.current(plan);
    return structuredClone({ id: plan.id, state: plan.state, version: plan.version, brainstorm_id: plan.brainstorm_id, created_at: plan.created_at,
      updated_at: plan.updated_at, body, references: this.available(body.references),
      versions: plan.versions.map(({ body: _body, ...summary }) => { void _body; return summary; }) });
  }

  private cleanBody(body: PlanBody): PlanBodyOut {
    const steps = body.steps ?? [];
    if (!body || steps.length > 30 || (body.references ?? []).length > 20) throw new ApiError("invalid_request");
    const clean: PlanBodyOut = { goal: text(body.goal, 500), references: [...(body.references ?? [])], assumptions: lines(body.assumptions),
      prerequisites: lines(body.prerequisites), risks: lines(body.risks), success_criteria: lines(body.success_criteria),
      steps: steps.map((s) => {
        if (!HEX.test(s.id) || (s.status !== undefined && !STEP_STATUSES.includes(s.status)) || (s.detail ?? "").length > 1000) throw new ApiError("invalid_request");
        return { id: s.id, title: text(s.title, 200), detail: s.detail ?? "", status: s.status ?? "todo" };
      }) };
    if (new Set(clean.steps.map((s) => s.id)).size !== clean.steps.length) throw new ApiError("invalid_request");
    return clean;
  }

  private append(plan: MockPlan, body: PlanBodyOut, author: "user" | "model" = "user", fake = false) {
    const at = now();
    plan.versions.push({ id: this.next("plan-version"), number: plan.versions.length + 1, author, fake, created_at: at, body });
    Object.assign(plan, { version: plan.version + 1, updated_at: at });
  }

  listPlans(): { plans: PlanSummary[] } {
    const all = [...this.plans.values()].sort((a, b) => (a.updated_at < b.updated_at ? 1 : -1));
    return { plans: all.map((p) => ({ id: p.id, state: p.state, version: p.version, updated_at: p.updated_at, goal: this.current(p).goal })) };
  }

  createPlan(body: PlanCreate): Plan {
    if (!OPERATION.test(body.client_operation_id)) throw new ApiError("invalid_request");
    const clean = this.cleanBody(body.body);
    const prior = [...this.plans.values()].find((p) => p.operation === body.client_operation_id);
    if (prior) {
      if (JSON.stringify(prior.versions[0]!.body) !== JSON.stringify(clean)) throw new ApiError("idempotency_conflict");
      return this.outPlan(prior);
    }
    if (this.available(clean.references).some((a) => !a.available)) throw new ApiError("not_found");
    if (body.brainstorm_id) this.brainstorm(body.brainstorm_id);
    const at = now();
    const plan: MockPlan = { id: hexId("plan", body.client_operation_id), state: "active", version: 0, brainstorm_id: body.brainstorm_id ?? null,
      created_at: at, updated_at: at, operation: body.client_operation_id, versions: [] };
    this.append(plan, clean);
    this.plans.set(plan.id, plan);
    return this.outPlan(plan);
  }

  getPlan(id: string): Plan {
    return this.outPlan(this.plan(id));
  }

  updatePlan(id: string, body: PlanBody, expected: number): Plan {
    const plan = this.plan(id);
    const clean = this.cleanBody(body);
    if (plan.version !== expected) throw new ApiError("version_mismatch");
    if (plan.state === "abandoned") throw new ApiError("invalid_state");
    this.append(plan, clean);
    return this.outPlan(plan);
  }

  deletePlan(id: string) {
    this.plan(id);
    this.plans.delete(id);
  }

  setStep(id: string, stepId: string, status: StepStatus, expected: number): Plan {
    const plan = this.plan(id);
    if (!STEP_STATUSES.includes(status)) throw new ApiError("invalid_request");
    if (plan.version !== expected) throw new ApiError("version_mismatch");
    if (plan.state === "abandoned") throw new ApiError("invalid_state");
    const body = structuredClone(this.current(plan));
    const step = body.steps.find((s) => s.id === stepId);
    if (!step) throw new ApiError("not_found");
    step.status = status;
    this.append(plan, body);
    return this.outPlan(plan);
  }

  control(id: string, action: PlanAction, expected: number): Plan {
    const plan = this.plan(id);
    const target = ({ pause: "paused", resume: "active", abandon: "abandoned" } as const)[action];
    if (!target) throw new ApiError("invalid_request");
    if (plan.version !== expected) throw new ApiError("version_mismatch");
    if (plan.state === "abandoned" || plan.state === target) throw new ApiError("invalid_state");
    Object.assign(plan, { state: target, version: plan.version + 1, updated_at: now() });
    return this.outPlan(plan);
  }

  planVersion(id: string, versionId: string): PlanVersion {
    const version = this.plan(id).versions.find((v) => v.id === versionId);
    if (!version) throw new ApiError("not_found");
    return structuredClone(version);
  }

  // ---- connections -------------------------------------------------------------

  listConnections(): { connections: Connection[] } {
    return { connections: structuredClone(this.connections.filter((c) => !this.dismissed.has(`${c.item_a}:${c.item_b}`))) };
  }

  dismissConnection(itemA: string, itemB: string) {
    const [a, b] = itemA < itemB ? [itemA, itemB] : [itemB, itemA];
    if (!this.connections.some((c) => (c.item_a === a && c.item_b === b) || (c.item_a === b && c.item_b === a))) throw new ApiError("not_found");
    this.dismissed.add(`${itemA}:${itemB}`).add(`${itemB}:${itemA}`);
  }

  // ---- drafts ------------------------------------------------------------------

  private parentVersion(kind: DraftKind, parent: string): number {
    if (kind === "research_draft") return this.session(parent).report.length;
    if (kind === "brainstorm") return this.brainstorm(parent).versions.length;
    return this.plan(parent).version;
  }

  private publicRun(d: MockDraft): DraftRun {
    return { run_id: d.run_id, kind: d.kind, parent_id: d.parent_id, state: d.state, reason: d.reason, created_at: d.created_at, updated_at: d.updated_at };
  }

  queueDraft(body: DraftCreate): DraftRun {
    if (!["research_draft", "brainstorm", "plan"].includes(body.kind) || !OPERATION.test(body.client_operation_id) || !HEX.test(body.parent_id)) {
      throw new ApiError("invalid_request");
    }
    const digest = `${body.kind}:${body.parent_id}`;
    const prior = this.drafts.find((d) => d.operation === body.client_operation_id);
    if (prior) {
      if (prior.digest !== digest) throw new ApiError("idempotency_conflict");
      return this.publicRun(prior);
    }
    if (body.kind === "research_draft") {
      const session = this.session(body.parent_id, true);
      const permitted = session.evidence.some((e) => this.active(session, "disclose_evidence_to_model", e.resource_id));
      if (!permitted) throw new ApiError("permission_required");
    } else if (body.kind === "brainstorm") {
      this.brainstorm(body.parent_id);
    } else if (this.plan(body.parent_id).state === "abandoned") {
      throw new ApiError("invalid_state");
    }
    if (!this.canQueue()) throw new ApiError("policy_required");
    const at = now();
    const draft: MockDraft = { run_id: hexId("draft", body.client_operation_id), kind: body.kind, parent_id: body.parent_id, state: "queued",
      reason: null, created_at: at, updated_at: at, proposal: null, operation: body.client_operation_id, digest };
    this.drafts.unshift(draft);
    return this.publicRun(draft);
  }

  listDrafts(kind: DraftKind, parent: string): { drafts: Draft[] } {
    const own = this.drafts.filter((d) => d.kind === kind && d.parent_id === parent);
    return { drafts: own.map((d) => structuredClone({ ...this.publicRun(d), proposal: d.proposal })) };
  }

  private draft(runId: string): MockDraft {
    const found = this.drafts.find((d) => d.run_id === runId);
    if (!found) throw new ApiError("not_found");
    return found;
  }

  adopt(runId: string, expected: number): Adopted {
    const draft = this.draft(runId);
    const proposal = draft.proposal;
    if (!proposal) throw new ApiError("not_found");
    if (proposal.state !== "proposed") throw new ApiError("invalid_state");
    if (this.scenario === "draft-stale" && !this.staleOnce) {
      // Someone else changed the parent after this page loaded: the adoption is refused, never merged.
      this.staleOnce = true;
      this.concurrentChange(draft);
    }
    if (this.parentVersion(draft.kind, draft.parent_id) !== expected) throw new ApiError("version_mismatch");
    const body = proposal.body as Record<string, unknown>;
    if (draft.kind === "brainstorm") {
      const b = body as BrainstormBody;
      this.addBrainstormVersion(draft.parent_id, { uses: b.uses, alternatives: b.alternatives, assumptions: b.assumptions,
        missing_evidence: b.missing_evidence, risks: b.risks }, expected, "model", proposal.fake);
    } else if (draft.kind === "plan") {
      const plan = this.plan(draft.parent_id);
      if (plan.state === "abandoned") throw new ApiError("invalid_state");
      const p = body as { goal: string; assumptions: string[]; prerequisites: string[]; risks: string[]; success_criteria: string[]; steps: { title: string; detail: string }[] };
      this.append(plan, { goal: p.goal, references: [...this.current(plan).references], assumptions: p.assumptions, prerequisites: p.prerequisites,
        risks: p.risks, success_criteria: p.success_criteria,
        steps: p.steps.map((s) => ({ id: this.next("step"), title: s.title, detail: s.detail, status: "todo" as StepStatus })) }, "model", proposal.fake);
    } else {
      const session = this.session(draft.parent_id, true);
      if (!this.active(session, "save_report")) throw new ApiError("permission_required");
      const r = body as { outcome: string; answer: string; claims: { text: string; label: Assessment["label"]; citations: AssessmentCreate["citations"] }[]; limitations: string[]; follow_ups: string[] };
      for (const claim of r.claims) {
        const made = this.assess(session.id, { claim: claim.text, label: claim.label, citations: claim.citations ?? [] });
        Object.assign(session.assessments.find((a) => a.id === made.id)!, { author: "model", fake: proposal.fake });
      }
      const report = [`Outcome: ${r.outcome}`, r.answer, ...(r.limitations.length ? [`Limitations:\n- ${r.limitations.join("\n- ")}`] : []),
        ...(r.follow_ups.length ? [`Follow-ups:\n- ${r.follow_ups.join("\n- ")}`] : [])].join("\n\n");
      this.saveReport(session.id, report, expected, "model", proposal.fake);
    }
    proposal.state = "adopted";
    return { kind: draft.kind, parent_id: draft.parent_id };
  }

  private concurrentChange(draft: MockDraft) {
    if (draft.kind === "plan") {
      const plan = this.plan(draft.parent_id);
      this.append(plan, { ...structuredClone(this.current(plan)), goal: `${this.current(plan).goal} (edited elsewhere)` });
    } else if (draft.kind === "brainstorm") {
      const b = this.brainstorm(draft.parent_id);
      this.addBrainstormVersion(b.id, { uses: ["Edited elsewhere."] }, b.versions.length);
    } else {
      const session = this.session(draft.parent_id);
      session.report.push({ id: this.next("report-version"), number: session.report.length + 1, author: "user", fake: false,
        body: "Edited elsewhere.", manifest_digest: "1".repeat(64), created_at: now(), stale: false, review: null });
    }
  }

  dismissDraft(runId: string) {
    const draft = this.draft(runId);
    if (draft.proposal?.state !== "proposed") throw new ApiError(draft.proposal ? "invalid_state" : "not_found");
    draft.proposal.state = "dismissed";
  }

  cancelDraft(runId: string): DraftRun {
    const draft = this.draft(runId);
    if (!CANCELLABLE.includes(draft.state)) throw new ApiError("invalid_state");
    Object.assign(draft, { state: "cancelled", reason: "user_cancelled", updated_at: now() });
    return this.publicRun(draft);
  }
}
