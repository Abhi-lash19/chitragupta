// Deterministic in-memory knowledge graph for the mock client (D-78): concepts found by matching a fixed list of
// invented phrases in the synthetic posts, their exact sentences as quotes, discoveries, the learning path,
// generated suggestions and web-search status. Development and tests only: no network, storage or model.
import { ApiError } from "@/lib/api/client";
import type {
  Concept, ConceptProgress, ConceptSuggestion, Discovery, DiscoveryList, DiscoveryResponse, EdgeRelation, FeedbackIn,
  FeedbackOut, GraphOverview, ItemConcepts, ItemSummary, LearningPath, Recommendation, RecommendationCorrection,
  SuggestionList, WebSearchStatus, ConceptExplanation, ConceptPairEvidence, PairExplanation,
} from "@/lib/api/types";
import type { MockEntry } from "./mock-client";
import { hexId } from "./mock-knowledge";
import type { Scenario } from "./scenarios";

/** Invented subject phrases that occur in the synthetic-620 posts (each in 50-120 of them). */
export const MOCK_CONCEPTS = [
  "query planner", "standard library", "fuzzing parsers", "container queries", "property-based testing", "logical replication",
  "compiler error messages", "zero-downtime migrations", "edge caching", "terminal UIs", "rollback",
];
const MIN_SOURCES = 2;
const SENTENCE = /(?<=[.!?])\s+/;

interface Mention { itemId: string; quote: string }
interface EdgeFeedback { action: "confirmed" | "rejected" | "corrected"; relation: EdgeRelation | null; revisions: string }
interface MockDiscovery { id: string; a: string; b: string; score: number; state: Discovery["state"]; created_at: string }

const conceptId = (label: string) => hexId("concept", label);
const pair = (a: string, b: string): [string, string] => (a < b ? [a, b] : [b, a]);

/** The exact sentence of `text` that mentions `phrase` (case-insensitive), or null. */
export function mentionQuote(text: string, phrase: string): string | null {
  const needle = phrase.toLowerCase();
  return text.split(SENTENCE).find((sentence) => sentence.toLowerCase().includes(needle)) ?? null;
}

export class MockGraph {
  private readonly mentions = new Map<string, Mention[]>();   // concept id -> mentions in live items
  private readonly labels = new Map<string, string>();
  private readonly conceptFeedback = new Map<string, { action: "confirmed" | "rejected" | "corrected"; label: string | null }>();
  private readonly mentionFeedback = new Set<string>();       // "concept|item" the owner rejected
  private readonly edges = new Map<string, EdgeFeedback>();
  private readonly progress = new Map<string, ConceptProgress>();
  private readonly corrections = new Map<string, "not_relevant" | "later">();
  private readonly suggestions = new Map<string, ConceptSuggestion[]>();
  private readonly discoveries: MockDiscovery[] = [];
  private counter = 0;
  private readonly conceptExplanations = new Map<string, ConceptExplanation>();
  private readonly pairExplanations = new Map<string, PairExplanation>();
  /** "graph-large": invented extra concepts and links, only to exercise the graph at a realistic large size. */
  private readonly extra: { concepts: GraphOverview["concepts"]; links: GraphOverview["links"] } = { concepts: [], links: [] };

