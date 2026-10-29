// Deterministic in-memory learning, card and organization state for the mock client. Development and tests
// only: no network, no storage, no provider and no worker. Every card is visibly fake fixture output; the
// "learning-active"/"learning-flaky" scenarios advance queued work on status reads to stand in for a
// separately started worker. Effective labels follow the backend rule: manual choices (including an explicit
// empty choice) win, otherwise the current card's suggestion applies.
import { ApiError } from "@/lib/api/client";
import { quoteDigest } from "@/lib/citations";
import type {
  Batch, BatchAction, BatchRequest, CardClaim, CategoryId, CategoryState, CategoryUpdate, Coverage, Dashboard, Intent,
  ItemDetail, ItemSummary, KnowledgeCard, LabelOrigin, Labels, Learning, LearningRun, Policy, PolicyState, PolicyUpdate,
  ReconcileResult, RelatedItem, RunState, Shelf, Topic, TopicEntry, TopicPage,
} from "@/lib/api/types";
import { CATEGORY_IDS, CATEGORY_LABELS } from "@/lib/format";
import type { Scenario } from "./scenarios";

export type BaseSummary = Omit<ItemSummary, "labels">;
export type BaseDetail = Omit<ItemDetail, "labels" | "learning" | "category_override">;
interface Entry { summary: BaseSummary; detail: BaseDetail }

type ItemState = Learning["state"];
type DraftClaim = Omit<CardClaim, "citations"> & { citations: { revision_id: string; start: number; end: number; quote: string }[] };
type DraftCard = Omit<KnowledgeCard, "claims"> & { claims: DraftClaim[] };
interface Work { state: ItemState; reason: string | null; generation: number; batch: string | null; cards: DraftCard[] }
interface Suggestion { intent: Intent | null; topics: string[]; categories: CategoryId[] }
interface MockTopic { id: string; name: string; key: string; version: number; active: boolean }
interface MockBatch { id: string; state: Batch["state"]; targets: string[]; created_at: string; operation: string; digest: string }

const CREATED = "2026-10-19T09:00:00Z";
const DAY_MS = 86_400_000;
const SUGGESTED_TOPICS = ["databases", "search", "machine learning", "developer tools", "privacy", "energy"];
const INTENTS: (Intent | null)[] = ["learn", null, "reference", "research", null, "try"];
const TERMINAL: RunState[] = ["completed", "completed_limited", "failed", "cancelled", "superseded"];
const RUN_STATE: Record<ItemState, RunState | "none"> = {
  not_enabled: "none", none: "none", queued: "queued", active: "leased", retry: "retry_wait", paused: "approval_paused",
  uncertain: "uncertain", failed: "failed", completed: "completed", completed_limited: "completed_limited",
  cancelled: "cancelled", superseded: "superseded",
};
const BUCKET: Partial<Record<ItemState, keyof Coverage["buckets"]>> = {
  active: "active", paused: "paused", uncertain: "uncertain", failed: "failed", completed: "full",
  completed_limited: "limited", cancelled: "cancelled", superseded: "superseded",
};

/** Deterministic 32-hex identifier (FNV-1a over four seeds); invented, never a real id. */
export function hexId(...parts: string[]): string {
  const text = parts.join("|");
  return [1, 2, 3, 4].map((seed) => {
    let hash = (0x811c9dc5 ^ seed) >>> 0;
    for (const char of text) hash = Math.imul(hash ^ char.codePointAt(0)!, 0x01000193) >>> 0;
    return hash.toString(16).padStart(8, "0");
  }).join("");
}

function topicKey(name: string): [string, string] {
  const display = name.normalize("NFC").split(/\s+/).filter(Boolean).join(" ");
  if (display.length < 1 || display.length > 40 || /\p{C}/u.test(display)) throw new ApiError("invalid_request");
  return [display, display.toLowerCase()];
}

function firstSentence(text: string): [number, string] {
  const points = Array.from(text);
  let end = points.findIndex((c, i) => i >= 20 && (c === "." || c === "\n"));
  end = end < 0 || end >= 160 ? Math.min(points.length, 120) : end + (points[end] === "." ? 1 : 0);
  return [end, points.slice(0, end).join("")];
}

