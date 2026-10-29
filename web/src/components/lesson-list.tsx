"use client";
// Lessons index (plan M3): resume any lesson. Lessons start only from explicitly selected sources ("Teach me"
// on a topic or an item), so this page has no create action of its own.
import Link from "next/link";
import { useResource } from "@/lib/api/provider";
import type { LessonList } from "@/lib/api/types";
import { DEPTH_LABELS, formatDateTime, labelFor } from "@/lib/format";
import { InboxIcon } from "./icons";
import { ErrorState } from "./states";
import { Badge, LiveStatus, PageHeader, Skeleton, StatePanel } from "./ui";

const LINK = "inline-flex min-h-11 items-center font-medium text-accent-strong underline underline-offset-2";

export function LessonIndex() {
  const [lessons, reload] = useResource<LessonList>((c) => c.listLessons(), []);
  const list = lessons.status === "ready" ? lessons.data.lessons : null;
  const uiState = lessons.status === "error" ? "error" : !list ? "loading" : list.length ? "ready" : "empty";
  return (
    <div data-ui-state={uiState} className="flex flex-col gap-6">
      <PageHeader title="Lessons" description={<>
        Lessons are made only from sources you select. Start one with “Teach me” on a topic or an item.{" "}
        <Link href="/memory" prefetch={false} className={LINK}>My memory</Link>
      </>} />
      {lessons.status === "error" ? <ErrorState error={lessons.error} onRetry={reload} />
        : !list ? (
          <>
            <LiveStatus>Loading lessons…</LiveStatus>
            <div className="flex flex-col gap-3">{Array.from({ length: 3 }, (_, i) => <Skeleton key={i} className="h-20" />)}</div>
          </>
        ) : !list.length ? (
          <StatePanel icon={<InboxIcon />} title="No lessons yet"
            action={<Link href="/home" prefetch={false} className="inline-flex min-h-11 items-center rounded-md bg-accent px-4 font-medium text-on-accent hover:bg-accent-strong">Browse topics</Link>}>
            Open a topic or an item and choose “Teach me” to select its sources.
          </StatePanel>
        ) : (
          <ul className="flex flex-col gap-3" aria-label="Your lessons">
            {list.map((lesson) => (
              <li key={lesson.id}>
                <Link href={`/lessons/${lesson.id}`} prefetch={false}
                  className="flex flex-col gap-2 rounded-lg border border-line bg-surface p-4 shadow-sm hover:border-control hover:shadow-md">
                  <span dir="auto" className="bidi-isolate font-semibold text-ink wrap-anywhere">{lesson.title}</span>
                  <span className="flex flex-wrap items-center gap-2 text-sm text-ink-3">
                    <Badge>{labelFor(DEPTH_LABELS, lesson.depth)}</Badge>
                    {lesson.has_version ? null : <Badge tone="warn">No version yet</Badge>}
                    <span>Updated {formatDateTime(lesson.updated_at)}</span>
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        )}
    </div>
  );
}