  constructor(private readonly entries: Map<string, MockEntry>, private readonly scenario: Scenario,
              private readonly summary: (entry: MockEntry) => ItemSummary) {
    const live = [...entries.values()].filter((e) => !e.detail.removed && e.detail.quality.body_state === "text_present");
    for (const label of MOCK_CONCEPTS) {
      const found: Mention[] = [];
      for (const e of live) {
        const quote = mentionQuote(e.detail.text, label);
        if (quote) found.push({ itemId: e.detail.id, quote });
      }
      if (found.length) {
        this.mentions.set(conceptId(label), found);
        this.labels.set(conceptId(label), label);
      }
    }
    if (scenario === "graph-large") this.buildLarge();
    // Discoveries: the first item pairs that share at least two concepts (sorted ids, so it is deterministic).
    const byItem = new Map<string, Set<string>>();
    for (const [id, list] of this.mentions) for (const m of list) byItem.set(m.itemId, (byItem.get(m.itemId) ?? new Set()).add(id));
    const items = [...byItem.keys()].sort();
    outer: for (let i = 0; i < items.length; i++) {
      for (let j = i + 1; j < items.length; j++) {
        const shared = [...byItem.get(items[i]!)!].filter((c) => byItem.get(items[j]!)!.has(c));
        if (shared.length < 2 || this.discoveries.some((d) => d.a === items[i] || d.b === items[j])) continue;
        const n = this.discoveries.length;
        this.discoveries.push({ id: hexId("discovery", items[i]!, items[j]!), a: items[i]!, b: items[j]!, score: 0.82 - 0.04 * n,
          state: "new", created_at: `2026-10-19T1${n}:00:00Z` });
        if (this.discoveries.length >= 5) break outer;
      }
    }
  }

  /** Deterministic invented concepts in groups of 6-14 with a few links between groups (no randomness). */
  private buildLarge() {
    const first = ["adaptive", "lazy", "bounded", "sharded", "streaming", "incremental", "probabilistic", "lock-free", "tiered", "columnar",
      "append-only", "speculative", "hybrid", "sparse", "dense", "causal", "eventual", "strict", "partial", "local"];
    const second = ["indexing", "compaction", "replication", "batching", "scheduling", "routing", "cache layers", "snapshots", "checkpoints",
      "queues", "joins", "filters", "sampling", "ranking", "tracing", "retries", "leases", "quorums", "pipelines", "rollouts"];
    let seed = 7;
    const next = () => { seed = (seed * 1103515245 + 12345) % 2147483648; return seed / 2147483648; };
    const groups: string[][] = [];
    while (this.extra.concepts.length < 360) {
      const ids: string[] = [];
      const size = 6 + Math.floor(next() * 9);
      for (let i = 0; i < size && this.extra.concepts.length < 360; i++) {
        const n = this.extra.concepts.length;
        const label = `${first[(n * 7 + groups.length) % 20]} ${second[(n * 3 + Math.floor(n / 20)) % 20]} ${n}`;
        const id = hexId("large-concept", String(n));
        ids.push(id);
        this.extra.concepts.push({ id, label, sources: 2 + Math.floor(next() * next() * 14), progress: next() < 0.05 ? "learning" : null });
      }
      for (let i = 0; i < ids.length; i++) for (let j = i + 1; j < ids.length; j++) {
        if (next() < 0.3) this.extra.links.push({ a: ids[i]!, b: ids[j]!, weight: 2 + Math.floor(next() * 4) });
      }
      for (let i = 1; i < ids.length; i++) {
        if (!this.extra.links.some((l) => l.a === ids[i] || l.b === ids[i])) this.extra.links.push({ a: ids[0]!, b: ids[i]!, weight: 2 });
      }
      if (groups.length) {
        const other = groups[Math.floor(next() * groups.length)]!;
        this.extra.links.push({ a: other[0]!, b: ids[0]!, weight: 2 });
      }
      groups.push(ids);
    }
  }

  // ---- reading -------------------------------------------------------------------------

  private label(id: string): string {
    const corrected = this.conceptFeedback.get(id);
    return corrected?.action === "corrected" && corrected.label ? corrected.label : this.labels.get(id)!;
  }

  /** Mentions the owner did not reject, in items that still exist. */
  private live(id: string): Mention[] {
    return (this.mentions.get(id) ?? []).filter((m) => {
      const e = this.entries.get(m.itemId);
      return e && !e.detail.removed && !this.mentionFeedback.has(`${id}|${m.itemId}`);
    });
  }

  private active(id: string): boolean {
    return this.conceptFeedback.get(id)?.action !== "rejected" && this.live(id).length >= MIN_SOURCES;
  }