export class MockKnowledge {
  private policy: Policy | null = null;
  private readonly allowed: "fake"[];
  private readonly work = new Map<string, Work>();
  private readonly suggestions = new Map<string, Suggestion>();
  private readonly overrides = new Map<string, { override_set: boolean; categories: CategoryId[] }>();
  private readonly topics = new Map<string, MockTopic>();
  private readonly keys = new Map<string, string>();
  private readonly aliases = new Map<string, string>();
  private readonly batches: MockBatch[] = [];
  private readonly runs = new Map<string, LearningRun>();
  private day = { cap_micros: 2_000_000, reserved_micros: 0, spent_micros: 0, cap_requests: 1000, used_requests: 0 };
  private holds = 0;
  private reads = 0;

  constructor(private readonly entries: Map<string, Entry>, private readonly scenario: Scenario) {
    const off = scenario === "learning-off" || scenario === "learning-setup";
    this.allowed = scenario === "learning-off" ? [] : ["fake"];
    if (!off) this.policy = this.newPolicy(1, { provider: "fake", currency: "USD", price_in_mtok_micros: 150_000,
      price_out_mtok_micros: 600_000, margin_percent: 20, max_input_tokens: 8000, max_output_tokens: 1200,
      day_cap_micros: 2_000_000, batch_cap_micros: 1_000_000, session_cap_micros: 500_000, day_request_cap: 1000,
      expires_at: "2026-11-18T09:00:00Z", disclose_source: true, persist_cards: true, persist_categories: true }, CREATED);

    const all = [...entries.values()];
    // Special states and seeded overrides use plain items that no matrix fixture selects.
    const plain = all.filter((e) => e.detail.quality.body_state === "text_present" && !e.detail.removed
      && e.detail.conflict_count === 0 && !e.detail.links.length && !e.detail.media.length && e.detail.text.length < 300);
    const special = new Map<string, [ItemState, string]>(off ? [] : [
      [plain.at(-1)?.detail.id ?? "", ["failed", "invalid_output"]], [plain.at(-2)?.detail.id ?? "", ["failed", "invalid_output"]],
      [plain.at(-3)?.detail.id ?? "", ["uncertain", "outcome_unknown"]], [plain.at(-4)?.detail.id ?? "", ["cancelled", "batch_cancelled"]],
    ]);
    const pending = new Set(scenario === "learning-active" || scenario === "learning-flaky" ? plain.slice(0, 40).map((e) => e.detail.id)
      : scenario === "learning-queued" ? plain.slice(0, 30).map((e) => e.detail.id) : []);
    for (const entry of all) {
      const id = entry.detail.id;
      const work: Work = { state: "completed", reason: null, generation: 0, batch: null, cards: [] };
      const fixed = special.get(id);
      if (off) work.state = "not_enabled";
      else if (fixed) [work.state, work.reason] = fixed;
      else if (pending.has(id)) work.state = "queued";
      else this.publish(entry, work);
      this.work.set(id, work);
    }
    // An uncertain attempt keeps its worst-case hold until it is resolved.
    this.holds = [...this.work.values()].filter((w) => w.state === "uncertain").length * 3_000;
    if (!off) {
      this.day = { ...this.day, spent_micros: 184_000, reserved_micros: this.holds, used_requests: 612 };
      const live = all.filter((e) => !e.detail.removed).map((e) => e.detail.id).sort();
      this.batches.push({ id: hexId("batch", "seed"), state: "active", targets: live, created_at: CREATED, operation: "seed-batch-0001", digest: "seed" });
      if (pending.size && scenario !== "learning-queued") {
        const ids = [...pending].sort();
        const batch: MockBatch = { id: hexId("batch", "pending"), state: "active", targets: ids, created_at: "2026-10-19T11:30:00Z", operation: "pending-batch-1", digest: "pending" };
        this.batches.unshift(batch);
        for (const id of ids) this.work.get(id)!.batch = batch.id;
      }
      if (plain.length > 8) {
        this.overrides.set(plain[6]!.detail.id, { override_set: true, categories: [] });
        this.overrides.set(plain[7]!.detail.id, { override_set: true, categories: ["science", "career_learning"] });
      }
    }
  }

