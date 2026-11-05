"use client";
// Assessments and report versions for one research session (plan M6). An assessment labels how cited evidence
// bears on a claim; every label except "insufficient evidence" needs at least one exact quote, located here in
// the saved evidence text by code-point offsets and re-checked by the server. Report versions are append-only,
// attributed (you or the model, fake when offline) and reviewed only by the person.
import { useState, type FormEvent } from "react";
import { asApiError, useApi } from "@/lib/api/provider";
import type { Assessment, AssessmentLabel, CitationIn, PermissionAction, Report, ResearchSession } from "@/lib/api/types";
import { ASSESSMENT_LABELS, PERMISSION_LABELS, formatDateTime, labelFor, plural } from "@/lib/format";
import { RichText } from "./rich-text-lazy";
import { Badge, Button, Card, SectionTitle, SelectField, TextAreaField, type Tone } from "./ui";
import { Status, failure, type Message } from "./workflow-status";

const MAX_CITATIONS = 8;
const LABEL_TONES: Record<string, Tone> = { supported: "success", qualified: "accent", contradicted: "danger", insufficient: "warn" };
type CitationDraft = { evidenceId: string; quote: string };
type Reassessing = { claimKey: string; version: number } | null;

/** Whether an active permission allows `action` now (the server re-checks every action anyway). */
export function activePermission(session: ResearchSession, action: PermissionAction, resourceId: string | null = null): boolean {
  return session.permissions.some((p) => p.active && p.action === action && p.resource_id === resourceId);
}

/** Code-point offsets of the first exact occurrence of `quote` in `text`, or null. */
export function locateQuote(text: string, quote: string): { start: number; end: number } | null {
  const at = quote ? text.indexOf(quote) : -1;
  if (at < 0) return null;
  const start = Array.from(text.slice(0, at)).length;
  return { start, end: start + Array.from(quote).length };
}

function AssessmentRow({ assessment, onReassess, open }: { assessment: Assessment; onReassess: () => void; open: boolean }) {
  const name = `assessment-${assessment.id}`;
  return (
    <li className="flex flex-col gap-2 rounded-md border border-line p-3" data-assessment-label={assessment.label}>
      <p id={name} dir="auto" className="bidi-isolate text-base text-ink wrap-anywhere">{assessment.claim}</p>
      <span className="flex flex-wrap items-center gap-2 text-sm text-ink-3">
        <Badge tone={LABEL_TONES[assessment.label] ?? "neutral"}>{labelFor(ASSESSMENT_LABELS, assessment.label)}</Badge>
        {assessment.author === "model" ? <Badge tone="accent">{assessment.fake ? "Model draft" : "By Sarvam"}</Badge> : <Badge>Your assessment</Badge>}
        {assessment.fake ? <Badge tone="warn">Fake/offline</Badge> : null}
        {assessment.weakened ? <Badge tone="warn">Cited evidence was deleted</Badge> : null}
        <span>Version {assessment.version} · {plural(assessment.citations.length, "exact quote")} from {plural(assessment.independent_extracts, "independent extract")}</span>
      </span>
      {assessment.note ? <p dir="auto" className="bidi-isolate text-base text-ink-2 wrap-anywhere">{assessment.note}</p> : null}
      {open ? <Button variant="ghost" className="self-start" onClick={onReassess} aria-describedby={name}>Reassess</Button> : null}
    </li>
  );
}

