// Deterministic in-memory Learn answers, Ask My Library, item connections, AI spending and a small topic map for
// the mock client (S2-S6). Development and tests only: no network, no storage and no model. Every answer and
// explanation is visibly invented test output; by default Sarvam reads as turned off (scenarios.ts `aiIssue`).
// Answers "stream" with timers so Stop, Continue and following an answer behave like the server's NDJSON.
import { ApiError } from "@/lib/api/client";
import type {
  AiFeature, AnswerFeature, AskConversation, CitationChecks, AskEvent, AskHome, AskMessage, AskQuestion, Connections, FeatureSpending, ItemConnection,
  ItemSummary, LearnBudget, LearnContextRef, LearnConversation, LearnEvent, LearnMessage, LearnSetup, LibraryMap,
  LimitsUpdate, MapSearch, MapStatus, Relation, Spending,
} from "@/lib/api/types";
import type { MockEntry } from "./mock-client";
import type { MockGraph } from "./mock-graph";
import { hexId } from "./mock-knowledge";
import { aiIssue, type Scenario } from "./scenarios";

const FEATURES: AiFeature[] = ["learn", "ask", "research", "organize", "connections"];
const ALLOWANCE = 100_000_000;
const REQUEST_CAP = 400;
const ANSWER_MICROS = 120_000;
const MODEL = "sarvam-105b";
const NO_MATCH = "Nothing saved in your library covers this. You can ask for a general answer instead; it will be "
  + "labelled as general knowledge, not as something you saved.";
/** Questions about baking match nothing saved in the synthetic library (the honest no-match answer). */
const UNMATCHED = /\b(bread|sourdough|baking)\b/i;
const SLOW = /\blong\b/i;
const RELATIONS: Relation[] = ["builds_on", "alternative_to", "same_idea", "unrelated"];
const CONFIDENCE = [0.72, 0.64, 0.81, 0.93];
const SIMILARITY = [0.83, 0.76, 0.69, 0.62];
/** Below this Prism confidence a type reads as uncertain (the server uses 0.5; the mock's invented values need 0.7). */
const LOW_CONFIDENCE = 0.7;
/** The knowledge-graph relation that brought the last context entry in (LearnContextRef.via). */
const VIA: Record<AnswerFeature, string> = { learn: "same_idea (model)", ask: "builds_on (owner)" };
const VERDICTS = [["supported", 0.86], ["insufficient", 0.58], ["contradicted", 0.71]] as const;
const CITED = /\[(L\d{1,3})\]/g;
const DIAGRAM = '```graph\n{"kind":"flow","direction":"LR","nodes":[{"id":"q","label":"Question"},{"id":"s","label":"Saved post"},'
  + '{"id":"a","label":"Answer"}],"edges":[{"from":"q","to":"s","label":"reads"},{"from":"s","to":"a"}]}\n```';

type Answer = LearnMessage | AskMessage;
type Listener = (delta: string | null) => void;
interface MockConversation { id: string; title: string; created_at: string; updated_at: string; messages: AskMessage[] }
interface Limit { cap_micros: number | null; request_cap: number | null; run_cap_micros: number | null; version: number }

const now = () => new Date().toISOString();
const sleep = (ms: number) => new Promise((done) => setTimeout(done, ms));
const words = (text: string) => text.split(/(?<= )/);

export class MockAi {
  private readonly ledger = new Map<AiFeature, { micros: number; requests: number }>(FEATURES.map((f) => [f, { micros: 0, requests: 0 }]));
  private readonly limits = new Map<AiFeature, Limit>(FEATURES.map((f) => [f, {
    cap_micros: null, request_cap: null, run_cap_micros: f === "research" || f === "ask" ? 1_500_000 : null, version: 0 }]));
  private readonly learn = new Map<string, LearnMessage[]>();
  private readonly asks = new Map<string, MockConversation>();
  private readonly typed = new Map<string, { relation: Relation; confidence: number; revision: string; explanation: string | null }>();
  private readonly listeners = new Map<string, Set<Listener>>();
  private readonly generations = new Map<string, number>();
  private counter = 0;
  private limitConflict: boolean;