  // ---- learning -------------------------------------------------------------

  private newPolicy(version: number, body: PolicyUpdate, at: string): Policy {
    return { ...body, id: hexId("policy", String(version)), version, state: "active", provider: body.provider as Policy["provider"],
      fake: body.provider === "fake", config_hash: hexId("config", body.provider, String(body.max_input_tokens), String(body.max_output_tokens))
        + hexId("config2", body.provider), created_at: at };
  }

  private usable(): Policy | null {
    const p = this.policy;
    return p && p.state === "active" && Date.parse(p.expires_at) > Date.now() && p.disclose_source && p.persist_cards ? p : null;
  }

  /** Whether new work may be queued (an active, unexpired policy that allows disclosure and storage). */
  canQueue(): boolean {
    return this.usable() !== null;
  }

  private inactiveReason(): "policy_required" | "policy_inactive" {
    return this.policy ? "policy_inactive" : "policy_required";
  }

  private live(): Entry[] {
    return [...this.entries.values()].filter((e) => !e.detail.removed);
  }

  /** Publishes a fixture card for the current revision (fake output only) and its label suggestion. */
  private publish(entry: Entry, work: Work) {
    const d = entry.detail;
    const n = Number.parseInt(d.id.slice(0, 6), 16);
    for (const card of work.cards) if (card.state === "current") card.state = "superseded";
    const base = { id: hexId("card", d.id, String(work.generation)), item_id: d.id, revision_id: d.current_revision_id,
      run_id: hexId("run", d.id, String(work.generation)), fake: true, state: "current" as const, created_at: CREATED };
    if (d.quality.body_state === "metadata_only") {
      work.cards.unshift({ ...base, title: "Fake card: no source text", outcome: "limited", abstained: true, limitations: ["metadata_only"], claims: [],
        blocks: [{ kind: "summary", text: "No text was captured for this post, so the fake provider abstained. Nothing here describes its content.", claim_ids: [] }] });
      work.state = "completed_limited";
      this.suggestions.delete(d.id);
      return;
    }
    const [end, quote] = firstSentence(d.text);
    const claims: DraftClaim[] = [
      { id: "c1", label: "source_report", text: `The post opens with: “${quote.slice(0, 200)}”`,
        citations: [{ revision_id: d.current_revision_id, start: 0, end, quote }] },
      { id: "c2", label: "inference", text: "Fake inference: the author seems to think this is worth revisiting.", citations: [] },
      { id: "c3", label: "recommendation", text: "Fake recommendation: compare it with related items in your library.", citations: [] },
    ];
    if (n % 5 === 0) claims.push({ id: "c4", label: "unknown", text: "Fake unknown: how this relates to later events is unclear.", citations: [] });
    work.cards.unshift({ ...base, title: `Fake card: ${quote.split(/\s+/).join(" ").slice(0, 60)}`, outcome: "full", abstained: false,
      limitations: d.quality.possible_truncation ? ["truncated_source"] : [], claims,
      blocks: [
        { kind: "summary", text: "Offline fake summary. It restates the post's opening sentence and adds no outside facts.", claim_ids: ["c1"] },
        { kind: "explanation", text: "Deterministic fixture output for reviewing the card layout. It is not an analysis of the post.", claim_ids: ["c2", "c3"] },
      ] });
    work.state = "completed";
    const categories: CategoryId[] = [CATEGORY_IDS[n % 6]!];
    if (n % 4 === 0) categories.push(CATEGORY_IDS[(n + 2) % 6]!);
    this.suggestions.set(d.id, { intent: INTENTS[n % INTENTS.length] ?? null, categories,
      topics: [...new Set([SUGGESTED_TOPICS[n % 6]!, ...(n % 3 === 0 ? [SUGGESTED_TOPICS[(n + 1) % 6]!] : [])])] });
  }

