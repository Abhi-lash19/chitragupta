"use client";
// "Teach me": explicit source selection for a new lesson (plan M3 UI; invariants I1, I3). Topic items and the
// current item are suggestions only; nothing is sent until the person ticks 1-8 sources and confirms. Each
// selection pins the exact revision the person chose; the server refuses it if that revision changed, and the
// model can never add a source.
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { asApiError, useApi } from "@/lib/api/provider";
import type { LessonDepth } from "@/lib/api/types";
import { DEPTH_LABELS } from "@/lib/format";
import { outcomeUnknown, useOperationKey } from "@/lib/operation";
import { Dialog } from "./dialog";
import { Button, CheckboxField, SelectField, TextAreaField, TextField } from "./ui";

export const MAX_SOURCES = 8;
const SHOWN = 25;

export type SourceSuggestion = { id: string; label: string; metadataOnly: boolean; revisionId?: string };
type Choice = { revision: string | null };

function failureText(code: string): string {
  switch (code) {
    case "stale_input": return "A selected item changed after you chose it. Untick and tick it again to use its latest text.";
    case "not_found": return "A selected item is no longer in your library. Untick it and try again.";
    case "policy_required": return "Nothing was created: lessons need an active learning policy. Set one up on the Learning page.";
    case "budget_exhausted": return "Nothing was created: a spending cap was reached.";
    case "context_too_large": return "The selected sources are too long together. Choose fewer: nothing is ever cut short.";
    case "idempotency_conflict": return "This request changed while it was being sent. Try again.";
    default: return "Nothing was created. Try again.";
  }
}

export function SourceSelector({ suggestions, defaultTitle, onCancel }: { suggestions: SourceSuggestion[]; defaultTitle: string; onCancel: () => void }) {
  const api = useApi();
  const router = useRouter();
  const operation = useOperationKey();
  const [title, setTitle] = useState(defaultTitle.slice(0, 120));
  const [objective, setObjective] = useState("");
  const [depth, setDepth] = useState<LessonDepth>("standard");
  const preselected = suggestions.length === 1 ? suggestions : [];
  const [chosen, setChosen] = useState<Map<string, Choice>>(() => new Map(preselected.map((s) => [s.id, { revision: s.revisionId ?? null }])));
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const shown = suggestions.slice(0, SHOWN);
  const full = chosen.size >= MAX_SOURCES;

  async function toggle(suggestion: SourceSuggestion, checked: boolean) {
    const next = new Map(chosen);
    if (!checked) { next.delete(suggestion.id); setChosen(next); return; }
    if (full) return;
    next.set(suggestion.id, { revision: suggestion.revisionId ?? null });
    setChosen(next);
    if (suggestion.revisionId || !api) return;
    // Pin the revision the person is choosing now (summaries do not carry it).
    try {
      const item = await api.getItem(suggestion.id);
      setChosen((current) => (current.has(suggestion.id) ? new Map(current).set(suggestion.id, { revision: item.current_revision_id }) : current));
    } catch {
      setChosen((current) => { const copy = new Map(current); copy.delete(suggestion.id); return copy; });
      setMessage("That item could not be loaded, so it was not selected.");
    }
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!api || busy) return;
    const sources = [...chosen].map(([item_id, c]) => ({ item_id, revision_id: c.revision ?? "" }));
    if (!sources.length || sources.length > MAX_SOURCES) { setMessage(`Choose between 1 and ${MAX_SOURCES} sources.`); return; }
    if (sources.some((s) => !s.revision_id)) { setMessage("Still loading a selected item. Try again in a moment."); return; }
    if (!title.trim() || !objective.trim()) { setMessage("Give the lesson a title and say what you want to learn."); return; }
    const body = { title: title.trim(), objective: objective.trim(), depth, sources };
    setBusy(true);
    setMessage(null);
    try {
      const lesson = await api.createLesson({ ...body, client_operation_id: operation.keyFor(JSON.stringify(body)) });
      operation.settle();
      router.push(`/lessons/${lesson.id}`);
    } catch (failure) {
      const error = asApiError(failure);
      if (outcomeUnknown(error)) {
        setMessage("We could not confirm whether the lesson was created. Create it again: it will not be duplicated.");
      } else {
        operation.settle();
        setMessage(failureText(error.code));
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-4" data-testid="source-selector">
      <TextField label="Lesson title" value={title} maxLength={120} required data-autofocus onChange={(e) => setTitle(e.target.value)} />
      <TextAreaField label="What do you want to learn?" value={objective} maxLength={300} required onChange={(e) => setObjective(e.target.value)}
        hint="Up to 300 characters." />
      <SelectField label="Depth" value={depth} onChange={(e) => setDepth(e.target.value as LessonDepth)}
        options={Object.entries(DEPTH_LABELS) as [string, string][]} />
      <fieldset className="flex flex-col gap-2">
        <legend className="text-sm font-medium text-ink-2">Sources</legend>
        <p className="text-base text-ink-2">
          Choose 1 to {MAX_SOURCES} sources. Only the sources you tick are used: the AI cannot add others. Their saved text is sent to
          the provider in your learning policy, and nothing is cut short.
        </p>
        <p role="status" aria-live="polite" className="text-sm font-medium text-ink" data-testid="source-count">
          {chosen.size} of {MAX_SOURCES} selected{full ? ". Untick one to choose another." : ""}
        </p>
        {suggestions.length > SHOWN ? <p className="text-sm text-ink-3">Showing the first {SHOWN} suggestions.</p> : null}
        <ul className="flex flex-col gap-2">
          {shown.map((s) => (
            <li key={s.id}>
              <CheckboxField label={`${s.label}${s.metadataOnly ? " (no saved text)" : ""}`} checked={chosen.has(s.id)}
                disabled={!chosen.has(s.id) && full} onChange={(e) => void toggle(s, e.target.checked)} />
            </li>
          ))}
        </ul>
      </fieldset>
      <div role="status" aria-live="polite">{message ? <p className="text-base text-danger">{message}</p> : null}</div>
      <div className="flex flex-wrap gap-3">
        <Button type="submit" variant="primary" busy={busy}>Create lesson</Button>
        <Button onClick={onCancel}>Cancel</Button>
      </div>
    </form>
  );
}

/** Launch button plus the selection dialog. */
export function TeachMe({ suggestions, defaultTitle, label = "Teach me…" }: { suggestions: SourceSuggestion[]; defaultTitle: string; label?: string }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button variant="primary" onClick={() => setOpen(true)} className="self-start">{label}</Button>
      <Dialog open={open} onClose={() => setOpen(false)} title="Teach me" variant="sheet"
        description="A lesson is made only from the sources you select here.">
        {open ? <SourceSelector suggestions={suggestions} defaultTitle={defaultTitle} onCancel={() => setOpen(false)} /> : null}
      </Dialog>
    </>
  );
}

export function suggestionLabel(item: { user_title?: string | null; author_label: string | null; excerpt?: string; text?: string }): string {
  const name = item.user_title ?? item.author_label ?? "Unknown author";
  const body = (item.excerpt ?? item.text ?? "").split(/\s+/).filter(Boolean).join(" ");
  return body ? `${name}: ${body.length > 80 ? `${body.slice(0, 79)}…` : body}` : name;
}