  constructor(private readonly entries: Map<string, MockEntry>, private readonly scenario: Scenario,
              private readonly summary: (entry: MockEntry) => ItemSummary, private readonly graph: MockGraph) {
    this.limitConflict = scenario === "ai-failing";
  }

  private id(kind: string): string {
    this.counter += 1;
    return hexId("ai", kind, String(this.counter));
  }

  private get issue() {
    return aiIssue(this.scenario);
  }

  /** Refuses before anything is "sent" when Sarvam is not set up, like the server. */
  requireReady() {
    if (this.issue) throw new ApiError(this.issue);
  }

  setup(): LearnSetup {
    return { provider: "sarvam", model: MODEL, ready: this.issue === null, issue: this.issue };
  }

  budget(): LearnBudget {
    const spent = [...this.ledger.values()].reduce((sum, f) => sum + f.micros, 0);
    const requests = [...this.ledger.values()].reduce((sum, f) => sum + f.requests, 0);
    return { cap_micros: ALLOWANCE, spent_micros: spent, reserved_micros: 0, remaining_micros: ALLOWANCE - spent, requests, request_cap: REQUEST_CAP };
  }

  /** Reserves on the shared ledger; a feature or run limit refuses first, as on the server. */
  charge(feature: AiFeature, micros: number) {
    const used = this.ledger.get(feature)!;
    const limit = this.limits.get(feature)!;
    if (limit.request_cap !== null && used.requests >= limit.request_cap) throw new ApiError("feature_budget_exhausted");
    if (limit.cap_micros !== null && used.micros + micros > limit.cap_micros) throw new ApiError("feature_budget_exhausted");
    used.micros += micros;
    used.requests += 1;
  }

  runCap(feature: AiFeature): number | null {
    return this.limits.get(feature)!.run_cap_micros;
  }

  // ---- streaming -----------------------------------------------------------------

  private notify(id: string, delta: string | null) {
    for (const listener of [...(this.listeners.get(id) ?? [])]) listener(delta);
  }

  /** Appends `chunks` to a streaming answer in the background; stopping or a finished answer ends it. */
  private generate(answer: Answer, chunks: string[], delay: number, finish: () => void) {
    // A stopped generation must never resume when a continuation makes the answer stream again.
    const token = (this.generations.get(answer.id) ?? 0) + 1;
    this.generations.set(answer.id, token);
    const current = () => answer.state === "streaming" && this.generations.get(answer.id) === token;
    void (async () => {
      for (const chunk of chunks) {
        await sleep(delay);
        if (!current()) return;
        answer.content += chunk;
        this.notify(answer.id, chunk);
      }
      if (!current()) return;
      finish();
      Object.assign(answer, { state: "complete", completed_at: now() });
      this.notify(answer.id, null);
    })();
  }

  private stopAnswer(answer: Answer | undefined) {
    if (!answer) throw new ApiError("not_found");
    if (answer.state !== "streaming") return;
    Object.assign(answer, { state: "interrupted", reason: "stopped_by_you", completed_at: now(), cost_micros: answer.cost_micros ?? ANSWER_MICROS,
      usage_source: "reported" });
    this.notify(answer.id, null);
  }

  /** started (with the text so far), every delta, then done; resolves false when this page closes its stream. */
  private follow<E>(answer: Answer, question: Answer | null, extra: object, onEvent: (event: E) => void, signal?: AbortSignal): Promise<boolean> {
    const base = { text: null, question: null, answer: null, budget: null, ...extra };
    const emit = (event: object) => onEvent(structuredClone({ ...base, ...event }) as E);
    emit({ type: "started", question, answer });
    if (answer.state !== "streaming") {
      emit({ type: "done", answer, budget: this.budget() });
      return Promise.resolve(true);
    }
    return new Promise((resolve) => {
      const set = this.listeners.get(answer.id) ?? new Set<Listener>();
      this.listeners.set(answer.id, set);
      const listener: Listener = (delta) => {
        if (delta !== null) { emit({ type: "delta", text: delta }); return; }
        set.delete(listener);
        emit({ type: "done", answer, budget: this.budget() });
        resolve(true);
      };
      set.add(listener);
      signal?.addEventListener("abort", () => { set.delete(listener); resolve(false); }, { once: true });
    });
  }

