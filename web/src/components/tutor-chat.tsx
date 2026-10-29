"use client";
// Resumable tutor for one lesson (plan M3 UI; invariants I1, I9, I10). Every request is an explicit action
// (ask, explain simply, show example, go deeper, practice). Each turn carries a key that is reused only to
// retry the same turn after an unknown outcome, so a lost response never duplicates a question. Queued,
// paused and uncertain answers are reported as such; fake answers are labelled. Editing replaces a question
// with a new turn; deleting removes one question with its answers; clearing removes the whole history.
import { useEffect, useState, type FormEvent } from "react";
import type { ApiError } from "@/lib/api/client";
import { asApiError, useApi } from "@/lib/api/provider";
import type { QueuedRunState, TutorAction, TutorMessage } from "@/lib/api/types";
import { RUN_STATE_TEXT, TUTOR_ACTION_LABELS, formatDateTime, labelFor } from "@/lib/format";
import { outcomeUnknown, useOperationKey } from "@/lib/operation";
import { usePolling } from "@/lib/polling";
import { Dialog } from "./dialog";
import { Badge, Button, Card, SectionTitle, Skeleton, TextAreaField } from "./ui";

const ACTIONS: TutorAction[] = ["ask", "explain_simply", "show_example", "go_deeper", "practice"];
const DEFAULT_TEXT: Record<TutorAction, string> = {
  ask: "", explain_simply: "Explain this lesson simply.", show_example: "Show an example from this lesson.",
  go_deeper: "Go deeper into this lesson.", practice: "Give me a practice exercise. Do not score me.",
};
// States where an answer may still arrive without anyone acting; others need a person (or never come).
const WAITING: (QueuedRunState | undefined)[] = [undefined, "queued", "leased", "retry_wait"];

type Message = { tone: "ok" | "warn" | "error"; text: string };
const TONE_CLASS = { ok: "text-success", warn: "text-warn", error: "text-danger" } as const;

function turnFailure(error: ApiError): Message {
  switch (error.code) {
    case "policy_required": return { tone: "error", text: "Nothing was sent: the tutor needs an active learning policy." };
    case "budget_exhausted": return { tone: "error", text: "Nothing was sent: a spending cap was reached." };
    case "context_too_large": return { tone: "error", text: "Nothing was sent: this request would exceed the context limit." };
    case "idempotency_conflict": return { tone: "error", text: "This turn changed while it was being sent. Send it again." };
    case "not_found": return { tone: "error", text: "That question no longer exists. The history was reloaded." };
    default: return { tone: "error", text: "Nothing was sent. Try again." };
  }
}

