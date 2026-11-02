"use client";
import { useEffect, useRef, useState, type ChangeEvent } from "react";
import { CheckIcon, FileIcon } from "@/components/icons";
import { ErrorState } from "@/components/states";
import { Badge, Button, Card, CheckboxField, LiveStatus, PageHeader, SectionTitle, Skeleton } from "@/components/ui";
import { GitHubStars } from "@/components/github-stars";
import { MAX_UPLOAD_BYTES, type ApiError } from "@/lib/api/client";
import { asApiError, useApi, useResource } from "@/lib/api/provider";
import type { ImportPreview, ImportRun, ImportRunPage } from "@/lib/api/types";
import { formatCount, formatDateTime, plural } from "@/lib/format";

const POLL_MS = 2000;
const MAX_POLLS = 60;
const UPLOAD_MESSAGES: Record<string, string> = {
  payload_too_large: "This file is larger than 10 MB, the import limit.",
  invalid_json: "This file is not valid JSON, so nothing was imported.",
  invalid_envelope: "This file is not an XUtil export.",
  count_mismatch: "The export's declared count does not match its records.",
  upload_changed: "The file changed after the preview. Preview it again before importing.",
  import_in_progress: "Another import is still running. Wait for it to finish, then try again.",
};

type Stage = { kind: "idle" } | { kind: "previewing" } | { kind: "preview"; preview: ImportPreview }
  | { kind: "committing"; run: ImportRun } | { kind: "error"; error: ApiError };

