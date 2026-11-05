"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useRef, useState, useSyncExternalStore } from "react";
import { Dialog } from "@/components/dialog";
import { ErrorState } from "@/components/states";
import { Button, Card, CheckboxField, LiveStatus, PageHeader, SectionTitle, Skeleton } from "@/components/ui";
import { asApiError, useApi, useResource } from "@/lib/api/provider";
import type { ErasurePreview, ErasureResult } from "@/lib/api/types";
import { formatCount } from "@/lib/format";
import { IMAGE_HOSTS, setPostImages, usePostImages } from "@/lib/images";

/** The visible opt-out for saved-post images (D-55). Works without a session; it is a browser preference. */
const noSubscription = () => () => undefined;

function ImageSettings() {
  const enabled = usePostImages();
  // The stored preference exists only in the browser: render the switch after mount so the server
  // snapshot never shows (or announces) the opposite of the user's choice.
  const mounted = useSyncExternalStore(noSubscription, () => true, () => false);
  return (
    <Card aria-labelledby="images-heading" className="flex flex-col gap-3">
      <SectionTitle id="images-heading">Post images</SectionTitle>
      <p className="reading-measure text-base text-ink-2">
        When on, your browser loads images of saved posts directly from {IMAGE_HOSTS.length ? IMAGE_HOSTS.join(", ") : "their source"} over HTTPS,
        only when they scroll into view and without sending this page&apos;s address. That site can still see your network address.
        Chitragupta itself never downloads or stores media.
      </p>
      {mounted ? (
        <>
          <CheckboxField label="Show saved-post images" checked={enabled} onChange={(e) => setPostImages(e.target.checked)} />
          <LiveStatus>{enabled ? "Post images are on." : "Post images are off. Media stays available as links."}</LiveStatus>
        </>
      ) : <Skeleton className="h-16 w-64" />}
    </Card>
  );
}

function SessionCard() {
  const api = useApi();
  const router = useRouter();
  const [failed, setFailed] = useState(false);
  async function end() {
    if (!api) return;
    try {
      await api.deleteSession();
      router.replace("/unlock");
    } catch {
      setFailed(true);
    }
  }
  return (
    <Card aria-labelledby="session-heading" className="flex flex-col gap-3">
      <SectionTitle id="session-heading">Session</SectionTitle>
      <p className="reading-measure text-base text-ink-2">End this browser session. Unlocking again needs a new launch token, so restart the server first.</p>
      <Button onClick={end} className="self-start">End session</Button>
      <div role="status" aria-live="polite">{failed ? <p className="text-base text-danger">The session was not ended. Try again.</p> : null}</div>
    </Card>
  );
}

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
      <ImageSettings />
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

      {preview.status === "ready" ? <SessionCard /> : null}
      <Card aria-labelledby="ai-spending-heading" className="flex flex-col gap-3">
        <SectionTitle id="ai-spending-heading">AI spending</SectionTitle>
        <p className="reading-measure text-base text-ink-2">What Learn, Ask, Research, the organizer and connections have spent from the shared Sarvam allowance, and the limits you set for each.</p>
        <Link href="/ai-spending" prefetch={false} className="inline-flex min-h-11 items-center self-start font-medium text-accent-strong underline underline-offset-2">Open AI spending</Link>
      </Card>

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
