"use client";
// Lesson reader (plan M3 UI; invariants I1, I3, I5). Section labels say whether a section restates a selected
// source, explains in general, or is the person's own text; none is presented as checked fact. Older versions
// stay readable with source staleness shown. Progress is only what the person marks (opened, in progress,
// completed), set per section of one exact version with If-Match; it never implies competence. Editing appends
// a user-attributed version; regeneration only queues a generated version, which never replaces an edited one.
import Link from "next/link";
import { useState, type FormEvent } from "react";
import type { ApiError } from "@/lib/api/client";
import { asApiError, useApi, useResource } from "@/lib/api/provider";
import type { AuthoredSection, Lesson, LessonSection, ProgressState, QueuedRunState, RevisionDetail, SectionCitation, SectionKind } from "@/lib/api/types";
import { splitAtSpan } from "@/lib/citations";
import {
  PROGRESS_LABELS, RUN_STATE_TEXT, SECTION_HINTS, SECTION_KIND_LABELS, SECTION_LABELS, formatDateTime, labelFor,
} from "@/lib/format";
import { outcomeUnknown, useOperationKey } from "@/lib/operation";
import { Dialog } from "./dialog";
import { Badge, Button, Card, SectionTitle, SelectField, Skeleton, TextAreaField, TextField, type Tone } from "./ui";

const LABEL_TONES: Record<string, Tone> = { source_supported: "accent", explanatory: "neutral", user_interpretation: "success" };
const LINK = "inline-flex min-h-11 items-center font-medium text-accent-strong underline underline-offset-2";
const MAX_SECTIONS = 12;

type Message = { tone: "ok" | "warn" | "error"; text: string; reload?: boolean; policy?: boolean };
const TONE_CLASS = { ok: "text-success", warn: "text-warn", error: "text-danger" } as const;

function Status({ message, onReload }: { message: Message | null; onReload?: () => void }) {
  return (
    <div role="status" aria-live="polite" className="flex flex-wrap items-center gap-3">
      {message ? <p className={`text-base ${TONE_CLASS[message.tone]}`}>{message.text}</p> : null}
      {message?.policy ? <Link href="/learning" prefetch={false} className={LINK}>Open Learning</Link> : null}
      {message?.reload && onReload ? <Button onClick={onReload}>Reload lesson</Button> : null}
    </div>
  );
}

function queueFailure(error: ApiError): Message {
  switch (error.code) {
    case "policy_required": return { tone: "error", text: "Nothing was queued: lessons need an active learning policy.", policy: true };
    case "budget_exhausted": return { tone: "error", text: "Nothing was queued: a spending cap was reached." };
    case "context_too_large": return { tone: "error", text: "Nothing was queued: the selected sources are too long together. Nothing is ever cut short." };
    default: return { tone: "error", text: "Nothing was queued. Try again." };
  }
}

function CitationDialog({ citation, sourceNumber, onClose }: { citation: SectionCitation | null; sourceNumber: number; onClose: () => void }) {
  const [revision] = useResource<RevisionDetail>(citation ? (c) => c.getRevision(citation.item_id, citation.revision_id) : null,
    [citation?.item_id, citation?.revision_id]);
  const parts = citation && revision.status === "ready" ? splitAtSpan(revision.data.text, citation.start, citation.end) : null;
  return (
    <Dialog open={citation !== null} onClose={onClose} title="Cited passage" variant="sheet"
      description={`From source ${sourceNumber}, in the exact revision you selected.`}>
      <div className="flex flex-col gap-4">
        <div role="status" aria-live="polite">
          {revision.status === "error" ? <p className="text-base text-danger">The cited revision could not be loaded.</p>
            : revision.status === "loading" ? <p className="text-base text-ink-2">Loading the cited passage…</p>
            : parts ? <p className="text-base text-ink-2">The highlighted passage is what this section cites. It has not been independently checked.</p>
            : <p className="text-base text-danger">This citation does not fit the saved text, so no passage is highlighted.</p>}
        </div>
        {revision.status === "loading" && citation ? <Skeleton className="h-40" /> : null}
        {parts ? (
          <div dir="auto" data-testid="citation-text" className="bidi-isolate max-h-96 overflow-y-auto whitespace-pre-wrap rounded-md border border-line p-3 font-serif text-base leading-relaxed text-ink-2 wrap-anywhere">
            {parts[0]}<mark className="rounded-sm bg-accent-soft px-0.5 text-ink underline decoration-accent decoration-2 underline-offset-2">{parts[1]}</mark>{parts[2]}
          </div>
        ) : null}
        <Button data-autofocus onClick={onClose} className="self-start">Close</Button>
      </div>
    </Dialog>
  );
}