export function AssessmentsCard({ session, assessments, refresh }: { session: ResearchSession; assessments: Assessment[]; refresh: () => Promise<void> }) {
  const api = useApi();
  const [claim, setClaim] = useState("");
  const [label, setLabel] = useState<AssessmentLabel>("supported");
  const [note, setNote] = useState("");
  const [citations, setCitations] = useState<CitationDraft[]>([{ evidenceId: "", quote: "" }]);
  const [reassessing, setReassessing] = useState<Reassessing>(null);
  const [message, setMessage] = useState<Message | null>(null);
  const [busy, setBusy] = useState(false);
  const evidenceOptions: [string, string][] = session.evidence.map((e, n) => [e.id, `Evidence ${n + 1}: ${e.title || e.requested_url}`.slice(0, 90)]);
  const update = (index: number, change: Partial<CitationDraft>) => setCitations((all) => all.map((c, i) => (i === index ? { ...c, ...change } : c)));

  function reset() {
    setClaim("");
    setNote("");
    setLabel("supported");
    setReassessing(null);
    setCitations([{ evidenceId: "", quote: "" }]);
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!api || busy) return;
    if (!claim.trim()) { setMessage({ tone: "error", text: "Write the claim you are assessing." }); return; }
    const used = citations.filter((c) => c.quote);   // quotes are matched exactly, so they are never trimmed
    if (label !== "insufficient" && !used.length) {
      setMessage({ tone: "error", text: "Add at least one exact quote, or choose “Insufficient evidence”." });
      return;
    }
    setBusy(true);
    setMessage(null);
    try {
      const resolved: CitationIn[] = [];
      for (const [n, c] of used.entries()) {
        const evidenceId = c.evidenceId || session.evidence[0]?.id;
        if (!evidenceId) { setMessage({ tone: "error", text: `Quote ${n + 1}: choose the evidence it comes from.` }); return; }
        const evidence = await api.getResearchEvidence(session.id, evidenceId);
        const span = locateQuote(evidence.text, c.quote);
        if (!span) { setMessage({ tone: "error", text: `Quote ${n + 1} does not appear exactly in the chosen evidence. Copy it character for character.` }); return; }
        resolved.push({ evidence_id: evidenceId, quote: c.quote, ...span });
      }
      await api.assessResearchClaim(session.id, { claim: claim.trim(), label, note: note.trim() || null, citations: resolved,
        claim_key: reassessing?.claimKey ?? null, expected_version: reassessing?.version ?? null });
      const again = reassessing !== null;
      reset();
      await refresh();
      setMessage({ tone: "ok", text: again ? "Saved as a new version of that assessment. The earlier one is kept." : "Assessment saved." });
    } catch (problem) {
      setMessage(failure(asApiError(problem), "The assessment was not saved."));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card aria-labelledby="assessments-heading" className="flex flex-col gap-4">
      <SectionTitle id="assessments-heading">Assessments</SectionTitle>
      <p className="text-base text-ink-2">Each label says only how the quoted evidence bears on the claim. It is not a verdict beyond that evidence.</p>
      {assessments.length ? (
        <ul className="flex flex-col gap-3" aria-label="Assessments">
          {assessments.map((a) => (
            <AssessmentRow key={a.id} assessment={a} open={session.state === "open"} onReassess={() => {
              setReassessing({ claimKey: a.claim_key, version: a.version });
              setClaim(a.claim);
              setLabel(a.label);
              setNote(a.note ?? "");
            }} />
          ))}
        </ul>
      ) : <p className="text-base text-ink-2">No assessments yet.</p>}
      {session.state === "open" ? (
        <form onSubmit={submit} className="flex flex-col gap-4 rounded-md border border-line p-4" aria-label={reassessing ? "Reassess claim" : "New assessment"}>
          <h3 className="text-base font-semibold text-ink">{reassessing ? `Reassess (now version ${reassessing.version})` : "New assessment"}</h3>
          <TextAreaField label="Claim" value={claim} maxLength={500} onChange={(e) => setClaim(e.target.value)} />
          <SelectField label="Label" value={label} onChange={(e) => setLabel(e.target.value as AssessmentLabel)}
            options={Object.entries(ASSESSMENT_LABELS) as [string, string][]} />
          {evidenceOptions.length ? citations.map((citation, n) => (
            <fieldset key={n} className="flex flex-col gap-3 rounded-md border border-line p-3">
              <legend className="px-1 text-sm font-medium text-ink-2">Exact quote {n + 1}</legend>
              <SelectField label="From evidence" value={citation.evidenceId || evidenceOptions[0]![0]} options={evidenceOptions} onChange={(e) => update(n, { evidenceId: e.target.value })} />
              <TextAreaField label="Quote, copied exactly" value={citation.quote} maxLength={2000} onChange={(e) => update(n, { quote: e.target.value })}
                hint="Character for character, as shown in the evidence text." />
              {citations.length > 1 ? (
                <Button variant="ghost" className="self-start" aria-label={`Remove quote ${n + 1}`}
                  onClick={() => setCitations((all) => all.filter((_, i) => i !== n))}>Remove quote</Button>
              ) : null}
            </fieldset>
          )) : <p className="text-base text-ink-2">No evidence is saved, so only “Insufficient evidence” can be recorded.</p>}
          {evidenceOptions.length && citations.length < MAX_CITATIONS ? (
            <Button className="self-start" onClick={() => setCitations((all) => [...all, { evidenceId: "", quote: "" }])}>Add another quote</Button>
          ) : null}
          <TextAreaField label="Note (optional)" value={note} maxLength={1000} onChange={(e) => setNote(e.target.value)} />
          <Status message={message} onReload={() => void refresh()} />
          <div className="flex flex-wrap gap-3">
            <Button type="submit" variant="primary" busy={busy}>{reassessing ? "Save new version" : "Save assessment"}</Button>
            {reassessing ? <Button onClick={reset}>Cancel</Button> : null}
          </div>
        </form>
      ) : <Status message={message} />}
    </Card>
  );
}

