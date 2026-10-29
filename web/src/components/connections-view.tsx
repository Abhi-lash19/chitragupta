"use client";
// Connections (plan M7): pairs of saved items that share a topic or an author. Each pair shows exactly those
// reasons and nothing inferred beyond them; dismissing hides the pair.
import Link from "next/link";
import { useState } from "react";
import { asApiError, useApi, useResource } from "@/lib/api/provider";
import type { Connection, ConnectionList } from "@/lib/api/types";
import { InboxIcon } from "./icons";
import { ErrorState } from "./states";
import { Badge, Button, LiveStatus, PageHeader, Skeleton, StatePanel } from "./ui";
import { Status, failure, type Message } from "./workflow-status";

const LINK = "inline-flex min-h-11 items-center font-medium text-accent-strong underline underline-offset-2";

function reasonText(reason: Connection["reasons"][number]): string {
  if (reason.kind === "shared_topic") return `Both are in the topic “${reason.topic ?? "unnamed"}”`;
  return `Both are by @${reason.author_handle ?? "the same author"}`;
}

export function ConnectionsView() {
  const api = useApi();
  const [connections, reload] = useResource<ConnectionList>((c) => c.listConnections(), []);
  const [hidden, setHidden] = useState<Set<string>>(new Set());
  const [message, setMessage] = useState<Message | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const list = connections.status === "ready" ? connections.data.connections.filter((c) => !hidden.has(`${c.item_a}:${c.item_b}`)) : null;
  const uiState = connections.status === "error" ? "error" : !list ? "loading" : list.length ? "ready" : "empty";

  async function dismiss(connection: Connection, n: number) {
    if (!api || busy) return;
    const key = `${connection.item_a}:${connection.item_b}`;
    setBusy(key);
    setMessage(null);
    try {
      await api.dismissConnection(connection.item_a, connection.item_b);
      setHidden((current) => new Set(current).add(key));
      setMessage({ tone: "ok", text: `Connection ${n} dismissed. The items themselves are unchanged.` });
    } catch (problem) {
      setMessage(failure(asApiError(problem), "Nothing was dismissed."));
    } finally {
      setBusy(null);
    }
  }

  return (
    <div data-ui-state={uiState} className="flex flex-col gap-6">
      <PageHeader title="Connections" description={<>
        Pairs of saved items that share a topic or an author. Each is explained by those reasons only.{" "}
        <Link href="/plans" prefetch={false} className={LINK}>Plans and brainstorms</Link>
      </>} />
      <Status message={message} />
      {connections.status === "error" ? <ErrorState error={connections.error} onRetry={reload} />
        : !list ? (
          <>
            <LiveStatus>Loading connections…</LiveStatus>
            <Skeleton className="h-24" />
          </>
        ) : !list.length ? (
          <StatePanel icon={<InboxIcon />} title="No connections">None of your saved items share a topic or an author, or you dismissed them.</StatePanel>
        ) : (
          <ul className="flex flex-col gap-3" aria-label="Connections">
            {list.map((connection, index) => {
              const n = index + 1;
              return (
                <li key={`${connection.item_a}:${connection.item_b}`} className="flex flex-col gap-3 rounded-lg border border-line bg-surface p-4 shadow-sm">
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="text-base font-semibold text-ink">Connection {n}</h2>
                    <Badge>Shared topic or author</Badge>
                  </div>
                  <ul className="flex list-disc flex-col gap-1 pl-6" aria-label={`Reasons for connection ${n}`}>
                    {connection.reasons.map((reason, r) => <li key={r} className="text-base text-ink-2 wrap-anywhere">{reasonText(reason)}</li>)}
                  </ul>
                  <div className="flex flex-wrap items-center gap-3">
                    <Link href={`/items/${connection.item_a}`} prefetch={false} className={LINK} aria-label={`Open the first item of connection ${n}`}>First item</Link>
                    <Link href={`/items/${connection.item_b}`} prefetch={false} className={LINK} aria-label={`Open the second item of connection ${n}`}>Second item</Link>
                    <Button variant="ghost" busy={busy === `${connection.item_a}:${connection.item_b}`} aria-label={`Dismiss connection ${n}`}
                      onClick={() => void dismiss(connection, n)}>Dismiss</Button>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
    </div>
  );
}