  learning(id: string): Learning {
    const work = this.work.get(id)!;
    const revision = this.entries.get(id)!.detail.current_revision_id;
    const card = work.cards.find((c) => c.state === "current" && c.revision_id === revision);
    let state = work.state;
    let reason = work.reason;
    if (!this.usable()) {
      if (state === "none" || state === "not_enabled") [state, reason] = ["not_enabled", this.inactiveReason()];
      else if (state === "queued" || state === "retry") [state, reason] = ["paused", this.inactiveReason()];
    } else if (state === "not_enabled") state = "none";
    return { state, reason, card_id: card?.id ?? null, fake: card?.fake ?? false };
  }

  async cards(id: string): Promise<KnowledgeCard[]> {
    const work = this.work.get(id);
    if (!work) throw new ApiError("not_found");
    return Promise.all(work.cards.map(async (card) => ({ ...card, claims: await Promise.all(card.claims.map(async (claim) => ({
      ...claim, citations: await Promise.all(claim.citations.map(async ({ quote, ...span }) => ({ ...span, quote_digest: (await quoteDigest(quote)) ?? "0".repeat(64) }))),
    }))) })));
  }

  coverage(): Coverage {
    this.reads += 1;
    if (this.scenario === "learning-flaky" && this.reads >= 2 && this.reads <= 4) throw new ApiError("database_unavailable");
    if ((this.scenario === "learning-active" || this.scenario === "learning-flaky") && this.reads > 1) this.advance();
    const buckets = { waiting: 0, active: 0, retry: 0, paused: 0, uncertain: 0, failed: 0, full: 0, limited: 0, cancelled: 0, superseded: 0 };
    let unscheduled = 0;
    const usable = this.usable();
    for (const entry of this.live()) {
      const { state } = this.work.get(entry.detail.id)!;
      if (state === "none" || state === "not_enabled") {
        buckets[usable ? "waiting" : "paused"] += 1;
        unscheduled += 1;
      } else if (state === "queued" || state === "retry") {
        buckets[usable ? (state === "queued" ? "waiting" : "retry") : "paused"] += 1;
      } else {
        buckets[BUCKET[state]!] += 1;
      }
    }
    return { targets: this.live().length, buckets, unscheduled, policy: usable ? structuredClone(usable) : null,
      paused_reason: usable ? null : this.inactiveReason(),
      spend: { currency: usable?.currency ?? this.policy?.currency ?? null, day: this.policy ? { ...this.day } : null, holds_micros: this.holds } };
  }

  /** One simulated worker step: finish what is running, then claim the next queued items. */
  private advance() {
    if (!this.usable()) return;
    let finished = 0;
    for (const [id, work] of this.work) {
      if (work.state === "active" && finished < 8) {
        finished += 1;
        this.publish(this.entries.get(id)!, work);
        this.day.spent_micros += 300;
        this.day.used_requests += 1;
      }
    }
    let claimed = 0;
    for (const work of [...this.work.values()]) {
      if (work.state === "queued" && claimed < 8) {
        claimed += 1;
        work.state = "active";
      }
    }
  }

  policyState(): PolicyState {
    return { policy: this.policy ? structuredClone(this.policy) : null, allowed_providers: [...this.allowed] };
  }

  setPolicy(body: PolicyUpdate, expected: number): Policy {
    if (expected !== (this.policy?.version ?? 0)) throw new ApiError("version_mismatch");
    if (!(this.allowed as string[]).includes(body.provider)) throw new ApiError("provider_not_verified");
    const expires = Date.parse(body.expires_at);
    if (Number.isNaN(expires) || expires <= Date.now() || expires > Date.now() + 30 * DAY_MS) throw new ApiError("invalid_request");
    const previous = this.policy;
    const next = this.newPolicy((previous?.version ?? 0) + 1, { ...body, expires_at: new Date(expires).toISOString() }, new Date().toISOString());
    if (previous && previous.config_hash !== next.config_hash) {
      // A changed model/limit is new work identity: unstarted old work is superseded, nothing restarts by itself.
      for (const work of this.work.values()) work.state = work.state === "queued" || work.state === "paused" || work.state === "retry" ? "superseded" : "none";
    }
    for (const work of this.work.values()) if (work.state === "not_enabled") work.state = "none";
    this.policy = next;
    return structuredClone(next);
  }

