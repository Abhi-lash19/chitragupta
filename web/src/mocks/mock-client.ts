// Deterministic in-memory ApiClient over synthetic-620 (O10). Development and tests only.
// No network, no browser storage, no SQL/ingestion/authorization logic; state resets on reload.
import { ApiClient, ApiError } from "@/lib/api/client";
import type {
  Annotation, ImportRun, ImportRunPage, ItemDetail, ItemPage, ItemSummary, ListQuery, Provenance,
  RevisionDetail, RevisionSummary, SearchQuery,
} from "@/lib/api/types";
import { MockKnowledge, type BaseDetail, type BaseSummary } from "./mock-knowledge";
import { MockLessons } from "./mock-lessons";
import { MockAi } from "./mock-ai";
import { MockGraph } from "./mock-graph";
import { MockResearch } from "./mock-research";
import { FAILING, fixedPreview, type Scenario } from "./scenarios";

/** Dataset entries carry Phase 2 fields; labels, learning and category choices are derived in memory. */
export interface MockEntry {
  summary: BaseSummary;
  detail: BaseDetail;
  revisions: RevisionSummary[];
  revision_details: Record<string, RevisionDetail>;
  provenance: Provenance;
}

export interface MockDataset {
  meta: { sentinel: string; seed: number; generated_at: string; count: number; other_owner_item_id: string };
  items: MockEntry[];
  import_runs: ImportRun[];
  search_examples: { q: string; expected_ids: string[] }[];
}

const SEARCH_CAP = 500;
const MOCK_RUN_ID = "a1b2c3d4e5f60718293a4b5c6d7e8f90";
export const MOCK_LAUNCH_TOKEN = "synthetic-launch-token-not-a-secret";
export const MOCK_PASSPHRASE = "synthetic passphrase not a secret";

export class MockApiClient implements ApiClient {
  generateItemBrief: ApiClient["generateItemBrief"] = id => this.getItemBrief(id);
  getItemBrief: ApiClient["getItemBrief"] = (id) => this.respond(() => {
    const item = this.entry(id).detail;
    const quote = (item.text ?? "").slice(0, 1200);
    return { enrichment: "off", explanation: null, item_id: id, revision: item.current_revision_id, kind: "post", state: quote ? "extract" : "limited_context",
      spans: quote ? [{ start: 0, end: quote.length, quote, heading: null }] : [],
      attribution: "The saved post says", limitation: "Source claims only; no independent verification." };
  });
  getKnowledgeNeighborhood: ApiClient["getKnowledgeNeighborhood"] = (id) => this.respond(() => {
    const entries = [...this.entries.values()].slice(0, 6);
    return { anchor: id ?? entries[0]?.detail.id ?? null, generation: null, topics: [], relations: [],
      candidates: entries.filter(e => e.detail.id !== (id ?? entries[0]?.detail.id)).map(e => e.detail.id),
      nodes: entries.map(e => ({ item: this.summary(e), revision: e.detail.current_revision_id, original_url: e.detail.canonical_url })) };
  });
  checkKnowledgeRelation: ApiClient["checkKnowledgeRelation"] = async () => { throw new ApiError("learn_disabled"); };
  private readonly entries: Map<string, MockEntry>;
  private readonly runs: ImportRun[];
  private readonly knowledge: MockKnowledge;
  private readonly lessons: MockLessons;
  private readonly research: MockResearch;
  private readonly ai: MockAi;
  private readonly graph: MockGraph;
  private polls = 0;
  private unlocked = false;
  private ended = false;

  constructor(private readonly dataset: MockDataset, private readonly scenario: Scenario = "default") {
    const items = scenario === "empty" ? [] : dataset.items;
    this.entries = new Map(items.map((entry) => [entry.detail.id, structuredClone(entry)]));
    this.runs = scenario === "empty" ? [] : structuredClone(dataset.import_runs);
    this.knowledge = new MockKnowledge(this.entries, scenario);
    this.lessons = new MockLessons(this.entries, scenario, () => this.knowledge.canQueue());
    this.graph = new MockGraph(this.entries, scenario, this.summary);
    this.ai = new MockAi(this.entries, scenario, this.summary, this.graph);
    this.research = new MockResearch(this.entries, scenario, this.ai);
  }

