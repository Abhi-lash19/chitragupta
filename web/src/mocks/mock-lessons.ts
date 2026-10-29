// Deterministic in-memory lessons, tutor history and personal memory for the mock client (Phase 3 M3/M4).
// Development and tests only: no network, no storage, no provider and no worker. Every generated version and
// tutor answer is visibly fake fixture output. As in MockKnowledge, the "learning-active" scenario stands in
// for a separately started worker: queued lesson and tutor runs finish on the next lesson read. Validation
// and error codes follow the backend contract (lessons.py, memory.py) closely enough for UI evidence only.
import { ApiError } from "@/lib/api/client";
import type {
  AuthoredSection, Lesson, LessonDepth, LessonSection, LessonSummary, MemoryAction, MemoryEntry, MemoryList, MemorySettings,
  MemorySettingsUpdate, ProgressUpdate, QueuedRun, QueuedRunState, SectionProgress, SourceSelection, TurnAccepted, TutorAction,
  TutorMessage,
} from "@/lib/api/types";
import type { MockEntry } from "./mock-client";
import { hexId } from "./mock-knowledge";
import type { Scenario } from "./scenarios";

const SEEDED = "2026-10-18T09:00:00Z";
const OPERATION = /^[A-Za-z0-9_-]{8,64}$/;
const TURN_KEY = /^[A-Za-z0-9_-]{8,58}$/;
const DEPTHS: readonly LessonDepth[] = ["intro", "standard", "deep"];
const KINDS: readonly string[] = ["overview", "explanation", "example", "analogy", "exercise", "summary"];
const ACTIONS: readonly string[] = ["ask", "explain_simply", "show_example", "go_deeper", "practice"];
const CLEAR_PHRASE = "clear my memory";

interface Version { id: string; number: number; author: "generated" | "user"; fake: boolean; created_at: string; sections: LessonSection[]; revisions: string[] }
interface Run { id: string; kind: "lesson" | "tutor"; state: QueuedRunState; digest: string; messageId?: string; seen?: boolean }
interface Message extends TutorMessage { turn_key: string; replaces: string | null }
interface MockLesson {
  id: string; title: string; objective: string; depth: LessonDepth; version: number; current: string | null; updated_at: string;
  sources: SourceSelection[]; versions: Version[]; progress: SectionProgress[]; messages: Message[]; runs: Run[]; operation: string; digest: string;
}

function text(value: unknown, max: number): string {
  if (typeof value !== "string" || !value.trim() || value.length > max) throw new ApiError("invalid_request");
  return value;
}

export class MockLessons {
  private readonly lessons = new Map<string, MockLesson>();
  private readonly operations = new Map<string, Run>();
  private memorySettings: MemorySettings = { extraction: false, storage: false, use_in_context: false, disclosure: false, version: 0, generation: 0 };
  private memory: (MemoryEntry & { last_supported_at: string })[] = [];
  private lostOnce = false;

  constructor(private readonly entries: Map<string, MockEntry>, private readonly scenario: Scenario, private readonly canQueue: () => boolean) {
    if (scenario === "empty") return;
    this.seedLessons();
    if (scenario !== "memory-off") this.seedMemory();
  }

  // ---- seed ------------------------------------------------------------------

