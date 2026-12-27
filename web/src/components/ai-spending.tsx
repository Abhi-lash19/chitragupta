"use client";
// AI spending (S3): what each Sarvam feature has committed on the one shared ledger, and the owner's limits per
// feature and per run. A reservation that would cross any limit is refused before anything is sent. Limits are
// versioned: an edit made elsewhere since this page loaded is refused (412) and never overwritten.
import { useState, type FormEvent } from "react";
import { asApiError, useApi, useResource } from "@/lib/api/provider";
import type { AiFeature, FeatureSpending, Spending } from "@/lib/api/types";
import { formatCount, formatMicros, parseMicros } from "@/lib/format";
import { ErrorState } from "./states";
import { Badge, Button, Card, LiveStatus, PageHeader, SectionTitle, Skeleton, TextField } from "./ui";
import { Status, failure, type Message } from "./workflow-status";

const FEATURES: Record<AiFeature, { name: string; what: string; run?: string }> = {
  learn: { name: "Learn", what: "Answers about one saved post or repository." },
  ask: { name: "Ask my library", what: "Answers across everything you saved, and their relevance checks.", run: "Per answer" },
  research: { name: "Research", what: "Research this runs, suggested sources and reports.", run: "Per run" },
  organize: { name: "Organizer", what: "Sarvam decisions for posts the topic map could not place." },
  connections: { name: "Connections", what: "Typing and explaining how saved items relate." },
};

const rupees = (micros: number) => `₹${formatMicros(micros, null)}`;
const limitText = (micros: number | null) => (micros === null ? "no limit" : rupees(micros));

type Draft = { cap: string; requests: string; run: string };
const toDraft = (f: FeatureSpending): Draft => ({
  cap: f.cap_micros === null ? "" : formatMicros(f.cap_micros, null), requests: f.request_cap === null ? "" : String(f.request_cap),
  run: f.run_cap_micros === null ? "" : formatMicros(f.run_cap_micros, null),
});

function FeatureRow({ feature, onSaved, onReload }: { feature: FeatureSpending; onSaved: (f: FeatureSpending) => void; onReload: () => void }) {
  const api = useApi();
  const info = FEATURES[feature.feature];
  const [draft, setDraft] = useState<Draft | null>(null);
  const [message, setMessage] = useState<Message | null>(null);
  const [busy, setBusy] = useState(false);
  const headingId = `spending-${feature.feature}`;

  async function save(event: FormEvent) {
    event.preventDefault();
    if (!api || !draft || busy) return;
    const money = (value: string) => (value.trim() ? parseMicros(value) : null);
    const cap = money(draft.cap);
    const run = info.run ? money(draft.run) : feature.run_cap_micros;
    const requests = draft.requests.trim() ? Number(draft.requests) : null;
    if ((draft.cap.trim() && cap === null) || (info.run && draft.run.trim() && run === null)
      || [cap, run].some((v) => v !== null && v > 100_000_000)) {
      setMessage({ tone: "error", text: "Write an amount in rupees between 0 and 100, for example 2.50, or leave it empty for no limit." });
      return;
    }
    if (requests !== null && (!Number.isInteger(requests) || requests < 0 || requests > 400)) {
      setMessage({ tone: "error", text: "Write a whole number of requests between 0 and 400, or leave it empty for no limit." });
      return;
    }
    setBusy(true);
    setMessage(null);
    try {
      const saved = await api.setAiLimits(feature.feature, { cap_micros: cap, request_cap: requests, run_cap_micros: run }, feature.version);
      onSaved(saved);
      setDraft(null);
      setMessage({ tone: "ok", text: `Limits for ${info.name} saved.` });
    } catch (problem) {
      setMessage(failure(asApiError(problem), "The limits were not changed."));
    } finally {
      setBusy(false);
    }
  }

  return (
    <li className="flex flex-col gap-3 rounded-md border border-line p-4" data-feature={feature.feature}>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 id={headingId} className="text-base font-semibold text-ink">{info.name}</h3>
        <span className="text-base text-ink" data-testid="feature-committed">{rupees(feature.committed_micros)} · {formatCount(feature.requests)} {feature.requests === 1 ? "request" : "requests"}</span>
      </div>
      <p className="text-sm text-ink-3">{info.what}</p>
      <p className="flex flex-wrap items-center gap-2 text-sm text-ink-2" data-testid="feature-limits">
        <Badge>Limit: {limitText(feature.cap_micros)}</Badge>
        <Badge>Requests: {feature.request_cap === null ? "no limit" : formatCount(feature.request_cap)}</Badge>
        {info.run ? <Badge>{info.run}: {limitText(feature.run_cap_micros)}</Badge> : null}
      </p>
      {draft ? (
        <form onSubmit={save} className="flex flex-col gap-3" aria-labelledby={headingId}>
          <TextField label={`${info.name}: limit in ₹ (empty: only the shared allowance)`} inputMode="decimal" value={draft.cap} maxLength={12}
            onChange={(e) => setDraft({ ...draft, cap: e.target.value })} />
          <TextField label={`${info.name}: request limit (empty: none)`} inputMode="numeric" value={draft.requests} maxLength={3}
            onChange={(e) => setDraft({ ...draft, requests: e.target.value })} />
          {info.run ? (
            <TextField label={`${info.name}: ${info.run.toLowerCase()} limit in ₹ (empty: none)`} inputMode="decimal" value={draft.run} maxLength={12}
              onChange={(e) => setDraft({ ...draft, run: e.target.value })} />
          ) : null}
          <div className="flex flex-wrap gap-3">
            <Button type="submit" variant="primary" busy={busy}>Save limits</Button>
            <Button onClick={() => { setDraft(null); setMessage(null); }}>Cancel</Button>
          </div>
        </form>
      ) : (
        <Button className="self-start" aria-label={`Change limits for ${info.name}`} onClick={() => { setDraft(toDraft(feature)); setMessage(null); }}>Change limits</Button>
      )}
      <Status message={message} onReload={() => { setDraft(null); setMessage(null); onReload(); }} />
    </li>
  );
}

