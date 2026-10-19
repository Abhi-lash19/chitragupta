"use client";
import { useRef, useState } from "react";
import { Dialog } from "@/components/dialog";
import { ErrorState } from "@/components/states";
import { Button, Card, LiveStatus, PageHeader, SectionTitle, Skeleton } from "@/components/ui";
import { asApiError, useApi, useResource } from "@/lib/api/provider";
import type { ErasurePreview, ErasureResult } from "@/lib/api/types";
import { formatCount } from "@/lib/format";

export default function DataControlsPage() {
  const api = useApi();
  const [preview, reload] = useResource<ErasurePreview>((c) => c.previewErasure(), []);
  const [open, setOpen] = useState(false);
  const [phrase, setPhrase] = useState("");
  const [result, setResult] = useState<ErasureResult | null>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);

  const expected = preview.status === "ready" ? preview.data.confirmation_phrase : "";
  const counts: [string, "items" | "revisions" | "import_runs" | "annotations" | "collections"][] = [
    ["Items", "items"], ["Revisions", "revisions"], ["Import runs", "import_runs"], ["Triage records", "annotations"], ["Collections", "collections"]];

  async function erase() {
    if (!api) return;
    try {
      setResult(await api.eraseLibrary({ confirmation: phrase }));
      setOpen(false);
      setPhrase("");
    } catch (error) {
      setFailure(asApiError(error).code === "confirmation_mismatch" ? "The phrase did not match. Nothing was erased." : "Nothing was erased. Try again.");
    }
  }

  function close() {
    setOpen(false);
    setPhrase("");
  }

  const uiState = result ? "completed" : preview.status === "ready" ? (open ? "confirming" : "ready") : preview.status;

  return (
    <div data-ui-state={uiState} className="flex flex-col gap-6">
      <PageHeader title="Data controls" description="Your library lives only in local storage on this computer." />
      {preview.status === "error" ? <ErrorState error={preview.error} onRetry={reload} /> : (
        <Card aria-labelledby="erase-heading" className="flex flex-col gap-4">
          <div className="flex flex-col gap-1">
            <SectionTitle id="erase-heading">Erase the whole library</SectionTitle>
            <p className="reading-measure text-base text-ink-2">
              Permanently deletes every imported item, revision, provenance record, triage note and search index entry. This cannot be undone.
            </p>
          </div>
          {result ? (
            <div role="status" className="rounded-md bg-success-soft p-4 text-base text-success">
              Erased {formatCount(result.items)} items, {formatCount(result.revisions)} revisions and {formatCount(result.import_runs)} import runs.
            </div>
          ) : preview.status !== "ready" ? (
            <><LiveStatus>Counting what would be erased…</LiveStatus><Skeleton className="h-20" /></>
          ) : (
            <>
              <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
                {counts.map(([label, key]) => (
                  <div key={key} className="rounded-md bg-canvas p-3">
                    <dt className="text-sm text-ink-3">{label}</dt>
                    <dd className="text-xl font-semibold">{formatCount(preview.data[key])}</dd>
                  </div>
                ))}
              </dl>
              <Button variant="danger" className="self-start" aria-haspopup="dialog" disabled={preview.data.items === 0}
                onClick={() => { setFailure(null); setOpen(true); }}>
                Erase library…
              </Button>
            </>
          )}
        </Card>
      )}

      <Dialog open={open} onClose={close} title="Erase the whole library?"
        description="This permanently deletes everything listed. It cannot be undone." initialFocus={input}>
        <form onSubmit={(e) => { e.preventDefault(); if (phrase === expected) void erase(); }} className="flex flex-col gap-4">
          <div className="flex flex-col gap-1.5">
            <label htmlFor="erase-phrase" className="text-base text-ink-2">Type <strong className="font-semibold text-ink">{expected}</strong> to confirm.</label>
            <input id="erase-phrase" ref={input} value={phrase} onChange={(e) => setPhrase(e.target.value)} autoComplete="off" spellCheck={false}
              className="min-h-11 w-full rounded-md border border-control bg-surface px-3 text-base text-ink" />
          </div>
          <div role="status" aria-live="polite">{failure ? <p className="text-base text-danger">{failure}</p> : null}</div>
          <div className="flex flex-col-reverse gap-3 sm:flex-row sm:justify-end">
            <Button onClick={close}>Cancel</Button>
            <Button type="submit" variant="danger" disabled={phrase !== expected}>Erase everything</Button>
          </div>
        </form>
      </Dialog>
    </div>
  );
}
