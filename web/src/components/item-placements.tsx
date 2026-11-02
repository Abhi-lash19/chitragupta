"use client";
// Where this post sits in the library map, and the owner's corrections. Removing a place is remembered:
// automatic organizing never puts the post back there. Adding a place is never undone automatically.
import Link from "next/link";
import { useState } from "react";
import { asApiError, useApi, useResource } from "@/lib/api/provider";
import type { ItemPlacements, LibraryMap, Placement } from "@/lib/api/types";
import { CloseIcon } from "./icons";
import { ORIGIN_TEXT, REASON_TEXT, nodeOptions } from "./library-map";
import { Button, Card, LiveStatus, SectionTitle, SelectField } from "./ui";

const STATUS_TEXT: Record<ItemPlacements["status"], string> = {
  placed: "Placed in the topic map.", review: "Waiting for review: pick a place below.",
  unsorted: "Fits no topic yet.", not_organized: "Not organized yet.",
};

const path = (p: Placement) => p.path.map((x) => x.name).join(" › ");

export default function ItemPlacementsPanel({ itemId }: { itemId: string }) {
  const api = useApi();
  const [loaded] = useResource<ItemPlacements>((c) => c.getItemPlacements(itemId), [itemId]);
  const [map] = useResource<LibraryMap>((c) => c.getLibraryMap(), []);
  const [view, setView] = useState<ItemPlacements | null>(null);
  const [choice, setChoice] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const data = view ?? (loaded.status === "ready" ? loaded.data : null);

  if (loaded.status === "error") {
    if (loaded.error.code === "library_map_unavailable") return null;
  }
  if (!data || map.status !== "ready" || !map.data.seeded) return null;

  async function change(nodeId: string, action: "accept" | "reject", label: string) {
    if (!api) return;
    setBusy(true);
    setMessage(null);
    try {
      setView(await api.setItemPlacement(itemId, nodeId, action));
      setMessage(action === "accept" ? `Added to ${label}.` : `Removed from ${label}. It will not be placed there again automatically.`);
      setChoice("");
    } catch (failure) {
      setMessage(asApiError(failure).code === "not_found" ? "That place no longer exists." : "That did not work. Try again.");
    } finally {
      setBusy(false);
    }
  }

  const options = nodeOptions(map.data.categories).filter(([id]) => !data.placed.some((p) => p.node_id === id));
  return (
    <Card aria-labelledby="placements-heading" className="flex flex-col gap-3" data-testid="item-placements" data-status={data.status}>
      <SectionTitle id="placements-heading">Topic map</SectionTitle>
      <p className="text-base text-ink-2">{STATUS_TEXT[data.status]}</p>
      {data.placed.length ? (
        <ul aria-label="Placed in" className="flex flex-col gap-2">
          {data.placed.map((p) => (
            <li key={p.node_id} className="flex items-center justify-between gap-2 rounded-md border border-line px-3">
              <span className="min-w-0 py-2">
                <Link href={`/home/map/${p.node_id}`} prefetch={false} className="inline-flex min-h-11 items-center font-medium text-ink hover:underline wrap-anywhere">{path(p)}</Link>
                <span className="block text-sm text-ink-2">{ORIGIN_TEXT[p.origin]} · {REASON_TEXT[p.reason]}</span>
              </span>
              <Button variant="ghost" busy={busy} aria-label={`Remove from ${path(p)}`} onClick={() => change(p.node_id, "reject", path(p))}>
                <CloseIcon className="size-4" />
              </Button>
            </li>
          ))}
        </ul>
      ) : null}
      {data.suggested.length ? (
        <div className="flex flex-col gap-2">
          <p className="text-sm font-medium text-ink-2">Suggested</p>
          <ul aria-label="Suggested places" className="flex flex-wrap gap-2">
            {data.suggested.map((p) => (
              <li key={p.node_id}><Button busy={busy} onClick={() => change(p.node_id, "accept", path(p))} aria-label={`Put in ${path(p)}`}>{path(p)}</Button></li>
            ))}
          </ul>
        </div>
      ) : null}
      <div className="flex flex-col gap-2">
        <SelectField label="Add to a topic" value={choice} onChange={(e) => setChoice(e.target.value)} options={[["", "Choose…"], ...options]} />
        <div><Button disabled={!choice} busy={busy} onClick={() => change(choice, "accept", options.find(([v]) => v === choice)?.[1] ?? "")}>Add</Button></div>
      </div>
      {data.rejected.length ? <p className="text-sm text-ink-3">Kept out of: {data.rejected.map(path).join(", ")}.</p> : null}
      {message ? <LiveStatus>{message}</LiveStatus> : null}
    </Card>
  );
}
