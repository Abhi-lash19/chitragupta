// The one narrow interface every component depends on (plan section 4, O10).
import type {
  Annotation, AnnotationUpdate, Batch, BatchAction, BatchList, BatchRequest, CardList, CategoryList, CategoryState,
  CategoryUpdate, Coverage, CurrentRevisionRequest, Dashboard, ErasurePreview, ErasureRequest, ErasureResult, ErrorCode,
  Health, ImportPreview, ImportRun, ImportRunDetail, ImportRunPage, ItemDetail, ItemPage, KnowledgeCard, LearningRun,
  ListQuery, Policy, PolicyState, PolicyUpdate, Provenance, ReconcileResult, RelatedList, RemovalState, RevisionDetail,
  RevisionList, SearchQuery, SessionRequest, SessionState, Topic, TopicDeleteResult, TopicItemPage, TopicMergeResult,
  TopicPage, AuthoredSection, Lesson, LessonDepth, LessonList, MemoryAction, MemoryList, MemorySettings, MemorySettingsUpdate,
  MemoryUpdateResult, ProgressUpdate, QueuedRun, SourceSelection, TurnAccepted, TutorAction, TutorMessageList,
  Adopted, Assessment, AssessmentCreate, AssessmentList, Brainstorm, BrainstormBody, BrainstormCreate, BrainstormList, ConnectionList,
  DraftCreate, DraftKind, DraftList, DraftRun, FetchResults, PermissionUpdate, Plan, PlanAction, PlanBody, PlanCreate,
  PlanList, PlanVersion, Report, ReportReviewIn, ResearchCreate, ResearchEvidence, ResearchList, ResearchResource,
  ResearchSession, ResourceCreate, StepStatus, LearnConversation, LearnEvent,
  ArchiveResult, ItemPlacements, LibraryMap, MapSearch, MapSort, MapStatus, NodeCreate, NodePage, NodeUpdate, NodeView,
  PlacementAction, ReviewPage, GitHubRepo, GitHubStatus,
  AiFeature, AskConversation, AskEvent, AskHome, AskQuestion, Connections, FeatureSpending, InvestigationReview,
  InvestigationStart, LimitsUpdate, Spending,
} from "./types";

export interface ApiClient {
  health(): Promise<Health>;
  getSession(): Promise<SessionState>;
  /** Exchanges the one-time launch token printed by `chitragupta serve` (O1). */
  createSession(body: SessionRequest): Promise<SessionState>;
  deleteSession(): Promise<void>;
  listItems(query: ListQuery): Promise<ItemPage>;
  searchItems(query: SearchQuery): Promise<ItemPage>;
  getItem(id: string): Promise<ItemDetail>;
  listRevisions(id: string): Promise<RevisionList>;
  getRevision(id: string, revisionId: string): Promise<RevisionDetail>;
  getProvenance(id: string): Promise<Provenance>;
  updateAnnotation(id: string, body: AnnotationUpdate, expectedVersion: number): Promise<Annotation>;
  selectCurrentRevision(id: string, body: CurrentRevisionRequest): Promise<ItemDetail>;
  setRemoved(id: string, removed: boolean): Promise<RemovalState>;
  previewImport(file: Blob): Promise<ImportPreview>;
  commitImport(file: Blob, expectedDigest: string, allowPartial: boolean): Promise<ImportRun>;
  listImports(cursor?: string): Promise<ImportRunPage>;
  getImport(runId: string, cursor?: string): Promise<ImportRunDetail>;
  previewErasure(): Promise<ErasurePreview>;
  eraseLibrary(body: ErasureRequest): Promise<ErasureResult>;

  // Phase 3 M1: routine learning. Mutations only record policy or queue work; nothing here runs a provider.
  getLearningCoverage(): Promise<Coverage>;
  getLearningPolicy(): Promise<PolicyState>;
  /** `expectedVersion` is the latest policy version, or 0 when none exists. */
  setLearningPolicy(body: PolicyUpdate, expectedVersion: number): Promise<Policy>;
  revokeLearningPolicy(expectedVersion: number): Promise<Policy>;
  reconcileLearning(limit: number): Promise<ReconcileResult>;
  listLearningBatches(): Promise<BatchList>;
  createLearningBatch(body: BatchRequest): Promise<Batch>;
  getLearningBatch(id: string): Promise<Batch>;
  controlLearningBatch(id: string, action: BatchAction): Promise<Batch>;
  listCards(itemId: string): Promise<CardList>;
  getCard(itemId: string, cardId: string): Promise<KnowledgeCard>;
  /** Explicit regeneration; a fresh `clientOperationId` per user action makes a retry idempotent. */
  regenerateCard(itemId: string, clientOperationId: string): Promise<LearningRun>;

