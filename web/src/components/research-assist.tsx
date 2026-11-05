"use client";
// Research with Sarvam (D-75). Sarvam proposes sources and writes reports; it never fetches, approves or saves on
// its own. A suggestion is only an address you may add; adding it fetches nothing, and every fetch, save and
// disclosure still needs its own exact permission. A report is sent only the question, the saved item it started
// from, and the extracts you allowed sending; every citation it saves quotes an examined extract word for word.
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { asApiError, useApi, useResource } from "@/lib/api/provider";
import type { ResearchList, ResearchRun, ResearchSession, ResearchSuggestion } from "@/lib/api/types";
import { PERMISSION_LABELS, formatDateTime } from "@/lib/format";
import { outcomeUnknown, useOperationKey } from "@/lib/operation";
import { usePolling } from "@/lib/polling";
import { activePermission } from "./research-report";
import { Badge, Button, Card, SectionTitle, TextAreaField } from "./ui";
import { Status, failure, type Message } from "./workflow-status";

const LINK = "inline-flex min-h-11 items-center font-medium text-accent-strong underline underline-offset-2";

export const RUN_ERRORS: Record<string, string> = {
  stopped_by_you: "You stopped it. What was already read stays as evidence.",
  run_budget_exhausted: "It reached the ₹ cap for this run before finishing. What was already read stays as evidence.",
  feature_budget_exhausted: "It reached the spending limit you set for Research. What was already read stays as evidence.",
  learn_training_unconfirmed: "Add SARVAM_TRAINING=opted_out to the local key file (docs/learn.md, setup step 2). Nothing was sent.",
  search_unavailable: "The scholarly search could not run. Nothing was saved from it.",
  ai_provider_failed: "Sarvam failed during this step. Anything it charged is recorded in the allowance.",
  research_fetch_disabled: "Fetching is turned off on this server, so no page could be read.",
  app_restarted: "Chitragupta restarted while this was running. Nothing from it was saved; start it again.",
  answer_cut_off: "Sarvam's answer was cut off before it finished. Nothing was saved.",
  model_output_invalid: "Sarvam's answer was not in the expected form. Nothing was saved.",
  provider_error: "Sarvam returned an error. Nothing was saved.",
  provider_bad_response: "Sarvam's reply could not be read. Nothing was saved.",
  provider_connection_lost: "The connection to Sarvam was lost. Nothing was saved.",
  provider_unreachable: "Sarvam could not be reached. Nothing was sent.",
  provider_rate_limited: "Sarvam is limiting requests right now. Try again later.",
  provider_auth_failed: "Sarvam did not accept the API key (see docs/learn.md).",
  provider_rejected: "Sarvam rejected the request. Nothing was saved.",
  budget_exhausted: "The Sarvam allowance is used up. Nothing was sent.",
  permission_required: "A permission was revoked before Sarvam was asked. Nothing was sent.",
  no_shareable_evidence: "No extract may be sent any more. Nothing was sent.",
  session_closed: "The session closed before Sarvam was asked.",
  github_token_missing: "Add a GitHub token to propose repository files (see docs/github-stars.md).",
};

const KIND_LABELS: Record<ResearchSuggestion["kind"], string> = {
  saved_link: "Link in the saved post", github_file: "Repository file", web: "Proposed by Sarvam",
};

function count(summary: ResearchRun["summary"], key: string): number {
  const value = summary[key];
  return typeof value === "number" ? value : 0;
}

function runText(run: ResearchRun): string {
  if (run.state === "running") return run.kind === "suggest" ? "Looking for sources…" : "Sarvam is writing the report…";
  if (run.state !== "done") return RUN_ERRORS[run.error ?? ""] ?? `It stopped. Nothing was saved. (${run.error ?? "unknown"})`;
  const s = run.summary;
  if (run.kind === "suggest") {
    const parts = [`${count(s, "saved_links")} saved link(s)`, `${count(s, "github_files")} repository file(s)`, `${count(s, "web")} web page(s)`];
    const notes = [s.web_skipped === "not_shared" ? "Sarvam was not asked: sharing the question is off." : null,
      typeof s.github_error === "string" ? (RUN_ERRORS[s.github_error] ?? `Repository files could not be listed (${s.github_error}).`) : null];
    return [`Proposed ${parts.join(", ")}.`, ...notes].filter(Boolean).join(" ");
  }
  const labels = ["supported", "qualified", "contradicted", "insufficient"].map((k) => `${count(s, k)} ${k}`).join(", ");
  const dropped = count(s, "dropped_citations");
  return `Saved report version ${count(s, "report_number")} from ${count(s, "sources")} extract(s): ${count(s, "findings")} finding(s) (${labels}).`
    + (dropped ? ` ${dropped} citation(s) that did not match an extract word for word were removed.` : "");
}

