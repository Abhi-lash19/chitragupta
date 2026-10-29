"use client";
// My memory (plan M4 UI; invariants I1, I4, I9). Four independent settings govern extraction, storage, use in
// answers and disclosure to the provider; turning extraction off keeps what is stored, and clearing is a
// separate typed confirmation. Each memory shows where it came from, how many activities support it, its age,
// its state and whether it can be used now. No confidence is shown, and stale inferences are marked unused.
import { useState, type FormEvent } from "react";
import type { ApiError } from "@/lib/api/client";
import { asApiError, useApi, useResource } from "@/lib/api/provider";
import type { MemoryAction, MemoryEntry, MemoryList, MemorySettings, MemorySettingsUpdate } from "@/lib/api/types";
import { MEMORY_KIND_LABELS, MEMORY_STATE_LABELS, formatDateTime, labelFor, plural } from "@/lib/format";
import { Dialog } from "./dialog";
import { ErrorState } from "./states";
import { Badge, Button, Card, CheckboxField, LiveStatus, PageHeader, SectionTitle, Skeleton, TextField, type Tone } from "./ui";

export const CLEAR_PHRASE = "clear my memory";
const STATE_TONES: Record<string, Tone> = { inferred: "neutral", confirmed: "success", disabled: "warn" };
const SETTINGS: { key: keyof MemorySettingsUpdate; label: string; hint: string }[] = [
  { key: "extraction", label: "Suggest memories automatically", hint: "After tutor activity, propose non-sensitive interests, preferences and recurring goals." },
  { key: "storage", label: "Keep suggested memories", hint: "Store proposed memories here so you can review them." },
  { key: "use_in_context", label: "Use memories in answers", hint: "Let the tutor take confirmed and current inferred memories into account." },
  { key: "disclosure", label: "Share memories with the provider", hint: "Send memories and the activity they come from to the provider in your learning policy." },
];

type Message = { tone: "ok" | "warn" | "error"; text: string; reload?: boolean };
const TONE_CLASS = { ok: "text-success", warn: "text-warn", error: "text-danger" } as const;

function conflictOr(error: ApiError, text: string): Message {
  return error.code === "version_mismatch" ? { tone: "warn", text: "This changed elsewhere. Reload to see the latest before trying again.", reload: true }
    : error.code === "not_found" ? { tone: "error", text: "This memory no longer exists.", reload: true } : { tone: "error", text };
}

function Status({ message }: { message: Message | null }) {
  return (
    <div role="status" aria-live="polite" className="flex flex-wrap items-center gap-3">
      {message ? <p className={`text-base ${TONE_CLASS[message.tone]}`}>{message.text}</p> : null}
      {message?.reload ? <Button onClick={() => window.location.reload()}>Reload</Button> : null}
    </div>
  );
}

/** Whether answers can use this memory now, and if not, why (mirrors the server's context rule). */
function usage(entry: MemoryEntry, settings: MemorySettings): string {
  if (entry.state === "disabled") return "Not used: you turned it off.";
  if (entry.stale) return "Not used: no new supporting activity for 90 days.";
  if (!settings.use_in_context) return "Not used: using memories in answers is off.";
  if (!settings.disclosure) return "Not used: sharing memories with the provider is off.";
  return "May be used in answers and shared with the provider in your learning policy.";
}