function SectionView({ lesson, section, onCite, onProgress, saving }: {
  lesson: Lesson; section: LessonSection; onCite: (citation: SectionCitation) => void;
  onProgress: (section: LessonSection, state: ProgressState) => void; saving: boolean;
}) {
  const progress = lesson.progress.find((p) => p.section === section.ordinal);
  const sourceNumber = (itemId: string) => lesson.sources.find((s) => s.item_id === itemId)?.ordinal ?? 0;
  const options: [string, string][] = [...(progress ? [] : [["", "Not marked yet"] as [string, string]]),
    ...Object.entries(PROGRESS_LABELS) as [string, string][]];
  return (
    <section id={`section-${section.ordinal}`} aria-labelledby={`section-${section.ordinal}-title`} data-section-label={section.label}
      className="flex scroll-mt-24 flex-col gap-3 rounded-md border border-line p-4">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-sm text-ink-3">Section {section.ordinal} · {labelFor(SECTION_KIND_LABELS, section.kind)}</span>
        <Badge tone={LABEL_TONES[section.label] ?? "neutral"}>{labelFor(SECTION_LABELS, section.label)}</Badge>
      </div>
      <h3 id={`section-${section.ordinal}-title`} dir="auto" className="bidi-isolate font-serif text-lg font-semibold text-ink wrap-anywhere">{section.title}</h3>
      <p dir="auto" className="bidi-isolate reading-measure whitespace-pre-wrap text-base text-ink-2 wrap-anywhere">{section.body}</p>
      <p className="text-sm text-ink-3">{labelFor(SECTION_HINTS, section.label)}</p>
      {section.citations.length ? (
        <div className="flex flex-wrap gap-2">
          {section.citations.map((citation, n) => (
            <Button key={`${citation.item_id}-${citation.start}-${n}`} variant="ghost" onClick={() => onCite(citation)}
              aria-label={`Show citation ${n + 1} for section ${section.ordinal}`}>
              Show cited passage (source {sourceNumber(citation.item_id)})
            </Button>
          ))}
        </div>
      ) : section.label === "source_supported" ? <p className="text-sm text-ink-3">No passage is cited for this section.</p> : null}
      <div className="max-w-xs">
        <SelectField label={`Your progress on section ${section.ordinal}`} value={progress?.state ?? ""} options={options} aria-busy={saving || undefined}
          onChange={(e) => { if (e.target.value) onProgress(section, e.target.value as ProgressState); }} />
      </div>
    </section>
  );
}

