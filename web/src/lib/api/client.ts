// The one narrow interface every component depends on (plan section 4, O10).
import type {
  Annotation, AnnotationUpdate, Batch, BatchAction, BatchList, BatchRequest, CardList, CategoryList, CategoryState,
  CategoryUpdate, Coverage, CurrentRevisionRequest, Dashboard, ErasurePreview, ErasureRequest, ErasureResult, ErrorCode,
  Health, ImportPreview, ImportRun, ImportRunDetail, ImportRunPage, ItemDetail, ItemPage, KnowledgeCard, LearningRun,
  ListQuery, Policy, PolicyState, PolicyUpdate, Provenance, ReconcileResult, RelatedList, RemovalState, RevisionDetail,
  RevisionList, SearchQuery, SessionRequest, SessionState, Topic, TopicDeleteResult, TopicItemPage, TopicMergeResult,
  TopicPage, AuthoredSection, Lesson, LessonDepth, LessonList, MemoryAction, MemoryList, MemorySettings, MemorySettingsUpdate,
  MemoryUpdateResult, ProgressUpdate, QueuedRun, SourceSelection, TurnAccepted, TutorAction, TutorMessageList,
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
}

const STATUS: Partial<Record<ErrorCode, number>> = {
  unauthenticated: 401, csrf_failed: 403, origin_rejected: 403, not_found: 404, version_mismatch: 412,
  revision_changed: 409, upload_changed: 409, import_in_progress: 409, payload_too_large: 413,
  rate_limited: 429, database_unavailable: 503, migration_required: 503, internal_error: 500,
  policy_required: 409, provider_not_verified: 409, budget_exhausted: 409, idempotency_conflict: 409,
  invalid_state: 409, operation_uncertain: 409, stale_input: 409, topic_exists: 409, permission_required: 403,
  context_too_large: 422,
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
