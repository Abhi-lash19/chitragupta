"use client";
// Research this (S6, decision O3): one approval runs a bounded investigation instead of page-by-page approvals.
// The dialog shows the caps and exactly what will be shared, fetched and saved before anything starts; the app then
// plans, searches scholarly sources, reads pages through the safe fetcher and writes a cited report. Progress is
// read from the session (bounded polling, I10). With "Pause before writing", the person may exclude sources first.
// Primary-source probabilities and finding labels are model judgements, never verification. When a Tavily key is set
// up the run also searches the web (D-78); a web result is only a lead: its snippet is never evidence, only a page the
// app fetched and read is. The web-search status shows usage against the local caps, never key details.
import { useState, type FormEvent } from "react";
import { asApiError, useApi, useResource } from "@/lib/api/provider";
import type { Investigation, InvestigationSource, ResearchSession, Spending, WebSearchStatus } from "@/lib/api/types";
import { formatCount, formatDateTime, formatMicros, labelFor, parseMicros } from "@/lib/format";
import { usePolling } from "@/lib/polling";
import { Dialog } from "./dialog";
import { RUN_ERRORS } from "./research-assist";
import { Badge, Button, Card, CheckboxField, SectionTitle, TextField, type Tone } from "./ui";
import { Status, failure, type Message } from "./workflow-status";

const DEFAULT_RUN_CAP = 1_500_000;
const STAGES: Record<Investigation["stage"], string> = {
  plan: "Planning sub-questions and searches", search: "Searching scholarly sources", read: "Reading pages", extract: "Extracting what the pages say",
  reflect: "Looking for gaps", review: "Waiting for your review", write: "Writing the report", verify: "Checking each citation", done: "Done",
};
const ORIGINS: Record<string, string> = {
  saved_link: "Link in the saved post", github_file: "Repository file", openalex: "OpenAlex", arxiv: "arXiv", crossref: "Crossref", sarvam: "Proposed by Sarvam",
  tavily: "Web search",
};
const WEB_ISSUE: Record<string, string> = {
  web_search_not_configured: "Web search is not set up, so only scholarly sources and the saved item's own links are searched.",
  web_search_key_invalid: "Web search is off: its key file could not be used. Only scholarly sources and the saved item's own links are searched.",
};

/** Whether runs can search the web, and today's and this month's searches against the local caps. */
export function WebSearchNote({ status }: { status: WebSearchStatus | null }) {
  if (!status) return null;
  return (
    <p className="text-sm text-ink-3" data-testid="web-search-status">
      {status.configured
        ? `Web search (Tavily) is on: ${formatCount(status.today)} of ${formatCount(status.day_cap)} searches today, ${formatCount(status.month)} of ${formatCount(status.month_cap)} this month. Results are leads; only pages that are read become evidence.`
        : WEB_ISSUE[status.issue ?? ""] ?? "Web search is not available."}
    </p>
  );
}
const STATUS: Record<InvestigationSource["status"], [string, Tone]> = {
  found: ["Found", "neutral"], read: ["Read", "success"], failed: ["Could not read", "warn"], skipped: ["Skipped", "neutral"], excluded: ["Excluded by you", "warn"],
};
const rupees = (micros: number) => `₹${formatMicros(micros, null)}`;
const count = (value: unknown) => (typeof value === "number" ? value : 0);

