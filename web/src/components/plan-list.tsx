"use client";
// Plans and brainstorms (plan M7). A plan is written by the person (or adopted from a labelled model draft) and
// its steps are only tracked. A brainstorm is speculative and uses only the 1-8 saved items the person ticks.
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { asApiError, useApi, useResource } from "@/lib/api/provider";
import type { BrainstormList, ItemSummary, PlanBody, PlanList } from "@/lib/api/types";
import { PLAN_STATE_LABELS, formatDateTime, labelFor } from "@/lib/format";
import { outcomeUnknown, useOperationKey } from "@/lib/operation";
import { Dialog } from "./dialog";
import { InboxIcon } from "./icons";
import { PlanForm } from "./plan-form";
import { suggestionLabel } from "./source-selector";
import { ErrorState } from "./states";
import { Badge, Button, LiveStatus, PageHeader, SectionTitle, Skeleton, StatePanel, TextAreaField, TextField, type Tone } from "./ui";
import { Status, failure, type Message } from "./workflow-status";

export const MAX_BRAINSTORM_ITEMS = 8;
const SHOWN = 25;
const LINK = "inline-flex min-h-11 items-center font-medium text-accent-strong underline underline-offset-2";
export const PLAN_STATE_TONES: Record<string, Tone> = { active: "accent", paused: "warn", abandoned: "neutral" };

/** Creates a plan, optionally from a brainstorm; on success opens it. */
export function NewPlanForm({ brainstormId, references, onCancel }: { brainstormId?: string; references: string[]; onCancel: () => void }) {
  const api = useApi();
  const router = useRouter();
  const operation = useOperationKey();
  const [message, setMessage] = useState<Message | null>(null);
  const [busy, setBusy] = useState(false);

  async function create(body: PlanBody) {
    if (!api || busy) return;
    setBusy(true);
    setMessage(null);
    try {
      const plan = await api.createPlan({ body, brainstorm_id: brainstormId ?? null, client_operation_id: operation.keyFor(JSON.stringify(body)) });
      operation.settle();
      router.push(`/plans/${plan.id}`);
    } catch (problem) {
      const error = asApiError(problem);
      if (outcomeUnknown(error)) setMessage({ tone: "warn", text: `We could not confirm whether the plan was created. Create it again: it will not be duplicated. (${error.code})` });
      else { operation.settle(); setMessage(failure(error, "Nothing was created.")); }
    } finally {
      setBusy(false);
    }
  }

  return <PlanForm initial={null} references={references} submitLabel="Create plan" busy={busy} message={message} onSubmit={(body) => void create(body)} onCancel={onCancel} />;
}