  private seedLessons() {
    const all = [...this.entries.values()];
    const plain = all.find((e) => e.detail.quality.body_state === "text_present" && !e.detail.removed && e.detail.conflict_count === 0
      && e.detail.text.length > 80 && e.detail.text.length < 400 && !e.detail.media.length);
    const conflict = all.find((e) => e.detail.conflict_count > 1 && e.revisions.some((r) => r.id !== e.detail.current_revision_id));
    if (plain) {
      const lesson = this.newLesson(hexId("lesson", "seed-1"), "Synthetic lesson: reading one saved post",
        "Understand what the saved post says and how to explain it.", "standard", [plain], "seed-lesson-0001", SEEDED);
      const v1 = this.generated(lesson, SEEDED);
      lesson.versions.push(v1);
      const v2: Version = { id: hexId("version", lesson.id, "2"), number: 2, author: "user", fake: false, created_at: "2026-10-18T10:00:00Z",
        revisions: lesson.sources.map((s) => s.revision_id), sections: [
          { ordinal: 1, kind: "overview", title: "My overview", body: "In my words: the post describes one synthetic idea worth revisiting.", label: "user_interpretation", citations: [] },
          { ordinal: 2, kind: "explanation", title: "Why it matters to me", body: "I want to compare it with related items before relying on it.", label: "user_interpretation", citations: [] },
          { ordinal: 3, kind: "exercise", title: "Try it", body: "Write one sentence that restates the post without adding facts.", label: "user_interpretation", citations: [] },
        ] };
      lesson.versions.push(v2);
      Object.assign(lesson, { current: v2.id, version: 3, updated_at: "2026-10-18T10:00:00Z" });
      lesson.progress.push({ version_id: v2.id, section: 1, state: "completed", version: 2 }, { version_id: v2.id, section: 2, state: "in_progress", version: 1 },
        { version_id: v1.id, section: 1, state: "opened", version: 1 });
      const ask = this.message(lesson, "user", "ask", "What is the main point of this post?", "seed-turn-0001", null, false, "2026-10-18T10:05:00Z");
      this.message(lesson, "assistant", "answer", "Fake tutor answer (offline test output). It restates the lesson overview and adds no outside facts.", "seed-turn-0001", ask.id, true, "2026-10-18T10:05:10Z");
      const simple = this.message(lesson, "user", "explain_simply", "Explain the lesson simply.", "seed-turn-0002", null, false, "2026-10-18T10:06:00Z");
      this.message(lesson, "assistant", "answer", "Fake simple explanation (offline test output): the post shares one idea; the lesson explains it in plain words.", "seed-turn-0002", simple.id, true, "2026-10-18T10:06:10Z");
      this.lessons.set(lesson.id, lesson);
    }
    if (conflict) {
      // Selected while an earlier revision was current: the item's revision has changed since, so it is stale.
      const older = conflict.revisions.find((r) => r.id !== conflict.detail.current_revision_id)!.id;
      const lesson = this.newLesson(hexId("lesson", "seed-2"), "Synthetic lesson: a post that changed", "See how a changed source is marked.",
        "intro", [], "seed-lesson-0002", "2026-10-17T09:00:00Z");
      lesson.sources = [{ item_id: conflict.detail.id, revision_id: older }];
      const v1 = this.generated(lesson, "2026-10-17T09:00:00Z");
      lesson.versions.push(v1);
      Object.assign(lesson, { current: v1.id, version: 2 });
      this.lessons.set(lesson.id, lesson);
    }
  }

  private seedMemory() {
    this.memorySettings = { extraction: true, storage: true, use_in_context: true, disclosure: true, version: 3, generation: 0 };
    const entry = (n: string, kind: MemoryEntry["kind"], state: MemoryEntry["state"], origin: MemoryEntry["origin"], textValue: string,
      support: number, supported: string): MemoryEntry & { last_supported_at: string } =>
      ({ id: hexId("memory", n), key: `synthetic_${n}`, kind, state, origin, text: textValue, version: 1, stale: false, support_count: support,
         updated_at: supported, last_supported_at: supported });
    this.memory = [
      entry("short_examples", "preference", "inferred", "inferred", "Prefers short code examples.", 3, "2026-10-18T10:06:10Z"),
      entry("databases", "interest", "confirmed", "user", "Interested in how databases store text.", 2, "2026-10-12T08:00:00Z"),
      entry("weekly_review", "recurring_goal", "disabled", "inferred", "Reviews saved posts every week.", 1, "2026-10-01T08:00:00Z"),
      entry("old_topic", "interest", "inferred", "inferred", "Interested in an earlier synthetic topic.", 1, "2026-06-01T08:00:00Z"),
    ];
  }

  private newLesson(id: string, title: string, objective: string, depth: LessonDepth, sources: MockEntry[], operation: string, at: string): MockLesson {
    return { id, title, objective, depth, version: 1, current: null, updated_at: at, operation, digest: "",
      sources: sources.map((e) => ({ item_id: e.detail.id, revision_id: e.detail.current_revision_id })), versions: [], progress: [], messages: [], runs: [] };
  }