export function MemoryEntryCard({ entry, settings, onChanged, onRemoved }: {
  entry: MemoryEntry; settings: MemorySettings; onChanged: (entry: MemoryEntry) => void; onRemoved: (text: string) => void;
}) {
  const api = useApi();
  const [editing, setEditing] = useState<string | null>(null);
  const [confirm, setConfirm] = useState<"reject" | "delete" | null>(null);
  const [message, setMessage] = useState<Message | null>(null);
  const [busy, setBusy] = useState(false);

  async function act(action: MemoryAction, text?: string) {
    if (!api || busy) return;
    setBusy(true);
    setMessage(null);
    try {
      const result = await api.updateMemory(entry.id, action, entry.version, text);
      if (result.entry) {
        onChanged(result.entry);
        setEditing(null);
        setMessage({ tone: "ok", text: action === "edit" ? "Saved as your own wording." : action === "confirm" ? "Confirmed." : action === "disable" ? "Turned off. It is kept but not used." : "Turned on." });
      } else {
        onRemoved("Rejected. It was deleted and will not be suggested again from the same activity.");
      }
    } catch (failure) {
      setMessage(conflictOr(asApiError(failure), "Nothing was changed. Try again."));
    } finally {
      setBusy(false);
      setConfirm(null);
    }
  }

  async function remove() {
    if (!api || busy) return;
    setBusy(true);
    try {
      await api.deleteMemory(entry.id);
      onRemoved("Deleted. It will not be suggested again from the same activity.");
    } catch (failure) {
      setMessage(conflictOr(asApiError(failure), "It was not deleted. Try again."));
    } finally {
      setBusy(false);
      setConfirm(null);
    }
  }

  function saveEdit(event: FormEvent) {
    event.preventDefault();
    const text = (editing ?? "").trim();
    if (!text) { setMessage({ tone: "error", text: "A memory cannot be empty." }); return; }
    void act("edit", text);
  }

  const name = `memory-${entry.id}`;
  return (
    <li data-memory-state={entry.state} data-stale={entry.stale || undefined} className="flex flex-col gap-3 rounded-md border border-line p-4">
      <div className="flex flex-wrap items-center gap-2">
        <Badge>{labelFor(MEMORY_KIND_LABELS, entry.kind)}</Badge>
        <Badge tone={STATE_TONES[entry.state] ?? "neutral"}>{labelFor(MEMORY_STATE_LABELS, entry.state)}</Badge>
        {entry.stale ? <Badge tone="warn">Stale: not used</Badge> : null}
      </div>
      {editing !== null ? (
        <form onSubmit={saveEdit} className="flex flex-col gap-3">
          <TextField label="Your wording" value={editing} maxLength={200} data-autofocus onChange={(e) => setEditing(e.target.value)} hint="Up to 200 characters." />
          <div className="flex flex-wrap gap-3">
            <Button type="submit" variant="primary" busy={busy}>Save</Button>
            <Button onClick={() => setEditing(null)}>Cancel</Button>
          </div>
        </form>
      ) : <p id={name} dir="auto" className="bidi-isolate text-base text-ink wrap-anywhere">{entry.text}</p>}
      <p className="text-sm text-ink-3">
        {entry.origin === "user" ? "Worded by you" : "Inferred from your tutor activity, not a confirmed fact"} · based on {plural(entry.support_count, "activity", "activities")} · updated {formatDateTime(entry.updated_at)}
      </p>
      <p className="text-sm text-ink-2" data-testid="memory-usage">{usage(entry, settings)}</p>
      {editing === null ? (
        <div role="group" aria-labelledby={name} className="flex flex-wrap gap-3">
          {entry.state === "inferred" ? <Button busy={busy} onClick={() => void act("confirm")}>Confirm</Button> : null}
          <Button variant="ghost" onClick={() => setEditing(entry.text)}>Edit</Button>
          {entry.state === "disabled" ? <Button variant="ghost" busy={busy} onClick={() => void act("enable")}>Turn on</Button>
            : <Button variant="ghost" busy={busy} onClick={() => void act("disable")}>Turn off</Button>}
          {entry.state === "inferred" ? <Button variant="ghost" onClick={() => setConfirm("reject")}>Reject…</Button>
            : <Button variant="ghost" onClick={() => setConfirm("delete")}>Delete…</Button>}
        </div>
      ) : null}
      <Status message={message} />
      <Dialog open={confirm !== null} onClose={() => setConfirm(null)} title={confirm === "reject" ? "Reject this memory?" : "Delete this memory?"}
        description="It is deleted, and the same activity cannot suggest it again.">
        <div className="flex flex-wrap gap-3">
          <Button variant="danger" busy={busy} onClick={() => void (confirm === "reject" ? act("reject") : remove())}>
            {confirm === "reject" ? "Reject memory" : "Delete memory"}
          </Button>
          <Button data-autofocus onClick={() => setConfirm(null)}>Keep it</Button>
        </div>
      </Dialog>
    </li>
  );
}