  private async respond<T>(value: () => T | Promise<T>): Promise<T> {
    if (this.scenario === "loading") return new Promise<T>(() => undefined);
    const failure = FAILING[this.scenario];
    if (failure && !(failure === "unauthenticated" && this.unlocked)) throw new ApiError(failure);
    if (this.ended) throw new ApiError("unauthenticated");   // like the API after DELETE /session
    return value();
  }

  private entry(id: string): MockEntry {
    const entry = this.entries.get(id);
    if (!entry) throw new ApiError("not_found");   // unknown and other-owner ids look the same
    return entry;
  }

  private summary = (entry: Pick<MockEntry, "summary" | "detail">): ItemSummary =>
    structuredClone({ ...entry.summary, labels: this.knowledge.labels(entry) });

  private detail(entry: MockEntry): ItemDetail {
    const id = entry.detail.id;
    return structuredClone({ ...entry.detail, learning: this.knowledge.learning(id), labels: this.knowledge.labels(entry),
                             category_override: this.knowledge.categoryOverride(id) });
  }

  health = () => this.respond(() => ({ status: "ok" as const }));

  getSession = () =>
    this.respond(() => ({ authenticated: true as const, csrf_token: "mock-csrf-token-0000000000000000", expires_at: "2026-10-19T20:00:00Z" }));

  /** Accepts only the invented MOCK_LAUNCH_TOKEN or MOCK_PASSPHRASE; it never stands in for real authentication. */
  createSession: ApiClient["createSession"] = async (body) => {
    if (this.scenario === "loading") return new Promise(() => undefined);
    if (body.launch_token !== MOCK_LAUNCH_TOKEN && body.passphrase !== MOCK_PASSPHRASE) throw new ApiError("unauthenticated");
    this.unlocked = true;
    this.ended = false;
    return { authenticated: true as const, csrf_token: "mock-csrf-token-0000000000000000", expires_at: "2026-10-19T20:00:00Z" };
  };

  deleteSession: ApiClient["deleteSession"] = () => this.respond(() => { this.ended = true; });

  listItems = (query: ListQuery) => this.respond(() => this.page(this.filtered(query), query));

  searchItems = (query: SearchQuery) =>
    this.respond(() => {
      const terms = query.q.normalize("NFC").toLocaleLowerCase("en-US").split(/\s+/).filter(Boolean);
      const matches = this.filtered(query).filter((summary) => {
        const d = this.entry(summary.id).detail;
        const haystack = [d.text, d.author_label, d.author_handle, d.annotation.user_title, summary.labels.topics.map((t) => t.name).join(" ")]
          .filter(Boolean).join(" ").toLocaleLowerCase("en-US");
        return terms.every((term) => haystack.includes(term));
      });
      return this.page(matches.slice(0, SEARCH_CAP), query);
    });

  getItem = (id: string) => this.respond(() => this.detail(this.entry(id)));

  listRevisions = (id: string) => this.respond(() => ({ revisions: structuredClone(this.entry(id).revisions) }));

  getRevision = (id: string, revisionId: string) =>
    this.respond(() => {
      const entry = this.entry(id);
      const stored = entry.revision_details[revisionId];
      if (stored) return structuredClone(stored);
      const original = entry.revisions[0];
      if (original?.id !== revisionId) throw new ApiError("not_found");
      const d = entry.detail;
      return { id: revisionId, created_at: original.created_at, schema_version: original.schema_version, text: d.text,
               author_label: d.author_label, published_at: d.published_at, links: d.links, media: d.media };
    });

  getProvenance = (id: string) => this.respond(() => structuredClone(this.entry(id).provenance));