  /** The last entry (L1 for Learn, L2 for Ask) came in through a knowledge-graph link. */
  private context(exclude: string, count: number, feature: AnswerFeature): LearnContextRef[] {
    const others = [...this.entries.values()].filter((e) => !e.detail.removed && e.detail.id !== exclude
      && e.detail.quality.body_state === "text_present").slice(0, count);
    return others.map((e, n) => ({ label: `L${n + 1}`, kind: "post" as const, item_id: e.detail.id, session_id: null,
      title: `Invented saved post ${n + 1} (mock)`, via: n === count - 1 ? VIA[feature] : null }));
  }

  // ---- Learn (one saved post) ------------------------------------------------------

  getLearn(entry: MockEntry): LearnConversation {
    const id = entry.detail.id;
    return structuredClone({ item_id: id, current_revision_id: entry.detail.current_revision_id, conversation_id: this.learn.has(id) ? hexId("learn", id) : null,
      messages: this.learn.get(id) ?? [], budget: this.budget(), setup: this.setup() });
  }

  askLearn(entry: MockEntry, text: string, onEvent: (event: LearnEvent) => void, signal?: AbortSignal): Promise<boolean> {
    this.requireReady();
    const question = text.trim();
    if (!question || question.length > 2000) throw new ApiError("invalid_request");
    const messages = this.learn.get(entry.detail.id) ?? [];
    if (messages.some((m) => m.state === "streaming")) throw new ApiError("answer_in_progress");
    if (this.scenario === "ai-failing") throw new ApiError("feature_budget_exhausted");
    this.charge("learn", ANSWER_MICROS);
    const at = now();
    const common = { completed_at: null, created_at: at, input_tokens: null, output_tokens: null, reasoning_tokens: null, calls: null,
      cost_micros: null, usage_source: null, unverified_quotes: null, revision_id: entry.detail.current_revision_id, sources: [], reason: null };
    const user: LearnMessage = { ...common, id: this.id("learn-q"), role: "user", content: question, state: "complete", completed_at: at,
      provider: null, model: null, context: [] };
    const context = this.context(entry.detail.id, 1, "learn");
    const answer: LearnMessage = { ...common, id: this.id("learn-a"), role: "assistant", content: "", state: "streaming", provider: "sarvam",
      model: MODEL, context };
    messages.push(user, answer);
    this.learn.set(entry.detail.id, messages);
    const body = /diagram/i.test(question)
      ? `Invented mock answer (offline test output). The post describes three steps:\n\n${DIAGRAM}\n`
      : "Invented mock answer (offline test output). The post says a small cache keeps recent results close. "
        + "Another saved post makes the same point [L1].\n\nBeyond the post: caches trade memory for speed.";
    this.generate(answer, words(body), 25, () => Object.assign(answer, {
      cost_micros: ANSWER_MICROS, usage_source: "reported", calls: 1, input_tokens: 900, output_tokens: 120 }));
    return this.follow(answer, user, {}, onEvent, signal);
  }

  followLearn(answerId: string, onEvent: (event: LearnEvent) => void, signal?: AbortSignal): Promise<boolean> {
    const answer = [...this.learn.values()].flat().find((m) => m.id === answerId);
    if (!answer) throw new ApiError("not_found");
    return this.follow(answer, null, {}, onEvent, signal);
  }

