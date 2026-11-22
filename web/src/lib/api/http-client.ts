// Same-origin `/api/v1` client (integrated in M5). No caching, no storage, cookies same-origin only.
import { ApiClient, ApiError } from "./client";
import type { ErrorCode, Health, LearnEvent, Lesson, QueuedRun, SessionState } from "./types";

type Method = "GET" | "POST" | "PUT" | "DELETE";

export class HttpApiClient implements ApiClient {
  generateItemBrief: ApiClient["generateItemBrief"] = (id) => this.request("POST", `/items/${id}/brief`);
  getItemBrief: ApiClient["getItemBrief"] = (id) => this.request("GET", `/items/${id}/brief`);
  getKnowledgeNeighborhood: ApiClient["getKnowledgeNeighborhood"] = (id, limit = 5) =>
    this.request("GET", `/knowledge/neighborhood?limit=${limit}${id ? `&item_id=${encodeURIComponent(id)}` : ""}`);
  checkKnowledgeRelation: ApiClient["checkKnowledgeRelation"] = (a, b) =>
    this.request("POST", `/knowledge/relations/${a}/${b}`);
  private csrfToken: string | null = null;

  private async request<T>(method: Method, path: string, init: { body?: BodyInit; json?: unknown; headers?: Record<string, string>; csrf?: boolean } = {}): Promise<T> {
    const headers: Record<string, string> = { Accept: "application/json", ...init.headers };
    if (method !== "GET" && init.csrf !== false) {
      headers["X-CSRF-Token"] = await this.csrf();
    }
    let body = init.body;
    if (init.json !== undefined) {
      headers["Content-Type"] = "application/json";
      body = JSON.stringify(init.json);
    }
    let response: Response;
    try {
      response = await fetch(`/api/v1${path}`, { method, headers, body, cache: "no-store", credentials: "same-origin", redirect: "error" });
    } catch {
      throw new ApiError("database_unavailable", 503);
    }
    if (!response.ok) {
      // A missing or replaced session invalidates the cached CSRF token.
      if (response.status === 401 || response.status === 403) this.csrfToken = null;
      throw new ApiError(await errorCode(response), response.status);
    }
    return (response.status === 204 ? undefined : await response.json()) as T;
  }

