"use client";
import Link from "next/link";
import { useResource } from "@/lib/api/provider";
import type { ItemBrief } from "@/lib/api/types";
import { Card, SectionTitle } from "./ui";

/** Free original extracts remain useful while model enrichment is unavailable. */
export function SaveBrief({ id, fallback, kind = "post" }: { id: string; fallback?: string; kind?: "post" | "readme" }) {
  const [resource] = useResource<ItemBrief>(c => c.getItemBrief(id), [id]);
  const brief = resource.status === "ready" ? resource.data : null;
  const [generated] = useResource<ItemBrief>(brief?.enrichment === "eligible" || brief?.enrichment === "running" ? async client => {
    let result = brief.enrichment === "eligible" ? await client.generateItemBrief(id) : brief;
    for (let attempt = 0; result.enrichment === "running" && attempt < 30; attempt++) {
      await new Promise(resolve => setTimeout(resolve, 3000));
      result = await client.getItemBrief(id);
    }
    return result;
  } : null, [id, brief?.revision, brief?.enrichment]);
  const current = generated.status === "ready" ? generated.data : brief;
  const explanation = current?.explanation;
  const spans = brief?.spans ?? (fallback ? [{ quote: fallback.slice(0, 1200), heading: null }] : []);
  return <Card className="flex flex-col gap-3" aria-labelledby="save-brief-title">
    <SectionTitle id="save-brief-title">Understand this save</SectionTitle>
    <p className="text-sm text-ink-2">{brief?.attribution ?? (kind === "readme" ? "The README says" : "The saved post says")}</p>
    {spans.length ? spans.map((s, i) => <blockquote key={i} className="border-l-2 border-accent pl-3 text-base text-ink whitespace-pre-wrap wrap-anywhere">{s.quote}</blockquote>)
      : <p>Limited context: there is no saved text to explain.</p>}
    {explanation && <div className="space-y-2"><p><strong>{kind === "readme" ? "The README describes" : "The post explains"}</strong> {explanation.idea}</p>
      <p>{explanation.evidence}</p><p>{explanation.application}</p><blockquote>{explanation.quote}</blockquote></div>}
    {generated.status === "error" && <p role="status">{generated.error.code === "budget_exhausted" ? "The AI budget is used up." : "The explanation is unavailable."}</p>}
    {current?.enrichment === "unavailable" && <p>The saved material could not support an explanation.</p>}
    {current?.enrichment === "running" && <p>The explanation is pending. Reopen this save to check again.</p>}
    <p className="text-sm text-ink-3">{brief?.limitation ?? "Original extract; no independent verification."}</p>
    <div className="flex flex-wrap gap-4">
      <a href="#learn" className="inline-flex min-h-11 items-center font-medium text-accent-strong underline">Ask a follow-up in Learn</a>
      <Link href={`/knowledge?item=${id}`} prefetch={false} className="inline-flex min-h-11 items-center font-medium text-accent-strong underline">Explore connections</Link>
    </div>
  </Card>;
}