export default function ImportPage() {
  const api = useApi();
  const [file, setFile] = useState<File | null>(null);
  const [stage, setStage] = useState<Stage>({ kind: "idle" });
  const [allowPartial, setAllowPartial] = useState(false);
  const [history, reloadHistory] = useResource<ImportRunPage>((c) => c.listImports(), []);
  const polls = useRef(0);
  const progressHeading = useRef<HTMLHeadingElement>(null);
  const showingProgress = stage.kind === "committing";
  useEffect(() => {
    if (showingProgress) progressHeading.current?.focus();
  }, [showingProgress]);

  async function choose(event: ChangeEvent<HTMLInputElement>) {
    const chosen = event.target.files?.[0] ?? null;
    setFile(chosen);
    setAllowPartial(false);
    if (!chosen || !api) return setStage({ kind: "idle" });
    if (chosen.size > MAX_UPLOAD_BYTES) return setStage({ kind: "error", error: asApiError(new (await import("@/lib/api/client")).ApiError("payload_too_large")) });
    setStage({ kind: "previewing" });
    try {
      setStage({ kind: "preview", preview: await api.previewImport(chosen) });
    } catch (failure) {
      setStage({ kind: "error", error: asApiError(failure) });
    }
  }

  async function commit(preview: ImportPreview) {
    if (!api || !file) return;
    try {
      const run = await api.commitImport(file, preview.file_digest, allowPartial);
      polls.current = 0;
      setStage({ kind: "committing", run });
      // The local API usually finishes within the request; polling only covers runs still in progress.
      if (run.status === "completed" || run.status === "failed") reloadHistory();
    } catch (failure) {
      setStage({ kind: "error", error: asApiError(failure) });
    }
  }

  // Bounded polling while a run is staged/committing; paused while the tab is hidden.
  const runId = stage.kind === "committing" ? stage.run.id : null;
  const runStatus = stage.kind === "committing" ? stage.run.status : null;
  useEffect(() => {
    if (!api || !runId || (runStatus !== "staged" && runStatus !== "committing")) return;
    const timer = window.setTimeout(async () => {
      if (document.hidden || polls.current >= MAX_POLLS) return;
      polls.current += 1;
      try {
        const detail = await api.getImport(runId);
        setStage({ kind: "committing", run: detail.run });
        if (detail.run.status === "completed") reloadHistory();
      } catch (failure) {
        setStage({ kind: "error", error: asApiError(failure) });
      }
    }, POLL_MS);
    return () => window.clearTimeout(timer);
  }, [api, runId, runStatus, reloadHistory]);

  const uiState = stage.kind === "error" ? "error" : stage.kind === "preview" ? "preview"
    : stage.kind === "committing" ? (stage.run.status === "completed" ? "completed" : "committing")
    : history.status === "error" ? "error" : history.status === "loading" ? "loading" : "ready";

  return (
    <div data-ui-state={uiState} className="flex flex-col gap-6">
      <PageHeader title="Import" description="Bring in your X bookmarks from an XUtil JSON export (previewed before anything is stored), and keep your GitHub Stars in sync below." />

      <Card aria-labelledby="choose-heading" className="flex flex-col gap-4">
        <SectionTitle id="choose-heading">1. Choose an export</SectionTitle>
        <label className="flex min-h-11 cursor-pointer flex-col items-center gap-2 rounded-lg border-2 border-dashed border-control bg-canvas px-4 py-8 text-center hover:border-accent has-focus-visible:outline-2 has-focus-visible:outline-focus">
          <FileIcon className="size-8 text-ink-3" />
          <span className="text-base font-medium text-accent-strong">Select a JSON file</span>
          <span className="text-sm text-ink-3">XUtil export, up to 10 MB. The file stays on this computer.</span>
          <input type="file" accept="application/json,.json" onChange={choose} className="sr-only" />
        </label>
        {file ? <p className="text-base text-ink-2 wrap-anywhere">Selected: <span className="font-medium text-ink">{file.name}</span> ({formatCount(Math.ceil(file.size / 1024))} KB)</p> : null}
      </Card>

      {stage.kind === "previewing" ? (
        <Card className="flex flex-col gap-3"><LiveStatus>Checking the export…</LiveStatus><Skeleton className="h-28" /></Card>
      ) : null}

      {stage.kind === "error" ? (
        UPLOAD_MESSAGES[stage.error.code] ? (
          <Card className="border-danger bg-danger-soft" aria-labelledby="upload-error"><h2 id="upload-error" className="text-lg font-semibold text-danger">Import not possible</h2>
            <p role="alert" className="mt-1 text-base text-ink">{UPLOAD_MESSAGES[stage.error.code]}</p></Card>
        ) : <ErrorState error={stage.error} />
      ) : null}

      {stage.kind === "preview" ? <PreviewPanel preview={stage.preview} allowPartial={allowPartial} setAllowPartial={setAllowPartial} onCommit={commit} /> : null}

      {stage.kind === "committing" ? (
        <Card aria-labelledby="run-heading" className="flex flex-col gap-3">
          {/* The import button disappears with the preview, so focus moves here instead of being lost. */}
          <h2 id="run-heading" ref={progressHeading} tabIndex={-1} className="font-serif text-lg font-semibold text-ink">3. Import progress</h2>
          <ol className="flex flex-col gap-2 sm:flex-row sm:gap-6">
            {(["staged", "committing", "completed"] as const).map((step) => {
              const order = ["staged", "committing", "completed"];
              const done = order.indexOf(stage.run.status) >= order.indexOf(step);
              return (
                <li key={step} className={`flex items-center gap-2 text-base ${done ? "text-ink" : "text-ink-3"}`}>
                  <span className={`flex size-6 items-center justify-center rounded-full ${done ? "bg-success-soft text-success" : "bg-subtle"}`}>{done ? <CheckIcon className="size-4" /> : null}</span>
                  {step === "staged" ? "Staged" : step === "committing" ? "Committing" : "Completed"}
                </li>
              );
            })}
          </ol>
          <LiveStatus>{stage.run.status === "completed" ? `Import completed. ${plural(stage.run.effects.inserted, "new item")} added.` : "Import in progress. This page updates automatically."}</LiveStatus>
        </Card>
      ) : null}

      <Card aria-labelledby="history-heading" className="flex flex-col gap-3">
        <SectionTitle id="history-heading">Import history</SectionTitle>
        {history.status === "loading" ? <Skeleton className="h-24" /> : history.status === "error" ? <ErrorState error={history.error} onRetry={reloadHistory} /> :
          history.data.runs.length === 0 ? <p className="text-base text-ink-2">No imports yet.</p> : (
            <ul className="flex flex-col divide-y divide-line">
              {history.data.runs.map((run) => (
                <li key={run.id} className="flex flex-col gap-1 py-3 sm:flex-row sm:items-center sm:justify-between">
                  <span className="font-medium">{formatDateTime(run.completed_at ?? run.created_at)}</span>
                  <span className="flex flex-wrap items-center gap-2 text-sm text-ink-2">
                    <Badge tone={run.status === "completed" ? "success" : run.status === "failed" ? "danger" : "neutral"}>{run.status}</Badge>
                    {plural(run.total, "record")} · {formatCount(run.effects.inserted)} new · {formatCount(run.outcomes.quarantined)} quarantined
                  </span>
                </li>
              ))}
            </ul>
          )}
      </Card>

      <GitHubStars />
    </div>
  );
}

