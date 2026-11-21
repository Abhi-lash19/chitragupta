"use client";
// One research session (plan M5/M6). The question is versioned; every permission binds the exact question
// version (and, for page actions, the exact address), so the ledger shows precisely what is allowed now. Grants
// send exactly the reviewed set; revocation is immediate. Fetching asks the server to fetch one exact address and
// shows the server's answer as returned, including a disabled fetcher. Evidence is extracted page text: a source
// claim, never verified fact. Assessments cite exact quotes; reports are versioned and reviewed by the person.
// Sarvam (research-assist.tsx) proposes sources and writes report versions only within the same permissions.
import { useState, type FormEvent } from "react";
import Link from "next/link";
import { asApiError, useApi, useResource } from "@/lib/api/provider";
import type {
  AssessmentList, PermissionAction, PermissionGrant, Report, ResearchEvidence, ResearchResource, ResearchSession,
} from "@/lib/api/types";
import { FETCH_OUTCOME_LABELS, PERMISSION_LABELS, formatCount, formatDateTime, labelFor } from "@/lib/format";
import { Dialog } from "./dialog";
import { AnchorLine, SarvamCard, SuggestionsCard } from "./research-assist";
import { InvestigationCard } from "./research-investigation";
import { AssessmentsCard, ReportCard, activePermission } from "./research-report";
import { Badge, Button, Card, SectionTitle, Skeleton, TextAreaField, TextField } from "./ui";
import { Status, failure, type Message } from "./workflow-status";

export type ResearchBundle = { session: ResearchSession; assessments: AssessmentList; report: Report };

const SESSION_ACTIONS: PermissionAction[] = ["disclose_search_query", "save_report"];
const RESOURCE_ACTIONS: PermissionAction[] = ["fetch_exact_url", "save_evidence", "disclose_evidence_to_model"];
const ORIGIN_LABELS: Record<string, string> = { user: "Added by you", saved_item: "From a saved item", redirect: "Redirect target" };

const grantKey = (g: PermissionGrant) => `${g.action}:${g.resource_id ?? ""}`;

function resourceName(session: ResearchSession, resourceId: string | null): string {
  if (!resourceId) return "This question";
  const n = session.resources.findIndex((r) => r.id === resourceId);
  return n < 0 ? "A removed address" : `Address ${n + 1}`;
}