/** Rendered only after the session loaded in the browser; `?investigate=1` (Learn's "Research this") opens the dialog. */
export function InvestigationCard({ session, refresh }: { session: ResearchSession; refresh: () => Promise<void> }) {
  const api = useApi();
  const run = session.investigation ?? null;
  const active = run?.state === "running" || run?.state === "waiting_approval";
  const [open, setOpen] = useState(() => session.state === "open" && !active
    && new URLSearchParams(window.location.search).get("investigate") === "1");
  const [message, setMessage] = useState<Message | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const { state: poll, resume } = usePolling(run?.state === "running", async () => { await refresh(); return true; });
  const [web] = useResource<WebSearchStatus>((c) => c.getWebSearchStatus(), [run?.state ?? "none"]);
  const webStatus = web.status === "ready" ? web.data : null;

  function close() {
    setOpen(false);
    if (window.location.search) window.history.replaceState(null, "", window.location.pathname);
  }

  async function act(key: string, call: () => Promise<unknown>, what: string) {
    if (!api || busy) return;
    setBusy(key);
    setMessage(null);
    try {
      await call();
      await refresh();
    } catch (problem) {
      setMessage(failure(asApiError(problem), what));
    } finally {
      setBusy(null);
    }
  }

  return (
    <Card aria-labelledby="investigation-heading" className="flex flex-col gap-4" data-testid="investigation" data-investigation-state={run?.state ?? "none"}>
      <SectionTitle id="investigation-heading">Research this</SectionTitle>
      <p className="text-base text-ink-2">
        One approval runs the whole investigation: Chitragupta plans searches, looks in arXiv, Crossref and OpenAlex{webStatus?.configured ? ", the web" : ""} and the saved item&apos;s own links,
        reads the best pages through its safe fetcher, and writes a report that quotes them. You set the limits first.
      </p>
      <WebSearchNote status={webStatus} />
      {run ? <Progress run={run} /> : null}
      {run?.state === "running" ? (
        <div className="flex flex-wrap items-center gap-3">
          <Button busy={busy === "stop"} onClick={() => void act("stop", () => api!.stopInvestigation(session.id, run.id), "It was not stopped.")}>Stop</Button>
          <span className="text-sm text-ink-3">Stop ends the run before its next step. Pages already read stay as evidence.</span>
        </div>
      ) : null}
      {run?.state === "waiting_approval" ? (
        <Review key={run.id} run={run} busy={busy} onStop={() => void act("stop", () => api!.stopInvestigation(session.id, run.id), "It was not stopped.")}
          onContinue={(exclude) => void act("review", () => api!.reviewInvestigation(session.id, run.id, { exclude, proceed: true }), "The report was not started.")} />
      ) : null}
      {poll.phase === "idle" ? (
        <Status message={{ tone: "warn", text: "Stopped checking for progress after 5 minutes." }}>
          <Button onClick={resume}>Check again</Button>
        </Status>
      ) : null}
      {session.state === "open" && !active ? (
        <Button variant="primary" className="self-start" aria-haspopup="dialog" onClick={() => { setMessage(null); setOpen(true); }}>
          {run ? "Research this again…" : "Research this…"}
        </Button>
      ) : session.state !== "open" && !run ? <p className="text-base text-ink-2">This session is closed: nothing more can be researched.</p> : null}
      <Status message={message} />
      {run && (run.sources.length || run.queries.length) ? <Sources run={run} /> : null}
      <StartDialog open={open} session={session} web={webStatus} onClose={close} onStarted={async () => { close(); await refresh(); }} />
    </Card>
  );
}

function Progress({ run }: { run: Investigation }) {
  const caps = run.caps;
  const p = run.progress;
  const facts = [`round ${Math.max(run.round, 1)} of ${caps.rounds ?? "?"}`, `${formatCount(count(p.pages_read))} of ${caps.pages ?? "?"} pages read`,
    `${formatCount(count(p.searches))} of ${caps.searches ?? "?"} searches`, `${rupees(run.spent_micros)} of ${rupees(caps.micros ?? DEFAULT_RUN_CAP)} spent`];
  const ended: Record<string, string> = {
    done: run.report_number ? `Done: report version ${run.report_number} is saved below for your review.` : "Done.",
    stopped: RUN_ERRORS.stopped_by_you!,
    interrupted: "Chitragupta restarted during this run, so it ended. Pages already read stay as evidence; start it again to continue.",
    failed: RUN_ERRORS[run.error ?? ""] ?? `It stopped after a problem (${run.error ?? "unknown"}). Pages already read stay as evidence.`,
  };
  const tone: Tone = run.state === "done" ? "success" : run.state === "running" ? "accent" : "warn";
  return (
    <div className="flex flex-col gap-2 rounded-md bg-subtle p-3" data-testid="investigation-progress">
      <span className="flex flex-wrap items-center gap-2 text-sm text-ink-3">
        <Badge tone={tone}>{run.state === "running" ? "Running" : run.state === "waiting_approval" ? "Waiting for you" : labelFor({ done: "Done",
          stopped: "Stopped", interrupted: "Interrupted", failed: "Failed" }, run.state)}</Badge>
        <span>Started {formatDateTime(run.created_at)}</span>
      </span>
      <p role="status" aria-live="polite" className="text-base text-ink" data-testid="investigation-stage">
        {run.state === "running" || run.state === "waiting_approval" ? `${STAGES[run.stage] ?? run.stage}…` : ended[run.state]}
      </p>
      <p className="text-sm text-ink-2">{facts.join(" · ")}</p>
    </div>
  );
}