  updateAnnotation = (id: string, body: Parameters<ApiClient["updateAnnotation"]>[1], expectedVersion: number) =>
    this.respond(() => {
      const entry = this.entry(id);
      if (this.scenario === "annotation-conflict" || expectedVersion !== entry.detail.annotation.version) {
        throw new ApiError("version_mismatch");
      }
      const annotation: Annotation = {
        ...body,
        intent: body.intent_override_set ? body.intent ?? null : null,
        topics: body.topics_override_set ? body.topics ?? [] : [],
        user_title: body.user_title ?? null,
        workflow_state: body.workflow_state ?? "inbox",
        note: body.note ?? "",
        intent_override_set: body.intent_override_set ?? false,
        topics_override_set: body.topics_override_set ?? false,
        version: expectedVersion + 1,
        updated_at: "2026-10-19T12:00:00Z",
      };
      entry.detail.annotation = annotation;
      Object.assign(entry.summary, { intent: annotation.intent, workflow_state: annotation.workflow_state,
                                     user_title: annotation.user_title, topics: annotation.topics });
      return structuredClone(annotation);
    });

  selectCurrentRevision = (id: string, body: { revision_id: string; expected_current_revision_id: string }) =>
    this.respond(() => {
      const entry = this.entry(id);
      if (this.scenario === "revision-changed" || body.expected_current_revision_id !== entry.detail.current_revision_id) {
        throw new ApiError("revision_changed");
      }
      const chosen = entry.revision_details[body.revision_id];
      if (!chosen) throw new ApiError("not_found");
      const text = chosen.text;
      for (const revision of entry.revisions) {
        revision.is_current = revision.id === body.revision_id;
        revision.is_selected_by_user = revision.id === body.revision_id;
      }
      entry.detail.current_revision_id = body.revision_id;
      entry.detail.text = text;
      entry.summary.excerpt = excerpt(text);
      this.knowledge.revisionChanged(id);
      return this.detail(entry);
    });

  setRemoved = (id: string, removed: boolean) =>
    this.respond(() => {
      const entry = this.entry(id);
      entry.detail.removed = removed;
      entry.summary.removed = removed;
      return { removed };
    });

  previewImport = (file: Blob) =>
    this.respond(() => {
      if (this.scenario === "upload-too-large") throw new ApiError("payload_too_large");
      if (this.scenario === "invalid-export") throw new ApiError("invalid_json", 422);
      return fixedPreview(file.size % 2 === 1);
    });

  commitImport = (_file: Blob, expectedDigest: string, allowPartial: boolean) =>
    this.respond(() => {
      if (this.scenario === "import-in-progress") throw new ApiError("import_in_progress");
      const preview = fixedPreview(allowPartial);
      if (expectedDigest !== preview.file_digest) throw new ApiError("upload_changed");
      this.polls = 0;
      const run: ImportRun = { id: MOCK_RUN_ID, status: "staged", created_at: "2026-10-19T12:00:00Z", completed_at: null,
                               total: preview.total, outcomes: preview.outcomes, effects: preview.effects };
      this.runs.unshift(run);
      return structuredClone(run);
    });

  listImports = () => this.respond((): ImportRunPage => ({ runs: structuredClone(this.runs), next_cursor: null }));

  getImport = (runId: string) =>
    this.respond(() => {
      const run = this.runs.find((candidate) => candidate.id === runId);
      if (!run) throw new ApiError("not_found");
      if (run.id === MOCK_RUN_ID && run.status !== "completed") {
        this.polls += 1;   // staged -> committing -> completed, so bounded polling ends
        run.status = this.polls >= 2 ? "completed" : "committing";
        run.completed_at = run.status === "completed" ? "2026-10-19T12:00:04Z" : null;
      }
      return { run: structuredClone(run), records: fixedPreview(true).records, next_cursor: null };
    });

  previewErasure = () =>
    this.respond(() => ({
      items: this.entries.size,
      revisions: [...this.entries.values()].reduce((sum, entry) => sum + entry.revisions.length, 0),
      collections: this.entries.size ? 1 : 0,
      import_runs: this.runs.length,
      annotations: [...this.entries.values()].filter((entry) => entry.detail.annotation.version > 0).length,
      confirmation_phrase: "erase my library",
    }));