  private ids(): string[] {
    return [...this.mentions.keys()].filter((id) => this.active(id)).sort((a, b) => this.live(b).length - this.live(a).length || (a < b ? -1 : 1));
  }

  private together(a: string, b: string): number {
    const there = new Set(this.live(b).map((m) => m.itemId));
    return this.live(a).filter((m) => there.has(m.itemId)).length;
  }

  overview(limit = 40): GraphOverview {
    const all = this.ids();
    const ids = all.slice(0, limit);
    const links: GraphOverview["links"] = [];
    for (let i = 0; i < ids.length; i++) {
      for (let j = i + 1; j < ids.length; j++) {
        const weight = this.together(ids[i]!, ids[j]!);
        if (weight) links.push({ a: ids[i]!, b: ids[j]!, weight });
      }
    }
    const sources = new Set(ids.flatMap((id) => this.live(id).map((m) => m.itemId))).size;
    if (this.extra.concepts.length && ids.length) links.push({ a: ids[0]!, b: this.extra.concepts[0]!.id, weight: 2 });
    return structuredClone({
      concepts: [...ids.map((id) => ({ id, label: this.label(id), sources: this.live(id).length, progress: this.progress.get(id) ?? null })),
        ...this.extra.concepts],
      links: [...links, ...this.extra.links], concept_count: all.length, edges: Math.round(links.reduce((sum, l) => sum + l.weight, 0) / 3), sources,
      pending: this.scenario === "graph-pending", discoveries: this.discoveries.filter((d) => d.state === "new").length,
    });
  }

  private known(id: string) {
    if (!this.mentions.has(id)) throw new ApiError("not_found");
  }

  /** The sources behind one line: items whose live mentions include both concepts, with each exact sentence. */
  pairEvidence(a: string, b: string): ConceptPairEvidence {
    this.known(a);
    this.known(b);
    if (a === b) throw new ApiError("not_found");
    const there = new Map(this.live(b).map((m) => [m.itemId, m.quote]));
    const both = this.live(a).filter((m) => there.has(m.itemId));
    return structuredClone({
      a: { id: a, label: this.label(a) }, b: { id: b, label: this.label(b) }, shared: both.length,
      sources: both.slice(0, 12).map((m) => ({ kind: "post" as const, item: this.summary(this.entries.get(m.itemId)!), session_id: null,
        quote_a: m.quote, quote_b: there.get(m.itemId)! })),
    });
  }

  conceptExplanation(id: string): ConceptExplanation | null {
    this.known(id);
    const stored = this.conceptExplanations.get(id);
    return stored ? structuredClone({ ...stored, cached: true }) : null;
  }

  /** One invented "Sarvam" explanation, grounded in the concept's own exact sentences; stored, so asking again is free. */
  explainConcept(id: string, charge: () => void): ConceptExplanation {
    const stored = this.conceptExplanation(id);
    if (stored) return stored;
    charge();
    const label = this.label(id);
    const sources = this.live(id).slice(0, 3).map((m, n) => {
      const entry = this.entries.get(m.itemId)!;
      return { label: `S${n + 1}`, kind: "post" as const, item_id: m.itemId, session_id: null, title: entry.summary.user_title ?? entry.summary.author_label };
    });
    const explanation: ConceptExplanation = {
      generated: true, model: "sarvam-105b", created_at: "2026-10-19T12:00:00Z", outdated: false, cached: false, sources,
      meaning: `Invented mock text: what "${label}" means in general terms.`,
      in_your_library: sources.map((s) => ({ point: `Invented mock point drawn from ${s.label}.`, sources: [s.label] })),
      why_it_matters: "Invented mock text: it comes up across several saved posts.",
      next_step: "Invented mock text: reread the first quoted post.",
    };
    this.conceptExplanations.set(id, explanation);
    return structuredClone(explanation);
  }

  pairExplanation(a: string, b: string): PairExplanation | null {
    if (!this.entries.has(a) || !this.entries.has(b)) throw new ApiError("not_found");
    const stored = this.pairExplanations.get(pair(a, b).join("|"));
    return stored ? structuredClone({ ...stored, cached: true }) : null;
  }