function AuthorDialog({ lesson, open, onClose, onSaved }: { lesson: Lesson; open: boolean; onClose: () => void; onSaved: (lesson: Lesson) => void }) {
  const api = useApi();
  const [sections, setSections] = useState<AuthoredSection[]>(() => lesson.sections.length
    ? lesson.sections.map((s) => ({ kind: s.kind, title: s.title, body: s.body })) : [{ kind: "overview", title: "", body: "" }]);
  const [message, setMessage] = useState<Message | null>(null);
  const [busy, setBusy] = useState(false);
  const update = (index: number, change: Partial<AuthoredSection>) => setSections((all) => all.map((s, i) => (i === index ? { ...s, ...change } : s)));

  async function save(event: FormEvent) {
    event.preventDefault();
    if (!api || busy) return;
    if (sections.some((s) => !s.title.trim() || !s.body.trim())) { setMessage({ tone: "error", text: "Every section needs a title and text." }); return; }
    setBusy(true);
    setMessage(null);
    try {
      const saved = await api.authorLessonVersion(lesson.id, sections.map((s) => ({ kind: s.kind, title: s.title.trim(), body: s.body.trim() })), lesson.version);
      onSaved(saved);
    } catch (failure) {
      const error = asApiError(failure);
      setMessage(error.code === "version_mismatch"
        ? { tone: "warn", text: "This lesson changed elsewhere. Reload it before saving your edit.", reload: true }
        : { tone: "error", text: outcomeUnknown(error) ? "We could not confirm the save. Reload the lesson to check before saving again." : "Your edit was not saved. Try again." });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open={open} onClose={onClose} title="Edit as a new version" variant="sheet"
      description="Saving adds a new version labelled as your interpretation. Earlier versions, their sources and progress are kept.">
      <form onSubmit={save} className="flex flex-col gap-5">
        {sections.map((section, index) => (
          <fieldset key={index} className="flex flex-col gap-3 rounded-md border border-line p-3">
            <legend className="px-1 text-sm font-medium text-ink-2">Section {index + 1}</legend>
            <SelectField label="Kind" value={section.kind} onChange={(e) => update(index, { kind: e.target.value as SectionKind })}
              options={Object.entries(SECTION_KIND_LABELS) as [string, string][]} />
            <TextField label="Title" value={section.title} maxLength={120} data-autofocus={index === 0 || undefined}
              onChange={(e) => update(index, { title: e.target.value })} />
            <TextAreaField label="Text" value={section.body} maxLength={4000} onChange={(e) => update(index, { body: e.target.value })} />
            {sections.length > 1 ? (
              <Button variant="ghost" className="self-start" aria-label={`Remove section ${index + 1}`}
                onClick={() => setSections((all) => all.filter((_, i) => i !== index))}>Remove section</Button>
            ) : null}
          </fieldset>
        ))}
        {sections.length < MAX_SECTIONS ? (
          <Button className="self-start" onClick={() => setSections((all) => [...all, { kind: "explanation", title: "", body: "" }])}>Add section</Button>
        ) : <p className="text-sm text-ink-3">A version has at most {MAX_SECTIONS} sections.</p>}
        <Status message={message} onReload={() => window.location.reload()} />
        <div className="flex flex-wrap gap-3">
          <Button type="submit" variant="primary" busy={busy}>Save as new version</Button>
          <Button onClick={onClose}>Cancel</Button>
        </div>
      </form>
    </Dialog>
  );
}

export function LessonReader({ lesson, onChange, onDeleted, onQueued, queued }: {
  lesson: Lesson; onChange: (lesson: Lesson) => void; onDeleted: () => void;
  onQueued: (state: QueuedRunState) => void; queued: QueuedRunState | null;
}) {
  const api = useApi();
  const regenerateKey = useOperationKey();
  const [citation, setCitation] = useState<SectionCitation | null>(null);
  const [message, setMessage] = useState<Message | null>(null);
  const [busy, setBusy] = useState<"regenerate" | "progress" | "delete" | "version" | null>(null);
  const [dialog, setDialog] = useState<"edit" | "delete" | null>(null);
  const [editKey, setEditKey] = useState(0);   // a fresh edit form, prefilled from the shown version, per opening

  const shown = lesson.versions.find((v) => v.id === lesson.shown_version_id) ?? null;
  const current = lesson.versions.find((v) => v.id === lesson.current_version_id) ?? null;
  const older = shown !== null && shown.id !== lesson.current_version_id;
  const staleSources = lesson.sources.filter((s) => s.stale);
  const marked = lesson.progress.filter((p) => p.state !== "completed").sort((a, b) => a.section - b.section);
  const resume = lesson.progress.length && marked.length
    ? lesson.sections.find((s) => s.ordinal === (marked.find((p) => p.state === "in_progress") ?? marked[0])!.section) : undefined;

  async function showVersion(versionId: string) {
    if (!api || busy) return;
    setBusy("version");
    setMessage(null);
    try {
      onChange(versionId === lesson.current_version_id ? await api.getLesson(lesson.id) : await api.getLessonVersion(lesson.id, versionId));
    } catch {
      setMessage({ tone: "error", text: "That version could not be loaded. Try again." });
    } finally {
      setBusy(null);
    }
  }

  async function setProgress(section: LessonSection, state: ProgressState) {
    if (!api || !shown || busy) return;
    const existing = lesson.progress.find((p) => p.section === section.ordinal);
    setBusy("progress");
    setMessage(null);
    try {
      let next = await api.setLessonProgress(lesson.id, { version_id: shown.id, section: section.ordinal, state }, existing?.version ?? 0);
      // The response shows the current version; keep the person on the version they were marking.
      if (next.shown_version_id !== shown.id) next = await api.getLessonVersion(lesson.id, shown.id);
      onChange(next);
      setMessage({ tone: "ok", text: `Section ${section.ordinal} marked “${labelFor(PROGRESS_LABELS, state)}”.` });
    } catch (failure) {
      const error = asApiError(failure);
      setMessage(error.code === "version_mismatch"
        ? { tone: "warn", text: "This section's progress changed elsewhere. Reload the lesson to see it.", reload: true }
        : { tone: "error", text: "Progress was not saved. Try again." });
    } finally {
      setBusy(null);
    }
  }

  async function regenerate() {
    if (!api || busy) return;
    setBusy("regenerate");
    setMessage(null);
    try {
      const run = await api.regenerateLesson(lesson.id, regenerateKey.keyFor(`regenerate:${lesson.id}`));
      regenerateKey.settle();
      onQueued(run.state);
      setMessage({ tone: run.state === "queued" ? "ok" : "warn", text: `New version: ${labelFor(RUN_STATE_TEXT, run.state)} Your current version stays${current?.author === "user" ? ", and a generated version never replaces your edit" : ""}.` });
    } catch (failure) {
      const error = asApiError(failure);
      if (outcomeUnknown(error)) setMessage({ tone: "warn", text: "We could not confirm the request. Regenerate again: it will not be duplicated." });
      else { regenerateKey.settle(); setMessage(queueFailure(error)); }
    } finally {
      setBusy(null);
    }
  }

  async function remove() {
    if (!api || busy) return;
    setBusy("delete");
    try {
      await api.deleteLesson(lesson.id);
      setDialog(null);
      onDeleted();
    } catch {
      setDialog(null);
      setMessage({ tone: "error", text: "The lesson was not deleted. Try again." });
    } finally {
      setBusy(null);
    }
  }

  const versionOptions = [...lesson.versions].sort((a, b) => b.number - a.number).map((v): [string, string] => [v.id,
    [`Version ${v.number}`, v.author === "user" ? "your edit" : "generated", v.fake ? "fake test output" : null, v.stale ? "sources changed" : null,
      v.id === lesson.current_version_id ? "current" : null].filter(Boolean).join(" · ")]);

  return (
    <div className="flex flex-col gap-6">
      <Card aria-labelledby="sources-heading" className="flex flex-col gap-3">
        <SectionTitle id="sources-heading">Selected sources</SectionTitle>
        <ol className="flex flex-col gap-2">
          {lesson.sources.map((source) => (
            <li key={source.item_id} className="flex flex-wrap items-center gap-2">
              <Link href={`/items/${source.item_id}`} prefetch={false} className={LINK}>Source {source.ordinal}</Link>
              {source.stale ? <Badge tone="warn">Changed since selected</Badge> : <Badge>Selected revision is current</Badge>}
            </li>
          ))}
        </ol>
        {staleSources.length ? (
          <p className="text-base text-warn">{staleSources.length === 1 ? "A selected source has" : "Some selected sources have"} a newer revision. Lesson versions keep the text you selected; start a new lesson to use the newer text.</p>
        ) : null}
      </Card>

      <Card aria-labelledby="lesson-content-heading" className="flex flex-col gap-4" data-version={shown?.number ?? "none"}>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <SectionTitle id="lesson-content-heading">{shown ? `Version ${shown.number}` : "Lesson"}</SectionTitle>
          {shown ? (
            <div className="flex flex-wrap gap-1.5">
              {shown.fake ? <Badge tone="warn">Fake test output</Badge> : null}
              {shown.author === "user" ? <Badge tone="success">Your edit</Badge> : <Badge>Generated</Badge>}
              {shown.stale ? <Badge tone="warn">Sources changed</Badge> : null}
              {older ? <Badge tone="warn">Older version</Badge> : null}
            </div>
          ) : null}
        </div>
        {lesson.versions.length > 1 ? (
          <div className="max-w-md">
            <SelectField label="Show version" value={shown?.id ?? ""} options={versionOptions} aria-busy={busy === "version" || undefined}
              onChange={(e) => void showVersion(e.target.value)} />
          </div>
        ) : null}
        {!shown ? (
          <p className="text-base text-ink-2" data-testid="lesson-pending">
            No version yet. {queued ? labelFor(RUN_STATE_TEXT, queued) : "Generation was queued when the lesson was created; it runs only while the learning worker is running."}
          </p>
        ) : (
          <>
            {older && current ? (
              <div className="flex flex-wrap items-center gap-3">
                <p className="text-base text-warn">You are viewing version {shown.number}. The current version is {current.number}.</p>
                <Button onClick={() => void showVersion(current.id)}>Show current version</Button>
              </div>
            ) : null}
            {shown.fake ? <p className="text-sm text-warn">Made by the offline fake provider for testing. It is not a real lesson.</p> : null}
            {shown.stale ? <p className="text-sm text-warn">A selected source changed after this version was made. It reflects the text you selected then.</p> : null}
            <p className="text-sm text-ink-3">Made {formatDateTime(shown.created_at)}{shown.author === "user" ? " from your edit" : ""}.</p>
            {resume ? <a href={`#section-${resume.ordinal}`} className={LINK}>Resume at section {resume.ordinal}: {resume.title}</a> : null}
            {lesson.sections.map((section) => (
              <SectionView key={`${shown.id}-${section.ordinal}`} lesson={lesson} section={section} onCite={setCitation} onProgress={setProgress} saving={busy === "progress"} />
            ))}
          </>
        )}
        <Status message={message} onReload={() => window.location.reload()} />
        <div className="flex flex-wrap gap-3">
          <Button onClick={regenerate} busy={busy === "regenerate"}>Regenerate lesson</Button>
          <Button onClick={() => { setEditKey((n) => n + 1); setDialog("edit"); }}>Edit as a new version…</Button>
          <Button variant="ghost" onClick={() => setDialog("delete")}>Delete lesson…</Button>
        </div>
      </Card>

      <CitationDialog citation={citation} sourceNumber={lesson.sources.find((s) => s.item_id === citation?.item_id)?.ordinal ?? 0} onClose={() => setCitation(null)} />
      <AuthorDialog key={editKey} lesson={lesson} open={dialog === "edit"} onClose={() => setDialog(null)} onSaved={(saved) => {
        setDialog(null);
        onChange(saved);
        const version = saved.versions.find((v) => v.id === saved.current_version_id);
        setMessage({ tone: "ok", text: `Saved as version ${version?.number ?? ""}, labelled as your interpretation. Earlier versions are kept.` });
      }} />
      <Dialog open={dialog === "delete"} onClose={() => setDialog(null)} title="Delete this lesson?"
        description="Its versions, progress and tutor history are deleted. Your saved items are kept.">
        <div className="flex flex-wrap gap-3">
          <Button variant="danger" busy={busy === "delete"} onClick={remove}>Delete lesson</Button>
          <Button data-autofocus onClick={() => setDialog(null)}>Keep it</Button>
        </div>
      </Dialog>
    </div>
  );
}
