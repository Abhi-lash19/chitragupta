"use client";
// Review inbox: posts the local organizer was not sure about (or that fit nothing). The owner picks a place
// (remembered for good). Optionally, at the bottom, the owner may start a capped Sarvam job that decides them
// from each post's closest topics; it never starts by itself.
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useState } from "react";
import { BackIcon, InboxIcon, SparkIcon } from "@/components/icons";
import { ItemRow, ItemRowSkeleton } from "@/components/item-row";
import { ISSUE_TEXT, nodeOptions, rupees, useMapStatus } from "@/components/library-map";
import { ErrorState } from "@/components/states";
import { Button, LiveStatus, SelectField, StatePanel, TextField } from "@/components/ui";
import { asApiError, useApi, useResource } from "@/lib/api/provider";
import type { ApiError } from "@/lib/api/client";
import type { LibraryMap, MapStatus, ReviewEntry, ReviewPage } from "@/lib/api/types";
import { plural } from "@/lib/format";

function SarvamPanel({ status, onStatus }: { status: MapStatus; onStatus: (s: MapStatus) => void }) {
  const api = useApi();
  const most = Math.min(200, status.review_count);
  const [count, setCount] = useState(String(Math.min(most, 24)));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const n = Math.max(0, Math.min(most, Number.parseInt(count, 10) || 0));
  const worst = Math.ceil(n / status.decide.posts_per_call) * status.decide.call_worst_micros;
  const cap = Math.min(worst, status.budget.remaining_micros);
  const running = Boolean(status.job && status.job.kind === "decide" && ["queued", "running"].includes(status.job.state));
  const issue = status.setup.sarvam_issue;

  async function start() {
    if (!api || !n || cap < 1) return;
    setBusy(true);
    setError(null);
    try {
      onStatus(await api.decideWithSarvam(n, cap));
    } catch (failure) {
      setError(asApiError(failure));
    } finally {
      setBusy(false);
    }
  }

  return (
    <details className="group rounded-lg border border-line bg-surface p-4 shadow-sm" data-testid="sarvam-panel">
      <summary className="flex min-h-11 cursor-pointer items-center font-medium text-ink-2 hover:text-ink">
        Optional: let Sarvam pick topics for you (uses your Sarvam allowance)
      </summary>
      <div className="mt-3 flex flex-col gap-3">
      <p className="text-base text-ink-2">
        Sarvam reads each chosen post (its text, cut to 1,000 characters, and link domains) with its 8 closest topics, and
        picks one or two of them, or none. Nothing is sent until you start. Shared allowance left: {rupees(status.budget.remaining_micros)}.
      </p>
      {issue ? <p role="note" className="rounded-md border border-warn bg-warn-soft p-3 text-base text-ink">{ISSUE_TEXT[issue] ?? issue}</p> : null}
      {!issue && most ? (
        <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
          <div className="sm:w-48">
            <TextField label="Posts to decide" type="number" inputMode="numeric" min={1} max={most} value={count}
              onChange={(e) => setCount(e.target.value)} />
          </div>
          <Button variant="primary" busy={busy || running} disabled={!n || cap < 1} onClick={start}>
            <SparkIcon /> Decide {plural(n, "post")} (at most {rupees(cap)})
          </Button>
        </div>
      ) : null}
      {!most ? <p className="text-sm text-ink-3">Nothing is waiting for review.</p> : null}
      {running && status.job ? <LiveStatus>Sarvam is deciding: {status.job.done} of {plural(status.job.total, "post")} done.</LiveStatus> : null}
      {status.job && status.job.kind === "decide" && status.job.state === "done" ? (
        <p className="text-sm text-ink-2" data-testid="decide-result">
          Sarvam decided {plural(status.job.done, "post")}: {status.job.placed} placed, {status.job.unsorted} fit nothing. Cost {rupees(status.job.spent_micros)}.
          {status.job.error && ISSUE_TEXT[status.job.error] ? ` ${ISSUE_TEXT[status.job.error]}` : ""}
        </p>
      ) : null}
      {status.job && status.job.kind === "decide" && status.job.state === "failed" ? (
        <p role="alert" className="text-base text-danger">Sarvam could not finish{status.job.error && ISSUE_TEXT[status.job.error] ? `: ${ISSUE_TEXT[status.job.error]}` : "."}</p>
      ) : null}
      {error ? <p role="alert" className="text-base text-danger">{ISSUE_TEXT[error.code] ?? "That did not work. Try again."}</p> : null}
      </div>
    </details>
  );
}