/**
 * A Research-this report (S6) starts with "## In short": that plain-language summary is shown first, findings and
 * evidence below, and the technical detail (the sources examined and how the report was checked) behind Details.
 * Any other report is shown whole.
 */
export function splitReport(body: string): { summary: string; main: string; details: string } | null {
  const sections = body.split(/\n(?=## )/);
  if (!sections[0]?.startsWith("## In short")) return null;
  const summary = sections[0].replace(/^## In short\s*/, "").trim();
  const at = sections.findIndex((s) => s.startsWith("## Sources examined"));
  const rest = at < 0 ? sections.slice(1) : sections.slice(1, at);
  return { summary, main: rest.join("\n").trim(), details: at < 0 ? "" : sections.slice(at).join("\n").trim() };
}

function ReportBody({ body, number }: { body: string; number: number }) {
  const parts = splitReport(body);
  if (!parts) {
    return (
      <article data-testid="report-body" aria-label={`Report version ${number}`} className="rounded-md border border-line p-4 leading-relaxed sm:p-6">
        <RichText text={body} headingLevel={4} />
      </article>
    );
  }
  return (
    <article data-testid="report-body" aria-label={`Report version ${number}`} className="flex flex-col gap-4 rounded-md border border-line p-4 leading-relaxed sm:p-6">
      <section aria-labelledby={`report-${number}-short`} className="flex flex-col gap-2 rounded-md bg-subtle p-4" data-testid="report-summary">
        <h4 id={`report-${number}-short`} className="text-base font-semibold text-ink">In short</h4>
        <RichText text={parts.summary || "No summary was written."} headingLevel={5} />
      </section>
      {parts.main ? <RichText text={parts.main} headingLevel={4} /> : null}
      {parts.details ? (
        <details data-testid="report-details">
          <summary className="w-fit cursor-pointer py-3 font-medium text-ink-2">Details</summary>
          <RichText text={parts.details} headingLevel={4} />
        </details>
      ) : null}
    </article>
  );
}

export function ReportCard({ session, report, refresh }: { session: ResearchSession; report: Report; refresh: () => Promise<void> }) {
  const api = useApi();
  const versions = [...report.versions].sort((a, b) => b.number - a.number);
  const latest = versions[0] ?? null;
  const [shownId, setShownId] = useState<string | null>(null);
  const shown = versions.find((v) => v.id === shownId) ?? latest;
  const [body, setBody] = useState("");
  const [note, setNote] = useState("");
  const [message, setMessage] = useState<Message | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const canSave = session.state === "open" && activePermission(session, "save_report");

  async function save(event: FormEvent) {
    event.preventDefault();
    if (!api || busy) return;
    if (!body.trim()) { setMessage({ tone: "error", text: "Write the report text first." }); return; }
    setBusy("save");
    setMessage(null);
    try {
      await api.saveResearchReport(session.id, body.trim(), latest?.number ?? 0);
      setBody("");
      setShownId(null);
      await refresh();
      setMessage({ tone: "ok", text: `Saved as report version ${(latest?.number ?? 0) + 1}. Earlier versions are kept.` });
    } catch (problem) {
      setMessage(failure(asApiError(problem), "The report was not saved."));
    } finally {
      setBusy(null);
    }
  }

  async function reviewShown(decision: "accepted" | "changes_requested") {
    if (!api || busy || !shown) return;
    setBusy(decision);
    setMessage(null);
    try {
      await api.reviewResearchReport(session.id, shown.id, { decision, note: note.trim() || null });
      setNote("");
      await refresh();
      setMessage({ tone: "ok", text: decision === "accepted" ? `You accepted version ${shown.number}.` : `You asked for changes to version ${shown.number}.` });
    } catch (problem) {
      setMessage(failure(asApiError(problem), "The review was not saved."));
    } finally {
      setBusy(null);
    }
  }

  return (
    <Card aria-labelledby="report-heading" className="flex flex-col gap-4" data-report-version={shown?.number ?? "none"}>
      <SectionTitle id="report-heading">Report</SectionTitle>
      {shown ? (
        <div className="flex flex-col gap-3">
          {versions.length > 1 ? (
            <div className="max-w-md">
              <SelectField label="Show report version" value={shown.id} onChange={(e) => setShownId(e.target.value)}
                options={versions.map((v): [string, string] => [v.id, [`Version ${v.number}`, v.author === "model" ? (v.fake ? "model draft" : "by Sarvam") : "yours",
                  v.fake ? "fake/offline" : null, v.id === latest?.id ? "latest" : null].filter(Boolean).join(" · ")])} />
            </div>
          ) : null}
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-base font-semibold text-ink">Version {shown.number}</h3>
            {shown.author === "model" ? <Badge tone="accent">{shown.fake ? "Model draft" : "Written by Sarvam"}</Badge> : <Badge tone="success">Your text</Badge>}
            {shown.fake ? <Badge tone="warn">Fake/offline</Badge> : null}
            {shown.stale ? <Badge tone="warn">Evidence changed since</Badge> : null}
            {shown.review ? <Badge tone={shown.review.decision === "accepted" ? "success" : "warn"}>
              {shown.review.decision === "accepted" ? "Accepted by you" : "Changes requested by you"}</Badge> : <Badge>Not reviewed</Badge>}
          </div>
          {shown.fake ? <p className="text-sm text-warn">Made by the offline fake provider for testing. It is not real model output.</p> : null}
          <ReportBody body={shown.body} number={shown.number} />
          <p className="text-sm text-ink-3">Saved {formatDateTime(shown.created_at)}{shown.review?.note ? ` · your review note: ${shown.review.note}` : ""}</p>
          {!shown.review ? (
            <div className="flex flex-col gap-3">
              <TextAreaField label={`Review note for version ${shown.number} (optional)`} value={note} maxLength={1000} onChange={(e) => setNote(e.target.value)} />
              <div className="flex flex-wrap gap-3">
                <Button busy={busy === "accepted"} onClick={() => void reviewShown("accepted")}>Accept version {shown.number}</Button>
                <Button variant="ghost" busy={busy === "changes_requested"} onClick={() => void reviewShown("changes_requested")}>Request changes</Button>
              </div>
            </div>
          ) : null}
        </div>
      ) : <p className="text-base text-ink-2">No report yet.</p>}
      <Status message={message} onReload={() => void refresh()} />
      {session.state === "open" ? (
        <form onSubmit={save} className="flex flex-col gap-3">
          <TextAreaField label="New report version" value={body} maxLength={20000} onChange={(e) => setBody(e.target.value)}
            hint="Saved with a record of the assessments and evidence it was written from." />
          {!canSave ? <p className="text-sm text-ink-3" data-testid="report-permission">Saving needs “{PERMISSION_LABELS.save_report}”.</p> : null}
          <Button type="submit" variant="primary" className="self-start" busy={busy === "save"} disabled={!canSave}>
            Save as version {(latest?.number ?? 0) + 1}
          </Button>
        </form>
      ) : null}
    </Card>
  );
}
