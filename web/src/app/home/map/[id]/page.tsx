"use client";
// One category, topic or subtopic: its posts (newest or oldest saved, best match, A to Z or Z to A), its children,
// and editing.
// Edits are versioned (If-Match); archiving sends the posts that were only here back to review.
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { Dialog } from "@/components/dialog";
import { BackIcon, InboxIcon } from "@/components/icons";
import { ItemRow, ItemRowSkeleton, itemHref } from "@/components/item-row";
import { ORIGIN_TEXT, REASON_TEXT } from "@/components/library-map";
import { ErrorState } from "@/components/states";
import { Button, Card, LiveStatus, SectionTitle, SelectField, StatePanel, TextField } from "@/components/ui";
import { asApiError, useApi, useResource } from "@/lib/api/provider";
import type { ApiError } from "@/lib/api/client";
import type { MapSort, NodePage } from "@/lib/api/types";
import { formatCount, plural } from "@/lib/format";

const LEVEL = ["category", "topic", "subtopic"];

function EditNode({ page, onSaved }: { page: NodePage; onSaved: () => void }) {
  const api = useApi();
  const router = useRouter();
  const node = page.node;
  const [name, setName] = useState(node.name);
  const [description, setDescription] = useState(node.description);
  const [keywords, setKeywords] = useState(node.keywords.join(", "));
  const [child, setChild] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [confirm, setConfirm] = useState(false);

  async function act(work: () => Promise<void>) {
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      await work();
    } catch (failure) {
      setError(asApiError(failure));
    } finally {
      setBusy(false);
    }
  }

  const words = () => keywords.split(",").map((w) => w.trim()).filter(Boolean).slice(0, 12);
  const save = (event: FormEvent) => {
    event.preventDefault();
    void act(async () => {
      await api!.updateMapNode(node.id, { name: name.trim(), description: description.trim(), keywords: words() }, node.version);
      setMessage("Saved.");
      onSaved();
    });
  };
  const add = (event: FormEvent) => {
    event.preventDefault();
    if (!child.trim()) return;
    void act(async () => {
      const created = await api!.createMapNode({ parent_id: node.id, name: child.trim(), description: "", keywords: [] });
      setChild("");
      router.push(`/home/map/${created.id}`);
    });
  };
  const errorText = error ? (error.code === "version_mismatch" ? "This changed elsewhere. Reload the page and try again."
    : error.code === "topic_exists" ? "A sibling already has that name." : "That did not work. Check the fields and try again.") : null;

  return (
    <Card aria-labelledby="edit-heading" className="flex flex-col gap-4">
      <SectionTitle id="edit-heading">Edit this {LEVEL[node.depth]}</SectionTitle>
      <form onSubmit={save} className="flex flex-col gap-3">
        <TextField label="Name" value={name} maxLength={60} required onChange={(e) => setName(e.target.value)} />
        <TextField label="Description" value={description} maxLength={400} onChange={(e) => setDescription(e.target.value)}
          hint="Used to recognise posts that belong here." />
        <TextField label="Keywords" value={keywords} maxLength={500} onChange={(e) => setKeywords(e.target.value)}
          hint="Comma separated, up to 12. A keyword counts only when the meaning also fits." />
        <div className="flex flex-wrap gap-3">
          <Button type="submit" variant="primary" busy={busy}>Save changes</Button>
          <Button variant="danger" onClick={() => setConfirm(true)}>Archive…</Button>
        </div>
      </form>
      {node.depth < 2 ? (
        <form onSubmit={add} className="flex flex-col gap-3 border-t border-line pt-4">
          <TextField label={`New ${LEVEL[node.depth + 1]} inside ${node.name}`} value={child} maxLength={60} onChange={(e) => setChild(e.target.value)} />
          <div><Button type="submit" busy={busy}>Add {LEVEL[node.depth + 1]}</Button></div>
        </form>
      ) : null}
      {message ? <LiveStatus>{message}</LiveStatus> : null}
      {errorText ? <p role="alert" className="text-base text-danger">{errorText}</p> : null}
      <Dialog open={confirm} onClose={() => setConfirm(false)} title={`Archive ${node.name}?`}>
        <p className="text-base text-ink-2">
          It disappears from Home with everything inside it. {plural(node.item_count, "post")} {node.item_count === 1 ? "is" : "are"} placed here;
          posts with no other place go back to review. Your posts themselves are not changed.
        </p>
        <div className="mt-6 flex flex-wrap gap-3">
          <Button variant="danger" busy={busy} onClick={() => act(async () => {
            await api!.archiveMapNode(node.id, node.version);
            setConfirm(false);
            const parent = page.path.at(-2);
            router.push(parent ? `/home/map/${parent.id}` : "/");
          })}>Archive</Button>
          <Button onClick={() => setConfirm(false)}>Cancel</Button>
        </div>
      </Dialog>
    </Card>
  );
}