function Entry({ entry, options, onDone }: { entry: ReviewEntry; options: [string, string][]; onDone: (id: string, text: string) => void }) {
  const api = useApi();
  const [choice, setChoice] = useState("");
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const place = async (nodeId: string, label: string) => {
    if (!api) return;
    setBusy(true);
    setFailed(false);
    try {
      await api.setItemPlacement(entry.item.id, nodeId, "accept");
      onDone(entry.item.id, `Placed in ${label}.`);
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  };
  return (
    <li className="flex list-none flex-col gap-3 rounded-lg border border-line bg-surface p-4 shadow-sm" data-review-item={entry.item.id}>
      <ul className="flex"><ItemRow item={entry.item} /></ul>
      {entry.placed.length ? <p className="text-sm text-ink-2">Already in {entry.placed.map((p) => p.path.map((x) => x.name).join(" › ")).join(", ")}.</p> : null}
      {entry.suggestions.length ? (
        <div className="flex flex-col gap-2">
          <p className="text-sm font-medium text-ink-2">Suggested</p>
          <ul aria-label="Suggested topics" className="flex flex-wrap gap-2">
            {entry.suggestions.map((s) => {
              const label = s.path.map((x) => x.name).join(" › ");
              return (
                <li key={s.node_id}>
                  <Button busy={busy} onClick={() => place(s.node_id, label)} aria-label={`Put in ${label}`}>{label}</Button>
                </li>
              );
            })}
          </ul>
        </div>
      ) : null}
      <div className="flex flex-col gap-2 sm:flex-row sm:items-end">
        <div className="min-w-0 flex-1">
          <SelectField label="Or choose a place" value={choice} onChange={(e) => setChoice(e.target.value)}
            options={[["", "Choose…"], ...options]} />
        </div>
        <Button disabled={!choice} busy={busy} onClick={() => place(choice, options.find(([v]) => v === choice)?.[1] ?? "")}>Place</Button>
      </div>
      {failed ? <p role="alert" className="text-base text-danger">That did not work. Try again.</p> : null}
    </li>
  );
}

export default function ReviewInboxPage() {
  const params = useSearchParams();
  const tab = params.get("status") === "unsorted" ? "unsorted" : "review";
  const api = useApi();
  const [page, reload] = useResource<ReviewPage>((c) => c.getMapReview(tab), [tab]);
  const [map] = useResource<LibraryMap>((c) => c.getLibraryMap(), []);
  const { status, set } = useMapStatus();
  const [done, setDone] = useState<Record<string, string>>({});
  const [more, setMore] = useState<{ tab: string; items: ReviewEntry[]; cursor: string | null } | null>(null);
  const [seenJob, setSeenJob] = useState<string | null>(null);

  const finished = status?.job && status.job.kind === "decide" && status.job.state === "done" ? status.job.id + status.job.updated_at : null;
  if (finished && finished !== seenJob) {
    setSeenJob(finished);
    if (seenJob !== null) reload();
  }

  const data = page.status === "ready" ? page.data : null;
  const extra = more && more.tab === tab ? more : null;
  const entries = data ? [...data.items, ...(extra?.items ?? [])].filter((e) => !done[e.item.id]) : [];
  const cursor = extra ? extra.cursor : data?.next_cursor ?? null;
  const options = map.status === "ready" ? nodeOptions(map.data.categories) : [];
  const last = Object.values(done).at(-1);
  const uiState = page.status === "loading" ? "loading" : page.status === "error" ? "error" : entries.length ? "ready" : "empty";

  async function loadMore() {
    if (!api || !cursor) return;
    const next = await api.getMapReview(tab, cursor);
    setMore({ tab, items: [...(extra?.items ?? []), ...next.items], cursor: next.next_cursor });
  }

  return (
    <div data-ui-state={uiState} className="flex flex-col gap-5">
      <Link href="/" prefetch={false} className="inline-flex min-h-11 items-center gap-2 self-start rounded-md pr-3 font-medium text-ink-2 hover:text-ink">
        <BackIcon /> Home
      </Link>
      <header className="flex flex-col gap-2">
        <h1 className="font-serif text-2xl font-semibold text-ink lg:text-3xl">Review</h1>
        <p className="text-base text-ink-2">Posts that could fit more than one topic, or none. Your choices are kept: a post you place is never moved, and never put back where you removed it.</p>
      </header>
      <nav aria-label="Review lists" className="flex gap-2">
        {(["review", "unsorted"] as const).map((value) => (
          <Link key={value} href={value === "review" ? "/home/review" : "/home/review?status=unsorted"} prefetch={false}
            aria-current={tab === value ? "page" : undefined}
            className={`inline-flex min-h-11 items-center rounded-md px-4 font-medium ${tab === value ? "bg-accent text-on-accent" : "border border-control text-ink hover:bg-subtle"}`}>
            {value === "review" ? "Needs a topic" : "Fits nothing"}
          </Link>
        ))}
      </nav>
      {last ? <LiveStatus>{last}</LiveStatus> : null}
      {page.status === "loading" ? (
        <ul className="grid grid-cols-1 gap-4">{Array.from({ length: 3 }, (_, i) => <ItemRowSkeleton key={i} />)}</ul>
      ) : page.status === "error" ? (
        <ErrorState error={page.error} onRetry={reload} />
      ) : !entries.length ? (
        <StatePanel icon={<InboxIcon />} title={tab === "review" ? "Nothing to review" : "Nothing here"}>
          {tab === "review" ? "Every organized post has a place." : "Every organized post fits at least one topic."}
        </StatePanel>
      ) : (
        <>
          <p className="text-sm text-ink-2">{plural((data?.total ?? 0) - Object.keys(done).length, "post")}</p>
          <ul className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            {entries.map((entry) => <Entry key={entry.item.id} entry={entry} options={options}
              onDone={(id, text) => setDone((d) => ({ ...d, [id]: text }))} />)}
          </ul>
          {cursor ? <div className="flex justify-center"><Button onClick={loadMore}>Load more</Button></div> : null}
        </>
      )}
      {/* Optional and never automatic: Sarvam is paid, so it runs only when you start it here. */}
      {tab === "review" && status && (status.review_count || status.job?.kind === "decide") ?<SarvamPanel status={status} onStatus={set} /> : null}
    </div>
  );
}