  // Phase 3 M2: organization and discovery. Topic and category edits are versioned (If-Match).
  listCategories(): Promise<CategoryList>;
  listTopics(after?: string): Promise<TopicPage>;
  createTopic(name: string): Promise<Topic>;
  renameTopic(id: string, name: string, expectedVersion: number): Promise<Topic>;
  mergeTopic(id: string, targetId: string, expectedVersion: number, preview: boolean): Promise<TopicMergeResult>;
  deleteTopic(id: string, expectedVersion: number, preview: boolean): Promise<TopicDeleteResult>;
  listTopicItems(id: string, cursor?: string): Promise<TopicItemPage>;
  getDashboard(): Promise<Dashboard>;
  listRelatedItems(itemId: string): Promise<RelatedList>;
  /** `expectedVersion` is the item's annotation version. */
  setItemCategories(itemId: string, body: CategoryUpdate, expectedVersion: number): Promise<CategoryState>;

  // Phase 3 M3: lessons from explicitly selected sources. Generation and answers are only queued here.
  createLesson(body: { title: string; objective: string; depth: LessonDepth; sources: SourceSelection[]; client_operation_id: string }): Promise<Lesson>;
  listLessons(): Promise<LessonList>;
  getLesson(id: string): Promise<Lesson>;
  getLessonVersion(id: string, versionId: string): Promise<Lesson>;
  /** Queues a generated version; it never replaces a user-authored current version. */
  regenerateLesson(id: string, clientOperationId: string): Promise<QueuedRun>;
  /** Appends a user-attributed version; `expectedVersion` is the lesson's `version`. */
  authorLessonVersion(id: string, sections: AuthoredSection[], expectedVersion: number): Promise<Lesson>;
  /** `expectedVersion` is the section's progress version, or 0 when none exists. */
  setLessonProgress(id: string, body: ProgressUpdate, expectedVersion: number): Promise<Lesson>;
  deleteLesson(id: string): Promise<void>;
  listTutorMessages(id: string): Promise<TutorMessageList>;
  /** Repeating a turn key returns the same turn; it never adds another. */
  askTutor(id: string, body: { turn_key: string; action: TutorAction; text: string }): Promise<TurnAccepted>;
  editTutorMessage(id: string, messageId: string, body: { turn_key: string; text: string }): Promise<TurnAccepted>;
  deleteTutorMessage(id: string, messageId: string): Promise<void>;
  clearLessonHistory(id: string): Promise<void>;

  // Phase 3 M4: personal memory. Settings and entries are versioned (If-Match).
  getMemorySettings(): Promise<MemorySettings>;
  setMemorySettings(body: MemorySettingsUpdate, expectedVersion: number): Promise<MemorySettings>;
  listMemory(): Promise<MemoryList>;
  updateMemory(id: string, action: MemoryAction, expectedVersion: number, text?: string): Promise<MemoryUpdateResult>;
  deleteMemory(id: string): Promise<void>;
  clearMemory(confirmation: string): Promise<void>;

  // Phase 3 M5/M6: research sessions. Nothing is disclosed or fetched without an exact, active permission.
  /** With `anchorItemId`: only the research started from that saved post or repository. */
  listResearch(anchorItemId?: string): Promise<ResearchList>;
  createResearch(body: ResearchCreate): Promise<ResearchSession>;
  getResearch(id: string): Promise<ResearchSession>;
  /** `expectedVersion` is the session's `question_version`. */
  updateResearchQuestion(id: string, question: string, expectedVersion: number): Promise<ResearchSession>;
  closeResearch(id: string): Promise<ResearchSession>;
  deleteResearch(id: string): Promise<void>;
  addResearchResource(id: string, body: ResourceCreate): Promise<ResearchResource>;
  /** Grants exactly the listed pairs and/or revokes permission ids; `expectedVersion` is `permission_version`. */
  setResearchPermissions(id: string, body: PermissionUpdate, expectedVersion: number): Promise<ResearchSession>;
  fetchResearch(id: string, resourceIds: string[]): Promise<FetchResults>;
  getResearchEvidence(id: string, evidenceId: string): Promise<ResearchEvidence>;
  deleteResearchEvidence(id: string, evidenceId: string): Promise<void>;
  listResearchAssessments(id: string): Promise<AssessmentList>;
  assessResearchClaim(id: string, body: AssessmentCreate): Promise<Assessment>;
  getResearchReport(id: string): Promise<Report>;
  /** `expectedNumber` is the latest report version number, or 0 when none exists. */
  saveResearchReport(id: string, body: string, expectedNumber: number): Promise<Report>;
  reviewResearchReport(id: string, versionId: string, body: ReportReviewIn): Promise<Report>;
  /** Research with Sarvam (D-75): each starts one background step and returns the session; poll `getResearch`. */
  suggestResearchSources(id: string): Promise<ResearchSession>;
  writeResearchReport(id: string): Promise<ResearchSession>;