export default function MapNodePage() {
  const params = useParams<{ id: string }>();
  const id = /^[0-9a-f]{32}$/.test(params.id ?? "") ? params.id : null;
  const api = useApi();
  const [sort, setSort] = useState<MapSort>("newest");
  const [page, reload] = useResource<NodePage>(id ? (c) => c.getMapNode(id, sort) : null, [id, sort]);
  const [more, setMore] = useState<{ key: string; items: NodePage["items"]; cursor: string | null } | null>(null);
  const [loadingMore, setLoadingMore] = useState(false);
  const key = `${id}:${sort}`;
  const data = page.status === "ready" ? page.data : null;
  const extra = more && more.key === key ? more : null;
  const items = data ? [...data.items, ...(extra?.items ?? [])] : [];
  const cursor = extra ? extra.cursor : data?.next_cursor ?? null;

  async function loadMore() {
    if (!api || !id || !cursor || loadingMore) return;
    setLoadingMore(true);
    try {
      const next = await api.getMapNode(id, sort, cursor);
      setMore({ key, items: [...(extra?.items ?? []), ...next.items], cursor: next.next_cursor });
    } finally {
      setLoadingMore(false);
    }
  }

  const uiState = !id ? "not-found" : page.status === "error" ? (page.error.code === "not_found" ? "not-found" : "error")
    : !data ? "loading" : data.total ? "ready" : "empty";

  return (
    <div data-ui-state={uiState} className="flex flex-col gap-5">
      <Link href="/" prefetch={false} className="inline-flex min-h-11 items-center gap-2 self-start rounded-md pr-3 font-medium text-ink-2 hover:text-ink">
        <BackIcon /> Home
      </Link>
      {uiState === "not-found" ? (
        <StatePanel icon={<InboxIcon />} title="Not found">This category or topic does not exist or was archived.</StatePanel>
      ) : page.status === "error" ? (
        <ErrorState error={page.error} onRetry={reload} />
      ) : !data ? (
        <>
          <LiveStatus>Loading…</LiveStatus>
          <ul className="grid grid-cols-1 gap-4 md:grid-cols-2">{Array.from({ length: 4 }, (_, i) => <ItemRowSkeleton key={i} />)}</ul>
        </>
      ) : (
        <>
          <header className="flex flex-col gap-2">
            {data.path.length > 1 ? (
              <nav aria-label="Breadcrumb">
                <ol className="flex flex-wrap items-center gap-1 text-sm text-ink-2">
                  {data.path.slice(0, -1).map((p) => (
                    <li key={p.id} className="flex items-center gap-1">
                      <Link href={`/home/map/${p.id}`} prefetch={false} className="inline-flex min-h-11 items-center hover:text-ink hover:underline">{p.name}</Link>
                      <span aria-hidden="true">›</span>
                    </li>
                  ))}
                </ol>
              </nav>
            ) : null}
            <h1 className="font-serif text-2xl font-semibold text-ink lg:text-3xl">{data.node.name}</h1>
            {data.node.description ? <p className="text-base text-ink-2">{data.node.description}</p> : null}
            <p className="text-sm text-ink-2">{plural(data.total, "post")}{data.node.github ? " · repositories also appear under their technical topics" : ""}</p>
          </header>

          {data.children.length ? (
            <section aria-labelledby="children-heading" className="flex flex-col gap-2">
              <h2 id="children-heading" className="font-serif text-xl font-semibold text-ink">{data.node.depth === 0 ? "Topics" : "Subtopics"}</h2>
              <ul className="flex flex-wrap gap-2">
                {data.children.map((c) => (
                  <li key={c.id}>
                    <Link href={`/home/map/${c.id}`} prefetch={false}
                      className="inline-flex min-h-11 items-center gap-2 rounded-full border border-line bg-surface px-4 text-base font-medium text-ink hover:border-control">
                      <span className="wrap-anywhere">{c.name}</span><span className="text-sm text-ink-3">{formatCount(c.item_count)}</span>
                    </Link>
                  </li>
                ))}
              </ul>
            </section>
          ) : null}

          <section aria-labelledby="posts-heading" className="flex flex-col gap-3">
            <div className="flex flex-wrap items-end justify-between gap-3">
              <h2 id="posts-heading" className="font-serif text-xl font-semibold text-ink">Posts</h2>
              <div className="w-48">
                <SelectField label="Sort posts" value={sort} onChange={(e) => setSort(e.target.value as MapSort)}
                  options={[["newest", "Newest saved"], ["oldest", "Oldest saved"], ["best_match", "Best match"], ["a_z", "A to Z"], ["z_a", "Z to A"]]} />
              </div>
            </div>
            {!items.length ? <p className="text-base text-ink-2">No posts are placed here yet.</p> : (
              <ul className="grid grid-cols-1 gap-4 md:grid-cols-2">
                {items.map(({ item, placements }) => (
                  <li key={item.id} className="flex list-none flex-col gap-2">
                    <ul className="flex"><ItemRow item={item} /></ul>
                    <p className="flex flex-wrap items-center gap-x-3 text-sm text-ink-2" data-testid="placement-reason">
                      <span>{placements.map((p) => `${p.name}: ${ORIGIN_TEXT[p.origin]} (${REASON_TEXT[p.reason]})`).join(" · ")}</span>
                      <Link href={`${itemHref(item)}#learn`} prefetch={false} className="inline-flex min-h-11 min-w-11 items-center justify-center px-2 font-medium text-accent-strong hover:underline">Learn</Link>
                    </p>
                  </li>
                ))}
              </ul>
            )}
            {cursor ? <div className="flex justify-center"><Button onClick={loadMore} busy={loadingMore}>{loadingMore ? "Loading…" : "Load more"}</Button></div> : null}
          </section>

          <EditNode key={`${data.node.id}:${data.node.version}`} page={data} onSaved={reload} />
        </>
      )}
    </div>
  );
}
