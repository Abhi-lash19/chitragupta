"use client";
// One action plan (plan M7). Steps are tracked only: their status is what the person marks, and there is no
// control that performs, runs or sends anything for a step. Every edit, reorder, deletion, status change and
// pause/resume/abandon carries the version shown (If-Match); a change made elsewhere is refused and re-read,
// never overwritten. Each version is attributed (you or a model draft, fake when offline) and stays readable.
import Link from "next/link";
import { useState } from "react";
import { asApiError, useApi, useResource } from "@/lib/api/provider";
import type { Plan, PlanAction, PlanBody, PlanBodyOut, PlanVersion, StepStatus } from "@/lib/api/types";
import { PLAN_STATE_LABELS, STEP_STATUS_LABELS, formatDateTime, labelFor } from "@/lib/format";
import { Dialog } from "./dialog";
import { DraftsPanel } from "./drafts-panel";
import { PlanForm } from "./plan-form";
import { PLAN_STATE_TONES } from "./plan-list";
import { Badge, Button, Card, SectionTitle, SelectField, Skeleton } from "./ui";
import { LineList, Status, failure, type Message } from "./workflow-status";

const LINK = "inline-flex min-h-11 items-center font-medium text-accent-strong underline underline-offset-2";
const STATUS_OPTIONS = Object.entries(STEP_STATUS_LABELS) as [string, string][];

function PlanDetails({ body }: { body: PlanBodyOut }) {
  return (
    <div className="flex flex-col gap-3">
      <LineList title="Assumptions" items={body.assumptions} />
      <LineList title="Prerequisites" items={body.prerequisites} />
      <LineList title="Risks" items={body.risks} />
      <LineList title="Success criteria" items={body.success_criteria} />
    </div>
  );
}

function VersionDialog({ planId, versionId, onClose }: { planId: string; versionId: string | null; onClose: () => void }) {
  const [version] = useResource<PlanVersion>(versionId ? (c) => c.getPlanVersion(planId, versionId) : null, [planId, versionId]);
  const v = version.status === "ready" ? version.data : null;
  return (
    <Dialog open={versionId !== null} onClose={onClose} title={v ? `Plan version ${v.number}` : "Plan version"} variant="sheet"
      description="An earlier version, read only.">
      <div className="flex flex-col gap-4">
        {version.status === "error" ? <p role="status" className="text-base text-danger">This version could not be loaded. ({version.error.code})</p>
          : !v ? <Skeleton className="h-40" /> : (
            <>
              <div className="flex flex-wrap gap-2">
                {v.author === "model" ? <Badge tone="accent">Model draft</Badge> : <Badge tone="success">Your edit</Badge>}
                {v.fake ? <Badge tone="warn">Fake/offline</Badge> : null}
              </div>
              <p dir="auto" className="bidi-isolate text-base text-ink wrap-anywhere">Goal: {v.body.goal}</p>
              <ol className="flex list-decimal flex-col gap-1 pl-6" aria-label="Steps in this version">
                {v.body.steps.map((s) => <li key={s.id} dir="auto" className="bidi-isolate text-base text-ink-2 wrap-anywhere">{s.title} ({labelFor(STEP_STATUS_LABELS, s.status)})</li>)}
              </ol>
              <PlanDetails body={v.body} />
            </>
          )}
        <Button data-autofocus onClick={onClose} className="self-start">Close</Button>
      </div>
    </Dialog>
  );
}