  private sourceText(source: SourceSelection): string {
    const entry = this.entries.get(source.item_id);
    return entry?.revision_details[source.revision_id]?.text ?? (entry?.detail.current_revision_id === source.revision_id ? entry.detail.text : "") ?? "";
  }

  /** A fake generated version: one source-supported overview citing the first source, the rest explanatory. */
  private generated(lesson: MockLesson, at: string): Version {
    const number = lesson.versions.length + 1;
    const first = lesson.sources[0]!;
    const points = Array.from(this.sourceText(first));
    const end = Math.min(points.length, 60);
    const quote = points.slice(0, end).join("");
    const sections: LessonSection[] = [
      { ordinal: 1, kind: "overview", title: "What the source says", label: "source_supported", body: `The selected post opens with: “${quote}”`,
        citations: end ? [{ item_id: first.item_id, revision_id: first.revision_id, start: 0, end }] : [] },
      { ordinal: 2, kind: "explanation", title: "Explanation", label: "explanatory", citations: [],
        body: "Fake explanation (offline test output). General background in plain words; it makes no claim about the source." },
      { ordinal: 3, kind: "analogy", title: "An analogy", label: "explanatory", citations: [],
        body: "Fake analogy (offline test output): like a note pinned to a corkboard, the post keeps one idea in view." },
      { ordinal: 4, kind: "exercise", title: "Optional practice", label: "explanatory", citations: [],
        body: "Optional: say the main idea in one sentence. Nothing is scored." },
    ];
    return { id: hexId("version", lesson.id, String(number)), number, author: "generated", fake: true, created_at: at, sections,
      revisions: lesson.sources.map((s) => s.revision_id) };
  }

  private message(lesson: MockLesson, role: TutorMessage["role"], action: TutorMessage["action"], body: string, key: string,
    replyTo: string | null, fake: boolean, at: string, replaces: string | null = null): Message {
    const message: Message = { id: hexId("message", lesson.id, role, key, String(lesson.messages.length)), role, action, text: body, state: "current",
      reply_to_id: replyTo, fake, created_at: at, turn_key: key, replaces };
    lesson.messages.push(message);
    return message;
  }

  // ---- reads -----------------------------------------------------------------

  private lesson(id: string): MockLesson {
    const lesson = this.lessons.get(id);
    if (!lesson) throw new ApiError("not_found");
    return lesson;
  }

  private current(itemId: string): string | null {
    const entry = this.entries.get(itemId);
    return entry && !entry.detail.removed ? entry.detail.current_revision_id : null;
  }

  private out(lesson: MockLesson, shown: string | null): Lesson {
    const version = lesson.versions.find((v) => v.id === shown);
    const now = lesson.sources.map((s) => this.current(s.item_id));
    return structuredClone({
      id: lesson.id, title: lesson.title, objective: lesson.objective, depth: lesson.depth, version: lesson.version,
      current_version_id: lesson.current, shown_version_id: version?.id ?? null,
      sources: lesson.sources.map((s, n) => ({ ordinal: n + 1, item_id: s.item_id, revision_id: s.revision_id, stale: s.revision_id !== now[n] })),
      versions: lesson.versions.map((v) => ({ id: v.id, number: v.number, author: v.author, fake: v.fake, created_at: v.created_at,
        stale: v.revisions.some((r, n) => r !== now[n]) })),
      sections: version?.sections ?? [], progress: lesson.progress.filter((p) => p.version_id === version?.id),
    });
  }

  listLessons(): { lessons: LessonSummary[] } {
    const lessons = [...this.lessons.values()].sort((a, b) => (a.updated_at === b.updated_at ? (a.id < b.id ? -1 : 1) : a.updated_at < b.updated_at ? 1 : -1));
    return { lessons: lessons.slice(0, 50).map((l) => ({ id: l.id, title: l.title, depth: l.depth, updated_at: l.updated_at, has_version: l.current !== null })) };
  }

