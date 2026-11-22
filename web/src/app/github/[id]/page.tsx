"use client";
import { SaveBrief } from "@/components/save-brief";
// One starred GitHub repository: its details, the original README as saved at the last sync, where it sits in
// the topic map, and Learn. Repository data comes only from GitHub's API via the server; nothing here calls
// GitHub, and the README is rendered as safe text (no HTML, scripts or remote images).
import dynamic from "next/dynamic";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { BackIcon } from "@/components/icons";
import { Monogram } from "@/components/item-row";
import { RichText } from "@/components/rich-text-lazy";
import { StartResearch } from "@/components/research-assist";
import { ErrorState } from "@/components/states";
import { Badge, Button, Card, LiveStatus, SectionTitle, Skeleton } from "@/components/ui";
import { useResource } from "@/lib/api/provider";
import type { GitHubRepo } from "@/lib/api/types";
import { formatDate, formatDateTime } from "@/lib/format";

const LearnPanel = dynamic(() => import("@/components/learn-panel"), { ssr: false, loading: () => <Skeleton className="h-40" /> });
const ItemPlacementsPanel = dynamic(() => import("@/components/item-placements"), { ssr: false });
const ItemConnections = dynamic(() => import("@/components/item-connections"), { ssr: false, loading: () => <Skeleton className="h-24" /> });
const ItemConcepts = dynamic(() => import("@/components/item-concepts"), { ssr: false, loading: () => <Skeleton className="h-24" /> });

function Facts({ repo }: { repo: GitHubRepo }) {
  const facts = [
    repo.language, repo.stargazers !== null ? `★ ${repo.stargazers.toLocaleString("en-US")}` : null,
    repo.forks !== null ? `${repo.forks.toLocaleString("en-US")} forks` : null, repo.license,
    repo.starred_at ? `starred ${formatDate(repo.starred_at)}` : null,
    repo.pushed_at ? `last push ${formatDate(repo.pushed_at)}` : null,
  ].filter(Boolean);
  return <p className="text-sm text-ink-3">{facts.join(" · ")}</p>;
}

export default function GitHubRepoPage() {
  const params = useParams<{ id: string }>();
  const id = /^[0-9a-f]{32}$/.test(params.id ?? "") ? params.id : null;
  const router = useRouter();
  const [resource, reload] = useResource<GitHubRepo>(id ? (c) => c.getGitHubRepo(id) : null, [id]);
  const repo = resource.status === "ready" ? resource.data : null;
  const uiState = !id ? "not-found" : resource.status === "error" ? (resource.error.code === "not_found" ? "not-found" : "error")
    : repo ? "ready" : "loading";

  return (
    <div data-ui-state={uiState} className="flex flex-col gap-5">
      <Link href="/" prefetch={false} onClick={(event) => {
        if (window.history.length > 1) { event.preventDefault(); router.back(); }
      }} className="inline-flex min-h-11 items-center gap-2 self-start rounded-md pr-3 font-medium text-ink-2 hover:text-ink">
        <BackIcon /> Back
      </Link>
      {uiState === "not-found" ? (
        <ErrorState error={{ code: "not_found", status: 404, name: "ApiError", message: "not_found" }} />
      ) : resource.status === "error" ? (
        <ErrorState error={resource.error} onRetry={reload} />
      ) : !repo ? (
        <>
          <LiveStatus>Loading repository…</LiveStatus>
          <Skeleton className="h-9 w-2/3" />
          <Skeleton className="h-72" />
        </>
      ) : (
        <div className="grid gap-8 xl:grid-cols-3">
          <article aria-labelledby="repo-title" className="flex min-w-0 flex-col gap-6 xl:col-span-2">
            <header className="flex flex-col gap-3">
              <div className="flex items-center gap-3">
                <Monogram name={repo.full_name} />
                <p className="min-w-0 text-base text-ink-2 wrap-anywhere">GitHub repository</p>
              </div>
              <h1 id="repo-title" className="font-serif text-2xl font-semibold text-ink wrap-anywhere lg:text-3xl">
                {repo.annotation.user_title ?? repo.full_name}
              </h1>
              {repo.description ? <p dir="auto" className="bidi-isolate text-base text-ink wrap-anywhere">{repo.description}</p> : null}
              <Facts repo={repo} />
              <div className="flex flex-wrap gap-1.5">
                <Badge tone="accent">GitHub</Badge>
                {!repo.starred ? <Badge tone="warn">{`No longer starred${repo.unstarred_at ? ` (since ${formatDate(repo.unstarred_at)})` : ""}`}</Badge> : null}
                {repo.archived ? <Badge>Archived</Badge> : null}
                {repo.fork ? <Badge>Fork</Badge> : null}
              </div>
              <div className="flex flex-wrap gap-3">
                <Button variant="primary" onClick={() => {
                  document.getElementById("learn")?.scrollIntoView({ behavior: "smooth", block: "start" });
                  document.getElementById("learn-question")?.focus({ preventScroll: true });
                }}>Learn</Button>
                <a href={repo.html_url} target="_blank" rel="noopener noreferrer"
                  className="inline-flex min-h-11 items-center rounded-md border border-control px-4 font-medium text-ink hover:bg-subtle">
                  Open on GitHub
                </a>
              </div>
            </header>

            <SaveBrief id={repo.id} kind="readme" fallback={repo.readme.state === "present" ? repo.readme.text : undefined} />

            <Card aria-labelledby="readme-heading" className="flex flex-col gap-3" data-readme-state={repo.readme.state}>
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <SectionTitle id="readme-heading">README</SectionTitle>
                <span className="text-sm text-ink-3">
                  {repo.readme.path ? `${repo.readme.path} · ` : ""}{repo.readme.checked_at ? `checked ${formatDateTime(repo.readme.checked_at)}` : "saved at the last sync"}
                </span>
              </div>
              {repo.readme.state === "present" ? (
                <>
                  <RichText text={repo.readme.text} />
                  {repo.readme.truncated ? <p className="text-sm text-warn">This README is very long; only its first part was saved.</p> : null}
                </>
              ) : (
                <p className="text-base text-ink-2">
                  {repo.readme.state === "missing" ? "This repository has no README. Learn can still use its description and details." : "This README is not plain text, so it was not saved."}
                </p>
              )}
            </Card>

            <LearnPanel key={repo.id} item={{ id: repo.id }} kind="repo" repoUrl={repo.html_url} />
            <StartResearch key={`research-${repo.id}`} itemId={repo.id} subject="repository" />
            <ItemConnections key={`connections-${repo.id}`} itemId={repo.id} />
            <ItemConcepts key={`concepts-${repo.id}`} itemId={repo.id} noun="repository" />
          </article>
          <aside aria-label="Topics and details" className="flex min-w-0 flex-col gap-6">
            <ItemPlacementsPanel key={`map-${repo.id}`} itemId={repo.id} />
            {repo.topics.length ? (
              <Card aria-labelledby="gh-topics-heading" className="flex flex-col gap-3">
                <SectionTitle id="gh-topics-heading">GitHub topics</SectionTitle>
                <ul className="flex flex-wrap gap-1.5">{repo.topics.map((t) => <li key={t}><Badge>{t}</Badge></li>)}</ul>
              </Card>
            ) : null}
            <p className="text-sm text-ink-3">
              Synced read-only from GitHub. First seen {formatDateTime(repo.first_seen_at)}; last listed {formatDateTime(repo.last_seen_at)}.
              {!repo.starred ? " It stays in your library with everything you learned about it." : ""}
            </p>
          </aside>
        </div>
      )}
    </div>
  );
}