  /** Extends the post's last unfinished answer in place, like Ask's continuation. */
  continueLearn(answerId: string, onEvent: (event: LearnEvent) => void, signal?: AbortSignal): Promise<boolean> {
    this.requireReady();
    const messages = [...this.learn.values()].find((list) => list.some((m) => m.id === answerId));
    const answer = messages?.find((m) => m.id === answerId);
    if (!messages || !answer) throw new ApiError("not_found");
    if (messages[messages.length - 1] !== answer || !["interrupted", "failed"].includes(answer.state) || !answer.content.trim()) {
      throw new ApiError("invalid_state");
    }
    this.charge("learn", ANSWER_MICROS);
    Object.assign(answer, { state: "streaming", reason: null, completed_at: null });
    this.generate(answer, words(" The rest of the invented mock answer arrives here."), 25, () => Object.assign(answer, {
      cost_micros: (answer.cost_micros ?? 0) + ANSWER_MICROS, calls: (answer.calls ?? 1) + 1 }));
    return this.follow(answer, null, {}, onEvent, signal);
  }

  stopLearn(answerId: string) {
    this.stopAnswer([...this.learn.values()].flat().find((m) => m.id === answerId));
  }

  clearLearn(itemId: string) {
    this.learn.delete(itemId);
  }

  // ---- Ask My Library --------------------------------------------------------------

  askHome(): AskHome {
    const conversations = [...this.asks.values()].sort((a, b) => (a.updated_at < b.updated_at ? 1 : a.updated_at > b.updated_at ? -1 : 0))
      .map(({ id, title, created_at, updated_at }) => ({ id, title, created_at, updated_at }));
    return structuredClone({ conversations, setup: this.setup(), budget: this.budget() });
  }

  private conversation(id: string): MockConversation {
    const found = this.asks.get(id);
    if (!found) throw new ApiError("not_found");
    return found;
  }

  askConversation(id: string): AskConversation {
    return structuredClone(this.conversation(id));
  }

  askLibrary(body: AskQuestion, onEvent: (event: AskEvent) => void, signal?: AbortSignal): Promise<boolean> {
    this.requireReady();
    const question = typeof body.text === "string" ? body.text.trim() : "";
    if (!question || question.length > 2000) throw new ApiError("invalid_request");
    const existing = body.conversation_id ? this.conversation(body.conversation_id) : null;
    if (existing?.messages.some((m) => m.state === "streaming")) throw new ApiError("answer_in_progress");
    // A failing relevance check refuses rather than claiming nothing is saved.
    if (this.scenario === "ai-failing") throw new ApiError("search_unavailable");
    const unmatched = !body.general && UNMATCHED.test(question);
    if (!unmatched) this.charge("ask", ANSWER_MICROS);
    const at = now();
    const conversation = existing ?? { id: this.id("ask-c"), title: question.slice(0, 80), created_at: at, updated_at: at, messages: [] };
    conversation.updated_at = at;
    this.asks.set(conversation.id, conversation);
    const common = { completed_at: null, created_at: at, input_tokens: null, output_tokens: null, reasoning_tokens: null, calls: null,
      cost_micros: null, usage_source: null, unverified_quotes: null, unknown_citations: null, reason: null, provider: null, model: null };
    const user: AskMessage = { ...common, id: this.id("ask-q"), role: "user", content: question, state: "complete", completed_at: at,
      mode: null, context: [] };
    conversation.messages.push(user);
    const extra = { conversation_id: conversation.id };
    if (unmatched) {
      // Nothing relevant: the fixed answer at ₹0, no model call.
      const answer: AskMessage = { ...common, id: this.id("ask-a"), role: "assistant", content: NO_MATCH, state: "complete", completed_at: at,
        mode: "library", calls: 0, cost_micros: 0, context: [] };
      conversation.messages.push(answer);
      return this.follow(answer, user, extra, onEvent, signal);
    }
    const general = Boolean(body.general);
    const context = general ? [] : this.context("", 2, "ask");
    const answer: AskMessage = { ...common, id: this.id("ask-a"), role: "assistant", content: "", state: "streaming", provider: "sarvam",
      model: MODEL, mode: general ? "general" : "library", context };
    conversation.messages.push(answer);
    const text = general
      ? "In general, bread rises because yeast makes gas that the dough traps. (Invented mock answer, offline test output.)"
      : "Invented mock answer (offline test output). Your saved posts describe caching in two ways: one keeps recent results "
        + "in memory [L1], the other precomputes them ahead of time [L2].\n\n## How these connect\n\nThe second builds on the first.";
    this.generate(answer, words(text), SLOW.test(question) ? 400 : 25, () => Object.assign(answer, {
      cost_micros: ANSWER_MICROS, usage_source: "reported", calls: 1, input_tokens: 1400, output_tokens: 160,
      unknown_citations: general ? 0 : 1, unverified_quotes: 0 }));
    return this.follow(answer, user, extra, onEvent, signal);
  }