  getLesson(id: string): Lesson {
    const lesson = this.lesson(id);
    this.advance(lesson);
    return this.out(lesson, lesson.current);
  }

  getVersion(id: string, versionId: string): Lesson {
    const lesson = this.lesson(id);
    if (!lesson.versions.some((v) => v.id === versionId)) throw new ApiError("not_found");
    return this.out(lesson, versionId);
  }

  messages(id: string): { messages: TutorMessage[] } {
    const lesson = this.lesson(id);
    this.advance(lesson);
    return { messages: lesson.messages.map((m): TutorMessage => ({ id: m.id, role: m.role, action: m.action, text: m.text, state: m.state,
      reply_to_id: m.reply_to_id, fake: m.fake, created_at: m.created_at })) };
  }

  /** Worker stand-in ("learning-active" only): queued lesson and tutor runs complete with fake output. */
  private advance(lesson: MockLesson) {
    if (this.scenario !== "learning-active") return;
    for (const run of lesson.runs) {
      if (run.state !== "queued") continue;
      // The read right after queueing only sees it queued; the stand-in worker finishes it by the next read.
      if (!run.seen) { run.seen = true; continue; }
      run.state = "completed";
      const at = new Date().toISOString();
      if (run.kind === "lesson") {
        const version = this.generated(lesson, at);
        lesson.versions.push(version);
        const author = lesson.versions.find((v) => v.id === lesson.current)?.author;
        // A generated version never replaces a user-authored current version.
        if (author !== "user") Object.assign(lesson, { current: version.id, version: lesson.version + 1 });
        lesson.updated_at = at;
      } else {
        const question = lesson.messages.find((m) => m.id === run.messageId);
        if (question) this.message(lesson, "assistant", "answer", `Fake tutor answer (offline test output) to: “${question.text.slice(0, 80)}”. It adds no outside facts.`,
          question.turn_key, question.id, true, at);
      }
    }
  }

  // ---- writes ----------------------------------------------------------------

  private queue(lesson: MockLesson, kind: Run["kind"], operation: string, digest: string, messageId?: string): Run {
    const prior = this.operations.get(operation);
    if (prior) {
      if (prior.digest !== digest || prior.kind !== kind) throw new ApiError("idempotency_conflict");
      return prior;
    }
    if (!this.canQueue()) throw new ApiError("policy_required");
    const run = { id: hexId("run", operation), kind, state: (this.scenario === "lesson-budget" ? "budget_paused" : "queued") as QueuedRunState, digest, messageId };
    lesson.runs.push(run);
    this.operations.set(operation, run);
    return run;
  }

  createLesson(body: { title: string; objective: string; depth: LessonDepth; sources: SourceSelection[]; client_operation_id: string }): Lesson {
    const title = text(body.title, 120), objective = text(body.objective, 300);
    const ids = body.sources.map((s) => s.item_id);
    if (!DEPTHS.includes(body.depth) || ids.length < 1 || ids.length > 8 || new Set(ids).size !== ids.length
        || !OPERATION.test(body.client_operation_id)) throw new ApiError("invalid_request");
    const digest = JSON.stringify([title, objective, body.depth, body.sources]);
    const prior = [...this.lessons.values()].find((l) => l.operation === body.client_operation_id);
    if (prior) {
      if (prior.digest !== digest) throw new ApiError("idempotency_conflict");
      return this.out(prior, prior.current);
    }
    for (const source of body.sources) {
      const current = this.current(source.item_id);
      if (current === null) throw new ApiError("not_found");   // unselectable: unknown, removed or another owner's
      if (current !== source.revision_id) throw new ApiError("stale_input");   // never substitute another revision
    }
    if (!this.canQueue()) throw new ApiError("policy_required");
    const at = new Date().toISOString();
    const lesson = this.newLesson(hexId("lesson", body.client_operation_id), title, objective, body.depth, [], body.client_operation_id, at);
    Object.assign(lesson, { sources: body.sources.map((s) => ({ ...s })), digest });
    this.queue(lesson, "lesson", body.client_operation_id, digest);
    this.lessons.set(lesson.id, lesson);
    return this.out(lesson, null);
  }