  revokePolicy(expected: number): Policy {
    if (!this.policy || this.policy.version !== expected) throw new ApiError("version_mismatch");
    this.policy = { ...this.policy, state: "revoked" };
    return structuredClone(this.policy);
  }

  private queueable(work: Work) {
    return work.state === "none" || work.state === "not_enabled";
  }

  reconcile(limit: number): ReconcileResult {
    if (!Number.isInteger(limit) || limit < 1 || limit > 1000) throw new ApiError("invalid_request");
    if (!this.usable()) throw new ApiError("policy_required");
    const missing = this.live().map((e) => e.detail.id).sort().filter((id) => this.queueable(this.work.get(id)!));
    for (const id of missing.slice(0, limit)) Object.assign(this.work.get(id)!, { state: "queued", reason: null });
    return { enqueued: Math.min(missing.length, limit), complete: missing.length <= limit };
  }

  private batchOut(batch: MockBatch): Batch {
    const states: Record<string, number> = {};
    for (const id of batch.targets) {
      const state = RUN_STATE[this.work.get(id)?.state ?? "none"];
      states[state] = (states[state] ?? 0) + 1;
    }
    const terminal = TERMINAL.reduce((sum, s) => sum + (states[s] ?? 0), 0);
    return { id: batch.id, state: batch.state, target_count: batch.targets.length, states, finished: terminal === batch.targets.length, created_at: batch.created_at };
  }

  listBatches(): Batch[] {
    return this.batches.slice(0, 25).map((b) => this.batchOut(b));
  }

  getBatch(id: string): Batch {
    const batch = this.batches.find((b) => b.id === id);
    if (!batch) throw new ApiError("not_found");
    return this.batchOut(batch);
  }

  createBatch(body: BatchRequest): Batch {
    if (!/^[A-Za-z0-9_-]{8,64}$/.test(body.client_operation_id) || !Number.isInteger(body.limit) || body.limit < 1 || body.limit > 1000) throw new ApiError("invalid_request");
    const digest = JSON.stringify([body.limit, body.item_ids ? [...body.item_ids].sort() : null]);
    const prior = this.batches.find((b) => b.operation === body.client_operation_id);
    if (prior) {
      if (prior.digest !== digest) throw new ApiError("idempotency_conflict");
      return this.batchOut(prior);
    }
    if (!this.usable()) throw new ApiError("policy_required");
    const live = this.live().map((e) => e.detail.id).sort();
    const targets = body.item_ids ? [...body.item_ids].sort() : live.slice(0, body.limit);
    if (targets.some((id) => !live.includes(id))) throw new ApiError("not_found");
    const batch: MockBatch = { id: hexId("batch", body.client_operation_id), state: "active", targets, created_at: new Date().toISOString(), operation: body.client_operation_id, digest };
    this.batches.unshift(batch);
    for (const id of targets) {
      const work = this.work.get(id)!;
      if (this.queueable(work)) Object.assign(work, { state: "queued", reason: null, batch: batch.id });
    }
    return this.batchOut(batch);
  }

  controlBatch(id: string, action: BatchAction): Batch {
    const batch = this.batches.find((b) => b.id === id);
    if (!batch) throw new ApiError("not_found");
    const [from, to] = ({ pause: [["active"], "paused"], resume: [["paused"], "active"], cancel: [["active", "paused"], "cancelled"] } as const)[action];
    if (!(from as readonly string[]).includes(batch.state)) throw new ApiError("invalid_state");
    batch.state = to;
    for (const target of batch.targets) {
      const work = this.work.get(target)!;
      if (work.batch !== batch.id) continue;
      if (action === "pause" && (work.state === "queued" || work.state === "retry")) Object.assign(work, { state: "paused", reason: "batch_paused" });
      else if (action === "resume" && work.state === "paused" && work.reason === "batch_paused") Object.assign(work, { state: "queued", reason: null });
      else if (action === "cancel" && (work.state === "queued" || work.state === "paused" || work.state === "retry")) Object.assign(work, { state: "cancelled", reason: "batch_cancelled" });
    }
    return this.batchOut(batch);
  }