/** On a saved post or repository page: start research about it, and return to earlier research. */
export function StartResearch({ itemId, subject }: { itemId: string; subject: string }) {
  const api = useApi();
  const router = useRouter();
  const operation = useOperationKey();
  const [sessions] = useResource<ResearchList>((c) => c.listResearch(itemId), [itemId]);
  const [question, setQuestion] = useState("");
  const [message, setMessage] = useState<Message | null>(null);
  const [busy, setBusy] = useState(false);
  const list = sessions.status === "ready" ? sessions.data.sessions : [];

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!api || busy) return;
    const text = question.trim();
    if (!text) { setMessage({ tone: "error", text: "Write the question you want to research." }); return; }
    setBusy(true);
    setMessage(null);
    try {
      const session = await api.createResearch({ question: text, anchor_item_id: itemId, client_operation_id: operation.keyFor(`${itemId}:${text}`) });
      operation.settle();
      router.push(`/research/${session.id}`);
    } catch (problem) {
      const error = asApiError(problem);
      if (outcomeUnknown(error)) setMessage({ tone: "warn", text: `We could not confirm whether it started. Start it again: it will not be duplicated. (${error.code})` });
      else { operation.settle(); setMessage(failure(error, "Nothing was started.")); }
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card aria-labelledby="item-research-heading" className="flex flex-col gap-4">
      <SectionTitle id="item-research-heading">Research</SectionTitle>
      <p className="text-base text-ink-2">
        Ask a question about this {subject}. Starting records the question only: nothing is searched, fetched or sent to Sarvam until you allow it.
      </p>
      <form onSubmit={submit} className="flex flex-col gap-3">
        <TextAreaField label="Research question" value={question} maxLength={1000} onChange={(e) => setQuestion(e.target.value)} />
        <Status message={message} />
        <Button type="submit" busy={busy} className="self-start">Start research</Button>
      </form>
      {list.length ? (
        <div className="flex flex-col gap-2">
          <h3 className="text-base font-semibold text-ink">Earlier research about this {subject}</h3>
          <ul className="flex flex-col gap-1" aria-label={`Research about this ${subject}`}>
            {list.slice(0, 5).map((s) => (
              <li key={s.id}>
                <Link href={`/research/${s.id}`} prefetch={false} className={`${LINK} wrap-anywhere`}>{s.question}</Link>
                <span className="ml-2 text-sm text-ink-3">{s.state === "open" ? "Open" : "Closed"} · {formatDateTime(s.updated_at)}</span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </Card>
  );
}

/** The saved post or repository a session started from. */
export function AnchorLine({ session }: { session: ResearchSession }) {
  const anchor = session.anchor;
  if (!anchor) return null;
  const href = anchor.source === "github" ? `/github/${anchor.id}` : `/items/${anchor.id}`;
  return (
    <p className="text-base text-ink-2">
      About {anchor.source === "github" ? "the saved repository" : "the saved post"}{" "}
      <Link href={href} prefetch={false} className={`${LINK} wrap-anywhere`}>{anchor.label}</Link>
    </p>
  );
}

export function SarvamCard({ session, refresh }: { session: ResearchSession; refresh: () => Promise<void> }) {
  const api = useApi();
  const [message, setMessage] = useState<Message | null>(null);
  const [busy, setBusy] = useState<"suggest" | "report" | null>(null);
  const open = session.state === "open";
  const running = session.runs.some((r) => r.state === "running");
  const shared = activePermission(session, "disclose_search_query");
  const canSave = activePermission(session, "save_report");
  const pages = session.evidence.filter((e) => activePermission(session, "disclose_evidence_to_model", e.resource_id)).length;
  const { state: poll, resume } = usePolling(running, async () => { await refresh(); return true; });

  async function start(kind: "suggest" | "report") {
    if (!api || busy) return;
    setBusy(kind);
    setMessage(null);
    try {
      await (kind === "suggest" ? api.suggestResearchSources(session.id) : api.writeResearchReport(session.id));
      await refresh();
    } catch (problem) {
      setMessage(failure(asApiError(problem), "Nothing was sent."));
    } finally {
      setBusy(null);
    }
  }

  const reportBlocked = !shared || !canSave
    ? `Needs “${PERMISSION_LABELS.disclose_search_query}” and “${PERMISSION_LABELS.save_report}” under Permissions.`
    : !pages ? `Needs at least one saved page with “${PERMISSION_LABELS.disclose_evidence_to_model}”.` : null;

  return (
    <Card aria-labelledby="sarvam-heading" className="flex flex-col gap-4" data-testid="sarvam-research">
      <SectionTitle id="sarvam-heading">Research with Sarvam</SectionTitle>
      <ul className="flex list-disc flex-col gap-1 pl-6 text-base text-ink-2">
        <li>{shared ? "Sarvam may see the question and the saved item it started from." : "Sarvam sees nothing yet: sharing the question is off."}</li>
        <li>{pages ? `${pages} saved page(s) may be sent to Sarvam for a report.` : "No saved page may be sent to Sarvam yet."}</li>
        <li>Each step is one Sarvam call, charged to the same allowance as Learn.</li>
      </ul>
      {open ? (
        <div className="flex flex-col gap-3">
          <div className="flex flex-col gap-1">
            <Button busy={busy === "suggest"} disabled={running} className="self-start" onClick={() => void start("suggest")}>Suggest sources</Button>
            <p className="text-sm text-ink-3">
              Lists the saved post&apos;s links or the repository&apos;s relevant files{shared ? ", and asks Sarvam for pages worth reading" : ""}. Nothing is fetched.
            </p>
          </div>
          <div className="flex flex-col gap-1">
            <Button variant="primary" busy={busy === "report"} disabled={running || reportBlocked !== null} className="self-start"
              onClick={() => void start("report")}>Write report with Sarvam</Button>
            <p className="text-sm text-ink-3">{reportBlocked ?? "Saves a new report version; earlier versions are never changed."}</p>
          </div>
        </div>
      ) : <p className="text-base text-ink-2">This session is closed: Sarvam can no longer be asked.</p>}
      <Status message={message} />
      {poll.phase === "idle" ? (
        <Status message={{ tone: "warn", text: "Stopped checking for progress after 5 minutes." }}>
          <Button onClick={resume}>Check again</Button>
        </Status>
      ) : null}
      {session.runs.length ? (
        <ul className="flex flex-col gap-2" aria-label="Sarvam steps" aria-live="polite">
          {session.runs.slice(0, 5).map((run) => (
            <li key={run.id} data-run-state={run.state} className="flex flex-col gap-1 rounded-md border border-line p-3">
              <span className="flex flex-wrap items-center gap-2 text-sm text-ink-3">
                <Badge tone={run.state === "done" ? "success" : run.state === "running" ? "accent" : "warn"}>
                  {run.state === "done" ? "Done" : run.state === "running" ? "Running" : run.state === "interrupted" ? "Interrupted" : "Failed"}
                </Badge>
                <span>{run.kind === "suggest" ? "Suggest sources" : "Report"} · {formatDateTime(run.created_at)}</span>
              </span>
              <p className="text-base text-ink wrap-anywhere">{runText(run)}</p>
            </li>
          ))}
        </ul>
      ) : null}
    </Card>
  );
}

export function SuggestionsCard({ session, refresh }: { session: ResearchSession; refresh: () => Promise<void> }) {
  const api = useApi();
  const [message, setMessage] = useState<Message | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  if (!session.suggestions.length) return null;

  async function add(suggestion: ResearchSuggestion) {
    if (!api || busy) return;
    setBusy(suggestion.id);
    setMessage(null);
    try {
      const fromItem = suggestion.kind === "saved_link" && session.anchor ? { item_id: session.anchor.id } : {};
      await api.addResearchResource(session.id, { url: suggestion.url, ...fromItem });
      await refresh();
      setMessage({ tone: "ok", text: "Added under Addresses. Nothing is fetched until you allow it." });
    } catch (problem) {
      setMessage(failure(asApiError(problem), "The address was not added."));
    } finally {
      setBusy(null);
    }
  }

  return (
    <Card aria-labelledby="suggestions-heading" className="flex flex-col gap-4">
      <SectionTitle id="suggestions-heading">Suggested sources</SectionTitle>
      <p className="text-base text-ink-2">Proposals only: none of these has been opened or checked. Add the ones worth reading, then allow fetching each.</p>
      <ul className="flex flex-col gap-3" aria-label="Suggested sources">
        {session.suggestions.map((s) => (
          <li key={s.id} className="flex flex-col gap-2 rounded-md border border-line p-3" data-suggestion-kind={s.kind}>
            <span className="flex flex-wrap items-center gap-2">
              <Badge tone={s.kind === "web" ? "accent" : "neutral"}>{KIND_LABELS[s.kind]}</Badge>
              {s.added ? <Badge tone="success">Added</Badge> : null}
            </span>
            {s.title ? <p dir="auto" className="bidi-isolate text-base font-semibold text-ink wrap-anywhere">{s.title}</p> : null}
            <p className="text-sm text-ink-2 break-all">{s.url}</p>
            {s.reason ? <p dir="auto" className="bidi-isolate text-sm text-ink-3 wrap-anywhere">{s.reason}</p> : null}
            {!s.added && session.state === "open" ? (
              <Button className="self-start" busy={busy === s.id} onClick={() => void add(s)} aria-label={`Add ${s.url}`}>Add address</Button>
            ) : null}
          </li>
        ))}
      </ul>
      <Status message={message} />
    </Card>
  );
}
