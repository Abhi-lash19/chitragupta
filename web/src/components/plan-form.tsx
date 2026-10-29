"use client";
// The plan editor used to create a plan and to save an edited version (plan M7). Steps keep stable IDs across
// edits, reorders and deletions; a new step gets a fresh random ID. Statuses are kept as tracked. Nothing here
// performs a step.
import { useState, type FormEvent } from "react";
import type { PlanBody, PlanBodyOut, StepStatus } from "@/lib/api/types";
import { newOperationId } from "@/lib/citations";
import { Button, TextAreaField, TextField } from "./ui";
import { Status, toLines, type Message } from "./workflow-status";

const MAX_STEPS = 30;
const MAX_LINES = 10;
type StepDraft = { id: string; title: string; detail: string; status: StepStatus };
const LISTS = [
  { key: "assumptions", label: "Assumptions" },
  { key: "prerequisites", label: "Prerequisites" },
  { key: "risks", label: "Risks" },
  { key: "success_criteria", label: "Success criteria" },
] as const;
type ListKey = (typeof LISTS)[number]["key"];

export function PlanForm({ initial, references, submitLabel, busy, message, onSubmit, onCancel }: {
  initial: PlanBodyOut | null; references: string[]; submitLabel: string; busy: boolean; message: Message | null;
  onSubmit: (body: PlanBody) => void; onCancel: () => void;
}) {
  const [goal, setGoal] = useState(initial?.goal ?? "");
  const [steps, setSteps] = useState<StepDraft[]>(() => initial?.steps.length
    ? initial.steps.map((s) => ({ id: s.id, title: s.title, detail: s.detail, status: s.status }))
    : [{ id: newOperationId(), title: "", detail: "", status: "todo" }]);
  const [lists, setLists] = useState<Record<ListKey, string>>(() => Object.fromEntries(LISTS.map(({ key }) => [key, (initial?.[key] ?? []).join("\n")])) as Record<ListKey, string>);
  const [problem, setProblem] = useState<string | null>(null);
  const update = (index: number, change: Partial<StepDraft>) => setSteps((all) => all.map((s, i) => (i === index ? { ...s, ...change } : s)));
  const move = (index: number, by: number) => setSteps((all) => {
    const next = [...all];
    const [step] = next.splice(index, 1);
    next.splice(index + by, 0, step!);
    return next;
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    const kept = steps.filter((s) => s.title.trim() || s.detail.trim());
    if (!goal.trim()) { setProblem("Write the goal of the plan."); return; }
    if (kept.some((s) => !s.title.trim())) { setProblem("Every step needs a title."); return; }
    const parsed = Object.fromEntries(LISTS.map(({ key }) => [key, toLines(lists[key])])) as Record<ListKey, string[]>;
    const tooLong = LISTS.find(({ key }) => parsed[key].length > MAX_LINES || parsed[key].some((line) => line.length > 300));
    if (tooLong) { setProblem(`${tooLong.label}: at most ${MAX_LINES} lines of up to 300 characters.`); return; }
    setProblem(null);
    onSubmit({ goal: goal.trim(), references, ...parsed,
      steps: kept.map((s) => ({ id: s.id, title: s.title.trim(), detail: s.detail.trim(), status: s.status })) });
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-5">
      <TextAreaField label="Goal" value={goal} maxLength={500} data-autofocus onChange={(e) => setGoal(e.target.value)} />
      <fieldset className="flex flex-col gap-3">
        <legend className="text-sm font-medium text-ink-2">Steps</legend>
        <p className="text-base text-ink-2">Steps are only tracked: Chitragupta never performs them.</p>
        <ol className="flex flex-col gap-3">
          {steps.map((step, index) => (
            <li key={step.id} className="flex flex-col gap-3 rounded-md border border-line p-3">
              <TextField label={`Step ${index + 1} title`} value={step.title} maxLength={200} onChange={(e) => update(index, { title: e.target.value })} />
              <TextField label={`Step ${index + 1} detail (optional)`} value={step.detail} maxLength={1000} onChange={(e) => update(index, { detail: e.target.value })} />
              <div className="flex flex-wrap gap-3">
                <Button variant="ghost" disabled={index === 0} aria-label={`Move step ${index + 1} up`} onClick={() => move(index, -1)}>Move up</Button>
                <Button variant="ghost" disabled={index === steps.length - 1} aria-label={`Move step ${index + 1} down`} onClick={() => move(index, 1)}>Move down</Button>
                <Button variant="ghost" aria-label={`Remove step ${index + 1}`} onClick={() => setSteps((all) => all.filter((_, i) => i !== index))}>Remove</Button>
              </div>
            </li>
          ))}
        </ol>
        {steps.length < MAX_STEPS ? (
          <Button className="self-start" onClick={() => setSteps((all) => [...all, { id: newOperationId(), title: "", detail: "", status: "todo" }])}>Add step</Button>
        ) : <p className="text-sm text-ink-3">A plan has at most {MAX_STEPS} steps.</p>}
      </fieldset>
      {LISTS.map(({ key, label }) => (
        <TextAreaField key={key} label={`${label} (optional)`} value={lists[key]} hint={`One per line, up to ${MAX_LINES}.`}
          onChange={(e) => setLists({ ...lists, [key]: e.target.value })} />
      ))}
      <Status message={problem ? { tone: "error", text: problem } : message} />
      <div className="flex flex-wrap gap-3">
        <Button type="submit" variant="primary" busy={busy}>{submitLabel}</Button>
        <Button onClick={onCancel}>Cancel</Button>
      </div>
    </form>
  );
}