function PreviewPanel({ preview, allowPartial, setAllowPartial, onCommit }: {
  preview: ImportPreview; allowPartial: boolean; setAllowPartial: (value: boolean) => void; onCommit: (preview: ImportPreview) => void;
}) {
  const outcomes: [string, number, string][] = [
    ["Accepted", preview.outcomes.accepted, "Stored as new or updated items"],
    ["Partial", preview.outcomes.partial, "Stored with quality notes"],
    ["Duplicate", preview.outcomes.duplicate, "Already in your library"],
    ["Conflict", preview.outcomes.conflict, "Kept as a separate revision"],
    ["Quarantined", preview.outcomes.quarantined, "Not stored"],
  ];
  const quality: [string, number][] = [["With text", preview.quality.text_bearing], ["Metadata only", preview.quality.metadata_only],
    ["Enriched by exporter", preview.quality.enriched], ["Not enriched", preview.quality.not_enriched]];
  const blocked = preview.outcomes.quarantined > 0 && !allowPartial;
  return (
    <Card aria-labelledby="preview-heading" className="flex flex-col gap-5">
      <div className="flex flex-col gap-1">
        <SectionTitle id="preview-heading">2. Review the preview</SectionTitle>
        <p className="text-base text-ink-2">{plural(preview.total, "record")} checked. Each record falls into exactly one outcome.</p>
      </div>
      <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        {outcomes.map(([label, value, hint]) => (
          <div key={label} className={`flex flex-col gap-0.5 rounded-md p-3 ${label === "Quarantined" && value > 0 ? "bg-danger-soft" : "bg-canvas"}`}>
            <dt className="text-sm text-ink-2">{label}</dt>
            <dd className="text-2xl font-semibold">{formatCount(value)}</dd>
            <dd className="text-sm text-ink-3">{hint}</dd>
          </div>
        ))}
      </dl>
      <div className="flex flex-col gap-2">
        <h3 className="text-base font-semibold">Quality counters</h3>
        <p className="text-sm text-ink-3">These overlap: one record can count in several.</p>
        <ul className="flex flex-wrap gap-2">{quality.map(([label, value]) => <li key={label}><Badge>{label}: {formatCount(value)}</Badge></li>)}</ul>
      </div>
      {preview.records.some((r) => r.issues.length) ? (
        <div className="flex flex-col gap-2">
          <h3 className="text-base font-semibold">Records with notes</h3>
          <ul className="flex flex-col gap-1.5">
            {preview.records.filter((r) => r.issues.length).slice(0, 20).map((record) => (
              <li key={record.ordinal} className="flex flex-wrap items-center gap-2 rounded-md bg-canvas px-3 py-2 text-sm">
                <span className="font-medium">Record #{record.ordinal}</span>
                <Badge tone={record.outcome === "quarantined" ? "danger" : record.outcome === "conflict" ? "warn" : "neutral"}>{record.outcome}</Badge>
                <span className="text-ink-2 wrap-anywhere">{record.issues.join(", ").replaceAll("_", " ")}</span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      {preview.outcomes.quarantined > 0 ? (
        <CheckboxField label={`Import the other records and skip ${plural(preview.outcomes.quarantined, "quarantined record")}`}
          checked={allowPartial} onChange={(e) => setAllowPartial(e.target.checked)} />
      ) : null}
      <div className="flex flex-wrap items-center gap-3">
        <Button variant="primary" disabled={blocked} onClick={() => onCommit(preview)}>Import {plural(preview.total - preview.outcomes.quarantined, "record")}</Button>
        {blocked ? <p className="text-base text-ink-2">Confirm skipping quarantined records to continue.</p> : null}
      </div>
    </Card>
  );
}