  regenerate(id: string, operation: string): LearningRun {
    if (!/^[A-Za-z0-9_-]{8,64}$/.test(operation)) throw new ApiError("invalid_request");
    const prior = this.runs.get(operation);
    if (prior) {
      if (prior.item_id !== id) throw new ApiError("idempotency_conflict");
      return structuredClone(prior);
    }
    if (!this.usable()) throw new ApiError("policy_required");
    const entry = this.entries.get(id);
    if (!entry || entry.detail.removed) throw new ApiError("not_found");
    const work = this.work.get(id)!;
    Object.assign(work, { state: "queued", reason: null, generation: work.generation + 1 });   // the current card stays until a new one succeeds
    const at = new Date().toISOString();
    const run: LearningRun = { id: hexId("run", id, String(work.generation)), item_id: id, revision_id: entry.detail.current_revision_id,
      generation: work.generation, state: "queued", reason: null, attempts: 0, batch_id: null, created_at: at, updated_at: at };
    this.runs.set(operation, run);
    return structuredClone(run);
  }

  /** A new current revision makes its cards stale and needs new work, as the import/selection hook does. */
  revisionChanged(id: string) {
    const work = this.work.get(id)!;
    for (const card of work.cards) if (card.state === "current") card.state = "stale";
    this.suggestions.delete(id);
    Object.assign(work, { state: this.usable() ? "queued" : "none", reason: null });
  }

  // ---- organization ---------------------------------------------------------

  private lookup(key: string): MockTopic | undefined {
    const id = this.keys.get(key) ?? this.aliases.get(key);
    return id ? this.topics.get(id) : undefined;
  }

  /** Topic for a name. Suggestions never recreate a deleted topic; a manual choice reactivates it. */
  private ensure(name: string, manual: boolean): MockTopic | null {
    let display: string, key: string;
    try { [display, key] = topicKey(name); } catch { return null; }
    const topic = this.lookup(key);
    if (!topic) {
      const created = { id: hexId("topic", key), name: display, key, version: 1, active: true };
      this.topics.set(created.id, created);
      this.keys.set(key, created.id);
      return created;
    }
    if (!topic.active) {
      if (!manual) return null;
      Object.assign(topic, { active: true, version: topic.version + 1 });
    }
    return topic;
  }

  labels(entry: Entry): Labels {
    const a = entry.detail.annotation;
    const s = this.suggestions.get(entry.detail.id);
    const intent = a.intent_override_set ? (a.intent ? { value: a.intent, origin: "manual" as const } : null)
      : s?.intent ? { value: s.intent, origin: "suggested" as const } : null;
    const topics = new Map<string, { id: string; name: string; origin: LabelOrigin }>();
    for (const [names, origin] of [a.topics_override_set ? [a.topics, "manual"] : [s?.topics ?? [], "suggested"]] as [string[], LabelOrigin][]) {
      for (const name of names) {
        const topic = this.ensure(name, origin === "manual");
        if (topic?.active && !topics.has(topic.id)) topics.set(topic.id, { id: topic.id, name: topic.name, origin });
      }
    }
    const override = this.overrides.get(entry.detail.id);
    const categories = override?.override_set ? override.categories.map((id) => ({ id, origin: "manual" as const }))
      : (s?.categories ?? []).map((id) => ({ id, origin: "suggested" as const }));
    categories.sort((x, y) => CATEGORY_IDS.indexOf(x.id) - CATEGORY_IDS.indexOf(y.id));
    return { intent, topics: [...topics.values()].sort((x, y) => (x.origin + x.name.toLowerCase()).localeCompare(y.origin + y.name.toLowerCase())), categories };
  }

  categoryOverride(id: string) {
    const override = this.overrides.get(id);
    return { override_set: override?.override_set ?? false, categories: [...(override?.categories ?? [])].sort() };
  }