  regenerate(id: string, operation: string): QueuedRun {
    const lesson = this.lesson(id);
    if (!OPERATION.test(operation)) throw new ApiError("invalid_request");
    const run = this.queue(lesson, "lesson", operation, `regenerate:${id}`);
    return { run_id: run.id, state: run.state };
  }

  author(id: string, sections: AuthoredSection[], expected: number): Lesson {
    if (!Array.isArray(sections) || sections.length < 1 || sections.length > 12) throw new ApiError("invalid_request");
    const clean = sections.map((s, n): LessonSection => {
      if (!KINDS.includes(s.kind)) throw new ApiError("invalid_request");
      return { ordinal: n + 1, kind: s.kind, title: text(s.title, 120), body: text(s.body, 4000), label: "user_interpretation", citations: [] };
    });
    const lesson = this.lesson(id);
    if (lesson.version !== expected) throw new ApiError("version_mismatch");
    const at = new Date().toISOString();
    const version: Version = { id: hexId("version", lesson.id, String(lesson.versions.length + 1)), number: lesson.versions.length + 1, author: "user",
      fake: false, created_at: at, sections: clean, revisions: lesson.sources.map((s) => s.revision_id) };
    lesson.versions.push(version);
    Object.assign(lesson, { current: version.id, version: lesson.version + 1, updated_at: at });
    return this.out(lesson, lesson.current);
  }

  setProgress(id: string, body: ProgressUpdate, expected: number): Lesson {
    const lesson = this.lesson(id);
    if (!["opened", "in_progress", "completed"].includes(body.state)) throw new ApiError("invalid_request");
    const version = lesson.versions.find((v) => v.id === body.version_id);
    if (!version?.sections.some((s) => s.ordinal === body.section)) throw new ApiError("not_found");
    const existing = lesson.progress.find((p) => p.version_id === body.version_id && p.section === body.section);
    if ((existing?.version ?? 0) !== expected) throw new ApiError("version_mismatch");
    if (existing) Object.assign(existing, { state: body.state, version: existing.version + 1 });
    else lesson.progress.push({ version_id: body.version_id, section: body.section, state: body.state, version: 1 });
    lesson.updated_at = new Date().toISOString();
    return this.out(lesson, lesson.current);   // like the API: the response shows the current version
  }

  deleteLesson(id: string) {
    this.lesson(id);
    this.lessons.delete(id);
  }

  ask(id: string, body: { turn_key: string; action: TutorAction; text: string }): TurnAccepted {
    const lesson = this.lesson(id);
    if (!TURN_KEY.test(body.turn_key) || !ACTIONS.includes(body.action)) throw new ApiError("invalid_request");
    const question = text(body.text, 2000);
    const prior = lesson.messages.find((m) => m.role === "user" && m.turn_key === body.turn_key && m.replaces === null);
    let message = prior;
    if (prior) {
      if (prior.text !== question || prior.action !== body.action) throw new ApiError("idempotency_conflict");
    } else {
      if (!this.canQueue()) throw new ApiError("policy_required");
      message = this.message(lesson, "user", body.action, question, body.turn_key, null, false, new Date().toISOString());
    }
    const run = this.queue(lesson, "tutor", `tutor-${body.turn_key}`, `m:${message!.id}`, message!.id);
    if (this.scenario === "lesson-flaky" && !this.lostOnce) {
      this.lostOnce = true;
      throw new ApiError("database_unavailable");   // saved, but the response never arrived
    }
    return { message_id: message!.id, run_id: run.id, state: run.state };
  }