function QuestionCard({ session, refresh, onDeleted }: { session: ResearchSession; refresh: () => Promise<void>; onDeleted: () => void }) {
  const api = useApi();
  const [editing, setEditing] = useState<string | null>(null);
  const [dialog, setDialog] = useState<"close" | "delete" | null>(null);
  const [message, setMessage] = useState<Message | null>(null);
  const [busy, setBusy] = useState(false);
  const open = session.state === "open";

  async function save(event: FormEvent) {
    event.preventDefault();
    if (!api || busy || editing === null) return;
    if (!editing.trim()) { setMessage({ tone: "error", text: "The question cannot be empty." }); return; }
    setBusy(true);
    setMessage(null);
    try {
      const saved = await api.updateResearchQuestion(session.id, editing.trim(), session.question_version);
      setEditing(null);
      await refresh();
      setMessage({ tone: "ok", text: `Saved as question version ${saved.question_version}. Permissions granted for an earlier wording no longer apply.` });
    } catch (problem) {
      setMessage(failure(asApiError(problem), "The question was not changed."));
    } finally {
      setBusy(false);
    }
  }

  async function finish(action: "close" | "delete") {
    if (!api || busy) return;
    setBusy(true);
    try {
      if (action === "delete") { await api.deleteResearch(session.id); setDialog(null); onDeleted(); return; }
      await api.closeResearch(session.id);
      setDialog(null);
      await refresh();
      setMessage({ tone: "ok", text: "Closed. Every permission stopped applying; what was saved is kept." });
    } catch (problem) {
      setDialog(null);
      setMessage(failure(asApiError(problem), "Nothing was changed."));
    } finally {
      setBusy(false);
    }
  }

  return (
    <header className="flex flex-col gap-3">
      <p className="text-sm text-ink-3">Research</p>
      {editing === null ? (
        <>
          <h1 className="bidi-isolate font-serif text-2xl font-semibold text-ink wrap-anywhere lg:text-3xl">{session.question}</h1>
          <AnchorLine session={session} />
          {session.sources?.length ? <section aria-label="Selected library sources" className="rounded-md border border-line p-3">
            <p className="text-sm text-ink-2">Background from your library · not external verification. Opening this draft starts no investigation.</p>
            <ol className="list-decimal pl-5">{session.sources.map((s, i) => <li key={s.item_id} className="wrap-anywhere">
              {s.current ? <Link href={`/${s.source === "github" ? "github" : "items"}/${s.item_id}`} prefetch={false}
                className="inline-flex min-h-11 items-center text-accent-strong underline">K{i+1}: {s.label}</Link>
                : <span className="text-warn">K{i+1}: changed or removed; investigation is blocked.</span>}
            </li>)}</ol>
          </section> : null}
        </>
      ) : (
        <form onSubmit={save} className="flex flex-col gap-3">
          <TextAreaField label="Research question" value={editing} maxLength={1000} data-autofocus onChange={(e) => setEditing(e.target.value)}
            hint="Saving makes a new question version. Permissions are tied to the exact wording, so you grant them again." />
          <div className="flex flex-wrap gap-3">
            <Button type="submit" variant="primary" busy={busy}>Save question</Button>
            <Button onClick={() => setEditing(null)}>Cancel</Button>
          </div>
        </form>
      )}
      <div className="flex flex-wrap items-center gap-2 text-sm text-ink-3">
        <Badge tone={open ? "accent" : "neutral"}>{open ? "Open" : "Closed"}</Badge>
        <Badge>Question version {session.question_version}</Badge>
        <span>{open ? `Permissions end by ${formatDateTime(session.expires_at)}` : "Closed: nothing more can be fetched or saved."}</span>
      </div>
      <Status message={message} onReload={() => void refresh()} />
      <div className="flex flex-wrap gap-3">
        {open && editing === null ? <Button onClick={() => setEditing(session.question)}>Edit question</Button> : null}
        {open ? <Button variant="ghost" onClick={() => setDialog("close")}>Close session…</Button> : null}
        <Button variant="ghost" onClick={() => setDialog("delete")}>Delete research…</Button>
      </div>
      <Dialog open={dialog !== null} onClose={() => setDialog(null)} title={dialog === "delete" ? "Delete this research?" : "Close this session?"}
        description={dialog === "delete" ? "Its addresses, permissions, evidence, assessments, reports and drafts are deleted. Your saved items are kept."
          : "Every permission stops applying. Evidence, assessments and reports are kept and stay readable."}>
        <div className="flex flex-wrap gap-3">
          <Button variant="danger" busy={busy} onClick={() => void finish(dialog === "delete" ? "delete" : "close")}>
            {dialog === "delete" ? "Delete research" : "Close session"}
          </Button>
          <Button data-autofocus onClick={() => setDialog(null)}>Keep it</Button>
        </div>
      </Dialog>
    </header>
  );
}