  eraseLibrary = (body: { confirmation: string }) =>
    this.respond(() => {
      if (body.confirmation !== "erase my library") throw new ApiError("confirmation_mismatch", 422);
      const result = { items: this.entries.size, revisions: 0, collections: this.entries.size ? 1 : 0,
                       import_runs: this.runs.length, annotations: 0 };
      result.revisions = [...this.entries.values()].reduce((sum, entry) => sum + entry.revisions.length, 0);
      result.annotations = [...this.entries.values()].filter((entry) => entry.detail.annotation.version > 0).length;
      this.entries.clear();
      this.runs.length = 0;
      return result;
    });

  // ---- Phase 3 learning, cards and organization (state lives in MockKnowledge) ----

  getLearningCoverage = () => this.respond(() => this.knowledge.coverage());
  getLearningPolicy = () => this.respond(() => this.knowledge.policyState());
  setLearningPolicy: ApiClient["setLearningPolicy"] = (body, expected) => this.respond(() => this.knowledge.setPolicy(body, expected));
  revokeLearningPolicy: ApiClient["revokeLearningPolicy"] = (expected) => this.respond(() => this.knowledge.revokePolicy(expected));
  reconcileLearning: ApiClient["reconcileLearning"] = (limit) => this.respond(() => this.knowledge.reconcile(limit));
  listLearningBatches = () => this.respond(() => ({ batches: this.knowledge.listBatches() }));
  createLearningBatch: ApiClient["createLearningBatch"] = (body) => this.respond(() => this.knowledge.createBatch(body));
  getLearningBatch: ApiClient["getLearningBatch"] = (id) => this.respond(() => this.knowledge.getBatch(id));
  controlLearningBatch: ApiClient["controlLearningBatch"] = (id, action) => this.respond(() => this.knowledge.controlBatch(id, action));
  listCards: ApiClient["listCards"] = (itemId) => this.respond(async () => ({ cards: await this.knowledge.cards(this.entry(itemId).detail.id) }));
  getCard: ApiClient["getCard"] = (itemId, cardId) =>
    this.respond(async () => {
      const card = (await this.knowledge.cards(this.entry(itemId).detail.id)).find((c) => c.id === cardId);
      if (!card) throw new ApiError("not_found");
      return card;
    });
  regenerateCard: ApiClient["regenerateCard"] = (itemId, operation) => this.respond(() => this.knowledge.regenerate(itemId, operation));

  listCategories = () => this.respond(() => this.knowledge.listCategories());
  listTopics: ApiClient["listTopics"] = (after) => this.respond(() => this.knowledge.listTopics(after));
  createTopic: ApiClient["createTopic"] = (name) => this.respond(() => this.knowledge.createTopic(name));
  renameTopic: ApiClient["renameTopic"] = (id, name, expected) => this.respond(() => this.knowledge.renameTopic(id, name, expected));
  mergeTopic: ApiClient["mergeTopic"] = (id, target, expected, preview) => this.respond(() => this.knowledge.mergeTopic(id, target, expected, preview));
  deleteTopic: ApiClient["deleteTopic"] = (id, expected, preview) => this.respond(() => this.knowledge.deleteTopic(id, expected, preview));
  listTopicItems: ApiClient["listTopicItems"] = (id, cursor) =>
    this.respond(() => {
      const [topic, members] = this.knowledge.topicItems(id);
      const page = this.page(this.sorted(members.map(this.summary), "imported_desc"), { cursor, limit: 25 });
      return { topic, items: page.items, total: page.total, next_cursor: page.next_cursor };
    });
  getDashboard = () => this.respond(() => this.knowledge.dashboard(this.summary));
  listRelatedItems: ApiClient["listRelatedItems"] = (itemId) => this.respond(() => ({ related: this.knowledge.related(this.entry(itemId), this.summary) }));
  setItemCategories: ApiClient["setItemCategories"] = (itemId, body, expected) =>
    this.respond(() => {
      const entry = this.entry(itemId);
      if (this.scenario === "annotation-conflict" || expected !== entry.detail.annotation.version) throw new ApiError("version_mismatch");
      const state = this.knowledge.setCategories(entry, body);
      entry.detail.annotation = { ...entry.detail.annotation, version: expected + 1, updated_at: "2026-10-19T12:00:00Z" };
      return { ...state, version: expected + 1 };
    });