  private askAnswer(answerId: string): [MockConversation, AskMessage] {
    for (const conversation of this.asks.values()) {
      const answer = conversation.messages.find((m) => m.id === answerId && m.role === "assistant");
      if (answer) return [conversation, answer];
    }
    throw new ApiError("not_found");
  }

  followAsk(answerId: string, onEvent: (event: AskEvent) => void, signal?: AbortSignal): Promise<boolean> {
    const [conversation, answer] = this.askAnswer(answerId);
    return this.follow(answer, null, { conversation_id: conversation.id }, onEvent, signal);
  }

  /** Extends the conversation's last unfinished answer in place. */
  continueAsk(answerId: string, onEvent: (event: AskEvent) => void, signal?: AbortSignal): Promise<boolean> {
    this.requireReady();
    const [conversation, answer] = this.askAnswer(answerId);
    const last = conversation.messages[conversation.messages.length - 1];
    if (last !== answer || !["interrupted", "failed"].includes(answer.state) || !answer.content.trim()) throw new ApiError("invalid_state");
    this.charge("ask", ANSWER_MICROS);
    Object.assign(answer, { state: "streaming", reason: null, completed_at: null });
    this.generate(answer, words(" The rest of the invented mock answer arrives here."), 25, () => Object.assign(answer, {
      cost_micros: (answer.cost_micros ?? 0) + ANSWER_MICROS, calls: (answer.calls ?? 1) + 1 }));
    return this.follow(answer, null, { conversation_id: conversation.id }, onEvent, signal);
  }

  stopAsk(answerId: string) {
    this.stopAnswer(this.askAnswer(answerId)[1]);
  }

  deleteAsk(id: string) {
    this.conversation(id);
    this.asks.delete(id);
  }

  // ---- connections -----------------------------------------------------------------

  private live(): MockEntry[] {
    return [...this.entries.values()].filter((e) => !e.detail.removed && e.detail.quality.body_state === "text_present");
  }

  connections(entry: MockEntry): Connections {
    const id = entry.detail.id;
    const topics = new Set(entry.summary.topics);
    const others = this.live().filter((e) => e.detail.id !== id);
    const scored = others.map((e, n) => {
      const reasons = ["meaning"];
      if (this.graph.shared(id, e.detail.id).length) reasons.push("concepts");
      if (e.summary.topics.some((t) => topics.has(t))) reasons.push("shared_topic");
      if (entry.summary.author_handle && e.summary.author_handle === entry.summary.author_handle) reasons.push("same_author");
      return { e, reasons, rank: reasons.length * 1000 - n };
    }).sort((a, b) => b.rank - a.rank).slice(0, 4);
    const connections: ItemConnection[] = scored.flatMap(({ e, reasons }, n) => {
      const typed = this.typed.get(`${id}|${e.detail.id}`);
      const feedback = this.graph.edge(id, e.detail.id);
      if (feedback?.action === "rejected") return [];   // the owner said these are not related: never shown again
      const shared = this.graph.shared(id, e.detail.id);
      const similarity = SIMILARITY[n] ?? 0.6;
      let relation: Relation | null = typed?.relation ?? null;
      let origin: ItemConnection["relation_origin"] = relation ? "model" : null;
      let uncertain = Boolean(typed && (typed.confidence < LOW_CONFIDENCE
        || (typed.relation === "unrelated" && (shared.length >= 2 || similarity >= 0.72))));
      // Like links.py: an owner correction (including plain "related") replaces the type; a confirmation clears doubt.
      if (feedback?.action === "corrected" && feedback.relation) {
        [relation, origin, uncertain] = [feedback.relation, "owner", false];
      } else if (feedback?.action === "confirmed") {
        uncertain = false;
        if (relation === null || relation === "unrelated") [relation, origin] = [null, "owner"];
      }
      return [{ item: this.summary(e), similarity, reasons, relation, relation_origin: origin, uncertain, confidence: typed?.confidence ?? null,
        explanation: typed?.explanation ?? null,
        outdated: Boolean(typed && typed.revision !== `${entry.detail.current_revision_id}|${e.detail.current_revision_id}`),
        feedback: feedback?.action ?? null, feedback_outdated: Boolean(feedback?.outdated), shared_concepts: shared,
        // D-80: like links.py, a neighbour with shared concepts is backed by evidence; one by wording alone is weak.
        strength: feedback?.action === "confirmed" || feedback?.action === "corrected" ? "strong" as const
          : shared.length ? "moderate" as const : "weak" as const,
        kind: shared.length ? "shared_concepts" as const : "similar" as const,
        why: shared.length ? `Both discuss ${shared.slice(0, 3).map((s) => `"${s.label}"`).join(", ")} (meaning similarity ${similarity.toFixed(2)}).`
          : `Their wording is close in meaning (meaning similarity ${similarity.toFixed(2)}), but they share no specific term, so this is a possible link rather than an established relationship.` }];
    });
    return structuredClone({ item_id: id, connections, embeddings_ready: true });
  }