  /** The replacement is a new turn; the original question and its answers leave the active history. */
  edit(id: string, messageId: string, body: { turn_key: string; text: string }): TurnAccepted {
    const lesson = this.lesson(id);
    if (!TURN_KEY.test(body.turn_key)) throw new ApiError("invalid_request");
    const question = text(body.text, 2000);
    const old = lesson.messages.find((m) => m.id === messageId);
    if (!old) throw new ApiError("not_found");
    if (old.role !== "user") throw new ApiError("invalid_state");
    if (!this.canQueue()) throw new ApiError("policy_required");
    lesson.messages = lesson.messages.filter((m) => m.id !== old.id && m.reply_to_id !== old.id);
    const message = this.message(lesson, "user", old.action, question, body.turn_key, null, false, new Date().toISOString(), old.id);
    const run = this.queue(lesson, "tutor", `tutor-${body.turn_key}`, `m:${message.id}`, message.id);
    return { message_id: message.id, run_id: run.id, state: run.state };
  }

  /** Deletes one question with its answers; pending runs for it are superseded. Answers never leave alone. */
  deleteMessage(id: string, messageId: string) {
    const lesson = this.lesson(id);
    const target = lesson.messages.find((m) => m.id === messageId);
    if (!target) throw new ApiError("not_found");
    if (target.role !== "user") throw new ApiError("invalid_state");
    lesson.messages = lesson.messages.filter((m) => m.id !== target.id && m.reply_to_id !== target.id);
    for (const run of lesson.runs) if (run.messageId === target.id && run.state !== "completed") run.state = "superseded";
  }

  clearHistory(id: string) {
    const lesson = this.lesson(id);
    for (const run of lesson.runs) if (run.kind === "tutor" && run.state !== "completed") run.state = "superseded";
    lesson.messages = [];
  }

  // ---- memory ----------------------------------------------------------------

  getMemorySettings(): MemorySettings {
    return { ...this.memorySettings };
  }

  setMemorySettings(body: MemorySettingsUpdate, expected: number): MemorySettings {
    const keys = ["extraction", "storage", "use_in_context", "disclosure"] as const;
    if (keys.some((k) => typeof body[k] !== "boolean")) throw new ApiError("invalid_request");
    if (expected !== this.memorySettings.version) throw new ApiError("version_mismatch");
    this.memorySettings = { ...this.memorySettings, extraction: body.extraction, storage: body.storage, use_in_context: body.use_in_context,
      disclosure: body.disclosure, version: this.memorySettings.version + 1 };
    return { ...this.memorySettings };
  }

  listMemory(): MemoryList {
    const now = Date.now();
    return { inferred_limit: 100, entries: this.memory.map(({ last_supported_at, ...e }) => ({ ...e,
      stale: e.state === "inferred" && Date.parse(last_supported_at) < now - 90 * 86_400_000 })) };
  }

  updateMemory(id: string, action: MemoryAction, expected: number, value?: string): { entry: MemoryEntry | null } {
    const entry = this.memory.find((e) => e.id === id);
    if (!entry) throw new ApiError("not_found");
    if (!["confirm", "edit", "disable", "enable", "reject"].includes(action)) throw new ApiError("invalid_request");
    if (entry.version !== expected) throw new ApiError("version_mismatch");
    if (action === "reject") {
      this.memory = this.memory.filter((e) => e !== entry);   // deleted, and the same evidence cannot recreate it
      return { entry: null };
    }
    if (action === "edit") {
      const trimmed = (value ?? "").trim();
      if (trimmed.length < 1 || trimmed.length > 200) throw new ApiError("invalid_request");
      Object.assign(entry, { text: trimmed, origin: "user", state: "confirmed" });
    } else {
      entry.state = action === "disable" ? "disabled" : "confirmed";
    }
    Object.assign(entry, { version: entry.version + 1, updated_at: new Date().toISOString() });
    return { entry: this.listMemory().entries.find((e) => e.id === id)! };
  }

  deleteMemory(id: string) {
    if (!this.memory.some((e) => e.id === id)) throw new ApiError("not_found");
    this.memory = this.memory.filter((e) => e.id !== id);
  }

  clearMemory(confirmation: string) {
    if (confirmation !== CLEAR_PHRASE) throw new ApiError("confirmation_mismatch", 422);
    this.memory = [];
    this.memorySettings = { ...this.memorySettings, generation: this.memorySettings.generation + 1, version: this.memorySettings.version + 1 };
  }
}