  // ---- Phase 3 M3 lessons/tutor and M4 memory (state lives in MockLessons) ----

  createLesson: ApiClient["createLesson"] = (body) => this.respond(() => this.lessons.createLesson(body));
  listLessons = () => this.respond(() => this.lessons.listLessons());
  getLesson: ApiClient["getLesson"] = (id) => this.respond(() => this.lessons.getLesson(id));
  getLessonVersion: ApiClient["getLessonVersion"] = (id, versionId) => this.respond(() => this.lessons.getVersion(id, versionId));
  regenerateLesson: ApiClient["regenerateLesson"] = (id, operation) => this.respond(() => this.lessons.regenerate(id, operation));
  authorLessonVersion: ApiClient["authorLessonVersion"] = (id, sections, expected) => this.respond(() => this.lessons.author(id, sections, expected));
  setLessonProgress: ApiClient["setLessonProgress"] = (id, body, expected) => this.respond(() => this.lessons.setProgress(id, body, expected));
  deleteLesson: ApiClient["deleteLesson"] = (id) => this.respond(() => this.lessons.deleteLesson(id));
  listTutorMessages: ApiClient["listTutorMessages"] = (id) => this.respond(() => this.lessons.messages(id));
  askTutor: ApiClient["askTutor"] = (id, body) => this.respond(() => this.lessons.ask(id, body));
  editTutorMessage: ApiClient["editTutorMessage"] = (id, messageId, body) => this.respond(() => this.lessons.edit(id, messageId, body));
  deleteTutorMessage: ApiClient["deleteTutorMessage"] = (id, messageId) => this.respond(() => this.lessons.deleteMessage(id, messageId));
  clearLessonHistory: ApiClient["clearLessonHistory"] = (id) => this.respond(() => this.lessons.clearHistory(id));

  // Learn needs the real server and a real model: by default the mock never invents an answer (Sarvam reads as
  // turned off). The "ai-ready" scenario answers with visibly invented text (mock-ai.ts).
  getLearn: ApiClient["getLearn"] = (itemId) => this.respond(() => this.ai.getLearn(this.entry(itemId)));
  askLearn: ApiClient["askLearn"] = (itemId, text, onEvent, signal) => this.respond(() => this.ai.askLearn(this.entry(itemId), text, onEvent, signal));
  followLearnAnswer: ApiClient["followLearnAnswer"] = (answerId, onEvent, signal) => this.respond(() => this.ai.followLearn(answerId, onEvent, signal));
  continueLearn: ApiClient["continueLearn"] = (answerId, onEvent, signal) => this.respond(() => this.ai.continueLearn(answerId, onEvent, signal));
  stopLearnAnswer: ApiClient["stopLearnAnswer"] = (answerId) => this.respond(() => this.ai.stopLearn(answerId));
  clearLearn: ApiClient["clearLearn"] = (itemId) => this.respond(() => this.ai.clearLearn(itemId));

  // Ask My Library and connections (S5): invented answers only in the AI scenarios; reading connections is free.
  getAsk: ApiClient["getAsk"] = () => this.respond(() => this.ai.askHome());
  getAskConversation: ApiClient["getAskConversation"] = (id) => this.respond(() => this.ai.askConversation(id));
  askLibrary: ApiClient["askLibrary"] = (body, onEvent, signal) => this.respond(() => this.ai.askLibrary(body, onEvent, signal));
  followAskAnswer: ApiClient["followAskAnswer"] = (answerId, onEvent, signal) => this.respond(() => this.ai.followAsk(answerId, onEvent, signal));
  continueAsk: ApiClient["continueAsk"] = (answerId, onEvent, signal) => this.respond(() => this.ai.continueAsk(answerId, onEvent, signal));
  stopAskAnswer: ApiClient["stopAskAnswer"] = (answerId) => this.respond(() => this.ai.stopAsk(answerId));
  deleteAskConversation: ApiClient["deleteAskConversation"] = (id) => this.respond(() => this.ai.deleteAsk(id));
  getItemConnections: ApiClient["getItemConnections"] = (itemId) => this.respond(() => this.ai.connections(this.entry(itemId)));
  classifyConnections: ApiClient["classifyConnections"] = (itemId) => this.respond(() => this.ai.classify(this.entry(itemId)));
  explainConnection: ApiClient["explainConnection"] = (itemId, otherId) => this.respond(() => this.ai.explain(this.entry(itemId), otherId));
  getAiSpending: ApiClient["getAiSpending"] = () => this.respond(() => this.ai.spending());
  setAiLimits: ApiClient["setAiLimits"] = (feature, body, expected) => this.respond(() => this.ai.setLimits(feature, body, expected));

