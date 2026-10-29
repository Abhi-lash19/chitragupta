"use client";
// Learning status and controls (plan M1 "UI baseline", M2 "UI"; invariants I6, I10). Coverage counts each
// current library item exactly once; money, holds and caps are shown separately and never as progress.
// Mutations only record a policy or queue work: cards are made by the separately started worker.
import Link from "next/link";
import { useCallback, useEffect, useState, type FormEvent, type ReactNode } from "react";
import type { ApiClient, ApiError } from "@/lib/api/client";
import { asApiError, useApi } from "@/lib/api/provider";
import type { Batch, BatchAction, Coverage, Policy, PolicyState, PolicyUpdate } from "@/lib/api/types";
import { newOperationId } from "@/lib/citations";
import { formatCount, formatDateTime, formatMicros, parseMicros, plural } from "@/lib/format";
import { usePolling, type PollState } from "@/lib/polling";
import { Dialog } from "./dialog";
import { AlertIcon, LearningIcon } from "./icons";
import { ErrorState } from "./states";
import { Badge, Button, Card, CheckboxField, LiveStatus, PageHeader, SectionTitle, SelectField, Skeleton, TextField, type Tone } from "./ui";

type Snapshot = { coverage: Coverage; policy: PolicyState; batches: Batch[] };

export const BUCKETS: [keyof Coverage["buckets"], string, string][] = [
  ["full", "Full card", "A card from the item's text"],
  ["limited", "Limited card", "Too little source text for a full card"],
  ["waiting", "Waiting", "Queued for the learning worker"],
  ["active", "In progress", "Being generated now"],
  ["retry", "Retrying", "Waiting to retry after an attempt that was not sent"],
  ["paused", "Paused", "Held until a policy or batch allows it"],
  ["uncertain", "Uncertain", "Outcome unknown; never retried automatically"],
  ["failed", "Failed", "No card was saved"],
  ["cancelled", "Cancelled", "Stopped before a card was made"],
  ["superseded", "Superseded", "Replaced by newer work"],
];

const OPEN_RUNS = ["queued", "leased", "retry_wait"];
const SESSION_ERRORS = ["unauthenticated", "csrf_failed", "origin_rejected"];

/** Work that can still change without the person doing anything: only then is polling useful. */
function activeWork({ coverage, batches }: Snapshot): boolean {
  if (coverage.paused_reason !== null) return false;
  const { waiting, active, retry } = coverage.buckets;
  return waiting + active + retry > 0
    || batches.some((b) => b.state === "active" && OPEN_RUNS.some((s) => (b.states[s] ?? 0) > 0));
}

async function snapshot(api: ApiClient): Promise<Snapshot> {
  const [coverage, policy, batches] = await Promise.all([api.getLearningCoverage(), api.getLearningPolicy(), api.listLearningBatches()]);
  return { coverage, policy, batches: batches.batches };
}