function BrainstormSelector({ onCancel }: { onCancel: () => void }) {
  const api = useApi();
  const router = useRouter();
  const operation = useOperationKey();
  const [query, setQuery] = useState("");
  const [searched, setSearched] = useState("");
  const [items] = useResource<ItemSummary[]>((c) => (searched ? c.searchItems({ q: searched, limit: SHOWN }) : c.listItems({ limit: SHOWN })).then((p) => p.items), [searched]);
  const [question, setQuestion] = useState("");
  const [chosen, setChosen] = useState<Map<string, string>>(new Map());
  const [message, setMessage] = useState<Message | null>(null);
  const [busy, setBusy] = useState(false);
  const full = chosen.size >= MAX_BRAINSTORM_ITEMS;
  const shown = items.status === "ready" ? items.data.filter((i) => !i.removed) : [];
  // A stable order: the current results, then chosen items from earlier searches.
  const choices = [...shown.map((i) => ({ id: i.id, label: suggestionLabel(i) })),
    ...[...chosen].filter(([id]) => !shown.some((i) => i.id === id)).map(([id, label]) => ({ id, label }))];

  function toggle(id: string, label: string, checked: boolean) {
    const next = new Map(chosen);
    if (checked && !full) next.set(id, label);
    else if (!checked) next.delete(id);
    setChosen(next);
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!api || busy) return;
    const ids = [...chosen.keys()];
    if (!question.trim()) { setMessage({ tone: "error", text: "Write what you want to brainstorm about." }); return; }
    if (!ids.length) { setMessage({ tone: "error", text: `Choose between 1 and ${MAX_BRAINSTORM_ITEMS} saved items.` }); return; }
    const body = { question: question.trim(), item_ids: ids };
    setBusy(true);
    setMessage(null);
    try {
      const brainstorm = await api.createBrainstorm({ ...body, client_operation_id: operation.keyFor(JSON.stringify(body)) });
      operation.settle();
      router.push(`/brainstorms/${brainstorm.id}`);
    } catch (problem) {
      const error = asApiError(problem);
      if (outcomeUnknown(error)) setMessage({ tone: "warn", text: `We could not confirm whether it was created. Create it again: it will not be duplicated. (${error.code})` });
      else { operation.settle(); setMessage(failure(error, "Nothing was created.")); }
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-4" data-testid="brainstorm-selector">
      <TextAreaField label="What do you want to brainstorm?" value={question} maxLength={500} data-autofocus onChange={(e) => setQuestion(e.target.value)}
        hint="A brainstorm is speculative: ideas to consider, not facts or advice." />
      <fieldset className="flex flex-col gap-2">
        <legend className="text-sm font-medium text-ink-2">Saved items</legend>
        <p className="text-base text-ink-2">Choose 1 to {MAX_BRAINSTORM_ITEMS} items. Only the items you tick are used.</p>
        <div className="flex flex-wrap items-end gap-3">
          <div className="min-w-0 flex-1">
            <TextField label="Find items" type="search" value={query} onChange={(e) => setQuery(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); setSearched(query.trim()); } }} />
          </div>
          <Button onClick={() => setSearched(query.trim())}>Find</Button>
        </div>
        <p role="status" aria-live="polite" className="text-sm font-medium text-ink" data-testid="item-count">
          {chosen.size} of {MAX_BRAINSTORM_ITEMS} selected{full ? ". Untick one to choose another." : ""}
        </p>
        {items.status === "loading" ? <Skeleton className="h-24" />
          : items.status === "error" ? <p className="text-base text-danger">Items could not be loaded. ({items.error.code})</p> : null}
        <ul className="flex flex-col gap-2">
          {choices.map((choice) => (
            <li key={choice.id}>
              <label className="flex min-h-11 cursor-pointer items-center gap-3 rounded-md px-1 text-base text-ink">
                <input type="checkbox" className="size-5 shrink-0 accent-accent" checked={chosen.has(choice.id)} disabled={!chosen.has(choice.id) && full}
                  onChange={(e) => toggle(choice.id, choice.label, e.target.checked)} />
                <span className="wrap-anywhere">{choice.label}</span>
              </label>
            </li>
          ))}
        </ul>
        {items.status === "ready" && !choices.length ? <p className="text-base text-ink-2">No items found.</p> : null}
      </fieldset>
      <Status message={message} />
      <div className="flex flex-wrap gap-3">
        <Button type="submit" variant="primary" busy={busy}>Create brainstorm</Button>
        <Button onClick={onCancel}>Cancel</Button>
      </div>
    </form>
  );
}