  // The library map needs the local server (embeddings run there); mock mode reports it as unavailable, except
  // "map-ready", which has a small invented map so Home search (S2) can be exercised.
  private unavailable = <T,>(): Promise<T> => this.respond(() => Promise.reject(new ApiError("library_map_unavailable")));
  private get mapReady() { return this.scenario === "map-ready"; }
  getLibraryMap: ApiClient["getLibraryMap"] = () => this.mapReady ? this.respond(() => this.ai.libraryMap()) : this.unavailable();
  getMapStatus: ApiClient["getMapStatus"] = () => this.mapReady ? this.respond(() => this.ai.mapStatus()) : this.unavailable();
  searchMap: ApiClient["searchMap"] = (q) => this.mapReady
    ? this.respond(() => this.ai.searchMap(q, this.research.listResearch().sessions[0]?.id ?? null)) : this.unavailable();
  getMapNode: ApiClient["getMapNode"] = () => this.unavailable();
  getMapReview: ApiClient["getMapReview"] = () => this.unavailable();
  organizeLibrary: ApiClient["organizeLibrary"] = () => this.unavailable();
  decideWithSarvam: ApiClient["decideWithSarvam"] = () => this.unavailable();
  cancelMapJob: ApiClient["cancelMapJob"] = () => this.unavailable();
  createMapNode: ApiClient["createMapNode"] = () => this.unavailable();
  updateMapNode: ApiClient["updateMapNode"] = () => this.unavailable();
  archiveMapNode: ApiClient["archiveMapNode"] = () => this.unavailable();
  getItemPlacements: ApiClient["getItemPlacements"] = () => this.unavailable();
  setItemPlacement: ApiClient["setItemPlacement"] = () => this.unavailable();

  // GitHub Stars needs the local server and a token: mock mode never invents repositories.
  getGitHubStatus: ApiClient["getGitHubStatus"] = () => this.respond(() => Promise.reject(new ApiError("github_unavailable")));
  syncGitHub: ApiClient["syncGitHub"] = () => this.respond(() => Promise.reject(new ApiError("github_unavailable")));
  getGitHubRepo: ApiClient["getGitHubRepo"] = () => this.respond(() => Promise.reject(new ApiError("not_found")));
  listGitHubRepos: ApiClient["listGitHubRepos"] = () => this.respond(() => Promise.reject(new ApiError("github_unavailable")));

  getMemorySettings = () => this.respond(() => this.lessons.getMemorySettings());
  setMemorySettings: ApiClient["setMemorySettings"] = (body, expected) => this.respond(() => this.lessons.setMemorySettings(body, expected));
  listMemory = () => this.respond(() => this.lessons.listMemory());
  updateMemory: ApiClient["updateMemory"] = (id, action, expected, text) => this.respond(() => this.lessons.updateMemory(id, action, expected, text));
  deleteMemory: ApiClient["deleteMemory"] = (id) => this.respond(() => this.lessons.deleteMemory(id));
  clearMemory: ApiClient["clearMemory"] = (confirmation) => this.respond(() => this.lessons.clearMemory(confirmation));

  // ---- Phase 3 M5/M6 research and S6 investigations (state lives in MockResearch) ----