  explainPair(a: string, b: string, charge: () => void): PairExplanation {
    const stored = this.pairExplanation(a, b);
    if (stored) return stored;
    charge();
    const title = (id: string) => { const e = this.entries.get(id)!; return e.summary.user_title ?? e.summary.author_label; };
    const explanation: PairExplanation = {
      generated: true, model: "sarvam-105b", created_at: "2026-10-19T12:00:00Z", outdated: false, cached: false,
      sources: [{ label: "A", kind: "post", item_id: a, session_id: null, title: title(a) }, { label: "B", kind: "post", item_id: b, session_id: null, title: title(b) }],
      relationship: "related", summary: "Invented mock text: both posts discuss overlapping ideas.",
      points: [{ point: "Invented mock point from the first post.", sources: ["A"] }, { point: "Invented mock point from the second post.", sources: ["B"] }],
      why_it_matters: "Invented mock text: reading them together shows two angles.", explore_next: "Invented mock text: compare their examples.",
    };
    this.pairExplanations.set(pair(a, b).join("|"), explanation);
    return structuredClone(explanation);
  }

  concept(id: string): Concept {
    const invented = this.extra.concepts.find((c) => c.id === id);
    if (invented) return structuredClone({ id, label: invented.label, sources: invented.sources, active: true, feedback: null, progress: invented.progress, related: [], mentions: [] });
    this.known(id);
    const related = this.ids().filter((other) => other !== id).map((other) => ({ id: other, label: this.label(other), shared_sources: this.together(id, other) }))
      .filter((r) => r.shared_sources > 0).sort((a, b) => b.shared_sources - a.shared_sources).slice(0, 5);
    return structuredClone({
      id, label: this.label(id), sources: this.live(id).length, active: this.active(id), feedback: this.conceptFeedback.get(id)?.action ?? null,
      progress: this.progress.get(id) ?? null, related,
      mentions: this.live(id).slice(0, 12).map((m) => ({ kind: "post" as const, item: this.summary(this.entries.get(m.itemId)!), session_id: null, quote: m.quote })),
    });
  }

  itemConcepts(entry: MockEntry): ItemConcepts {
    const itemId = entry.detail.id;
    const concepts = this.ids().flatMap((id) => {
      const mention = this.live(id).find((m) => m.itemId === itemId);
      return mention ? [{ id, label: this.label(id), sources: this.live(id).length, quote: mention.quote, progress: this.progress.get(id) ?? null }] : [];
    });
    return structuredClone({ item_id: itemId, concepts });
  }

  /** Concepts both items mention, with each item's exact sentence (for connections). */
  shared(a: string, b: string) {
    return this.ids().flatMap((id) => {
      const here = this.live(id).find((m) => m.itemId === a);
      const there = this.live(id).find((m) => m.itemId === b);
      return here && there ? [{ concept_id: id, label: this.label(id), quote_here: here.quote, quote_there: there.quote }] : [];
    });
  }

  private revisions(a: string, b: string): string {
    const [x, y] = pair(a, b);
    return `${this.entries.get(x)?.detail.current_revision_id}|${this.entries.get(y)?.detail.current_revision_id}`;
  }

  /** The owner's feedback on a pair of items, and whether either item changed since. */
  edge(a: string, b: string): { action: EdgeFeedback["action"]; relation: EdgeRelation | null; outdated: boolean } | null {
    const found = this.edges.get(pair(a, b).join("|"));
    return found ? { action: found.action, relation: found.relation, outdated: found.revisions !== this.revisions(a, b) } : null;
  }

  // ---- owner feedback --------------------------------------------------------------------