function BrainstormsSection() {
  const [brainstorms] = useResource<BrainstormList>((c) => c.listBrainstorms(), []);
  if (brainstorms.status === "error") return <p className="text-base text-danger">Brainstorms could not be loaded. ({brainstorms.error.code})</p>;
  if (brainstorms.status !== "ready" || !brainstorms.data.brainstorms.length) return null;
  return (
    <section aria-labelledby="brainstorms-heading" className="flex flex-col gap-3">
      <SectionTitle id="brainstorms-heading">Your brainstorms</SectionTitle>
      <ul className="flex flex-col gap-3" aria-label="Your brainstorms">
        {brainstorms.data.brainstorms.map((b) => (
          <li key={b.id}>
            <Link href={`/brainstorms/${b.id}`} prefetch={false}
              className="flex flex-col gap-2 rounded-lg border border-line bg-surface p-4 shadow-sm hover:border-control hover:shadow-md">
              <span dir="auto" className="bidi-isolate font-semibold text-ink wrap-anywhere">{b.question}</span>
              <span className="flex flex-wrap items-center gap-2 text-sm text-ink-3">
                <Badge tone="warn">Speculative</Badge>
                <span>{b.versions} {b.versions === 1 ? "version" : "versions"} · {formatDateTime(b.created_at)}</span>
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}

export function PlansIndex() {
  const [plans, reload] = useResource<PlanList>((c) => c.listPlans(), []);
  const [dialog, setDialog] = useState<"plan" | "brainstorm" | null>(null);
  const list = plans.status === "ready" ? plans.data.plans : null;
  const uiState = plans.status === "error" ? "error" : !list ? "loading" : list.length ? "ready" : "empty";
  return (
    <div data-ui-state={uiState} className="flex flex-col gap-6">
      <PageHeader title="Plans" description={<>
        <p>Plans you write and track yourself; steps are never performed for you. Brainstorms explore ideas from saved items you choose.</p>
        <nav aria-label="Related sections" className="flex flex-wrap gap-4">
          <Link href="/connections" prefetch={false} className={LINK}>Connections</Link>
          <Link href="/research" prefetch={false} className={LINK}>Research</Link>
        </nav>
      </>}>
        <div className="flex flex-wrap gap-3">
          <Button variant="primary" onClick={() => setDialog("plan")}>New plan…</Button>
          <Button onClick={() => setDialog("brainstorm")}>New brainstorm…</Button>
        </div>
      </PageHeader>
      {plans.status === "error" ? <ErrorState error={plans.error} onRetry={reload} />
        : !list ? (
          <>
            <LiveStatus>Loading plans…</LiveStatus>
            {Array.from({ length: 2 }, (_, i) => <Skeleton key={i} className="h-20" />)}
          </>
        ) : !list.length ? (
          <StatePanel icon={<InboxIcon />} title="No plans yet">Write a plan, or start with a brainstorm from saved items.</StatePanel>
        ) : (
          <section aria-labelledby="plans-heading" className="flex flex-col gap-3">
            <SectionTitle id="plans-heading">Your plans</SectionTitle>
            <ul className="flex flex-col gap-3" aria-label="Your plans">
              {list.map((plan) => (
                <li key={plan.id}>
                  <Link href={`/plans/${plan.id}`} prefetch={false}
                    className="flex flex-col gap-2 rounded-lg border border-line bg-surface p-4 shadow-sm hover:border-control hover:shadow-md">
                    <span dir="auto" className="bidi-isolate font-semibold text-ink wrap-anywhere">{plan.goal}</span>
                    <span className="flex flex-wrap items-center gap-2 text-sm text-ink-3">
                      <Badge tone={PLAN_STATE_TONES[plan.state] ?? "neutral"}>{labelFor(PLAN_STATE_LABELS, plan.state)}</Badge>
                      <span>Updated {formatDateTime(plan.updated_at)}</span>
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          </section>
        )}
      <BrainstormsSection />
      <Dialog open={dialog === "plan"} onClose={() => setDialog(null)} title="New plan" variant="sheet" description="Write the goal and the steps you will track.">
        {dialog === "plan" ? <NewPlanForm references={[]} onCancel={() => setDialog(null)} /> : null}
      </Dialog>
      <Dialog open={dialog === "brainstorm"} onClose={() => setDialog(null)} title="New brainstorm" variant="sheet"
        description="A speculative brainstorm from saved items you select.">
        {dialog === "brainstorm" ? <BrainstormSelector onCancel={() => setDialog(null)} /> : null}
      </Dialog>
    </div>
  );
}