  listResearch: ApiClient["listResearch"] = (anchorItemId) => this.respond(() => this.research.listResearch(anchorItemId));
  suggestResearchSources: ApiClient["suggestResearchSources"] = (id) => this.respond(() => this.research.suggest(id));
  writeResearchReport: ApiClient["writeResearchReport"] = (id) => this.respond(() => this.research.writeReport(id));
  startInvestigation: ApiClient["startInvestigation"] = (id, body) => this.respond(() => this.research.startInvestigation(id, body));
  stopInvestigation: ApiClient["stopInvestigation"] = (id, runId) => this.respond(() => this.research.stopInvestigation(id, runId));
  reviewInvestigation: ApiClient["reviewInvestigation"] = (id, runId, body) => this.respond(() => this.research.reviewInvestigation(id, runId, body));
  createResearch: ApiClient["createResearch"] = (body) => this.respond(() => this.research.createResearch(body));
  getResearch: ApiClient["getResearch"] = (id) => this.respond(() => this.research.getResearch(id, true));
  updateResearchQuestion: ApiClient["updateResearchQuestion"] = (id, question, expected) => this.respond(() => this.research.updateQuestion(id, question, expected));
  closeResearch: ApiClient["closeResearch"] = (id) => this.respond(() => this.research.closeResearch(id));
  deleteResearch: ApiClient["deleteResearch"] = (id) => this.respond(() => this.research.deleteResearch(id));
  addResearchResource: ApiClient["addResearchResource"] = (id, body) => this.respond(() => this.research.addResource(id, body));
  setResearchPermissions: ApiClient["setResearchPermissions"] = (id, body, expected) => this.respond(() => this.research.setPermissions(id, body, expected));
  fetchResearch: ApiClient["fetchResearch"] = (id, resourceIds) => this.respond(() => this.research.fetch(id, resourceIds));
  getResearchEvidence: ApiClient["getResearchEvidence"] = (id, evidenceId) => this.respond(() => this.research.evidence(id, evidenceId));
  deleteResearchEvidence: ApiClient["deleteResearchEvidence"] = (id, evidenceId) => this.respond(() => this.research.deleteEvidence(id, evidenceId));
  listResearchAssessments: ApiClient["listResearchAssessments"] = (id) => this.respond(() => this.research.assessments(id));
  assessResearchClaim: ApiClient["assessResearchClaim"] = (id, body) => this.respond(() => this.research.assess(id, body));
  getResearchReport: ApiClient["getResearchReport"] = (id) => this.respond(() => this.research.report(id));
  saveResearchReport: ApiClient["saveResearchReport"] = (id, body, expected) => this.respond(() => this.research.saveReport(id, body, expected));
  reviewResearchReport: ApiClient["reviewResearchReport"] = (id, versionId, body) => this.respond(() => this.research.review(id, versionId, body));

  // ---- knowledge graph, discoveries, learning path (D-78; state lives in MockGraph) ----

  getKnowledgeGraph: ApiClient["getKnowledgeGraph"] = (limit) => this.respond(() => this.graph.overview(limit));
  getConcept: ApiClient["getConcept"] = (id) => this.respond(() => this.graph.concept(id));
  getItemConcepts: ApiClient["getItemConcepts"] = (itemId) => this.respond(() => this.graph.itemConcepts(this.entry(itemId)));
  setGraphFeedback: ApiClient["setGraphFeedback"] = (body) => this.respond(() => this.graph.feedback(body));
  listDiscoveries: ApiClient["listDiscoveries"] = () => this.respond(() => this.graph.listDiscoveries());
  updateDiscovery: ApiClient["updateDiscovery"] = (id, state) => this.respond(() => this.graph.updateDiscovery(id, state));
  getLearningPath: ApiClient["getLearningPath"] = () => this.respond(() => this.graph.learningPath());
  setConceptProgress: ApiClient["setConceptProgress"] = (id, status) => this.respond(() => this.graph.setProgress(id, status));
  correctRecommendation: ApiClient["correctRecommendation"] = (id, action) => this.respond(() => this.graph.correct(id, action));
  listSuggestions: ApiClient["listSuggestions"] = (conceptId) => this.respond(() => this.graph.listSuggestions(conceptId));
  // One invented "Sarvam" call: refused like the server when Sarvam is not set up, failing in "ai-failing".
  generateSuggestions: ApiClient["generateSuggestions"] = (conceptId) => this.respond(() => this.graph.generateSuggestions(conceptId, () => {
    this.ai.requireReady();
    if (this.scenario === "ai-failing") throw new ApiError("ai_provider_failed", 502);
    this.ai.charge("learn", 60_000);
  }));
  getCitationChecks: ApiClient["getCitationChecks"] = (feature, messageId) => this.respond(() => this.ai.citationChecks(feature, messageId));
  getWebSearchStatus: ApiClient["getWebSearchStatus"] = () => this.respond(() => this.graph.webSearch());
  getConceptPairEvidence: ApiClient["getConceptPairEvidence"] = (a, b) => this.respond(() => this.graph.pairEvidence(a, b));
  getConceptExplanation: ApiClient["getConceptExplanation"] = (id) => this.respond(() => ({ explanation: this.graph.conceptExplanation(id) }));
  // Explanations: one invented "Sarvam" call each (refused when Sarvam is not set up), charged like the server.
  explainConcept: ApiClient["explainConcept"] = (id) => this.respond(() => this.graph.explainConcept(id, () => {
    this.ai.requireReady();
    if (this.scenario === "ai-failing") throw new ApiError("ai_provider_failed", 502);
    this.ai.charge("learn", 30_000);
  }));
  getPairExplanation: ApiClient["getPairExplanation"] = (a, b) => this.respond(() => ({ explanation: this.graph.pairExplanation(a, b) }));
  explainPair: ApiClient["explainPair"] = (a, b) => this.respond(() => this.graph.explainPair(a, b, () => {
    this.ai.requireReady();
    if (this.scenario === "ai-failing") throw new ApiError("ai_provider_failed", 502);
    this.ai.charge("connections", 30_000);
  }));