  classify(entry: MockEntry): Connections {
    this.requireReady();
    if (this.scenario === "ai-failing") throw new ApiError("ai_provider_failed", 502);
    this.charge("connections", 7_000);
    this.connections(entry).connections.forEach((c, n) => {
      const key = `${entry.detail.id}|${c.item.id}`;
      const other = this.entries.get(c.item.id)!;
      this.typed.set(key, { relation: RELATIONS[n % RELATIONS.length]!, confidence: CONFIDENCE[n % CONFIDENCE.length]!,
        revision: `${entry.detail.current_revision_id}|${other.detail.current_revision_id}`, explanation: this.typed.get(key)?.explanation ?? null });
    });
    return this.connections(entry);
  }

  explain(entry: MockEntry, otherId: string): Connections {
    this.requireReady();
    const other = this.entries.get(otherId);
    if (!other || !this.connections(entry).connections.some((c) => c.item.id === otherId)) throw new ApiError("not_found");
    if (this.scenario === "ai-failing") throw new ApiError("ai_provider_failed", 502);
    this.charge("connections", 40_000);
    const key = `${entry.detail.id}|${otherId}`;
    const known = this.typed.get(key);
    this.typed.set(key, { relation: known?.relation ?? "same_idea", confidence: known?.confidence ?? 0.7,
      revision: `${entry.detail.current_revision_id}|${other.detail.current_revision_id}`,
      explanation: "Invented mock explanation (offline test output): both posts describe keeping results close to where they are used." });
    return this.connections(entry);
  }

  // ---- citation checks (D-78): invented Prism verdicts per cited sentence of a complete answer ----------

  citationChecks(feature: AnswerFeature, messageId: string): CitationChecks {
    const answer: Answer | undefined = feature === "learn" ? [...this.learn.values()].flat().find((m) => m.id === messageId)
      : [...this.asks.values()].flatMap((c) => c.messages).find((m) => m.id === messageId);
    if (!answer || answer.role !== "assistant") throw new ApiError("not_found");
    const labels = new Set(answer.context.map((c) => c.label));
    const checks: CitationChecks["checks"] = [];
    if (answer.state === "complete" && labels.size) {
      for (const sentence of answer.content.split(/(?<=[.!?])\s+|\n+/)) {
        for (const label of new Set([...sentence.matchAll(CITED)].map((m) => m[1]!).filter((l) => labels.has(l)))) {
          const text = sentence.replace(CITED, "").replace(/\s+([.,;:!?])/g, "$1").replace(/\s+/g, " ").trim();
          if (text.length < 20) continue;
          const [verdict, confidence] = VERDICTS[checks.length % VERDICTS.length]!;
          checks.push({ label, sentence: text, verdict, confidence });
        }
      }
    }
    const count = (verdict: string) => checks.filter((c) => c.verdict === verdict).length;
    return { message_id: messageId, feature, checks,
      summary: { supported: count("supported"), contradicted: count("contradicted"), insufficient: count("insufficient") } };
  }