export function LearningDashboard() {
  const api = useApi();
  const [data, setData] = useState<Snapshot | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [refreshFailed, setRefreshFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (!api) return;
    let live = true;
    snapshot(api).then(
      (next) => { if (live) { setData(next); setError(null); } },
      (failure: unknown) => { if (live) setError(asApiError(failure)); },
    );
    return () => { live = false; };
  }, [api, attempt]);

  const tick = useCallback(async () => {
    if (!api) return false;
    try {
      const [coverage, batches] = await Promise.all([api.getLearningCoverage(), api.listLearningBatches()]);
      setData((previous) => previous && { ...previous, coverage, batches: batches.batches });
      setRefreshFailed(false);
      return true;
    } catch (failure) {
      const problem = asApiError(failure);
      if (SESSION_ERRORS.includes(problem.code)) setError(problem);   // an ended session stops polling
      else setRefreshFailed(true);
      return false;
    }
  }, [api]);

  const { state: poll, resume } = usePolling(Boolean(data && !error && activeWork(data)), tick);
  const reload = useCallback(() => setAttempt((n) => n + 1), []);

  const uiState = error ? "error" : !data ? "loading" : data.coverage.paused_reason ? "paused" : "ready";
  return (
    <div data-ui-state={uiState} data-polling={poll.phase} data-poll-delay={poll.delay} data-refreshes={poll.refreshes} className="flex flex-col gap-6">
      <PageHeader title="Learning" description="Automatic categories and short, evidence-aware cards for every saved item.">
        <nav aria-label="Learning sections" className="flex flex-wrap gap-4">
          <Link href="/lessons" prefetch={false} className="inline-flex min-h-11 items-center font-medium text-accent-strong underline underline-offset-2">Lessons</Link>
          <Link href="/memory" prefetch={false} className="inline-flex min-h-11 items-center font-medium text-accent-strong underline underline-offset-2">My memory</Link>
          <Link href="/research" prefetch={false} className="inline-flex min-h-11 min-w-11 items-center font-medium text-accent-strong underline underline-offset-2">Research</Link>
          <Link href="/plans" prefetch={false} className="inline-flex min-h-11 min-w-11 items-center font-medium text-accent-strong underline underline-offset-2">Plans</Link>
          <Link href="/connections" prefetch={false} className="inline-flex min-h-11 min-w-11 items-center font-medium text-accent-strong underline underline-offset-2">Connections</Link>
        </nav>
      </PageHeader>
      {error ? (
        <ErrorState error={error} onRetry={() => { setError(null); reload(); }} />
      ) : !data ? (
        <>
          <LiveStatus>Loading learning status…</LiveStatus>
          <Skeleton className="h-32" />
          <Skeleton className="h-48" />
        </>
      ) : (
        <>
          {data.policy.policy?.fake ? (
            <p className="rounded-md border border-warn bg-warn-soft px-4 py-3 text-base text-warn">
              <strong className="font-semibold">Fake provider.</strong> Cards and labels made under this policy are offline test output, not an analysis
              of your items, and no real money is spent.
            </p>
          ) : null}
          <StatusCard data={data} poll={poll} refreshFailed={refreshFailed} onResume={resume} />
          <CoverageCard coverage={data.coverage} onChanged={reload} />
          <SpendCard coverage={data.coverage} policy={data.policy.policy} />
          <BatchesCard batches={data.batches} usable={data.coverage.paused_reason === null} onChanged={reload} />
          <PolicyCard state={data.policy} onChanged={reload} />
        </>
      )}
    </div>
  );
}

function StatusCard({ data, poll, refreshFailed, onResume }: { data: Snapshot; poll: PollState; refreshFailed: boolean; onResume: () => void }) {
  const { coverage } = data;
  const open = coverage.buckets.waiting + coverage.buckets.active + coverage.buckets.retry;
  const [title, text]: [string, ReactNode] = coverage.paused_reason === "policy_required"
    ? ["Learning is paused: no policy", "Nothing is sent to an AI provider until a learning policy with a provider, data sharing and a budget is set."]
    : coverage.paused_reason === "policy_inactive"
      ? ["Learning is paused: policy not active", "The latest policy is revoked, expired, or does not allow sharing source text and saving cards. Unstarted work stays paused."]
      : open > 0
        ? ["Learning is working", <>{plural(open, "item")} waiting or in progress. Queued work runs only while the learning worker is running (<code className="font-mono text-sm">chitragupta learning-run</code>).</>]
        : ["Learning is up to date", "No work is waiting. New imports are queued automatically while the policy stays active."];
  const status = poll.phase === "live" ? "Updating every 5 seconds while work is active."
    : poll.phase === "backoff" ? `Could not refresh the status. Trying again in ${Math.round(poll.delay / 1000)} seconds.`
    : poll.phase === "hidden" ? "Updates pause while this tab is hidden."
    : poll.phase === "idle" ? "Updates paused after 5 minutes without activity."
    : null;
  return (
    <Card className="flex flex-col gap-4 md:flex-row md:items-start md:gap-6" aria-labelledby="learning-status">
      <div className={`flex size-12 shrink-0 items-center justify-center rounded-full ${coverage.paused_reason ? "bg-warn-soft text-warn" : "bg-accent-soft text-accent-strong"}`}>
        {coverage.paused_reason ? <AlertIcon /> : <LearningIcon />}
      </div>
      <div className="flex min-w-0 flex-col gap-2">
        <h2 id="learning-status" className="text-xl font-semibold">{title}</h2>
        <p className="reading-measure text-base text-ink-2">{text}</p>
        <div role="status" aria-live="polite" className="flex flex-wrap items-center gap-3">
          {status ? <p className={`text-sm ${refreshFailed ? "text-warn" : "text-ink-3"}`}>{status}</p> : null}
          {poll.phase === "idle" ? <Button onClick={onResume}>Resume updates</Button> : null}
        </div>
      </div>
    </Card>
  );
}