  private filtered(query: ListQuery): ItemSummary[] {
    const origin = query.label_origin ?? undefined;
    const topicKey = query.topic ? query.topic.normalize("NFC").split(/\s+/).filter(Boolean).join(" ").toLowerCase() : null;
    const summaries = [...this.entries.values()].map(this.summary).filter((s) => {
      const { intent, categories, topics } = s.labels;
      return (query.include_removed || !s.removed) &&
        (!query.workflow || s.workflow_state === query.workflow) &&
        (!query.intent || (query.intent === "unset" ? intent === null : intent?.value === query.intent && (!origin || intent.origin === origin))) &&
        (!query.category ? !origin || (query.intent && query.intent !== "unset")
          || [intent, ...categories, ...topics].some((label) => label?.origin === origin)
          : categories.some((c) => c.id === query.category && (!origin || c.origin === origin))) &&
        (!query.body_state || s.body_state === query.body_state) &&
        (query.has_conflict === undefined || query.has_conflict === null || (s.conflict_count > 0) === query.has_conflict) &&
        (!topicKey || topics.some((t) => t.name.toLowerCase() === topicKey));
    });
    return this.sorted(summaries, query.sort ?? "imported_desc");
  }

  private sorted(summaries: ItemSummary[], sort: NonNullable<ListQuery["sort"]>): ItemSummary[] {
    const key = sort === "published_desc"
      ? (s: ItemSummary) => s.published_at ?? ""
      : (s: ItemSummary) => s.imported_at;
    return summaries.sort((a, b) => {
      const ka = key(a), kb = key(b);
      if (ka !== kb) return ka === "" ? 1 : kb === "" ? -1 : ka < kb ? 1 : -1;   // newest first, unknown dates last
      return a.id < b.id ? -1 : 1;
    });
  }

  private page(summaries: ItemSummary[], query: Pick<ListQuery, "cursor" | "limit">): ItemPage {
    const limit = Math.min(Math.max(query.limit ?? 25, 1), 50);
    const offset = query.cursor?.startsWith("m:") ? Number.parseInt(query.cursor.slice(2), 10) || 0 : 0;
    const items = summaries.slice(offset, offset + limit);
    const next = offset + limit < summaries.length ? `m:${offset + limit}` : null;
    return { items: structuredClone(items), total: summaries.length, next_cursor: next };
  }
}

function excerpt(text: string): string {
  const collapsed = text.split(/\s+/).filter(Boolean).join(" ");
  return collapsed.length <= 280 ? collapsed : `${collapsed.slice(0, 279).trimEnd()}…`;
}
