"use client";
// GitHub Stars: the server syncs the owner's public starred repositories read-only (automatically while the
// app runs, and on Sync now). This card shows what happened, in plain words, and polls only while a run is
// active (bounded polling, I10). The token never reaches the browser.
import { useCallback, useState } from "react";
import { asApiError, useApi, useResource } from "@/lib/api/provider";
import type { ApiError } from "@/lib/api/client";
import type { GitHubRun, GitHubStatus } from "@/lib/api/types";
import { formatDateTime, plural } from "@/lib/format";
import { usePolling } from "@/lib/polling";
import { Button, Card, LiveStatus, SectionTitle } from "./ui";

const SETUP: Record<string, string> = {
  github_token_missing: "Add GITHUB_STARS_TOKEN to the local file .env.chitragupta-github-local in the project folder (see docs/github-stars.md). A read-only token is enough.",
  github_token_file_invalid: "The local GitHub token file could not be read. It must hold one line: GITHUB_STARS_TOKEN=… (see docs/github-stars.md).",
  github_unavailable: "GitHub Stars works only with the local library.",
};

const ERRORS: Record<string, string> = {
  github_auth_failed: "GitHub did not accept the token. Create a new one and replace it in the local file.",
  github_rate_limited: "GitHub's rate limit was reached. Syncing continues automatically after it resets.",
  github_unreachable: "GitHub could not be reached. It will try again automatically.",
  github_request_cap: "The run reached its request limit; the next run continues where it left off.",
  github_error: "GitHub returned an unexpected response. It will try again automatically.",
  internal_error: "Something went wrong in Chitragupta. It will try again automatically.",
};

function RunLine({ run }: { run: GitHubRun }) {
  if (run.state === "queued" || run.state === "running") {
    return <LiveStatus>Syncing: {plural(run.seen, "repository", "repositories")} listed, {run.added} new, {run.readmes_fetched} READMEs saved…</LiveStatus>;
  }
  if (run.state === "done") {
    const parts = [`${plural(run.seen, "starred repository", "starred repositories")} checked`, `${run.added} new`,
      `${run.updated} updated`, `${run.readmes_fetched} READMEs saved`];
    if (run.unstarred) parts.push(`${run.unstarred} no longer starred (kept)`);
    if (run.restarred) parts.push(`${run.restarred} starred again`);
    return <p className="text-base text-ink-2" data-testid="github-run" data-run-state="done">Last sync {formatDateTime(run.finished_at)}: {parts.join(", ")}.</p>;
  }
  return (
    <p role="alert" className="text-base text-danger" data-testid="github-run" data-run-state={run.state}>
      The last sync stopped: {ERRORS[run.error ?? ""] ?? "it did not finish."}
      {run.error === "github_rate_limited" && run.rate_limit_reset ? ` Reset at ${formatDateTime(run.rate_limit_reset)}.` : ""}
    </p>
  );
}

export function GitHubStars() {
  const api = useApi();
  const [loaded] = useResource<GitHubStatus>((c) => c.getGitHubStatus(), []);
  const [latest, setLatest] = useState<GitHubStatus | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const status = latest ?? (loaded.status === "ready" ? loaded.data : null);
  const active = Boolean(status?.run && (status.run.state === "queued" || status.run.state === "running"));
  const tick = useCallback(async () => {
    if (!api) return false;
    try {
      setLatest(await api.getGitHubStatus());
      return true;
    } catch {
      return false;
    }
  }, [api]);
  usePolling(active, tick);

  async function sync() {
    if (!api) return;
    setBusy(true);
    setError(null);
    try {
      setLatest(await api.syncGitHub());
    } catch (failure) {
      setError(asApiError(failure));
    } finally {
      setBusy(false);
    }
  }

  if (loaded.status === "error" && !latest) {
    return (
      <Card aria-labelledby="github-heading" className="flex flex-col gap-3" data-testid="github-stars">
        <SectionTitle id="github-heading">GitHub Stars</SectionTitle>
        <p className="text-base text-ink-2">{SETUP[loaded.error.code] ?? "GitHub Stars could not be loaded."}</p>
      </Card>
    );
  }
  return (
    <Card aria-labelledby="github-heading" className="flex flex-col gap-3" data-testid="github-stars"
      data-configured={status ? String(status.configured) : undefined}>
      <SectionTitle id="github-heading">GitHub Stars</SectionTitle>
      <p className="text-base text-ink-2">
        Your public starred repositories, with their READMEs, are kept here and sorted into topics like your posts. Syncing is
        read-only and runs by itself while Chitragupta is open{status?.interval_hours ? ` (every ${status.interval_hours} hours)` : ""}.
        Unstarred repositories stay, marked as no longer starred.
      </p>
      {!status ? <LiveStatus>Loading…</LiveStatus> : !status.configured ? (
        <p role="note" className="rounded-md border border-warn bg-warn-soft p-3 text-base text-ink" data-testid="github-setup">
          {SETUP[status.issue ?? ""] ?? "GitHub Stars is not set up."}
        </p>
      ) : (
        <>
          <p className="text-base text-ink">
            {plural(status.counts.total, "repository", "repositories")}
            {status.counts.unstarred ? ` (${status.counts.unstarred} no longer starred)` : ""} · {status.counts.with_readme} with a README
          </p>
          {status.run ? <RunLine run={status.run} /> : <p className="text-base text-ink-2">Not synced yet.</p>}
          {status.next_auto_at && !active ? <p className="text-sm text-ink-3">Next automatic sync: {formatDateTime(status.next_auto_at)}.</p> : null}
          <div className="flex flex-wrap gap-3">
            <Button variant="primary" busy={busy || active} onClick={() => void sync()}>{active ? "Syncing…" : "Sync now"}</Button>
          </div>
        </>
      )}
      {error ? <p role="alert" className="text-base text-danger">{SETUP[error.code] ?? "Sync did not start. Try again."}</p> : null}
    </Card>
  );
}