function ResourceRow({ session, resource, number, onFetch, busy }: {
  session: ResearchSession; resource: ResearchResource; number: number; onFetch: () => void; busy: boolean;
}) {
  const allowed = activePermission(session, "fetch_exact_url", resource.id);
  const fetches = session.fetches.filter((f) => f.resource_id === resource.id);
  const last = fetches[fetches.length - 1];
  const name = `resource-${resource.id}`;
  return (
    <li className="flex flex-col gap-2 rounded-md border border-line p-4" data-resource={number}>
      <p id={name} className="text-base font-semibold text-ink">Address {number}</p>
      <p className="text-base text-ink-2 break-all" data-testid="resource-url">{resource.url}</p>
      <p className="text-sm text-ink-3">{labelFor(ORIGIN_LABELS, resource.origin)}{resource.hop ? ` · redirect hop ${resource.hop}` : ""}</p>
      {last ? (
        <p className="text-sm text-ink-2" data-testid="fetch-result">
          Last fetch: {labelFor(FETCH_OUTCOME_LABELS, last.outcome)} ({last.reason}){last.status ? ` · HTTP ${last.status}` : ""} · {formatDateTime(last.finished_at ?? last.started_at)}
        </p>
      ) : <p className="text-sm text-ink-3">Not fetched.</p>}
      {session.state === "open" ? (
        <div className="flex flex-wrap items-center gap-3" role="group" aria-labelledby={name}>
          <Button busy={busy} disabled={!allowed} onClick={onFetch}>Fetch address {number}</Button>
          {!allowed ? <span className="text-sm text-ink-3">Needs “{PERMISSION_LABELS.fetch_exact_url}” for this address.</span> : null}
        </div>
      ) : null}
    </li>
  );
}

function ResourcesCard({ session, refresh }: { session: ResearchSession; refresh: () => Promise<void> }) {
  const api = useApi();
  const [url, setUrl] = useState("");
  const [message, setMessage] = useState<Message | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  async function add(event: FormEvent) {
    event.preventDefault();
    if (!api || busy) return;
    if (!url.trim()) { setMessage({ tone: "error", text: "Enter an address first." }); return; }
    setBusy("add");
    setMessage(null);
    try {
      await api.addResearchResource(session.id, { url: url.trim() });
      setUrl("");
      await refresh();
      setMessage({ tone: "ok", text: "Address added. Nothing is fetched until you allow it." });
    } catch (problem) {
      setMessage(failure(asApiError(problem), "The address was not added."));
    } finally {
      setBusy(null);
    }
  }

  async function fetchOne(resource: ResearchResource, number: number) {
    if (!api || busy) return;
    setBusy(resource.id);
    setMessage(null);
    try {
      const result = await api.fetchResearch(session.id, [resource.id]);
      const outcome = result.fetches[0];
      await refresh();
      setMessage({ tone: outcome?.outcome === "completed" ? "ok" : "warn",
        text: `Address ${number}: ${outcome ? `${labelFor(FETCH_OUTCOME_LABELS, outcome.outcome)} (${outcome.reason})` : "no result returned"}.` });
    } catch (problem) {
      setMessage(failure(asApiError(problem), "Nothing was fetched."));
    } finally {
      setBusy(null);
    }
  }

  return (
    <Card aria-labelledby="resources-heading" className="flex flex-col gap-4">
      <SectionTitle id="resources-heading">Addresses</SectionTitle>
      <p className="text-base text-ink-2">A fetch asks the local server to request one exact address, once. What comes back is shown as returned.</p>
      {session.resources.length ? (
        <ol className="flex flex-col gap-3">
          {session.resources.map((resource, n) => (
            <ResourceRow key={resource.id} session={session} resource={resource} number={n + 1} busy={busy === resource.id}
              onFetch={() => void fetchOne(resource, n + 1)} />
          ))}
        </ol>
      ) : <p className="text-base text-ink-2">No addresses yet.</p>}
      <Status message={message} />
      {session.state === "open" ? (
        <form onSubmit={add} className="flex flex-col gap-3">
          <TextField label="Address to research" type="url" inputMode="url" value={url} maxLength={2048} autoComplete="off"
            placeholder="https://" onChange={(e) => setUrl(e.target.value)} hint="Adding an address does not fetch it." />
          <Button type="submit" busy={busy === "add"} className="self-start">Add address</Button>
        </form>
      ) : null}
    </Card>
  );
}