export function TutorChat({ lessonId }: { lessonId: string }) {
  const api = useApi();
  const askKey = useOperationKey();
  const editKey = useOperationKey();
  const [list, setList] = useState<{ id: string; messages: TutorMessage[] } | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [states, setStates] = useState<Record<string, QueuedRunState>>({});
  const [draft, setDraft] = useState("");
  const [editing, setEditing] = useState<{ id: string; text: string } | null>(null);
  const [confirm, setConfirm] = useState<{ kind: "delete"; id: string; number: number } | { kind: "clear" } | null>(null);
  const [message, setMessage] = useState<Message | null>(null);
  const [busy, setBusy] = useState(false);

  async function refresh(): Promise<boolean> {
    if (!api) return false;
    try {
      const result = await api.listTutorMessages(lessonId);
      setList({ id: lessonId, messages: result.messages });
      setLoadFailed(false);
      return true;
    } catch {
      setLoadFailed(true);
      return false;
    }
  }

  useEffect(() => {
    if (!api) return;
    let live = true;
    api.listTutorMessages(lessonId).then((result) => { if (live) setList({ id: lessonId, messages: result.messages }); },
      () => { if (live) setLoadFailed(true); });
    return () => { live = false; };
  }, [api, lessonId]);

  const messages = list?.id === lessonId ? list.messages : null;
  const answered = new Set((messages ?? []).flatMap((m) => (m.role === "assistant" && m.reply_to_id ? [m.reply_to_id] : [])));
  const unanswered = (messages ?? []).filter((m) => m.role === "user" && !answered.has(m.id));
  const poll = usePolling(unanswered.some((m) => WAITING.includes(states[m.id])), refresh);
  const questions = (messages ?? []).filter((m) => m.role === "user");

  async function send(action: TutorAction, event?: FormEvent) {
    event?.preventDefault();
    if (!api || busy) return;
    const text = draft.trim() || DEFAULT_TEXT[action];
    if (!text) { setMessage({ tone: "error", text: "Type a question first." }); return; }
    setBusy(true);
    setMessage(null);
    try {
      const turn = await api.askTutor(lessonId, { turn_key: askKey.keyFor(`${action}\n${text}`), action, text });
      askKey.settle();
      setStates((s) => ({ ...s, [turn.message_id]: turn.state }));
      setDraft("");
      setMessage({ tone: turn.state === "queued" ? "ok" : "warn", text: `Sent. ${labelFor(RUN_STATE_TEXT, turn.state)}` });
      await refresh();
    } catch (failure) {
      const error = asApiError(failure);
      if (outcomeUnknown(error)) {
        setMessage({ tone: "warn", text: "We could not confirm whether this was sent. Send it again: it will not be duplicated." });
      } else {
        askKey.settle();
        setMessage(turnFailure(error));
      }
    } finally {
      setBusy(false);
    }
  }

  async function saveEdit(event: FormEvent) {
    event.preventDefault();
    if (!api || busy || !editing) return;
    const text = editing.text.trim();
    if (!text) { setMessage({ tone: "error", text: "An edited question cannot be empty." }); return; }
    setBusy(true);
    setMessage(null);
    try {
      const turn = await api.editTutorMessage(lessonId, editing.id, { turn_key: editKey.keyFor(`${editing.id}\n${text}`), text });
      editKey.settle();
      setStates((s) => ({ ...s, [turn.message_id]: turn.state }));
      setEditing(null);
      setMessage({ tone: "ok", text: `Edited. Your edited question replaces the original and its answer. ${labelFor(RUN_STATE_TEXT, turn.state)}` });
      await refresh();
    } catch (failure) {
      const error = asApiError(failure);
      if (outcomeUnknown(error)) setMessage({ tone: "warn", text: "We could not confirm the edit. Save again: it will not be duplicated." });
      else { editKey.settle(); setMessage(turnFailure(error)); if (error.code === "not_found") { setEditing(null); await refresh(); } }
    } finally {
      setBusy(false);
    }
  }

  async function confirmed() {
    if (!api || busy || !confirm) return;
    setBusy(true);
    try {
      if (confirm.kind === "delete") {
        await api.deleteTutorMessage(lessonId, confirm.id);
        setMessage({ tone: "ok", text: `Question ${confirm.number} and its answers were deleted.` });
      } else {
        await api.clearLessonHistory(lessonId);
        setMessage({ tone: "ok", text: "The tutor history for this lesson was cleared." });
      }
      setEditing(null);
    } catch {
      setMessage({ tone: "error", text: confirm.kind === "delete" ? "The question was not deleted. Try again." : "The history was not cleared. Try again." });
    } finally {
      setBusy(false);
      setConfirm(null);
      await refresh();
    }
  }

  return (
    <Card aria-labelledby="tutor-heading" className="flex flex-col gap-4" data-polling={poll.state.phase}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <SectionTitle id="tutor-heading">Tutor</SectionTitle>
        {messages?.length ? <Button variant="ghost" onClick={() => setConfirm({ kind: "clear" })}>Clear history…</Button> : null}
      </div>
      <p className="text-base text-ink-2">The tutor answers from this lesson and its selected sources only. Answers are made only while the learning worker is running.</p>
      {!messages ? (loadFailed ? (
        <div className="flex flex-wrap items-center gap-3">
          <p className="text-base text-danger">The tutor history could not be loaded.</p>
          <Button onClick={() => void refresh()}>Try again</Button>
        </div>
      ) : <Skeleton className="h-24" />) : messages.length ? (
        <ol aria-label="Conversation" className="flex flex-col gap-3">
          {messages.map((m) => {
            const number = questions.indexOf(m) + 1;
            return (
              <li key={m.id} data-role={m.role} className={`flex flex-col gap-2 rounded-md border p-3 ${m.role === "user" ? "border-line bg-canvas" : "border-line"}`}>
                <div className="flex flex-wrap items-center gap-2 text-sm text-ink-3">
                  <span className="font-semibold text-ink">{m.role === "user" ? `You · question ${number}` : "Tutor"}</span>
                  {m.role === "user" ? <Badge>{labelFor(TUTOR_ACTION_LABELS, m.action)}</Badge> : null}
                  {m.fake ? <Badge tone="warn">Fake test output</Badge> : null}
                  <span>{formatDateTime(m.created_at)}</span>
                </div>
                {editing?.id === m.id ? (
                  <form onSubmit={saveEdit} className="flex flex-col gap-3">
                    <TextAreaField label={`Edit question ${number}`} value={editing.text} maxLength={2000} data-autofocus
                      onChange={(e) => setEditing({ id: m.id, text: e.target.value })} />
                    <div className="flex flex-wrap gap-3">
                      <Button type="submit" variant="primary" busy={busy}>Save edit</Button>
                      <Button onClick={() => setEditing(null)}>Cancel</Button>
                    </div>
                  </form>
                ) : <p dir="auto" className="bidi-isolate whitespace-pre-wrap text-base text-ink wrap-anywhere">{m.text}</p>}
                {m.role === "user" && !answered.has(m.id) ? (
                  <p className="text-sm text-ink-2" data-testid="turn-state">
                    {states[m.id] ? labelFor(RUN_STATE_TEXT, states[m.id]!) : "Waiting for an answer. Answers are made only while the learning worker is running."}
                  </p>
                ) : null}
                {m.role === "user" && editing?.id !== m.id ? (
                  <div className="flex flex-wrap gap-3">
                    <Button variant="ghost" aria-label={`Edit question ${number}`} onClick={() => setEditing({ id: m.id, text: m.text })}>Edit</Button>
                    <Button variant="ghost" aria-label={`Delete question ${number}`} onClick={() => setConfirm({ kind: "delete", id: m.id, number })}>Delete</Button>
                  </div>
                ) : null}
              </li>
            );
          })}
        </ol>
      ) : <p className="text-base text-ink-2">No questions yet.</p>}
      <form onSubmit={(e) => void send("ask", e)} className="flex flex-col gap-3">
        <TextAreaField label="Your question" value={draft} maxLength={2000} onChange={(e) => setDraft(e.target.value)}
          hint="Ask needs a question. The other actions use your text, or a standard request when it is empty." />
        <div role="group" aria-label="Tutor actions" className="flex flex-wrap gap-3">
          {ACTIONS.map((action) => (
            <Button key={action} type={action === "ask" ? "submit" : "button"} variant={action === "ask" ? "primary" : "secondary"} busy={busy}
              onClick={action === "ask" ? undefined : () => void send(action)}>
              {labelFor(TUTOR_ACTION_LABELS, action)}
            </Button>
          ))}
        </div>
      </form>
      <div role="status" aria-live="polite" className="flex flex-wrap items-center gap-3">
        {message ? <p className={`text-base ${TONE_CLASS[message.tone]}`}>{message.text}</p> : null}
        {poll.state.phase === "idle" ? <Button onClick={poll.resume}>Check for answers</Button> : null}
      </div>
      <Dialog open={confirm !== null} onClose={() => setConfirm(null)}
        title={confirm?.kind === "clear" ? "Clear the tutor history?" : "Delete this question?"}
        description={confirm?.kind === "clear"
          ? "Every question and answer in this lesson is deleted. The lesson, its versions and your progress are kept."
          : "The question, its earlier edits and its answers are deleted. Nothing else changes."}>
        <div className="flex flex-wrap gap-3">
          <Button variant="danger" busy={busy} onClick={confirmed}>{confirm?.kind === "clear" ? "Clear history" : "Delete question"}</Button>
          <Button data-autofocus onClick={() => setConfirm(null)}>Keep it</Button>
        </div>
      </Dialog>
    </Card>
  );
}