  /** NDJSON answer stream: every line is one event; a refusal before streaming is a normal ApiError. */
  private async stream<E extends { type: LearnEvent["type"] }>(method: Method, path: string, json: unknown, onEvent: (event: E) => void, signal?: AbortSignal): Promise<boolean> {
    const headers: Record<string, string> = { Accept: "application/x-ndjson" };
    if (method !== "GET") headers["X-CSRF-Token"] = await this.csrf();
    if (json !== undefined) headers["Content-Type"] = "application/json";
    let response: Response;
    try {
      response = await fetch(`/api/v1${path}`, { method, headers, body: json === undefined ? undefined : JSON.stringify(json),
        cache: "no-store", credentials: "same-origin", redirect: "error", signal });
    } catch {
      if (signal?.aborted) return false;
      throw new ApiError("database_unavailable", 503);
    }
    if (!response.ok || !response.body) {
      if (response.status === 401 || response.status === 403) this.csrfToken = null;
      throw new ApiError(await errorCode(response), response.status);
    }
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let finished = false;
    try {
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        for (let end = buffer.indexOf("\n"); end >= 0; end = buffer.indexOf("\n")) {
          const line = buffer.slice(0, end).trim();
          buffer = buffer.slice(end + 1);
          if (!line) continue;
          const event = JSON.parse(line) as E;
          if (event.type === "done") finished = true;
          onEvent(event);
        }
      }
    } catch {
      // The connection ended early. The answer keeps going on the server; the caller follows it again.
    }
    return finished;
  }

  private async csrf(): Promise<string> {
    if (!this.csrfToken) {
      this.csrfToken = (await this.getSession()).csrf_token;
    }
    return this.csrfToken;
  }

  health = () => this.request<Health>("GET", "/health");
  getSession = () => this.request<SessionState>("GET", "/session");
  // Bootstrap carries no CSRF token (none exists yet); the server still requires an allowed Origin.
  createSession: ApiClient["createSession"] = async (body) => {
    const state = await this.request<SessionState>("POST", "/session", { json: body, csrf: false });
    this.csrfToken = state.csrf_token;
    return state;
  };
  deleteSession: ApiClient["deleteSession"] = async () => {
    await this.request<void>("DELETE", "/session");
    this.csrfToken = null;
  };
  listItems: ApiClient["listItems"] = (query) => this.request("GET", `/items${search(query)}`);
  searchItems: ApiClient["searchItems"] = (query) => this.request("GET", `/search${search(query)}`);
  getItem: ApiClient["getItem"] = (id) => this.request("GET", `/items/${id}`);
  listRevisions: ApiClient["listRevisions"] = (id) => this.request("GET", `/items/${id}/revisions`);
  getRevision: ApiClient["getRevision"] = (id, revisionId) => this.request("GET", `/items/${id}/revisions/${revisionId}`);
  getProvenance: ApiClient["getProvenance"] = (id) => this.request("GET", `/items/${id}/provenance`);
  updateAnnotation: ApiClient["updateAnnotation"] = (id, body, expectedVersion) =>
    this.request("PUT", `/items/${id}/annotation`, { json: body, headers: { "If-Match": String(expectedVersion) } });
  selectCurrentRevision: ApiClient["selectCurrentRevision"] = (id, body) =>
    this.request("POST", `/items/${id}/current-revision`, { json: body });
  setRemoved: ApiClient["setRemoved"] = (id, removed) => this.request(removed ? "POST" : "DELETE", `/items/${id}/removal`);
  previewImport: ApiClient["previewImport"] = (file) =>
    this.request("POST", "/imports/preview", { body: file, headers: { "Content-Type": "application/json" } });
  commitImport: ApiClient["commitImport"] = (file, expectedDigest, allowPartial) =>
    this.request("POST", `/imports${search({ expected_digest: expectedDigest, allow_partial: allowPartial })}`,
      { body: file, headers: { "Content-Type": "application/json" } });
  listImports: ApiClient["listImports"] = (cursor) => this.request("GET", `/imports${search({ cursor })}`);
  getImport: ApiClient["getImport"] = (runId, cursor) => this.request("GET", `/imports/${runId}${search({ cursor })}`);
  previewErasure: ApiClient["previewErasure"] = () => this.request("GET", "/erasure");
  eraseLibrary: ApiClient["eraseLibrary"] = (body) => this.request("POST", "/erasure", { json: body });

  getLearningCoverage: ApiClient["getLearningCoverage"] = () => this.request("GET", "/learning");
  getLearningPolicy: ApiClient["getLearningPolicy"] = () => this.request("GET", "/learning/policy");
  setLearningPolicy: ApiClient["setLearningPolicy"] = (body, expectedVersion) =>
    this.request("PUT", "/learning/policy", { json: body, headers: ifMatch(expectedVersion) });
  revokeLearningPolicy: ApiClient["revokeLearningPolicy"] = (expectedVersion) =>
    this.request("DELETE", "/learning/policy", { headers: ifMatch(expectedVersion) });
  reconcileLearning: ApiClient["reconcileLearning"] = (limit) => this.request("POST", "/learning/reconcile", { json: { limit } });
  listLearningBatches: ApiClient["listLearningBatches"] = () => this.request("GET", "/learning/batches");
  createLearningBatch: ApiClient["createLearningBatch"] = (body) => this.request("POST", "/learning/batches", { json: body });
  getLearningBatch: ApiClient["getLearningBatch"] = (id) => this.request("GET", `/learning/batches/${segment(id)}`);
  controlLearningBatch: ApiClient["controlLearningBatch"] = (id, action) =>
    this.request("POST", `/learning/batches/${segment(id)}/control`, { json: { action } });
  listCards: ApiClient["listCards"] = (itemId) => this.request("GET", `/items/${segment(itemId)}/cards`);
  getCard: ApiClient["getCard"] = (itemId, cardId) => this.request("GET", `/items/${segment(itemId)}/cards/${segment(cardId)}`);
  regenerateCard: ApiClient["regenerateCard"] = (itemId, clientOperationId) =>
    this.request("POST", `/items/${segment(itemId)}/learning`, { json: { client_operation_id: clientOperationId } });

  listCategories: ApiClient["listCategories"] = () => this.request("GET", "/organization/categories");
  listTopics: ApiClient["listTopics"] = (after) => this.request("GET", `/organization/topics${search({ after })}`);
  createTopic: ApiClient["createTopic"] = (name) => this.request("POST", "/organization/topics", { json: { name } });
  renameTopic: ApiClient["renameTopic"] = (id, name, expectedVersion) =>
    this.request("PUT", `/organization/topics/${segment(id)}`, { json: { name }, headers: ifMatch(expectedVersion) });
  mergeTopic: ApiClient["mergeTopic"] = (id, targetId, expectedVersion, preview) =>
    this.request("POST", `/organization/topics/${segment(id)}/merge`, { json: { target_id: targetId, preview }, headers: ifMatch(expectedVersion) });
  deleteTopic: ApiClient["deleteTopic"] = (id, expectedVersion, preview) =>
    this.request("DELETE", `/organization/topics/${segment(id)}${search({ preview: preview || undefined })}`, { headers: ifMatch(expectedVersion) });
  listTopicItems: ApiClient["listTopicItems"] = (id, cursor) => this.request("GET", `/topics/${segment(id)}/items${search({ cursor })}`);
  getDashboard: ApiClient["getDashboard"] = () => this.request("GET", "/dashboard");
  listRelatedItems: ApiClient["listRelatedItems"] = (itemId) => this.request("GET", `/items/${segment(itemId)}/related`);
  setItemCategories: ApiClient["setItemCategories"] = (itemId, body, expectedVersion) =>
    this.request("PUT", `/items/${segment(itemId)}/categories`, { json: body, headers: ifMatch(expectedVersion) });

  createLesson: ApiClient["createLesson"] = (body) => this.request("POST", "/lessons", { json: body });
  listLessons: ApiClient["listLessons"] = () => this.request("GET", "/lessons");
  getLesson: ApiClient["getLesson"] = (id) => this.request("GET", `/lessons/${segment(id)}`);
  getLessonVersion: ApiClient["getLessonVersion"] = (id, versionId) => this.request("GET", `/lessons/${segment(id)}/versions/${segment(versionId)}`);
  regenerateLesson: ApiClient["regenerateLesson"] = async (id, clientOperationId) =>
    (await this.request<{ run: QueuedRun }>("POST", `/lessons/${segment(id)}/versions`, { json: { mode: "regenerate", client_operation_id: clientOperationId } })).run;
  authorLessonVersion: ApiClient["authorLessonVersion"] = async (id, sections, expectedVersion) =>
    (await this.request<{ lesson: Lesson }>("POST", `/lessons/${segment(id)}/versions`, { json: { mode: "authored", expected_version: expectedVersion, sections } })).lesson;
  setLessonProgress: ApiClient["setLessonProgress"] = (id, body, expectedVersion) =>
    this.request("PUT", `/lessons/${segment(id)}/progress`, { json: body, headers: ifMatch(expectedVersion) });
  deleteLesson: ApiClient["deleteLesson"] = (id) => this.request("DELETE", `/lessons/${segment(id)}`);
  listTutorMessages: ApiClient["listTutorMessages"] = (id) => this.request("GET", `/lessons/${segment(id)}/messages`);
  askTutor: ApiClient["askTutor"] = (id, body) => this.request("POST", `/lessons/${segment(id)}/messages`, { json: body });
  editTutorMessage: ApiClient["editTutorMessage"] = (id, messageId, body) =>
    this.request("PUT", `/lessons/${segment(id)}/messages/${segment(messageId)}`, { json: body });
  deleteTutorMessage: ApiClient["deleteTutorMessage"] = (id, messageId) => this.request("DELETE", `/lessons/${segment(id)}/messages/${segment(messageId)}`);
  clearLessonHistory: ApiClient["clearLessonHistory"] = (id) => this.request("DELETE", `/lessons/${segment(id)}/history`);

  getMemorySettings: ApiClient["getMemorySettings"] = () => this.request("GET", "/memory/settings");
  setMemorySettings: ApiClient["setMemorySettings"] = (body, expectedVersion) =>
    this.request("PUT", "/memory/settings", { json: body, headers: ifMatch(expectedVersion) });
  listMemory: ApiClient["listMemory"] = () => this.request("GET", "/memory");
  updateMemory: ApiClient["updateMemory"] = (id, action, expectedVersion, text) =>
    this.request("PUT", `/memory/${segment(id)}`, { json: text === undefined ? { action } : { action, text }, headers: ifMatch(expectedVersion) });
  deleteMemory: ApiClient["deleteMemory"] = (id) => this.request("DELETE", `/memory/${segment(id)}`);
  clearMemory: ApiClient["clearMemory"] = (confirmation) => this.request("POST", "/memory/clear", { json: { confirmation } });

  listResearch: ApiClient["listResearch"] = (anchorItemId) =>
    this.request("GET", anchorItemId ? `/research?anchor_item_id=${encodeURIComponent(anchorItemId)}` : "/research");
  createResearch: ApiClient["createResearch"] = (body) => this.request("POST", "/research", { json: body });
  getResearch: ApiClient["getResearch"] = (id) => this.request("GET", `/research/${segment(id)}`);
  updateResearchQuestion: ApiClient["updateResearchQuestion"] = (id, question, expectedVersion) =>
    this.request("PUT", `/research/${segment(id)}`, { json: { question }, headers: ifMatch(expectedVersion) });
  closeResearch: ApiClient["closeResearch"] = (id) => this.request("POST", `/research/${segment(id)}/close`);
  deleteResearch: ApiClient["deleteResearch"] = (id) => this.request("DELETE", `/research/${segment(id)}`);
  addResearchResource: ApiClient["addResearchResource"] = (id, body) => this.request("POST", `/research/${segment(id)}/resources`, { json: body });
  setResearchPermissions: ApiClient["setResearchPermissions"] = (id, body, expectedVersion) =>
    this.request("PUT", `/research/${segment(id)}/permissions`, { json: body, headers: ifMatch(expectedVersion) });
  fetchResearch: ApiClient["fetchResearch"] = (id, resourceIds) =>
    this.request("POST", `/research/${segment(id)}/fetches`, { json: { resource_ids: resourceIds } });
  getResearchEvidence: ApiClient["getResearchEvidence"] = (id, evidenceId) =>
    this.request("GET", `/research/${segment(id)}/evidence/${segment(evidenceId)}`);
  deleteResearchEvidence: ApiClient["deleteResearchEvidence"] = (id, evidenceId) =>
    this.request("DELETE", `/research/${segment(id)}/evidence/${segment(evidenceId)}`);
  listResearchAssessments: ApiClient["listResearchAssessments"] = (id) => this.request("GET", `/research/${segment(id)}/assessments`);
  assessResearchClaim: ApiClient["assessResearchClaim"] = (id, body) => this.request("POST", `/research/${segment(id)}/assessments`, { json: body });
  getResearchReport: ApiClient["getResearchReport"] = (id) => this.request("GET", `/research/${segment(id)}/report`);
  saveResearchReport: ApiClient["saveResearchReport"] = (id, body, expectedNumber) =>
    this.request("POST", `/research/${segment(id)}/report/versions`, { json: { body, expected_number: expectedNumber } });
  reviewResearchReport: ApiClient["reviewResearchReport"] = (id, versionId, body) =>
    this.request("POST", `/research/${segment(id)}/report/versions/${segment(versionId)}/review`, { json: body });
  suggestResearchSources: ApiClient["suggestResearchSources"] = (id) => this.request("POST", `/research/${segment(id)}/suggestions`);
  writeResearchReport: ApiClient["writeResearchReport"] = (id) => this.request("POST", `/research/${segment(id)}/report/sarvam`);

  getLearn: ApiClient["getLearn"] = (itemId) => this.request("GET", `/items/${segment(itemId)}/learn`);
  askLearn: ApiClient["askLearn"] = (itemId, text, onEvent, signal) =>
    this.stream("POST", `/items/${segment(itemId)}/learn/messages`, { text }, onEvent, signal);
  followLearnAnswer: ApiClient["followLearnAnswer"] = (answerId, onEvent, signal) =>
    this.stream("GET", `/learn/messages/${segment(answerId)}/stream`, undefined, onEvent, signal);
  continueLearn: ApiClient["continueLearn"] = (answerId, onEvent, signal) =>
    this.stream("POST", `/learn/messages/${segment(answerId)}/continue`, undefined, onEvent, signal);
  stopLearnAnswer: ApiClient["stopLearnAnswer"] = (answerId) => this.request("POST", `/learn/messages/${segment(answerId)}/stop`);
  clearLearn: ApiClient["clearLearn"] = (itemId) => this.request("DELETE", `/items/${segment(itemId)}/learn`);

  getLibraryMap: ApiClient["getLibraryMap"] = () => this.request("GET", "/library-map");
  getMapStatus: ApiClient["getMapStatus"] = () => this.request("GET", "/library-map/status");
  searchMap: ApiClient["searchMap"] = (q) => this.request("GET", `/library-map/search${search({ q })}`);
  getMapNode: ApiClient["getMapNode"] = (id, sort, cursor) =>
    this.request("GET", `/library-map/nodes/${segment(id)}${search({ sort, cursor })}`);
  getMapReview: ApiClient["getMapReview"] = (status, cursor) => this.request("GET", `/library-map/review${search({ status, cursor })}`);
  organizeLibrary: ApiClient["organizeLibrary"] = () => this.request("POST", "/library-map/organize");
  getGitHubStatus: ApiClient["getGitHubStatus"] = () => this.request("GET", "/github/status");
  syncGitHub: ApiClient["syncGitHub"] = () => this.request("POST", "/github/sync");
  getGitHubRepo: ApiClient["getGitHubRepo"] = (itemId) => this.request("GET", `/github/repos/${segment(itemId)}`);
  decideWithSarvam: ApiClient["decideWithSarvam"] = (itemLimit, maxMicros) =>
    this.request("POST", "/library-map/decide", { json: { item_limit: itemLimit, max_micros: maxMicros } });
  cancelMapJob: ApiClient["cancelMapJob"] = (jobId) => this.request("POST", `/library-map/jobs/${segment(jobId)}/cancel`);
  createMapNode: ApiClient["createMapNode"] = (body) => this.request("POST", "/library-map/nodes", { json: body });
  updateMapNode: ApiClient["updateMapNode"] = (id, body, expectedVersion) =>
    this.request("PUT", `/library-map/nodes/${segment(id)}`, { json: body, headers: ifMatch(expectedVersion) });
  archiveMapNode: ApiClient["archiveMapNode"] = (id, expectedVersion) =>
    this.request("DELETE", `/library-map/nodes/${segment(id)}`, { headers: ifMatch(expectedVersion) });
  getItemPlacements: ApiClient["getItemPlacements"] = (itemId) => this.request("GET", `/items/${segment(itemId)}/placements`);
  setItemPlacement: ApiClient["setItemPlacement"] = (itemId, nodeId, action) =>
    this.request("POST", `/items/${segment(itemId)}/placements`, { json: { node_id: nodeId, action } });

  getAsk: ApiClient["getAsk"] = () => this.request("GET", "/ask");
  getAskConversation: ApiClient["getAskConversation"] = (id) => this.request("GET", `/ask/conversations/${segment(id)}`);
  askLibrary: ApiClient["askLibrary"] = (body, onEvent, signal) => this.stream("POST", "/ask/messages", body, onEvent, signal);
  followAskAnswer: ApiClient["followAskAnswer"] = (answerId, onEvent, signal) =>
    this.stream("GET", `/ask/messages/${segment(answerId)}/stream`, undefined, onEvent, signal);
  continueAsk: ApiClient["continueAsk"] = (answerId, onEvent, signal) =>
    this.stream("POST", `/ask/messages/${segment(answerId)}/continue`, undefined, onEvent, signal);
  stopAskAnswer: ApiClient["stopAskAnswer"] = (answerId) => this.request("POST", `/ask/messages/${segment(answerId)}/stop`);
  deleteAskConversation: ApiClient["deleteAskConversation"] = (id) => this.request("DELETE", `/ask/conversations/${segment(id)}`);
  getItemConnections: ApiClient["getItemConnections"] = (itemId) => this.request("GET", `/items/${segment(itemId)}/connections`);
  classifyConnections: ApiClient["classifyConnections"] = (itemId) => this.request("POST", `/items/${segment(itemId)}/connections/classify`);
  explainConnection: ApiClient["explainConnection"] = (itemId, otherId) =>
    this.request("POST", `/items/${segment(itemId)}/connections/${segment(otherId)}/explain`);

  startInvestigation: ApiClient["startInvestigation"] = (sessionId, body) =>
    this.request("POST", `/research/${segment(sessionId)}/investigations`, { json: body });
  stopInvestigation: ApiClient["stopInvestigation"] = (sessionId, runId) =>
    this.request("POST", `/research/${segment(sessionId)}/investigations/${segment(runId)}/stop`);
  reviewInvestigation: ApiClient["reviewInvestigation"] = (sessionId, runId, body) =>
    this.request("POST", `/research/${segment(sessionId)}/investigations/${segment(runId)}/review`, { json: body });

  getAiSpending: ApiClient["getAiSpending"] = () => this.request("GET", "/ai/spending");
  setAiLimits: ApiClient["setAiLimits"] = (feature, body, expectedVersion) =>
    this.request("PUT", `/ai/spending/${segment(feature)}`, { json: body, headers: ifMatch(expectedVersion) });

  getKnowledgeGraph: ApiClient["getKnowledgeGraph"] = (limit) =>
    this.request("GET", limit ? `/knowledge?limit=${limit}` : "/knowledge");
  getConcept: ApiClient["getConcept"] = (id) => this.request("GET", `/knowledge/concepts/${segment(id)}`);
  getItemConcepts: ApiClient["getItemConcepts"] = (itemId) => this.request("GET", `/items/${segment(itemId)}/concepts`);
  setGraphFeedback: ApiClient["setGraphFeedback"] = (body) => this.request("POST", "/knowledge/feedback", { json: body });
  listDiscoveries: ApiClient["listDiscoveries"] = () => this.request("GET", "/knowledge/discoveries");
  updateDiscovery: ApiClient["updateDiscovery"] = (id, state) => this.request("POST", `/knowledge/discoveries/${segment(id)}`, { json: { state } });
  getLearningPath: ApiClient["getLearningPath"] = () => this.request("GET", "/learning-path");
  setConceptProgress: ApiClient["setConceptProgress"] = (id, status) =>
    this.request("PUT", `/learning-path/concepts/${segment(id)}`, { json: { status } });
  correctRecommendation: ApiClient["correctRecommendation"] = (id, action) =>
    this.request("POST", `/learning-path/concepts/${segment(id)}/correction`, { json: { action } });
  listSuggestions: ApiClient["listSuggestions"] = (conceptId) => this.request("GET", `/learning-path/concepts/${segment(conceptId)}/suggestions`);
  generateSuggestions: ApiClient["generateSuggestions"] = (conceptId) => this.request("POST", `/learning-path/concepts/${segment(conceptId)}/suggestions`);
  getCitationChecks: ApiClient["getCitationChecks"] = (feature, messageId) =>
    this.request("GET", `/answers/${segment(feature)}/${segment(messageId)}/citation-checks`);
  getWebSearchStatus: ApiClient["getWebSearchStatus"] = () => this.request("GET", "/web-search");
  getConceptPairEvidence: ApiClient["getConceptPairEvidence"] = (a, b) =>
    this.request("GET", `/knowledge/concepts/${segment(a)}/shared/${segment(b)}`);
  getConceptExplanation: ApiClient["getConceptExplanation"] = (id) => this.request("GET", `/knowledge/concepts/${segment(id)}/explanation`);
  explainConcept: ApiClient["explainConcept"] = (id) => this.request("POST", `/knowledge/concepts/${segment(id)}/explanation`);
  getPairExplanation: ApiClient["getPairExplanation"] = (a, b) =>
    this.request("GET", `/knowledge/pairs/${segment(a)}/${segment(b)}/explanation`);
  explainPair: ApiClient["explainPair"] = (a, b) => this.request("POST", `/knowledge/pairs/${segment(a)}/${segment(b)}/explanation`);
  listGitHubRepos: ApiClient["listGitHubRepos"] = (cursor) => this.request("GET", `/github/repos${search({ cursor })}`);
}

function ifMatch(version: number): Record<string, string> {
  return { "If-Match": String(version) };
}

function segment(value: string): string {
  return encodeURIComponent(value);
}

function search(query: object): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== null && value !== "") params.set(key, String(value));
  }
  const text = params.toString();
  return text ? `?${text}` : "";
}

async function errorCode(response: Response): Promise<ErrorCode> {
  // A non-JSON 5xx comes from the Next proxy itself (FastAPI down or timed out), not from the API.
  const fallback: ErrorCode = response.status >= 500 ? "database_unavailable" : "internal_error";
  try {
    const body = (await response.json()) as { error?: { code?: ErrorCode } };
    return body.error?.code ?? fallback;
  } catch {
    return fallback;
  }
}