function GrantBox({ label, checked, already, onChange }: { label: string; checked: boolean; already: boolean; onChange: (checked: boolean) => void }) {
  return (
    <label className="flex min-h-11 cursor-pointer items-center gap-3 rounded-md px-1 text-base text-ink">
      <input type="checkbox" className="size-5 shrink-0 accent-accent" checked={already || checked} disabled={already}
        onChange={(e) => onChange(e.target.checked)} />
      <span className="wrap-anywhere">{label}{already ? " (allowed now)" : ""}</span>
    </label>
  );
}

function PermissionsCard({ session, refresh }: { session: ResearchSession; refresh: () => Promise<void> }) {
  const api = useApi();
  const [chosen, setChosen] = useState<Map<string, PermissionGrant>>(new Map());
  const [review, setReview] = useState(false);
  const [message, setMessage] = useState<Message | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const open = session.state === "open";
  const toggle = (grant: PermissionGrant, checked: boolean) => setChosen((current) => {
    const next = new Map(current);
    if (checked) next.set(grantKey(grant), grant); else next.delete(grantKey(grant));
    return next;
  });
  const grants = [...chosen.values()];

  async function update(body: { grant?: PermissionGrant[]; revoke?: string[] }, done: string) {
    if (!api || busy) return;
    setBusy(body.revoke?.[0] ?? "grant");
    setMessage(null);
    try {
      await api.setResearchPermissions(session.id, { ...body, purpose: "research" }, session.permission_version);
      setChosen(new Map());
      setReview(false);
      await refresh();
      setMessage({ tone: "ok", text: done });
    } catch (problem) {
      setReview(false);
      setMessage(failure(asApiError(problem), "No permission was changed."));
    } finally {
      setBusy(null);
    }
  }

  const describe = (g: { action: PermissionAction; resource_id?: string | null }) =>
    `${labelFor(PERMISSION_LABELS, g.action)} — ${resourceName(session, g.resource_id ?? null)}`;

  return (
    <Card aria-labelledby="permissions-heading" className="flex flex-col gap-4">
      <SectionTitle id="permissions-heading">Permissions</SectionTitle>
      <p className="text-base text-ink-2">
        Each permission allows one action for question version {session.question_version}{" "}
        and, for a page action, one exact address. You grant exactly what you tick, and can revoke it at any time.
      </p>
      {open ? (
        <div className="flex flex-col gap-3">
          <fieldset className="flex flex-col gap-2">
            <legend className="text-base font-semibold text-ink">This question</legend>
            {SESSION_ACTIONS.map((action) => {
              const grant = { action, resource_id: null };
              return <GrantBox key={action} label={labelFor(PERMISSION_LABELS, action)} checked={chosen.has(grantKey(grant))}
                already={activePermission(session, action)} onChange={(checked) => toggle(grant, checked)} />;
            })}
          </fieldset>
          {session.resources.map((resource, n) => (
            <fieldset key={resource.id} className="flex flex-col gap-2">
              <legend className="text-base font-semibold text-ink wrap-anywhere">Address {n + 1}: {resource.url}</legend>
              {RESOURCE_ACTIONS.map((action) => {
                const grant = { action, resource_id: resource.id };
                return <GrantBox key={action} label={labelFor(PERMISSION_LABELS, action)} checked={chosen.has(grantKey(grant))}
                  already={activePermission(session, action, resource.id)} onChange={(checked) => toggle(grant, checked)} />;
              })}
            </fieldset>
          ))}
          <p role="status" aria-live="polite" className="text-sm font-medium text-ink" data-testid="grant-count">{grants.length} selected to grant</p>
          <Button variant="primary" className="self-start" disabled={!grants.length} onClick={() => setReview(true)}>Review and grant…</Button>
        </div>
      ) : <p className="text-base text-ink-2">This session is closed: nothing can be granted.</p>}
      <Status message={message} onReload={() => void refresh()} />
      <h3 className="text-base font-semibold text-ink">Ledger</h3>
      {session.permissions.length ? (
        <ul className="flex flex-col gap-2" aria-label="Permission ledger">
          {[...session.permissions].reverse().map((p) => (
            <li key={p.id} data-permission-active={p.active} className="flex flex-col gap-2 rounded-md border border-line p-3">
              <p className="text-base text-ink wrap-anywhere">{describe(p)}</p>
              <span className="flex flex-wrap items-center gap-2 text-sm text-ink-3">
                <Badge tone={p.active ? "success" : p.revoked_at ? "warn" : "neutral"}>
                  {p.active ? "Allowed now" : p.revoked_at ? "Revoked" : "Not active"}
                </Badge>
                <span>For question version {p.question_version} · granted {formatDateTime(p.granted_at)}
                  {p.revoked_at ? ` · revoked ${formatDateTime(p.revoked_at)}` : p.active ? ` · until ${formatDateTime(p.expires_at)}` : ""}</span>
              </span>
              {p.active ? (
                <Button variant="ghost" className="self-start" busy={busy === p.id} aria-label={`Revoke: ${describe(p)}`}
                  onClick={() => void update({ revoke: [p.id] }, `Revoked: ${describe(p)}.`)}>Revoke</Button>
              ) : null}
            </li>
          ))}
        </ul>
      ) : <p className="text-base text-ink-2">Nothing has been allowed.</p>}
      <Dialog open={review} onClose={() => setReview(false)} title="Grant exactly these?"
        description={`For question version ${session.question_version}, until ${formatDateTime(session.expires_at)} at the latest.`}>
        <div className="flex flex-col gap-4">
          <ul className="flex list-disc flex-col gap-1 pl-6" aria-label="Permissions to grant" data-testid="grant-review">
            {grants.map((g) => <li key={grantKey(g)} className="text-base text-ink wrap-anywhere">{describe(g)}</li>)}
          </ul>
          <div className="flex flex-wrap gap-3">
            <Button variant="primary" busy={busy === "grant"} onClick={() => void update({ grant: grants }, `Granted ${grants.length === 1 ? "1 permission" : `${grants.length} permissions`}.`)}>
              Grant exactly these
            </Button>
            <Button data-autofocus onClick={() => setReview(false)}>Cancel</Button>
          </div>
        </div>
      </Dialog>
    </Card>
  );
}