function CoverageCard({ coverage, onChanged }: { coverage: Coverage; onChanged: () => void }) {
  const api = useApi();
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const done = coverage.buckets.full + coverage.buckets.limited;
  async function reconcile() {
    if (!api || busy) return;
    setBusy(true);
    try {
      const result = await api.reconcileLearning(200);
      setMessage(`Queued ${plural(result.enqueued, "item")}.${result.complete ? "" : " More remain: queue again to continue."}`);
      onChanged();
    } catch (failure) {
      setMessage(asApiError(failure).code === "policy_required" ? "Nothing was queued: learning needs an active policy first." : "Nothing was queued. Try again.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <Card aria-labelledby="coverage-heading" className="flex flex-col gap-4">
      <div className="flex flex-col gap-1">
        <SectionTitle id="coverage-heading">Coverage</SectionTitle>
        <p className="text-base text-ink-2">
          <span data-testid="coverage-targets">{plural(coverage.targets, "item")}</span> in your library, each counted once.
          {" "}{formatCount(done)} have a card ({formatCount(coverage.buckets.full)} full, {formatCount(coverage.buckets.limited)} limited).
        </p>
      </div>
      {coverage.targets ? <progress className="h-2 w-full accent-accent" max={coverage.targets} value={done} aria-label="Items with a card" /> : null}
      <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        {BUCKETS.map(([key, label, hint]) => (
          <div key={key} data-bucket={key} className={`flex flex-col gap-0.5 rounded-md p-3 ${coverage.buckets[key] ? "bg-canvas" : "bg-surface"}`}>
            <dt className="text-sm text-ink-3" title={hint}>{label}</dt>
            <dd className="text-lg font-semibold text-ink">{formatCount(coverage.buckets[key])}</dd>
          </div>
        ))}
      </dl>
      <p className="text-sm text-ink-3">
        {coverage.unscheduled
          ? `${plural(coverage.unscheduled, "item")} ${coverage.unscheduled === 1 ? "has" : "have"} no work scheduled yet${coverage.paused_reason ? "." : "; they are counted as waiting."}`
          : "Every item has work scheduled or finished."}
        {" "}Uncertain items keep their cost hold until resolved and are never retried automatically.
      </p>
      {coverage.paused_reason === null && coverage.unscheduled > 0 ? (
        <div className="flex flex-col gap-2">
          <Button onClick={reconcile} busy={busy} className="self-start">Queue unscheduled items</Button>
          <div role="status" aria-live="polite">{message ? <p className="text-base text-ink-2">{message}</p> : null}</div>
        </div>
      ) : message ? <div role="status" aria-live="polite"><p className="text-base text-ink-2">{message}</p></div> : null}
    </Card>
  );
}

function SpendCard({ coverage, policy }: { coverage: Coverage; policy: Policy | null }) {
  const { spend } = coverage;
  const currency = spend.currency;
  const money = (micros: number) => formatMicros(micros, currency);
  const rows: [string, string][] = spend.day ? [
    ["Spent today (UTC)", money(spend.day.spent_micros)],
    ["Reserved today", money(spend.day.reserved_micros)],
    ["Daily cap", money(spend.day.cap_micros)],
    ["Requests today", `${formatCount(spend.day.used_requests)} of ${formatCount(spend.day.cap_requests)}`],
  ] : [];
  return (
    <Card aria-labelledby="spend-heading" className="flex flex-col gap-4">
      <div className="flex flex-col gap-1">
        <SectionTitle id="spend-heading">Spending and limits</SectionTitle>
        <p className="text-base text-ink-2">Separate from coverage: money and request limits never count as progress.</p>
      </div>
      {policy?.fake ? <p className="text-sm text-warn">Fake provider: these amounts are simulated test values. No real money is spent.</p> : null}
      {rows.length ? (
        <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {rows.map(([label, value]) => (
            <div key={label} className="flex flex-col gap-0.5 rounded-md bg-canvas p-3">
              <dt className="text-sm text-ink-3">{label}</dt>
              <dd className="text-base font-semibold text-ink">{value}</dd>
            </div>
          ))}
        </dl>
      ) : <p className="text-base text-ink-2">Nothing has been spent today.</p>}
      <p data-testid="spend-holds" className="text-base text-ink-2">
        Held for uncertain or unsettled work: <span className="font-semibold text-ink">{money(spend.holds_micros)}</span>. Holds stay until the outcome is known.
      </p>
      {policy ? (
        <p className="text-sm text-ink-3">
          Policy caps: {money(policy.day_cap_micros)} per day, {money(policy.batch_cap_micros)} per batch, {money(policy.session_cap_micros)} per worker run,
          {" "}{plural(policy.day_request_cap, "request")} per day.
        </p>
      ) : null}
    </Card>
  );
}

const BATCH_TONE: Record<Batch["state"], Tone> = { active: "accent", paused: "warn", cancelled: "neutral", completed: "success" };
const BATCH_LABEL: Record<Batch["state"], string> = { active: "Active", paused: "Paused", cancelled: "Cancelled", completed: "Completed" };

function batchSummary(batch: Batch): string {
  const n = (key: string) => batch.states[key] ?? 0;
  const parts: [number, string][] = [
    [n("completed") + n("completed_limited"), "with a card"], [n("queued") + n("leased") + n("retry_wait"), "waiting or running"],
    [n("approval_paused") + n("budget_paused"), "paused"], [n("uncertain"), "uncertain"], [n("failed"), "failed"],
    [n("cancelled"), "cancelled"], [n("superseded"), "superseded"], [n("none"), "not scheduled"],
  ];
  return parts.filter(([count]) => count > 0).map(([count, label]) => `${formatCount(count)} ${label}`).join(" · ") || "No items";
}

function BatchesCard({ batches, usable, onChanged }: { batches: Batch[]; usable: boolean; onChanged: () => void }) {
  const api = useApi();
  const [message, setMessage] = useState<string | null>(null);
  const [cancelling, setCancelling] = useState<Batch | null>(null);
  const [limit, setLimit] = useState("50");
  const [busy, setBusy] = useState(false);

  async function control(batch: Batch, action: BatchAction) {
    if (!api || busy) return;
    setBusy(true);
    try {
      await api.controlLearningBatch(batch.id, action);
      setMessage({ pause: "Batch paused. Unstarted items wait until you resume it.", resume: "Batch resumed.", cancel: "Batch cancelled. Unstarted items will not run; cost already incurred stays recorded." }[action]);
      onChanged();
    } catch (failure) {
      setMessage(asApiError(failure).code === "invalid_state" ? "That batch already changed. The list has been refreshed." : "Nothing changed. Try again.");
      onChanged();
    } finally {
      setBusy(false);
      setCancelling(null);
    }
  }

  async function create(event: FormEvent) {
    event.preventDefault();
    const size = Number(limit);
    if (!api || busy) return;
    if (!Number.isInteger(size) || size < 1 || size > 1000) { setMessage("Choose between 1 and 1,000 items."); return; }
    setBusy(true);
    try {
      const batch = await api.createLearningBatch({ client_operation_id: newOperationId(), limit: size });
      setMessage(`Batch created for ${plural(batch.target_count, "item")}.`);
      onChanged();
    } catch (failure) {
      setMessage(asApiError(failure).code === "policy_required" ? "No batch was created: learning needs an active policy first." : "No batch was created. Try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card aria-labelledby="batches-heading" className="flex flex-col gap-4">
      <div className="flex flex-col gap-1">
        <SectionTitle id="batches-heading">Batches</SectionTitle>
        <p className="text-base text-ink-2">A batch freezes a bounded set of items. Pausing or cancelling stops unstarted work; nothing already sent is undone.</p>
      </div>
      {batches.length ? (
        <ul className="flex flex-col gap-3">
          {batches.map((batch) => (
            <li key={batch.id} data-batch={batch.id} className="flex flex-col gap-3 rounded-md border border-line p-4 sm:flex-row sm:items-center sm:justify-between">
              <div className="flex min-w-0 flex-col gap-1">
                <p className="flex flex-wrap items-center gap-2">
                  <span className="font-medium">Batch of {plural(batch.target_count, "item")}</span>
                  <Badge tone={BATCH_TONE[batch.state]}>{BATCH_LABEL[batch.state]}</Badge>
                  {batch.finished ? <Badge tone="success">Finished</Badge> : null}
                </p>
                <p className="text-sm text-ink-3">Started {formatDateTime(batch.created_at)}</p>
                <p className="text-sm text-ink-2">{batchSummary(batch)}</p>
              </div>
              <div className="flex shrink-0 flex-wrap gap-2">
                {batch.state === "active" ? <Button busy={busy} onClick={() => control(batch, "pause")}>Pause</Button> : null}
                {batch.state === "paused" ? <Button busy={busy} onClick={() => control(batch, "resume")}>Resume</Button> : null}
                {batch.state === "active" || batch.state === "paused" ? <Button variant="ghost" busy={busy} onClick={() => setCancelling(batch)}>Cancel…</Button> : null}
              </div>
            </li>
          ))}
        </ul>
      ) : <p className="text-base text-ink-2">No batches yet.</p>}
      {usable ? (
        <form onSubmit={create} className="flex flex-col gap-3 sm:flex-row sm:items-end">
          <div className="sm:w-48">
            <TextField label="Items in a new batch" inputMode="numeric" value={limit} maxLength={4} onChange={(e) => setLimit(e.target.value)} />
          </div>
          <Button type="submit" busy={busy}>Start a batch</Button>
        </form>
      ) : null}
      <div role="status" aria-live="polite">{message ? <p className="text-base text-ink-2">{message}</p> : null}</div>
      <Dialog open={cancelling !== null} onClose={() => setCancelling(null)} title="Cancel this batch?"
        description="Unstarted items in it will not run. Work already sent and its cost stay recorded.">
        <div className="flex flex-wrap gap-3">
          <Button variant="danger" data-autofocus busy={busy} onClick={() => cancelling && control(cancelling, "cancel")}>Cancel batch</Button>
          <Button onClick={() => setCancelling(null)}>Keep it</Button>
        </div>
      </Dialog>
    </Card>
  );
}

const PROVIDER_LABELS: Record<string, string> = { fake: "Fake (offline test output)", openrouter: "OpenRouter", groq: "Groq", sarvam: "Sarvam" };
const yes = (value: boolean) => (value ? "Yes" : "No");

function PolicyCard({ state, onChanged }: { state: PolicyState; onChanged: () => void }) {
  const api = useApi();
  const policy = state.policy;
  const [editing, setEditing] = useState(false);
  const [opened, setOpened] = useState(0);
  const [revoking, setRevoking] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const money = (micros: number) => formatMicros(micros, policy?.currency);

  async function revoke() {
    if (!api || !policy) return;
    try {
      await api.revokeLearningPolicy(policy.version);
      setMessage("Policy revoked. Unstarted work is paused; nothing new is sent.");
      onChanged();
    } catch (failure) {
      setMessage(asApiError(failure).code === "version_mismatch" ? "The policy changed elsewhere. Reload the page to see it." : "The policy was not revoked. Try again.");
    } finally {
      setRevoking(false);
    }
  }

  return (
    <Card aria-labelledby="policy-heading" className="flex flex-col gap-4">
      <div className="flex flex-col gap-1">
        <SectionTitle id="policy-heading">Policy</SectionTitle>
        <p className="text-base text-ink-2">What may be shared with an AI provider, what may be saved, and the spending limits.</p>
      </div>
      {policy ? (
        <dl className="grid gap-x-6 gap-y-2 sm:grid-cols-2">
          {([
            ["Provider", PROVIDER_LABELS[policy.provider] ?? policy.provider],
            ["State", `${policy.state === "active" ? "Active" : policy.state === "revoked" ? "Revoked" : "Superseded"} · version ${policy.version}`],
            ["Shares source text", yes(policy.disclose_source)],
            ["Saves cards / categories", `${yes(policy.persist_cards)} / ${yes(policy.persist_categories)}`],
            ["Price per million tokens", `${money(policy.price_in_mtok_micros)} in · ${money(policy.price_out_mtok_micros)} out · ${policy.margin_percent}% margin`],
            ["Token limits", `${formatCount(policy.max_input_tokens)} in · ${formatCount(policy.max_output_tokens)} out`],
            ["Expires", formatDateTime(policy.expires_at)],
          ] as [string, string][]).map(([label, value]) => (
            <div key={label} className="flex flex-col">
              <dt className="text-sm text-ink-3">{label}</dt>
              <dd className="text-base text-ink wrap-anywhere">{value}</dd>
            </div>
          ))}
        </dl>
      ) : <p className="text-base text-ink-2">No learning policy has been set.</p>}
      {state.allowed_providers.length ? (
        <div className="flex flex-wrap gap-3">
          <Button variant={policy ? "secondary" : "primary"} onClick={() => { setOpened((n) => n + 1); setEditing(true); }}>{policy ? "Change policy…" : "Set up a policy…"}</Button>
          {policy?.state === "active" ? <Button variant="ghost" onClick={() => setRevoking(true)}>Revoke policy…</Button> : null}
        </div>
      ) : (
        <p className="text-base text-ink-2">
          This server does not allow any AI provider, so a policy cannot be set here. Nothing is sent anywhere.
        </p>
      )}
      <div role="status" aria-live="polite">{message ? <p className="text-base text-ink-2">{message}</p> : null}</div>
      {/* Keyed per opening so the form starts from the current policy each time; the dialog returns focus on close. */}
      {state.allowed_providers.length ? (
        <PolicyDialog key={opened} open={editing} state={state} onClose={() => setEditing(false)}
          onSaved={() => { setEditing(false); setMessage("Policy saved."); onChanged(); }} />
      ) : null}
      <Dialog open={revoking} onClose={() => setRevoking(false)} title="Revoke the learning policy?"
        description="Unstarted work pauses and nothing new is sent. Existing cards and recorded costs stay.">
        <div className="flex flex-wrap gap-3">
          <Button variant="danger" data-autofocus onClick={revoke}>Revoke policy</Button>
          <Button onClick={() => setRevoking(false)}>Keep it</Button>
        </div>
      </Dialog>
    </Card>
  );
}

const DEFAULT_DAYS = 7;

function PolicyDialog({ open, state, onClose, onSaved }: { open: boolean; state: PolicyState; onClose: () => void; onSaved: () => void }) {
  const api = useApi();
  const p = state.policy;
  const amount = (micros: number | undefined, fallback: string) => (micros === undefined ? fallback : formatMicros(micros, null).replaceAll(",", ""));
  const [form, setForm] = useState({
    provider: (p && (state.allowed_providers as string[]).includes(p.provider) ? p.provider : state.allowed_providers[0] ?? "") as string,
    currency: p?.currency ?? "USD", priceIn: amount(p?.price_in_mtok_micros, "0.15"), priceOut: amount(p?.price_out_mtok_micros, "0.60"),
    margin: String(p?.margin_percent ?? 20), maxIn: String(p?.max_input_tokens ?? 8000), maxOut: String(p?.max_output_tokens ?? 1200),
    dayCap: amount(p?.day_cap_micros, "1.00"), batchCap: amount(p?.batch_cap_micros, "0.50"), sessionCap: amount(p?.session_cap_micros, "0.25"),
    requests: String(p?.day_request_cap ?? 500), days: String(DEFAULT_DAYS),
    disclose: p?.disclose_source ?? false, cards: p?.persist_cards ?? false, categories: p?.persist_categories ?? false,
  });
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (patch: Partial<typeof form>) => setForm((f) => ({ ...f, ...patch }));
  const int = (value: string) => (/^\d{1,9}$/.test(value.trim()) ? Number(value.trim()) : null);

  async function save(event: FormEvent) {
    event.preventDefault();
    if (!api || busy) return;
    const money = [form.priceIn, form.priceOut, form.dayCap, form.batchCap, form.sessionCap].map(parseMicros);
    const numbers = [form.margin, form.maxIn, form.maxOut, form.requests, form.days].map(int);
    const days = numbers[4];
    if (money.some((m) => m === null) || numbers.some((n) => n === null) || !days || days > 30 || !/^[A-Z]{3}$/.test(form.currency)) {
      setProblem("Check the values: amounts use up to six decimals, the currency is a three-letter code and the policy lasts 1 to 30 days.");
      return;
    }
    const [priceIn, priceOut, dayCap, batchCap, sessionCap] = money as number[];
    const [margin, maxIn, maxOut, requests] = numbers as number[];
    const body: PolicyUpdate = {
      provider: form.provider, currency: form.currency, price_in_mtok_micros: priceIn!, price_out_mtok_micros: priceOut!,
      margin_percent: margin!, max_input_tokens: maxIn!, max_output_tokens: maxOut!, day_cap_micros: dayCap!,
      batch_cap_micros: batchCap!, session_cap_micros: sessionCap!, day_request_cap: requests!,
      expires_at: new Date(Date.now() + days * 86_400_000).toISOString(),
      disclose_source: form.disclose, persist_cards: form.cards, persist_categories: form.categories,
    };
    setBusy(true);
    setProblem(null);
    try {
      await api.setLearningPolicy(body, p?.version ?? 0);
      onSaved();
    } catch (failure) {
      const code = asApiError(failure).code;
      setProblem(code === "version_mismatch" ? "The policy changed elsewhere. Close this and reload the page before saving again."
        : code === "provider_not_verified" ? "This server cannot use that provider."
        : code === "invalid_request" ? "The server rejected these values. Check the limits and the expiry (at most 30 days)."
        : "The policy was not saved. Try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open={open} onClose={onClose} title={p ? "Change learning policy" : "Set up learning"} variant="sheet"
      description="Saving records a new policy version. It sends nothing by itself; queued work runs only when the learning worker is started.">
      <form onSubmit={save} className="flex flex-col gap-4">
        <SelectField label="Provider" value={form.provider} onChange={(e) => set({ provider: e.target.value })}
          options={state.allowed_providers.map((id) => [id, PROVIDER_LABELS[id] ?? id])} data-autofocus />
        {form.provider === "fake" ? <p className="text-sm text-warn">The fake provider makes deterministic offline test output, never a real analysis.</p> : null}
        <CheckboxField label="Share each item's source text with this provider" checked={form.disclose} onChange={(e) => set({ disclose: e.target.checked })} />
        <CheckboxField label="Save generated cards" checked={form.cards} onChange={(e) => set({ cards: e.target.checked })} />
        <CheckboxField label="Save suggested categories and topics" checked={form.categories} onChange={(e) => set({ categories: e.target.checked })} />
        {!form.disclose || !form.cards ? <p className="text-sm text-ink-3">Learning stays paused unless source sharing and saving cards are both allowed.</p> : null}
        <TextField label="Currency" value={form.currency} maxLength={3} onChange={(e) => set({ currency: e.target.value.toUpperCase() })} />
        <TextField label="Input price per million tokens" inputMode="decimal" value={form.priceIn} onChange={(e) => set({ priceIn: e.target.value })} />
        <TextField label="Output price per million tokens" inputMode="decimal" value={form.priceOut} onChange={(e) => set({ priceOut: e.target.value })} />
        <TextField label="Safety margin (%)" inputMode="numeric" value={form.margin} onChange={(e) => set({ margin: e.target.value })} />
        <TextField label="Maximum input tokens" inputMode="numeric" value={form.maxIn} onChange={(e) => set({ maxIn: e.target.value })} />
        <TextField label="Maximum output tokens" inputMode="numeric" value={form.maxOut} onChange={(e) => set({ maxOut: e.target.value })} />
        <TextField label="Daily spending cap" inputMode="decimal" value={form.dayCap} onChange={(e) => set({ dayCap: e.target.value })} />
        <TextField label="Spending cap per batch" inputMode="decimal" value={form.batchCap} onChange={(e) => set({ batchCap: e.target.value })} />
        <TextField label="Spending cap per worker run" inputMode="decimal" value={form.sessionCap} onChange={(e) => set({ sessionCap: e.target.value })} />
        <TextField label="Requests per day" inputMode="numeric" value={form.requests} onChange={(e) => set({ requests: e.target.value })} />
        <TextField label="Policy lasts (days, 1 to 30)" inputMode="numeric" value={form.days} onChange={(e) => set({ days: e.target.value })} />
        <div role="status" aria-live="polite">{problem ? <p className="text-base text-danger">{problem}</p> : null}</div>
        <div className="flex flex-wrap gap-3">
          <Button type="submit" variant="primary" busy={busy}>Save policy</Button>
          <Button onClick={onClose}>Cancel</Button>
        </div>
      </form>
    </Dialog>
  );
}