  // Phase 3 M7: speculative brainstorms, tracked plans (steps are never performed) and connections.
  createBrainstorm(body: BrainstormCreate): Promise<Brainstorm>;
  listBrainstorms(): Promise<BrainstormList>;
  getBrainstorm(id: string): Promise<Brainstorm>;
  /** `expectedNumber` is the latest brainstorm version number, or 0 when none exists. */
  addBrainstormVersion(id: string, body: BrainstormBody, expectedNumber: number): Promise<Brainstorm>;
  deleteBrainstorm(id: string): Promise<void>;
  listPlans(): Promise<PlanList>;
  createPlan(body: PlanCreate): Promise<Plan>;
  getPlan(id: string): Promise<Plan>;
  /** Edit, reorder or delete steps as a new version; `expectedVersion` is the plan's `version`. */
  updatePlan(id: string, body: PlanBody, expectedVersion: number): Promise<Plan>;
  deletePlan(id: string): Promise<void>;
  setPlanStep(id: string, stepId: string, status: StepStatus, expectedVersion: number): Promise<Plan>;
  controlPlan(id: string, action: PlanAction, expectedVersion: number): Promise<Plan>;
  getPlanVersion(id: string, versionId: string): Promise<PlanVersion>;
  listConnections(): Promise<ConnectionList>;
  dismissConnection(itemA: string, itemB: string): Promise<void>;

  // Model-assisted drafts: queueing only records the request; the owner's CLI worker makes the proposal.
  queueDraft(body: DraftCreate): Promise<DraftRun>;
  listDrafts(kind: DraftKind, parentId: string): Promise<DraftList>;
  /** `expectedVersion` is the parent's current version as the person saw it; a stale one is refused (412). */
  adoptDraft(runId: string, expectedVersion: number): Promise<Adopted>;
  dismissDraft(runId: string): Promise<void>;
  cancelDraft(runId: string): Promise<DraftRun>;

  // Learn: the server answers each question with a real model, in-process (no worker command).
  getLearn(itemId: string): Promise<LearnConversation>;
  /**
   * Asks one question and streams its answer to `onEvent` (`started`, `delta`, `ping`, `done`). Rejects with
   * an ApiError when the server refuses before anything is sent. Resolves `true` once `done` arrived, or
   * `false` when the connection ended first; the answer continues on the server and can be followed again.
   */
  askLearn(itemId: string, text: string, onEvent: (event: LearnEvent) => void, signal?: AbortSignal): Promise<boolean>;
  /** `signal` closes only this page's stream (for example on navigation); the server keeps answering. */
  followLearnAnswer(answerId: string, onEvent: (event: LearnEvent) => void, signal?: AbortSignal): Promise<boolean>;
  /** Extends the conversation's last unfinished answer in place, streaming only the new text. */
  continueLearn(answerId: string, onEvent: (event: LearnEvent) => void, signal?: AbortSignal): Promise<boolean>;
  stopLearnAnswer(answerId: string): Promise<void>;
  clearLearn(itemId: string): Promise<void>;

  // Library map (topic-first Home). Organizing runs on the server in the background (no worker command);
  // Sarvam decides review posts only when the owner starts a capped job.
  getLibraryMap(): Promise<LibraryMap>;
  getMapStatus(): Promise<MapStatus>;
  searchMap(q: string): Promise<MapSearch>;
  getMapNode(id: string, sort: MapSort, cursor?: string): Promise<NodePage>;
  getMapReview(status: "review" | "unsorted", cursor?: string): Promise<ReviewPage>;
  organizeLibrary(): Promise<MapStatus>;
  decideWithSarvam(itemLimit: number, maxMicros: number): Promise<MapStatus>;
  cancelMapJob(jobId: string): Promise<MapStatus>;
  createMapNode(body: NodeCreate): Promise<NodeView>;
  /** `expectedVersion` is the node's `version`. */
  updateMapNode(id: string, body: NodeUpdate, expectedVersion: number): Promise<NodeView>;
  archiveMapNode(id: string, expectedVersion: number): Promise<ArchiveResult>;
  getItemPlacements(itemId: string): Promise<ItemPlacements>;
  setItemPlacement(itemId: string, nodeId: string, action: PlacementAction): Promise<ItemPlacements>;

