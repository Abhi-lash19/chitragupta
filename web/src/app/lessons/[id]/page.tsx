"use client";
// One lesson: the selected sources, the shown version with explicit progress, and the resumable tutor. While
// the lesson has no version yet, or a regeneration was just queued, the lesson is re-read with the same
// bounded polling as the Learning page; reads never change anything.
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { BackIcon, InboxIcon } from "@/components/icons";
import { LessonReader } from "@/components/lesson-reader";
import { ErrorState } from "@/components/states";
import { TutorChat } from "@/components/tutor-chat";
import { Badge, LiveStatus, Skeleton, StatePanel } from "@/components/ui";
import { useApi, useResource } from "@/lib/api/provider";
import type { Lesson, QueuedRunState } from "@/lib/api/types";
import { DEPTH_LABELS, labelFor } from "@/lib/format";
import { usePolling } from "@/lib/polling";

const BACK = "inline-flex min-h-11 items-center gap-2 self-start rounded-md pr-3 font-medium text-ink-2 hover:text-ink";

export default function LessonPage() {
  const params = useParams<{ id: string }>();
  const id = /^[0-9a-f]{32}$/.test(params.id ?? "") ? params.id : null;
  const api = useApi();
  const [resource, reload] = useResource<Lesson>(id ? (c) => c.getLesson(id) : null, [id]);
  const [override, setOverride] = useState<Lesson | null>(null);
  const [queued, setQueued] = useState<{ state: QueuedRunState; versions: number } | null>(null);
  const [deleted, setDeleted] = useState(false);

  const loaded = resource.status === "ready" ? resource.data : null;
  const lesson = override && override.id === loaded?.id ? override : loaded;
  const viewingCurrent = lesson !== null && lesson.shown_version_id === lesson.current_version_id;
  const waiting = lesson !== null && viewingCurrent && (lesson.current_version_id === null
    || (queued !== null && queued.state === "queued" && lesson.versions.length === queued.versions));
  const poll = usePolling(waiting && !deleted, async () => {
    if (!api || !id) return false;
    const fresh = await api.getLesson(id);
    setOverride(fresh);
    return true;
  });

  const uiState = deleted ? "deleted" : !id ? "not-found" : resource.status === "error"
    ? (resource.error.code === "not_found" ? "not-found" : "error") : lesson ? "ready" : "loading";

  return (
    <div data-ui-state={uiState} data-polling={poll.state.phase} className="flex flex-col gap-5">
      <Link href="/lessons" prefetch={false} className={BACK}><BackIcon /> Lessons</Link>
      {deleted ? (
        <StatePanel icon={<InboxIcon />} title="Lesson deleted"
          action={<Link href="/lessons" prefetch={false} className="inline-flex min-h-11 items-center rounded-md bg-accent px-4 font-medium text-on-accent hover:bg-accent-strong">Back to lessons</Link>}>
          Its versions, progress and tutor history were deleted. Your saved items are kept.
        </StatePanel>
      ) : uiState === "not-found" ? (
        <StatePanel icon={<InboxIcon />} title="Lesson not found">This lesson does not exist, was deleted, or is not yours.</StatePanel>
      ) : resource.status === "error" ? (
        <ErrorState error={resource.error} onRetry={reload} />
      ) : !lesson ? (
        <>
          <LiveStatus>Loading lesson…</LiveStatus>
          <Skeleton className="h-9 w-2/3" />
          <Skeleton className="h-72" />
        </>
      ) : (
        <div className="grid gap-8 xl:grid-cols-5">
          <article aria-labelledby="lesson-title" className="flex min-w-0 flex-col gap-6 xl:col-span-3">
            <header className="flex flex-col gap-2">
              <p className="text-sm text-ink-3">Lesson</p>
              <h1 id="lesson-title" className="bidi-isolate font-serif text-2xl font-semibold text-ink wrap-anywhere lg:text-3xl">{lesson.title}</h1>
              <p dir="auto" className="bidi-isolate text-base text-ink-2 wrap-anywhere">Goal: {lesson.objective}</p>
              <div className="flex flex-wrap gap-1.5"><Badge>{labelFor(DEPTH_LABELS, lesson.depth)}</Badge></div>
            </header>
            <LessonReader lesson={lesson} queued={queued?.state ?? null} onChange={setOverride} onDeleted={() => setDeleted(true)}
              onQueued={(state) => setQueued({ state, versions: lesson.versions.length })} />
          </article>
          <aside aria-label="Tutor" className="flex min-w-0 flex-col gap-6 xl:col-span-2">
            <TutorChat lessonId={lesson.id} />
          </aside>
        </div>
      )}
    </div>
  );
}