export function AiSpendingView() {
  const api = useApi();
  const [resource, reload] = useResource<Spending>((c) => c.getAiSpending(), []);
  const [fresh, setFresh] = useState<Spending | null>(null);
  const data = fresh ?? (resource.status === "ready" ? resource.data : null);
  const uiState = resource.status === "error" && !fresh ? "error" : data ? "ready" : "loading";

  async function refresh() {
    if (!api) return;
    try { setFresh(await api.getAiSpending()); } catch { reload(); }
  }

  return (
    <div data-ui-state={uiState} className="flex flex-col gap-5">
      <PageHeader title="AI spending" description="Every Sarvam call is reserved on one shared ledger before it is sent and settled once. A call that would cross the shared allowance, a feature's limit or a run's limit is refused before anything is sent." />
      {resource.status === "error" && !fresh ? <ErrorState error={resource.error} onRetry={reload} />
        : !data ? (<><LiveStatus>Loading spending…</LiveStatus><Skeleton className="h-72" /></>) : (
          <>
            <Card aria-labelledby="shared-heading" className="flex flex-col gap-2">
              <SectionTitle id="shared-heading">Shared allowance this month</SectionTitle>
              <p className="text-base text-ink" data-testid="shared-allowance">
                {rupees(data.shared.spent_micros + data.shared.reserved_micros)} of {rupees(data.shared.cap_micros)} used · {formatCount(data.shared.requests)} of {formatCount(data.shared.request_cap)} requests
              </p>
              <p className="text-sm text-ink-3">Learn, Ask, Research, the organizer and connections all draw on it. It resets at 00:00 UTC on the 1st of each month; your feature limits are monthly too.{data.other_micros || data.other_requests
                ? ` Earlier charges recorded before features were tagged: ${rupees(data.other_micros)} · ${formatCount(data.other_requests)} requests.` : ""}</p>
            </Card>
            <Card aria-labelledby="features-heading" className="flex flex-col gap-4">
              <SectionTitle id="features-heading">By feature</SectionTitle>
              <p className="text-base text-ink-2">Committed spend is settled charges plus open reservations. Leave a limit empty to use only the shared allowance.</p>
              <ul className="flex flex-col gap-3" aria-label="Spending by feature">
                {data.features.map((f) => (
                  <FeatureRow key={f.feature} feature={f} onReload={() => void refresh()}
                    onSaved={(saved) => setFresh({ ...data, features: data.features.map((x) => (x.feature === saved.feature ? saved : x)) })} />
                ))}
              </ul>
            </Card>
          </>
        )}
    </div>
  );
}