export function PlanWorkspace({ plan, refresh, onChange, onDeleted }: {
  plan: Plan; refresh: () => Promise<void>; onChange: (plan: Plan) => void; onDeleted: () => void;
}) {
  const api = useApi();
  const [dialog, setDialog] = useState<"edit" | "abandon" | "delete" | null>(null);
  const [editKey, setEditKey] = useState(0);
  const [viewing, setViewing] = useState<string | null>(null);
  const [message, setMessage] = useState<Message | null>(null);
  const [editMessage, setEditMessage] = useState<Message | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const abandoned = plan.state === "abandoned";

  async function run(key: string, action: () => Promise<Plan | void>, done: string, what = "Nothing was changed.") {
    if (!api || busy) return;
    setBusy(key);
    setMessage(null);
    try {
      const next = await action();
      if (next) onChange(next);
      setMessage({ tone: "ok", text: done });
      return true;
    } catch (problem) {
      const error = asApiError(problem);
      setMessage(failure(error, what));
      if (error.code === "version_mismatch") await refresh();
      return false;
    } finally {
      setBusy(null);
    }
  }

  async function save(body: PlanBody) {
    if (!api || busy) return;
    setBusy("edit");
    setEditMessage(null);
    try {
      onChange(await api.updatePlan(plan.id, body, plan.version));
      setDialog(null);
      setMessage({ tone: "ok", text: "Saved as a new version. Earlier versions are kept." });
    } catch (problem) {
      const error = asApiError(problem);
      setEditMessage(failure(error, "The plan was not saved."));
    } finally {
      setBusy(null);
    }
  }

  const control = (action: PlanAction, done: string) => void run(action, () => api!.controlPlan(plan.id, action, plan.version), done).then(() => setDialog(null));

  return (
    <div className="flex flex-col gap-6">
      <header className="flex flex-col gap-2">
        <p className="text-sm text-ink-3">Plan</p>
        <h1 className="bidi-isolate font-serif text-2xl font-semibold text-ink wrap-anywhere lg:text-3xl">{plan.body.goal}</h1>
        <div className="flex flex-wrap items-center gap-2 text-sm text-ink-3">
          <Badge tone={PLAN_STATE_TONES[plan.state] ?? "neutral"}>{labelFor(PLAN_STATE_LABELS, plan.state)}</Badge>
          <span>Updated {formatDateTime(plan.updated_at)}</span>
          {plan.brainstorm_id ? <Link href={`/brainstorms/${plan.brainstorm_id}`} prefetch={false} className={LINK}>From a brainstorm</Link> : null}
        </div>
      </header>
      <Status message={message} onReload={() => void refresh()} />
      <div className="grid gap-8 xl:grid-cols-5">
        <div className="flex min-w-0 flex-col gap-6 xl:col-span-3">
          <Card aria-labelledby="steps-heading" className="flex flex-col gap-4">
            <SectionTitle id="steps-heading">Steps</SectionTitle>
            <p className="text-base text-ink-2" data-testid="tracking-only">Steps are only tracked here. Chitragupta never performs a step or acts on your behalf.</p>
            {plan.body.steps.length ? (
              <ol className="flex flex-col gap-3" aria-label="Plan steps">
                {plan.body.steps.map((step, n) => (
                  <li key={step.id} data-step-id={step.id} data-step-status={step.status} className="flex flex-col gap-2 rounded-md border border-line p-3">
                    <p dir="auto" className="bidi-isolate text-base font-semibold text-ink wrap-anywhere">{n + 1}. {step.title}</p>
                    {step.detail ? <p dir="auto" className="bidi-isolate text-base text-ink-2 wrap-anywhere">{step.detail}</p> : null}
                    <div className="max-w-xs">
                      <SelectField label={`Status of step ${n + 1}`} value={step.status} options={STATUS_OPTIONS} disabled={abandoned}
                        aria-busy={busy === step.id || undefined}
                        onChange={(e) => void run(step.id, () => api!.setPlanStep(plan.id, step.id, e.target.value as StepStatus, plan.version),
                          `Step ${n + 1} marked “${labelFor(STEP_STATUS_LABELS, e.target.value)}”.`)} />
                    </div>
                  </li>
                ))}
              </ol>
            ) : <p className="text-base text-ink-2">No steps yet.</p>}
            <PlanDetails body={plan.body} />
            <div className="flex flex-wrap gap-3">
              <Button disabled={abandoned} onClick={() => { setEditKey((k) => k + 1); setEditMessage(null); setDialog("edit"); }}>Edit plan…</Button>
              {plan.state === "active" ? <Button variant="ghost" busy={busy === "pause"} onClick={() => control("pause", "Paused. Nothing about the plan changed.")}>Pause plan</Button> : null}
              {plan.state === "paused" ? <Button variant="ghost" busy={busy === "resume"} onClick={() => control("resume", "Resumed.")}>Resume plan</Button> : null}
              {!abandoned ? <Button variant="ghost" onClick={() => setDialog("abandon")}>Abandon…</Button> : null}
              <Button variant="ghost" onClick={() => setDialog("delete")}>Delete plan…</Button>
            </div>
            {abandoned ? <p className="text-base text-ink-2">This plan is abandoned. It stays readable, and can no longer be edited.</p> : null}
          </Card>
          {plan.references.length ? (
            <Card aria-labelledby="references-heading" className="flex flex-col gap-2">
              <SectionTitle id="references-heading">Saved items it refers to</SectionTitle>
              <ul className="flex flex-col gap-2">
                {plan.references.map((ref, n) => (
                  <li key={ref.item_id} className="flex flex-wrap items-center gap-2">
                    {ref.available ? <Link href={`/items/${ref.item_id}`} prefetch={false} className={LINK}>Item {n + 1}</Link>
                      : <span className="text-base text-ink-2">Item {n + 1}</span>}
                    {ref.available ? null : <Badge tone="warn">No longer in your library</Badge>}
                  </li>
                ))}
              </ul>
            </Card>
          ) : null}
        </div>
        <div className="flex min-w-0 flex-col gap-6 xl:col-span-2">
          <Card aria-labelledby="history-heading" className="flex flex-col gap-3">
            <SectionTitle id="history-heading">Version history</SectionTitle>
            <ol className="flex flex-col gap-2" aria-label="Plan versions">
              {[...plan.versions].sort((a, b) => b.number - a.number).map((v) => (
                <li key={v.id} className="flex flex-wrap items-center gap-2">
                  <span className="text-base text-ink">Version {v.number}</span>
                  {v.author === "model" ? <Badge tone="accent">Model draft</Badge> : <Badge>Your edit</Badge>}
                  {v.fake ? <Badge tone="warn">Fake/offline</Badge> : null}
                  <span className="text-sm text-ink-3">{formatDateTime(v.created_at)}</span>
                  <Button variant="ghost" aria-label={`View version ${v.number}`} onClick={() => setViewing(v.id)}>View</Button>
                </li>
              ))}
            </ol>
          </Card>
          <DraftsPanel kind="plan" parentId={plan.id} expectedVersion={plan.version} onAdopted={() => void refresh()} onStale={() => void refresh()}
            blocked={abandoned ? "This plan is abandoned." : null} />
        </div>
      </div>
      <VersionDialog planId={plan.id} versionId={viewing} onClose={() => setViewing(null)} />
      <Dialog open={dialog === "edit"} onClose={() => setDialog(null)} title="Edit plan" variant="sheet"
        description="Saving adds a new version. Step IDs and statuses are kept; earlier versions stay readable.">
        {dialog === "edit" ? (
          <PlanForm key={editKey} initial={plan.body} references={plan.body.references} submitLabel="Save as new version" busy={busy === "edit"}
            message={editMessage} onSubmit={(body) => void save(body)} onCancel={() => setDialog(null)} />
        ) : null}
        {editMessage?.stale ? <Button className="mt-3" onClick={() => { setDialog(null); void refresh(); }}>Close and reload the plan</Button> : null}
      </Dialog>
      <Dialog open={dialog === "abandon"} onClose={() => setDialog(null)} title="Abandon this plan?"
        description="It stays readable with its history, but can no longer be edited or tracked.">
        <div className="flex flex-wrap gap-3">
          <Button variant="danger" busy={busy === "abandon"} onClick={() => control("abandon", "Abandoned. The plan and its history are kept.")}>Abandon plan</Button>
          <Button data-autofocus onClick={() => setDialog(null)}>Keep it</Button>
        </div>
      </Dialog>
      <Dialog open={dialog === "delete"} onClose={() => setDialog(null)} title="Delete this plan?" description="The plan, its versions and drafts are deleted. Saved items are kept.">
        <div className="flex flex-wrap gap-3">
          <Button variant="danger" busy={busy === "delete"} onClick={() => void run("delete", () => api!.deletePlan(plan.id), "Deleted.").then((ok) => { setDialog(null); if (ok) onDeleted(); })}>Delete plan</Button>
          <Button data-autofocus onClick={() => setDialog(null)}>Keep it</Button>
        </div>
      </Dialog>
    </div>
  );
}