  setCategories(entry: Entry, body: CategoryUpdate): Omit<CategoryState, "version"> {
    const categories = body.categories ?? [];
    if ((!body.override_set && categories.length) || new Set(categories).size !== categories.length
        || categories.some((c) => !(CATEGORY_IDS as readonly string[]).includes(c))) throw new ApiError("invalid_request");
    this.overrides.set(entry.detail.id, { override_set: body.override_set, categories: [...categories] });
    return { category_override: this.categoryOverride(entry.detail.id), labels: this.labels(entry) };
  }

  listCategories() {
    const counts = new Map<string, number>();
    for (const entry of this.live()) for (const c of this.labels(entry).categories) counts.set(c.id, (counts.get(c.id) ?? 0) + 1);
    return { categories: CATEGORY_IDS.map((id) => ({ id, label: CATEGORY_LABELS[id]!, item_count: counts.get(id) ?? 0 })) };
  }

  private members(topicId: string, entries = [...this.entries.values()]): Entry[] {
    return entries.filter((e) => this.labels(e).topics.some((t) => t.id === topicId));
  }

  private activeTopic(id: string): MockTopic {
    for (const entry of this.entries.values()) this.labels(entry);   // materialize topics named by labels
    const topic = this.topics.get(id);
    if (!topic?.active) throw new ApiError("not_found");
    return topic;
  }

  private topicOut(topic: MockTopic): Topic {
    return { id: topic.id, name: topic.name, version: topic.version };
  }

  listTopics(after?: string): TopicPage {
    for (const entry of this.entries.values()) this.labels(entry);
    const active = [...this.topics.values()].filter((t) => t.active && t.key > (after ?? "")).sort((x, y) => (x.key < y.key ? -1 : 1));
    const page = active.slice(0, 50);
    const counts = new Map<string, { manual: number; suggested: number }>();
    for (const entry of this.entries.values()) {
      for (const t of this.labels(entry).topics) {
        const count = counts.get(t.id) ?? { manual: 0, suggested: 0 };
        count[t.origin] += 1;
        counts.set(t.id, count);
      }
    }
    const topics: TopicEntry[] = page.map((t) => ({ ...this.topicOut(t), manual_count: counts.get(t.id)?.manual ?? 0, suggested_count: counts.get(t.id)?.suggested ?? 0 }));
    return { topics, next_after: active.length > 50 ? page.at(-1)!.key : null };
  }

  createTopic(name: string): Topic {
    const [, key] = topicKey(name);
    if (this.lookup(key)?.active) throw new ApiError("topic_exists");
    return this.topicOut(this.ensure(name, true)!);
  }

  private versioned(id: string, expected: number): MockTopic {
    const topic = this.activeTopic(id);
    if (this.scenario === "topic-conflict" || topic.version !== expected) throw new ApiError("version_mismatch");
    return topic;
  }

  renameTopic(id: string, name: string, expected: number): Topic {
    const [display, key] = topicKey(name);
    const topic = this.versioned(id, expected);
    const other = this.lookup(key);
    if (other && other.id !== id) throw new ApiError("topic_exists");   // combining two topics is an explicit merge
    if (key !== topic.key) {
      this.aliases.set(topic.key, id);
      this.aliases.delete(key);
      this.keys.delete(topic.key);
      this.keys.set(key, id);
    }
    Object.assign(topic, { name: display, key, version: topic.version + 1 });
    return this.topicOut(topic);
  }

  mergeTopic(id: string, targetId: string, expected: number, preview: boolean) {
    const source = this.versioned(id, expected);
    const target = this.activeTopic(targetId);
    if (source.id === target.id) throw new ApiError("invalid_request");
    const affected = this.members(id).length;
    if (preview) return { affected_items: affected, target: null };
    for (const [key, topicId] of this.aliases) if (topicId === id) this.aliases.set(key, targetId);
    this.aliases.set(source.key, targetId);
    this.keys.delete(source.key);
    Object.assign(source, { active: false, version: source.version + 1 });
    return { affected_items: affected, target: this.topicOut(target) };
  }