function EvidenceDialog({ sessionId, evidenceId, onClose }: { sessionId: string; evidenceId: string | null; onClose: () => void }) {
  const [evidence] = useResource<ResearchEvidence>(evidenceId ? (c) => c.getResearchEvidence(sessionId, evidenceId) : null, [sessionId, evidenceId]);
  return (
    <Dialog open={evidenceId !== null} onClose={onClose} title="Evidence text" variant="sheet"
      description="The text extracted from the fetched page. It is what the page said, not verified fact.">
      <div className="flex flex-col gap-4">
        <div role="status" aria-live="polite">
          {evidence.status === "error" ? <p className="text-base text-danger">The evidence could not be loaded. ({evidence.error.code})</p>
            : evidence.status === "loading" ? <p className="text-base text-ink-2">Loading the evidence…</p> : null}
        </div>
        {evidence.status === "loading" && evidenceId ? <Skeleton className="h-40" /> : null}
        {evidence.status === "ready" ? (
          <>
            {evidence.data.truncated ? <p className="text-sm text-warn">The page was longer than what was kept.</p> : null}
            <div dir="auto" data-testid="evidence-text" className="bidi-isolate max-h-96 overflow-y-auto whitespace-pre-wrap rounded-md border border-line p-3 font-serif text-base leading-relaxed text-ink-2 wrap-anywhere">
              {evidence.data.text}
            </div>
          </>
        ) : null}
        <Button data-autofocus onClick={onClose} className="self-start">Close</Button>
      </div>
    </Dialog>
  );
}

