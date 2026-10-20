// The one narrow interface every component depends on (plan section 4, O10).
import type {
  Annotation, AnnotationUpdate, CurrentRevisionRequest, ErasurePreview, ErasureRequest, ErasureResult,
  ErrorCode, Health, ImportPreview, ImportRun, ImportRunDetail, ImportRunPage, ItemDetail, ItemPage,
  ListQuery, Provenance, RemovalState, RevisionDetail, RevisionList, SearchQuery, SessionRequest, SessionState,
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
}

const STATUS: Partial<Record<ErrorCode, number>> = {
  unauthenticated: 401, csrf_failed: 403, origin_rejected: 403, not_found: 404, version_mismatch: 412,
  revision_changed: 409, upload_changed: 409, import_in_progress: 409, payload_too_large: 413,
  rate_limited: 429, database_unavailable: 503, migration_required: 503, internal_error: 500,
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