  feedback(body: FeedbackIn): FeedbackOut {
    const action = body.action ?? null;
    if (body.target === "concept") {
      this.known(body.a_id);
      if (body.b_id) throw new ApiError("invalid_request");
      const label = body.label?.trim() ?? "";
      if (action === "corrected" && (!label || label.length > 80)) throw new ApiError("invalid_request");
      if (action) this.conceptFeedback.set(body.a_id, { action, label: action === "corrected" ? label : null });
      else this.conceptFeedback.delete(body.a_id);
      return { target: "concept", a_id: body.a_id, b_id: "", action, updated_items: (this.mentions.get(body.a_id) ?? []).length };
    }
    if (body.target === "mention") {
      this.known(body.a_id);
      if (!this.entries.has(body.b_id) || (action !== "rejected" && action !== null)) throw new ApiError("invalid_request");
      const key = `${body.a_id}|${body.b_id}`;
      if (action) this.mentionFeedback.add(key); else this.mentionFeedback.delete(key);
      return { target: "mention", a_id: body.a_id, b_id: body.b_id, action, updated_items: 1 };
    }
    if (!this.entries.has(body.a_id) || !this.entries.has(body.b_id) || body.a_id === body.b_id) throw new ApiError("not_found");
    if (action === "corrected" && !body.relation) throw new ApiError("invalid_request");
    const key = pair(body.a_id, body.b_id).join("|");
    if (action) this.edges.set(key, { action, relation: action === "corrected" ? body.relation ?? null : null, revisions: this.revisions(body.a_id, body.b_id) });
    else this.edges.delete(key);
    return { target: "edge", a_id: body.a_id, b_id: body.b_id, action, updated_items: 2 };
  }

  // ---- discoveries -------------------------------------------------------------------------

  private discovery(d: MockDiscovery): Discovery {
    const a = this.entries.get(d.a)!, b = this.entries.get(d.b)!;
    const shared = this.shared(d.a, d.b).map((s) => ({ concept_id: s.concept_id, label: s.label, quote_a: s.quote_here, quote_b: s.quote_there }));
    const terms = shared.map((s) => s.label);
    return structuredClone({ id: d.id, state: d.state, score: d.score, similarity: 0.71, item_a: this.summary(a), item_b: this.summary(b),
      trigger_item_id: d.b, shared, created_at: d.created_at, terms,
      why: `Both discuss ${terms.slice(0, 3).map((t) => `"${t}"`).join(", ")} (meaning similarity 0.71).` });
  }

  listDiscoveries(): DiscoveryList {
    const open = this.discoveries.filter((d) => d.state === "new" && this.entries.has(d.a) && this.entries.has(d.b));
    return { discoveries: open.map((d) => this.discovery(d)), open: open.length };
  }

  updateDiscovery(id: string, state: DiscoveryResponse): Discovery {
    const found = this.discoveries.find((d) => d.id === id);
    if (!found) throw new ApiError("not_found");
    if (!["useful", "not_useful", "dismissed"].includes(state)) throw new ApiError("invalid_request");
    found.state = state;
    if (state !== "dismissed") {
      this.edges.set(pair(found.a, found.b).join("|"), { action: state === "useful" ? "confirmed" : "rejected", relation: null,
        revisions: this.revisions(found.a, found.b) });
    }
    return this.discovery(found);
  }

  // ---- learning path ---------------------------------------------------------------------------

  // D-80: why, evidence counts and a next step, as learning_path.py words them (from counts, no model).
  private explained(id: string, because: string[]) {
    const items = this.live(id).length, label = this.label(id);
    const first = this.live(id)[0];
    return {
      why: because.length ? `"${label}" keeps appearing next to "${because[0]}" (you are learning); it is in ${items} of your saved items.`
        : `You saved several things about "${label}": it is in ${items} of your saved items.`,
      evidence: { items, authors: items, repositories: 0 },
      next_step: { action: first ? "read" as const : "explain" as const, item_id: first?.itemId ?? null,
        text: first ? `Read the saved post that mentions "${label}" most directly, then mark it Learning if you want experiments for it.`
          : `Ask for an explanation of "${label}".` },
      explained: false,
    };
  }