function EvidenceCard({ session, refresh }: { session: ResearchSession; refresh: () => Promise<void> }) {
  const api = useApi();
  const [shown, setShown] = useState<string | null>(null);
  const [removing, setRemoving] = useState<string | null>(null);
  const [message, setMessage] = useState<Message | null>(null);
  const [busy, setBusy] = useState(false);

  async function remove() {
    if (!api || busy || !removing) return;
    setBusy(true);
    try {
      await api.deleteResearchEvidence(session.id, removing);
      setRemoving(null);
      await refresh();
      setMessage({ tone: "ok", text: "Evidence deleted. Assessments that cited it now show that they are weaker." });
    } catch (problem) {
      setRemoving(null);
      setMessage(failure(asApiError(problem), "The evidence was not deleted."));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card aria-labelledby="evidence-heading" className="flex flex-col gap-4">
      <SectionTitle id="evidence-heading">Evidence</SectionTitle>
      <p className="text-base text-ink-2">Text saved from fetched pages, only where you allowed saving. It is what each page said, not verified fact.</p>
      {session.evidence.length ? (
        <ul className="flex flex-col gap-3" aria-label="Saved evidence">
          {session.evidence.map((e, n) => (
            <li key={e.id} className="flex flex-col gap-2 rounded-md border border-line p-3">
              <p dir="auto" className="bidi-isolate text-base font-semibold text-ink wrap-anywhere">{e.title || `Evidence ${n + 1}`}</p>
              <p className="text-sm text-ink-3 break-all">{e.requested_url}</p>
              <span className="flex flex-wrap items-center gap-2 text-sm text-ink-3">
                {e.truncated ? <Badge tone="warn">Shortened page</Badge> : null}
                <span>{formatCount(e.chars)} characters · {resourceName(session, e.resource_id)} · saved {formatDateTime(e.retrieved_at)}</span>
              </span>
              <div className="flex flex-wrap gap-3">
                <Button onClick={() => setShown(e.id)} aria-label={`Show text of evidence ${n + 1}`}>Show text</Button>
                <Button variant="ghost" onClick={() => setRemoving(e.id)} aria-label={`Delete evidence ${n + 1}`}>Delete…</Button>
              </div>
            </li>
          ))}
        </ul>
      ) : <p className="text-base text-ink-2">No evidence saved.</p>}
      <Status message={message} />
      <EvidenceDialog sessionId={session.id} evidenceId={shown} onClose={() => setShown(null)} />
      <Dialog open={removing !== null} onClose={() => setRemoving(null)} title="Delete this evidence?"
        description="Its text is deleted. Assessments that cite it keep their wording but lose this support.">
        <div className="flex flex-wrap gap-3">
          <Button variant="danger" busy={busy} onClick={() => void remove()}>Delete evidence</Button>
          <Button data-autofocus onClick={() => setRemoving(null)}>Keep it</Button>
        </div>
      </Dialog>
    </Card>
  );
}

export function ResearchWorkspace({ data, refresh, onDeleted }: { data: ResearchBundle; refresh: () => Promise<void>; onDeleted: () => void }) {
  const { session, assessments, report } = data;
  return (
    <div className="flex flex-col gap-6">
      <QuestionCard session={session} refresh={refresh} onDeleted={onDeleted} />
      <InvestigationCard session={session} refresh={refresh} />
      {/* The report is the result: full width and first (always here, so saving a version never remounts it). */}
      <ReportCard session={session} report={report} refresh={refresh} />
      <div className="grid gap-8 xl:grid-cols-2">
        <div className="flex min-w-0 flex-col gap-6">
          <SarvamCard session={session} refresh={refresh} />
          <SuggestionsCard session={session} refresh={refresh} />
          <ResourcesCard session={session} refresh={refresh} />
          <PermissionsCard session={session} refresh={refresh} />
          <EvidenceCard session={session} refresh={refresh} />
        </div>
        <div className="flex min-w-0 flex-col gap-6">
          <AssessmentsCard session={session} assessments={assessments.assessments} refresh={refresh} />
        </div>
      </div>
    </div>
  );
}