  // ---- AI spending -------------------------------------------------------------------

  private feature(feature: AiFeature): FeatureSpending {
    const used = this.ledger.get(feature)!;
    const limit = this.limits.get(feature)!;
    return { feature, committed_micros: used.micros, requests: used.requests, ...limit };
  }

  spending(): Spending {
    return structuredClone({ shared: this.budget(), features: FEATURES.map((f) => this.feature(f)), other_micros: 0, other_requests: 0 });
  }

  setLimits(feature: AiFeature, body: LimitsUpdate, expected: number): FeatureSpending {
    const limit = this.limits.get(feature);
    if (!limit) throw new ApiError("not_found");
    if (this.limitConflict) {
      // "ai-failing": someone else changed this feature's limits first.
      this.limitConflict = false;
      limit.version += 1;
    }
    const value = (v: number | null | undefined, top: number) => {
      if (v === null || v === undefined) return null;
      if (!Number.isInteger(v) || v < 0 || v > top) throw new ApiError("invalid_request");
      return v;
    };
    const next = { cap_micros: value(body.cap_micros, 100_000_000), request_cap: value(body.request_cap, 400),
      run_cap_micros: value(body.run_cap_micros, 100_000_000) };
    if (limit.version !== expected) throw new ApiError("version_mismatch");
    Object.assign(limit, next, { version: expected + 1 });
    return structuredClone(this.feature(feature));
  }

  // ---- a small topic map for Home search ("map-ready") ---------------------------------

  libraryMap(): LibraryMap {
    const total = this.live().length;
    const node = (id: string, name: string, depth: number, count: number, children: LibraryMap["categories"]) => ({
      id: hexId("map-node", id), name, depth, item_count: count, children, description: "", github: false, keywords: [], origin: "seed" as const, version: 1 });
    return { categories: [node("technology", "Technology", 0, total, [node("caching", "Caching", 1, Math.min(total, 12), [])])],
      job: null, organized_items: total, placed_items: total, review_count: 0, seeded: true, total_items: total, unsorted_count: 0, your_topics: [] };
  }

  mapStatus(): MapStatus {
    const total = this.live().length;
    return { budget: this.budget(), decide: { call_worst_micros: 0, posts_per_call: 0 }, job: null, organized_items: total, pending_items: 0,
      review_count: 0, running: false, total_items: total, unsorted_count: 0,
      setup: { embedding_model: "mock", embeddings_issue: null, embeddings_ready: true, sarvam_issue: this.issue, sarvam_ready: this.issue === null } };
  }

  /** Words only, over invented passages: the first match carries a README-style passage, and research hits follow. */
  searchMap(q: string, researchSessionId: string | null): MapSearch {
    const terms = q.toLowerCase().split(/\s+/).filter((t) => /[\p{L}\p{N}]/u.test(t));
    if (!terms.length || q.length > 256) throw new ApiError("invalid_search_query");   // e.g. only punctuation
    const items = this.live().filter((e) => terms.some((t) => e.detail.text.toLowerCase().includes(t))).slice(0, 6)
      .map((e, n) => ({ item: this.summary(e), matched: ["words" as const],
        passage: n === 0 ? { kind: "learn_answer" as const, heading: "Earlier Learn answer", excerpt: `…an invented passage that mentions ${terms[0]} in a longer answer (mock)…` } : null }));
    const research = researchSessionId ? [{ session_id: researchSessionId, kind: "evidence" as const, title: "Invented page about indexes (mock)",
      excerpt: `…invented evidence text that mentions ${terms[0]} (mock)…` }] : [];
    return { query: q, topics: [], meaning_used: false, items, research };
  }
}
