// Deterministic in-memory ApiClient over synthetic-620 (O10). Development and tests only.
// No network, no browser storage, no SQL/ingestion/authorization logic; state resets on reload.
import { ApiClient, ApiError } from "@/lib/api/client";
import type {
  Annotation, ImportRun, ImportRunPage, ItemDetail, ItemPage, ItemSummary, ListQuery, Provenance,
  RevisionDetail, RevisionSummary, SearchQuery,
} from "@/lib/api/types";
import { FAILING, fixedPreview, type Scenario } from "./scenarios";

export interface MockEntry {
  summary: ItemSummary;
  detail: ItemDetail;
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

export class MockApiClient implements ApiClient {
  private readonly entries: Map<string, MockEntry>;
  private readonly runs: ImportRun[];
  private polls = 0;
  private unlocked = false;
  private ended = false;

  constructor(private readonly dataset: MockDataset, private readonly scenario: Scenario = "default") {
    const items = scenario === "empty" ? [] : dataset.items;
    this.entries = new Map(items.map((entry) => [entry.detail.id, structuredClone(entry)]));
    this.runs = scenario === "empty" ? [] : structuredClone(dataset.import_runs);
  }

  private async respond<T>(value: () => T): Promise<T> {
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

  health = () => this.respond(() => ({ status: "ok" as const }));

  getSession = () =>
    this.respond(() => ({ authenticated: true as const, csrf_token: "mock-csrf-token-0000000000000000", expires_at: "2026-10-19T20:00:00Z" }));

  /** Accepts only the invented MOCK_LAUNCH_TOKEN; it never stands in for real authentication. */
  createSession: ApiClient["createSession"] = async (body) => {
    if (this.scenario === "loading") return new Promise(() => undefined);
    if (body.launch_token !== MOCK_LAUNCH_TOKEN) throw new ApiError("unauthenticated");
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
        const haystack = [d.text, d.author_label, d.author_handle, d.annotation.user_title, d.annotation.topics.join(" ")]
          .filter(Boolean).join(" ").toLocaleLowerCase("en-US");
        return terms.every((term) => haystack.includes(term));
      });
      return this.page(matches.slice(0, SEARCH_CAP), query);
    });

  getItem = (id: string) => this.respond(() => structuredClone(this.entry(id).detail));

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
      return structuredClone(entry.detail);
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

  private filtered(query: ListQuery): ItemSummary[] {
    const summaries = [...this.entries.values()].map((entry) => entry.summary).filter((s) =>
      (query.include_removed || !s.removed) &&
      (!query.workflow || s.workflow_state === query.workflow) &&
      (!query.intent || (query.intent === "unset" ? s.intent === null : s.intent === query.intent)) &&
      (!query.body_state || s.body_state === query.body_state) &&
      (query.has_conflict === undefined || query.has_conflict === null || (s.conflict_count > 0) === query.has_conflict) &&
      (!query.topic || s.topics.includes(query.topic)));
    const key = query.sort === "published_desc"
      ? (s: ItemSummary) => s.published_at ?? ""
      : (s: ItemSummary) => s.imported_at;
    return summaries.sort((a, b) => {
      const ka = key(a), kb = key(b);
      if (ka !== kb) return ka === "" ? 1 : kb === "" ? -1 : ka < kb ? 1 : -1;   // newest first, unknown dates last
      return a.id < b.id ? -1 : 1;
    });
  }

  private page(summaries: ItemSummary[], query: ListQuery): ItemPage {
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