  deleteTopic(id: string, expected: number, preview: boolean) {
    const topic = this.versioned(id, expected);
    const affected = this.members(id).length;
    if (preview) return { affected_items: affected };
    const names = new Set([topic.key, ...[...this.aliases].filter(([, t]) => t === id).map(([k]) => k)]);
    for (const entry of this.entries.values()) {
      const a = entry.detail.annotation;
      if (!a.topics_override_set) continue;
      const kept = a.topics.filter((n) => !names.has(topicKey(n)[1]));
      if (kept.length === a.topics.length) continue;
      entry.detail.annotation = { ...a, topics: kept, version: a.version + 1 };
      entry.summary.topics = kept;
    }
    Object.assign(topic, { active: false, version: topic.version + 1 });   // its name stays reserved: suggestions cannot recreate it
    return { affected_items: affected };
  }

  topicItems(id: string): [Topic, Entry[]] {
    const topic = this.activeTopic(id);
    return [this.topicOut(topic), this.members(id, this.live())];
  }

  dashboard(summary: (entry: Entry) => ItemSummary): Dashboard {
    const live = this.live();
    const recent = [...live].sort((x, y) => (x.detail.imported_at === y.detail.imported_at ? (x.detail.id < y.detail.id ? -1 : 1)
      : x.detail.imported_at < y.detail.imported_at ? 1 : -1)).slice(0, 8);
    const updated = (e: Entry) => e.detail.annotation.updated_at ?? "";
    const resume = live.filter((e) => e.detail.annotation.workflow_state === "in_progress")
      .sort((x, y) => (updated(x) === updated(y) ? (x.detail.id < y.detail.id ? -1 : 1) : updated(x) < updated(y) ? 1 : -1)).slice(0, 8);
    const categories = new Map<string, number>();
    const topics = new Map<string, number>();
    for (const entry of live) {
      const labels = this.labels(entry);
      for (const c of labels.categories) categories.set(c.id, (categories.get(c.id) ?? 0) + 1);
      for (const t of labels.topics) topics.set(t.id, (topics.get(t.id) ?? 0) + 1);
    }
    const shelves: Shelf[] = [];
    if (recent.length) shelves.push({ kind: "recent", item_ids: recent.map((e) => e.detail.id) });
    if (resume.length) shelves.push({ kind: "resume", item_ids: resume.map((e) => e.detail.id) });
    if (categories.size) shelves.push({ kind: "categories", categories: CATEGORY_IDS.filter((id) => categories.has(id))
      .map((id) => ({ id, label: CATEGORY_LABELS[id]!, item_count: categories.get(id)! })).sort((x, y) => y.item_count - x.item_count) });
    if (topics.size) shelves.push({ kind: "topics", topics: [...topics].map(([id, n]) => ({ id, name: this.topics.get(id)!.name, item_count: n }))
      .sort((x, y) => y.item_count - x.item_count || x.name.toLowerCase().localeCompare(y.name.toLowerCase())).slice(0, 12) });
    const ids = [...new Set([...recent, ...resume].map((e) => e.detail.id))];
    return { shelves, items: ids.map((id) => summary(this.entries.get(id)!)) };
  }

  related(entry: Entry, summary: (entry: Entry) => ItemSummary): RelatedItem[] {
    const own = this.labels(entry).topics;
    const reasons = new Map<string, RelatedItem["reasons"]>();
    for (const other of this.live()) {
      if (other.detail.id === entry.detail.id) continue;
      const theirs = new Set(this.labels(other).topics.map((t) => t.id));
      const why: RelatedItem["reasons"] = own.filter((t) => theirs.has(t.id)).map((t) => ({ kind: "shared_topic" as const, topic: t.name }));
      if (entry.detail.author_handle && other.detail.author_handle === entry.detail.author_handle) why.push({ kind: "same_author", author_handle: entry.detail.author_handle });
      if (why.length) reasons.set(other.detail.id, why);
    }
    return [...reasons].sort(([a, x], [b, y]) => y.length - x.length || (a < b ? -1 : 1)).slice(0, 10)
      .map(([id, why]) => ({ item: summary(this.entries.get(id)!), reasons: why }));
  }
}