function Review({ run, busy, onContinue, onStop }: { run: Investigation; busy: string | null; onContinue: (exclude: string[]) => void; onStop: () => void }) {
  const read = run.sources.filter((s) => s.status === "read");
  const [excluded, setExcluded] = useState<Set<string>>(new Set());
  const kept = read.length - excluded.size;
  return (
    <fieldset className="flex flex-col gap-2 rounded-md border border-warn p-3">
      <legend className="px-1 text-base font-semibold text-ink">Review the pages read before the report is written</legend>
      <p className="text-sm text-ink-2">Untick a page to leave it out of the report. It stays saved as evidence.</p>
      {read.map((s) => (
        <CheckboxField key={s.id} label={s.title ?? s.url} checked={!excluded.has(s.id)} onChange={(e) => setExcluded((current) => {
          const next = new Set(current);
          if (e.target.checked) next.delete(s.id); else next.add(s.id);
          return next;
        })} />
      ))}
      <p className="text-sm text-ink-3" data-testid="review-count">{kept} of {read.length} pages will be used.</p>
      <div className="flex flex-wrap gap-3">
        <Button variant="primary" busy={busy === "review"} disabled={!kept} onClick={() => onContinue([...excluded])}>Continue: write the report</Button>
        <Button busy={busy === "stop"} onClick={onStop}>Stop</Button>
      </div>
    </fieldset>
  );
}

function Sources({ run }: { run: Investigation }) {
  return (
    <div className="flex flex-col gap-3">
      <h3 className="text-base font-semibold text-ink">Sources</h3>
      {run.sources.length ? (
        <ul className="flex flex-col gap-2" aria-label="Investigation sources">
          {run.sources.map((s) => {
            const [label, tone] = STATUS[s.status] ?? [s.status, "neutral" as Tone];
            return (
              <li key={s.id} className="flex flex-col gap-1 rounded-md border border-line p-3" data-source-status={s.status}>
                {s.title ? <p dir="auto" className="bidi-isolate text-base font-medium text-ink wrap-anywhere">{s.title}</p> : null}
                <p className="text-sm text-ink-2 break-all">{s.url}</p>
                <span className="flex flex-wrap items-center gap-2 text-sm text-ink-3">
                  <Badge tone={tone}>{label}</Badge>
                  <span>{labelFor(ORIGINS, s.origin)} · round {s.round}</span>
                  {s.primary_source !== null ? <span>Primary source: {Math.round(s.primary_source * 100)}% (model judgement)</span> : null}
                  {s.reason ? <span>({s.reason})</span> : null}
                </span>
                {s.origin === "tavily" && s.status !== "read" ? (
                  <p className="text-sm text-ink-2" data-testid="web-lead">Web search result: a lead only. Its snippet is not evidence; only a page that is read becomes evidence.</p>
                ) : null}
              </li>
            );
          })}
        </ul>
      ) : <p className="text-base text-ink-2">No sources found yet.</p>}
      <details className="text-sm text-ink-3">
        <summary className="w-fit cursor-pointer py-3 font-medium text-ink-2">Details</summary>
        <div className="flex flex-col gap-2">
          {run.queries.length ? (
            <ul className="flex list-disc flex-col gap-1 pl-6" aria-label="Searches">
              {run.queries.map((q, n) => <li key={n} className="wrap-anywhere">{labelFor(ORIGINS, q.provider)}: “{q.query}” · {q.outcome} · {formatCount(q.results)} results · round {q.round}</li>)}
            </ul>
          ) : <p>No searches yet.</p>}
          {run.plan?.sub_questions?.length ? <p className="wrap-anywhere">Sub-questions: {run.plan.sub_questions.join(" · ")}</p> : null}
          <p>Learnings extracted: {formatCount(run.learnings)}. Caps: {Object.entries(run.caps).map(([k, v]) => `${k} ${k === "micros" ? rupees(v) : v}`).join(", ")}.</p>
        </div>
      </details>
    </div>
  );
}