  // GitHub Stars: synced on the server (automatically and on Sync now); repositories are library items.
  getGitHubStatus(): Promise<GitHubStatus>;
  syncGitHub(): Promise<GitHubStatus>;
  getGitHubRepo(itemId: string): Promise<GitHubRepo>;

  // Ask My Library (S5): one question across everything saved, answered on the server and streamed like Learn.
  getAsk(): Promise<AskHome>;
  getAskConversation(id: string): Promise<AskConversation>;
  /** The first event carries the conversation id (a new one when `conversation_id` is absent). */
  askLibrary(body: AskQuestion, onEvent: (event: AskEvent) => void, signal?: AbortSignal): Promise<boolean>;
  followAskAnswer(answerId: string, onEvent: (event: AskEvent) => void, signal?: AbortSignal): Promise<boolean>;
  continueAsk(answerId: string, onEvent: (event: AskEvent) => void, signal?: AbortSignal): Promise<boolean>;
  stopAskAnswer(answerId: string): Promise<void>;
  deleteAskConversation(id: string): Promise<void>;
  /** Reading connections is free; typing and explaining them are owner actions charged to the allowance. */
  getItemConnections(itemId: string): Promise<Connections>;
  classifyConnections(itemId: string): Promise<Connections>;
  explainConnection(itemId: string, otherId: string): Promise<Connections>;

  // Research this (S6): one approval for a bounded investigation; progress is read from `getResearch`.
  startInvestigation(sessionId: string, body: InvestigationStart): Promise<ResearchSession>;
  stopInvestigation(sessionId: string, runId: string): Promise<ResearchSession>;
  reviewInvestigation(sessionId: string, runId: string, body: InvestigationReview): Promise<ResearchSession>;

  // AI spending: the shared allowance and owner-set limits per feature; `expectedVersion` is the feature's `version`.
  getAiSpending(): Promise<Spending>;
  setAiLimits(feature: AiFeature, body: LimitsUpdate, expectedVersion: number): Promise<FeatureSpending>;
}

const STATUS: Partial<Record<ErrorCode, number>> = {
  unauthenticated: 401, csrf_failed: 403, origin_rejected: 403, not_found: 404, version_mismatch: 412,
  revision_changed: 409, upload_changed: 409, import_in_progress: 409, payload_too_large: 413,
  rate_limited: 429, database_unavailable: 503, migration_required: 503, internal_error: 500,
  policy_required: 409, provider_not_verified: 409, budget_exhausted: 409, idempotency_conflict: 409,
  invalid_state: 409, operation_uncertain: 409, stale_input: 409, topic_exists: 409, permission_required: 403,
  context_too_large: 422, session_closed: 409, research_fetch_disabled: 409, too_many_resources: 409,
  resource_not_in_item: 422, url_invalid: 422, url_port_refused: 422, citation_mismatch: 422,
  research_ai_unavailable: 409, run_in_progress: 409, too_many_runs: 429, no_shareable_evidence: 409,
  learn_disabled: 409, learn_key_missing: 409, learn_retention_unconfirmed: 409, learn_key_file_invalid: 409,
  answer_in_progress: 409, library_map_unavailable: 409, embeddings_unavailable: 409, embedding_model_missing: 409,
  embedding_model_mismatch: 409, github_unavailable: 409, github_token_missing: 409, github_token_file_invalid: 409,
  learn_training_unconfirmed: 409, feature_budget_exhausted: 409, run_budget_exhausted: 409, nothing_relevant: 409,
  search_unavailable: 409, ai_provider_failed: 502,
};

export class ApiError extends Error {
  readonly code: ErrorCode;
  readonly status: number;

  constructor(code: ErrorCode, status?: number) {
    super(code);
    this.name = "ApiError";
    this.code = code;
    this.status = status ?? STATUS[code] ?? 400;
  }
}

export const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;