function SettingsForm({ settings, onSaved }: { settings: MemorySettings; onSaved: (settings: MemorySettings) => void }) {
  const api = useApi();
  const [draft, setDraft] = useState<MemorySettingsUpdate>({ extraction: settings.extraction, storage: settings.storage,
    use_in_context: settings.use_in_context, disclosure: settings.disclosure });
  const [message, setMessage] = useState<Message | null>(null);
  const [busy, setBusy] = useState(false);
  const changed = SETTINGS.some(({ key }) => draft[key] !== settings[key]);

  async function save(event: FormEvent) {
    event.preventDefault();
    if (!api || busy || !changed) return;
    setBusy(true);
    setMessage(null);
    try {
      const saved = await api.setMemorySettings(draft, settings.version);
      onSaved(saved);
      setMessage({ tone: "ok", text: saved.extraction || !settings.extraction ? "Settings saved." : "Settings saved. Existing memories are kept; clearing them is separate." });
    } catch (failure) {
      setMessage(conflictOr(asApiError(failure), "Settings were not saved. Try again."));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card aria-labelledby="memory-settings-heading" className="flex flex-col gap-4">
      <SectionTitle id="memory-settings-heading">Memory settings</SectionTitle>
      <p className="text-base text-ink-2">Each setting is independent and off until you turn it on. Sensitive topics such as health, politics or religion are never inferred.</p>
      <form onSubmit={save} className="flex flex-col gap-3">
        {SETTINGS.map(({ key, label, hint }) => (
          <div key={key} className="flex flex-col">
            <CheckboxField label={label} checked={draft[key]} onChange={(e) => setDraft({ ...draft, [key]: e.target.checked })} />
            <p className="pl-9 text-sm text-ink-3">{hint}</p>
          </div>
        ))}
        <p className="text-sm text-ink-2" data-testid="memory-extraction-state">
          {draft.extraction && draft.storage && draft.disclosure ? "New memories may be suggested after tutor activity."
            : "No new memories are suggested: that needs suggesting, keeping and sharing all on."}
        </p>
        <Button type="submit" variant="primary" busy={busy} disabled={!changed} className="self-start">Save settings</Button>
      </form>
      <Status message={message} />
    </Card>
  );
}

function ClearMemory({ count, onCleared }: { count: number; onCleared: () => void }) {
  const api = useApi();
  const [open, setOpen] = useState(false);
  const [typed, setTyped] = useState("");
  const [message, setMessage] = useState<Message | null>(null);
  const [busy, setBusy] = useState(false);

  async function clear(event: FormEvent) {
    event.preventDefault();
    if (!api || busy || typed !== CLEAR_PHRASE) return;
    setBusy(true);
    try {
      await api.clearMemory(typed);
      setOpen(false);
      setTyped("");
      setMessage({ tone: "ok", text: "Your memory was cleared. Earlier activity will not be used to suggest it again." });
      onCleared();
    } catch {
      setMessage({ tone: "error", text: "Nothing was cleared. Try again." });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card aria-labelledby="memory-clear-heading" className="flex flex-col gap-3">
      <SectionTitle id="memory-clear-heading">Clear all memory</SectionTitle>
      <p className="text-base text-ink-2">Deletes all {plural(count, "memory", "memories")}. Your settings, lessons and tutor history are kept.</p>
      <Button variant="danger" className="self-start" disabled={count === 0} onClick={() => setOpen(true)}>Clear memory…</Button>
      <Status message={message} />
      <Dialog open={open} onClose={() => setOpen(false)} title="Clear all memory?" description={`Type “${CLEAR_PHRASE}” to confirm. This cannot be undone.`}>
        <form onSubmit={clear} className="flex flex-col gap-4">
          <TextField label={`Type “${CLEAR_PHRASE}” to confirm`} value={typed} data-autofocus autoComplete="off" onChange={(e) => setTyped(e.target.value)} />
          <div className="flex flex-wrap gap-3">
            <Button type="submit" variant="danger" busy={busy} disabled={typed !== CLEAR_PHRASE}>Clear memory</Button>
            <Button onClick={() => setOpen(false)}>Cancel</Button>
          </div>
        </form>
      </Dialog>
    </Card>
  );
}

export function MemoryDashboard() {
  const api = useApi();
  const [data, reload] = useResource<[MemorySettings, MemoryList]>((c) => Promise.all([c.getMemorySettings(), c.listMemory()]), []);
  const [settingsOverride, setSettings] = useState<MemorySettings | null>(null);
  const [entriesOverride, setEntries] = useState<MemoryEntry[] | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const ready = data.status === "ready" ? data.data : null;
  const settings = settingsOverride ?? ready?.[0] ?? null;
  const entries = entriesOverride ?? ready?.[1].entries ?? null;
  const limit = ready?.[1].inferred_limit ?? 0;
  const inferred = (entries ?? []).filter((e) => e.state === "inferred").length;
  const uiState = data.status === "error" ? "error" : !settings || !entries ? "loading" : entries.length ? "ready" : "empty";

  return (
    <div data-ui-state={uiState} className="flex flex-col gap-6">
      <PageHeader title="My memory" description="What Chitragupta has learned about your interests and preferences from tutor activity, and how it may be used." />
      {data.status === "error" ? <ErrorState error={data.error} onRetry={reload} />
        : !settings || !entries ? (
          <>
            <LiveStatus>Loading your memory…</LiveStatus>
            <Skeleton className="h-64" />
          </>
        ) : (
          <div className="grid gap-8 xl:grid-cols-5">
            <section aria-labelledby="memory-list-heading" className="flex min-w-0 flex-col gap-4 xl:col-span-3">
              <SectionTitle id="memory-list-heading">Memories</SectionTitle>
              <LiveStatus>{plural(entries.length, "memory", "memories")} · {inferred} of at most {limit} inferred kept.</LiveStatus>
              {notice ? <p role="status" className="text-base text-success">{notice}</p> : null}
              {entries.length ? (
                <ul className="flex flex-col gap-3">
                  {entries.map((entry) => (
                    <MemoryEntryCard key={entry.id} entry={entry} settings={settings}
                      onChanged={(next) => setEntries(entries.map((e) => (e.id === next.id ? next : e)))}
                      onRemoved={(text) => { setEntries(entries.filter((e) => e.id !== entry.id)); setNotice(text); }} />
                  ))}
                </ul>
              ) : <p className="text-base text-ink-2">No memories are stored.</p>}
            </section>
            <aside aria-label="Memory controls" className="flex min-w-0 flex-col gap-6 xl:col-span-2">
              <SettingsForm settings={settings} onSaved={setSettings} />
              <ClearMemory count={entries.length} onCleared={() => {
                setEntries([]);
                // Clearing advances the settings version: reread it so the next settings save is not refused.
                api?.getMemorySettings().then(setSettings, () => undefined);
              }} />
            </aside>
          </div>
        )}
    </div>
  );
}