  learningPath(): LearningPath {
    const ids = this.ids();
    const marked = ids.filter((id) => this.progress.get(id) === "learning" || this.progress.get(id) === "known");
    // "later" hides a recommendation for a while on the server (LATER_DAYS); here until it is undone.
    const open = ids.filter((id) => !this.progress.has(id) && !this.corrections.has(id));
    let next: Recommendation[];
    const evidence = (id: string) => this.live(id).slice(0, 2).map((m) => ({ item: this.summary(this.entries.get(m.itemId)!), quote: m.quote }));
    if (marked.length) {
      next = open.map((id) => {
        const because = marked.filter((m) => this.together(id, m) > 0);
        const score = because.reduce((sum, m) => sum + this.together(id, m), 0) / Math.max(this.live(id).length, 1);
        return { id, label: this.label(id), score: Math.round(score * 1000) / 1000, because: because.map((m) => ({ id: m, label: this.label(m) })),
          items: evidence(id), memory_match: false, ...this.explained(id, because.map((m) => this.label(m))) };
      }).filter((r) => r.because.length).sort((a, b) => b.score - a.score || (a.id < b.id ? -1 : 1)).slice(0, 5);
    } else {
      next = open.slice(0, 5).map((id) => ({ id, label: this.label(id), score: 0.5, because: [], items: evidence(id), memory_match: false,
        ...this.explained(id, []) }));
    }
    return structuredClone({
      basis: marked.length ? "progress" as const : "library" as const, next,
      progress: [...this.progress].map(([id, status]) => ({ id, label: this.label(id), status, active: this.active(id) })),
    });
  }

  setProgress(id: string, status: ConceptProgress | null): LearningPath {
    this.known(id);
    if (status !== null && !["learning", "known", "not_interested"].includes(status)) throw new ApiError("invalid_request");
    if (status) this.progress.set(id, status); else this.progress.delete(id);
    return this.learningPath();
  }

  correct(id: string, action: RecommendationCorrection): LearningPath {
    this.known(id);
    if (action !== null && action !== "not_relevant" && action !== "later") throw new ApiError("invalid_request");
    if (action) this.corrections.set(id, action); else this.corrections.delete(id);
    return this.learningPath();
  }

  // ---- generated experiments and applications (one invented "Sarvam" call) ------------------------

  listSuggestions(id: string): SuggestionList {
    this.known(id);
    return structuredClone({ concept_id: id, suggestions: this.suggestions.get(id) ?? [] });
  }

  generateSuggestions(id: string, charge: () => void): ConceptSuggestion {
    this.known(id);
    charge();
    this.counter += 1;
    const label = this.label(id);
    const sources = this.live(id).slice(0, 2).map((m, n) => {
      const entry = this.entries.get(m.itemId)!;
      return { label: `S${n + 1}`, kind: "post" as const, item_id: m.itemId, session_id: null, title: entry.summary.user_title ?? entry.summary.author_label };
    });
    const suggestion: ConceptSuggestion = {
      id: hexId("suggestion", id, String(this.counter)), generated: true, model: "sarvam-105b", created_at: new Date().toISOString(), sources,
      experiments: [{ title: `Try ${label} on a toy project (invented mock suggestion)`, why: "Offline test output: it shows how the idea behaves on something small.",
        steps: ["Pick a tiny example.", "Apply the idea once.", "Write down what changed."], sources: sources.slice(0, 1).map((s) => s.label) }],
      applications: [{ title: `Use ${label} in a side project (invented mock suggestion)`, description: "Offline test output, not real model text.",
        sources: sources.map((s) => s.label) }],
    };
    this.suggestions.set(id, [suggestion, ...(this.suggestions.get(id) ?? [])]);
    return structuredClone(suggestion);
  }

  // ---- web search (Tavily) status: configured only in the AI scenarios ------------------------------

  webSearch(): WebSearchStatus {
    const configured = this.scenario === "ai-ready" || this.scenario === "ai-failing";
    return { configured, issue: configured ? null : "web_search_not_configured", today: configured ? 3 : 0, month: configured ? 41 : 0,
      day_cap: 40, month_cap: 800 };
  }
}