function StartDialog({ open, session, web, onClose, onStarted }: {
  open: boolean; session: ResearchSession; web: WebSearchStatus | null; onClose: () => void; onStarted: () => Promise<void>;
}) {
  const api = useApi();
  const [spending] = useResource<Spending>(open ? (c) => c.getAiSpending() : null, [open ? "open" : "closed"]);
  const runCap = spending.status === "ready" ? spending.data.features.find((f) => f.feature === "research")?.run_cap_micros ?? DEFAULT_RUN_CAP : DEFAULT_RUN_CAP;
  const [searches, setSearches] = useState("6");
  const [pages, setPages] = useState("12");
  const [rounds, setRounds] = useState("2");
  const [cap, setCap] = useState("");
  const [review, setReview] = useState(false);
  const [message, setMessage] = useState<Message | null>(null);
  const [busy, setBusy] = useState(false);

  async function start(event: FormEvent) {
    event.preventDefault();
    if (!api || busy) return;
    const whole = (value: string, low: number, high: number) => (/^\d{1,2}$/.test(value.trim()) && Number(value) >= low && Number(value) <= high ? Number(value) : null);
    const caps = { searches: whole(searches, 0, 12), pages: whole(pages, 1, 20), rounds: whole(rounds, 1, 3) };
    const micros = cap.trim() ? parseMicros(cap) : null;
    if (caps.searches === null || caps.pages === null || caps.rounds === null) {
      setMessage({ tone: "error", text: "Use whole numbers: searches 0–12, pages 1–20, rounds 1–3." });
      return;
    }
    if (cap.trim() && (micros === null || micros < 50_000 || micros > runCap)) {
      setMessage({ tone: "error", text: `The ₹ cap must be between ₹0.05 and ${rupees(runCap)} (the research run limit), or empty.` });
      return;
    }
    setBusy(true);
    setMessage(null);
    try {
      await api.startInvestigation(session.id, { caps: { searches: caps.searches, pages: caps.pages, rounds: caps.rounds, micros }, review_sources: review });
      await onStarted();
    } catch (problem) {
      setMessage(failure(asApiError(problem), "Nothing was started."));
    } finally {
      setBusy(false);
    }
  }

  const shownCap = cap.trim() && parseMicros(cap) !== null ? rupees(parseMicros(cap)!) : rupees(runCap);
  return (
    <Dialog open={open} onClose={onClose} title="Research this question?" description="Set the limits. Nothing is shared, fetched or charged until you start.">
      <form onSubmit={start} className="flex flex-col gap-4" aria-label="Research this">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <TextField label="Searches (0–12)" inputMode="numeric" value={searches} maxLength={2} onChange={(e) => setSearches(e.target.value)} />
          <TextField label="Pages (1–20)" inputMode="numeric" value={pages} maxLength={2} onChange={(e) => setPages(e.target.value)} />
          <TextField label="Rounds (1–3)" inputMode="numeric" value={rounds} maxLength={1} onChange={(e) => setRounds(e.target.value)} />
        </div>
        <TextField label="₹ cap for this run (optional)" inputMode="decimal" value={cap} maxLength={8} placeholder={formatMicros(runCap, null)}
          onChange={(e) => setCap(e.target.value)} hint={`Empty uses the research run limit, ${rupees(runCap)}, which is also the most allowed.`} />
        <CheckboxField label="Pause before writing so I can review sources" checked={review} onChange={(e) => setReview(e.target.checked)} />
        <div className="flex flex-col gap-1 rounded-md bg-subtle p-3" data-testid="investigation-disclosure">
          <p className="text-base font-semibold text-ink">Starting allows, for this run only:</p>
          <ul className="flex list-disc flex-col gap-1 pl-6 text-base text-ink-2">
            <li>Sharing with Sarvam (India): the question, the saved item it started from, the search queries, and the text of the pages it reads.</li>
            {web?.configured ? (
              <li>Searching arXiv, Crossref and OpenAlex (free official APIs) and the web through Tavily (United States; the search queries only) with up to {searches.trim() || "?"} queries in all, plus the saved item&apos;s own links or files. Web results are leads: their snippets are never used as evidence.</li>
            ) : (
              <li>Searching arXiv, Crossref and OpenAlex (free official APIs) with up to {searches.trim() || "?"} queries, plus the saved item&apos;s own links or files. Web search is not set up.</li>
            )}
            <li>Fetching and saving up to {pages.trim() || "?"} pages it selects, through the safe fetcher, as evidence in this session.</li>
            <li>Saving a new report version for you to review, and charging at most {shownCap} on the shared allowance.</li>
          </ul>
          <p className="text-sm text-ink-3">Nothing else from your library is sent. Labels in the report are model judgements about the pages read, not verification.</p>
        </div>
        <Status message={message} />
        <div className="flex flex-wrap gap-3">
          <Button type="submit" variant="primary" busy={busy}>Start research</Button>
          <Button data-autofocus onClick={onClose}>Cancel</Button>
        </div>
      </form>
    </Dialog>
  );
}
