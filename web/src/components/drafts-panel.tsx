"use client";
// Model-assisted drafts for a report, brainstorm or plan. Asking only queues a run: it is made solely when the
// owner runs `chitragupta learning-run --work drafts`, so this panel never polls or implies progress; Refresh
// re-reads. A proposal is always labelled as a model draft (and fake/offline when it is), never applied on its
// own, and adopted only by an explicit button carrying the parent version the person saw (If-Match). A 412 is
// shown as a change made elsewhere: nothing is overwritten and the parent is re-read for review.
import { useState } from "react";
import type { ApiClient } from "@/lib/api/client";
import { asApiError, useApi, useResource } from "@/lib/api/provider";
import type { BrainstormDraftBody, Draft, DraftKind, DraftList, PlanDraftBody, ResearchDraftBody } from "@/lib/api/types";
import {
  ASSESSMENT_LABELS, DRAFT_KIND_NAMES, DRAFT_STATE_TEXT, PROPOSAL_STATE_LABELS, formatDateTime, labelFor, plural,
} from "@/lib/format";
import { outcomeUnknown, useOperationKey } from "@/lib/operation";
import { ErrorState } from "./states";
import { Badge, Button, Card, SectionTitle, Skeleton } from "./ui";
import { LineList, Status, failure, type Message } from "./workflow-status";

const CANCELLABLE = new Set(["queued", "budget_paused", "approval_paused", "retry_wait"]);

function ResearchProposal({ body }: { body: ResearchDraftBody }) {
  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-2"><span className="text-base text-ink-2">Proposed outcome:</span>
        <Badge>{labelFor(ASSESSMENT_LABELS, body.outcome)}</Badge></div>
      <p dir="auto" className="bidi-isolate whitespace-pre-wrap text-base text-ink wrap-anywhere">{body.answer}</p>
      {body.claims.length ? (
        <div className="flex flex-col gap-1">
          <h4 className="text-base font-semibold text-ink">Claims</h4>
          <ul className="flex flex-col gap-2">
            {body.claims.map((claim, n) => (
              <li key={n} className="flex flex-col gap-1">
                <p dir="auto" className="bidi-isolate text-base text-ink-2 wrap-anywhere">{claim.text}</p>
                <span className="flex flex-wrap items-center gap-2 text-sm text-ink-3">
                  <Badge>{labelFor(ASSESSMENT_LABELS, claim.label)}</Badge>
                  {claim.citations.length ? `cites ${plural(claim.citations.length, "exact passage")}` : "no citation"}
                </span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      <LineList title="Limitations" items={body.limitations} />
      <LineList title="Follow-ups" items={body.follow_ups} />
    </div>
  );
}

function BrainstormProposal({ body }: { body: BrainstormDraftBody }) {
  return (
    <div className="flex flex-col gap-3">
      <LineList title="Uses" items={body.uses} />
      <LineList title="Alternatives" items={body.alternatives} />
      <LineList title="Assumptions" items={body.assumptions} />
      <LineList title="Missing evidence" items={body.missing_evidence} />
      <LineList title="Risks" items={body.risks} />
    </div>
  );
}

function PlanProposal({ body }: { body: PlanDraftBody }) {
  return (
    <div className="flex flex-col gap-3">
      <p dir="auto" className="bidi-isolate text-base text-ink wrap-anywhere">Goal: {body.goal}</p>
      {body.steps.length ? (
        <div className="flex flex-col gap-1">
          <h4 className="text-base font-semibold text-ink">Steps</h4>
          <ol className="flex list-decimal flex-col gap-1 pl-6">
            {body.steps.map((step, n) => (
              <li key={n} dir="auto" className="bidi-isolate text-base text-ink-2 wrap-anywhere">{step.title}{step.detail ? ` — ${step.detail}` : ""}</li>
            ))}
          </ol>
        </div>
      ) : null}
      <LineList title="Assumptions" items={body.assumptions} />
      <LineList title="Prerequisites" items={body.prerequisites} />
      <LineList title="Risks" items={body.risks} />
      <LineList title="Success criteria" items={body.success_criteria} />
    </div>
  );
}

function DraftItem({ draft, number, busy, onAdopt, onDismiss, onCancel }: {
  draft: Draft; number: number; busy: boolean; onAdopt: () => void; onDismiss: () => void; onCancel: () => void;
}) {
  const proposal = draft.proposal;
  const heading = `draft-${draft.run_id}`;
  return (
    <li data-draft-state={draft.state} data-proposal-state={proposal?.state ?? "none"} aria-labelledby={heading}
      className="flex flex-col gap-3 rounded-md border border-line p-4">
      <div className="flex flex-wrap items-center gap-2">
        <h3 id={heading} className="text-base font-semibold text-ink">Draft {number}</h3>
        <Badge tone="accent">Model draft</Badge>
        {proposal?.fake ? <Badge tone="warn">Fake/offline</Badge> : null}
        {proposal ? <Badge tone={proposal.state === "adopted" ? "success" : "neutral"}>{labelFor(PROPOSAL_STATE_LABELS, proposal.state)}</Badge> : null}
      </div>
      <p className="text-sm text-ink-3" data-testid="draft-state">
        {labelFor(DRAFT_STATE_TEXT, draft.state)}{draft.reason ? ` (${draft.reason})` : ""} · asked {formatDateTime(draft.created_at)}
      </p>
      {proposal ? (
        <>
          {proposal.fake ? <p className="text-sm text-warn">Made by the offline fake provider for testing. It is not real model output.</p> : null}
          {draft.kind === "research_draft" ? <ResearchProposal body={proposal.body as ResearchDraftBody} />
            : draft.kind === "brainstorm" ? <BrainstormProposal body={proposal.body as BrainstormDraftBody} />
            : <PlanProposal body={proposal.body as PlanDraftBody} />}
        </>
      ) : null}
      {proposal?.state === "proposed" || CANCELLABLE.has(draft.state) ? (
        <div role="group" aria-labelledby={heading} className="flex flex-wrap gap-3">
          {proposal?.state === "proposed" ? (
            <>
              <Button variant="primary" busy={busy} onClick={onAdopt}>Adopt as a new version</Button>
              <Button variant="ghost" busy={busy} onClick={onDismiss}>Dismiss</Button>
            </>
          ) : null}
          {!proposal && CANCELLABLE.has(draft.state) ? <Button variant="ghost" busy={busy} onClick={onCancel}>Cancel request</Button> : null}
        </div>
      ) : null}
    </li>
  );
}

export function DraftsPanel({ kind, parentId, expectedVersion, blocked, onAdopted, onStale }: {
  kind: DraftKind; parentId: string;
  /** The parent's version as currently shown: sent as If-Match so a change made elsewhere is refused. */
  expectedVersion: number;
  /** Why asking is not possible now (for example an abandoned plan), or null. */
  blocked?: string | null;
  onAdopted: () => void;
  onStale: () => void;
}) {
  const api = useApi();
  const operation = useOperationKey();
  const [drafts, reload] = useResource<DraftList>((c: ApiClient) => c.listDrafts(kind, parentId), [kind, parentId]);
  const [message, setMessage] = useState<Message | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const name = labelFor(DRAFT_KIND_NAMES, kind);

  async function ask() {
    if (!api || busy) return;
    setBusy("ask");
    setMessage(null);
    try {
      const run = await api.queueDraft({ kind, parent_id: parentId, client_operation_id: operation.keyFor(`${kind}:${parentId}`) });
      operation.settle();
      setMessage({ tone: "ok", text: `Asked for a model draft. ${labelFor(DRAFT_STATE_TEXT, run.state)}` });
      reload();
    } catch (problem) {
      const error = asApiError(problem);
      if (!outcomeUnknown(error)) operation.settle();
      setMessage(failure(error, "Nothing was queued."));
    } finally {
      setBusy(null);
    }
  }

  async function act(draft: Draft, action: "adopt" | "dismiss" | "cancel") {
    if (!api || busy) return;
    setBusy(draft.run_id);
    setMessage(null);
    try {
      if (action === "adopt") {
        await api.adoptDraft(draft.run_id, expectedVersion);
        setMessage({ tone: "ok", text: `Adopted as a new ${name} version, attributed to the model. Earlier versions are kept.` });
        onAdopted();
      } else if (action === "dismiss") {
        await api.dismissDraft(draft.run_id);
        setMessage({ tone: "ok", text: "Dismissed. Nothing was changed." });
      } else {
        await api.cancelDraft(draft.run_id);
        setMessage({ tone: "ok", text: "Request cancelled before anything was made." });
      }
      reload();
    } catch (problem) {
      const error = asApiError(problem);
      setMessage(failure(error, action === "adopt" ? "Nothing was adopted." : "Nothing was changed."));
      if (error.code === "version_mismatch") onStale();
    } finally {
      setBusy(null);
    }
  }

  const list = drafts.status === "ready" ? drafts.data.drafts : null;
  return (
    <Card aria-labelledby={`drafts-${kind}-heading`} className="flex flex-col gap-4" data-testid="drafts-panel">
      <SectionTitle id={`drafts-${kind}-heading`}>Model drafts</SectionTitle>
      <p className="text-base text-ink-2">
        A model draft is only a proposal for a new {name} version. Asking queues it; it is made only when you run
        “chitragupta learning-run --work drafts” on this computer. This page never runs it or checks on its own: use Refresh.
      </p>
      {blocked ? <p className="text-base text-warn">{blocked}</p> : null}
      <div className="flex flex-wrap gap-3">
        <Button variant="primary" busy={busy === "ask"} disabled={Boolean(blocked)} onClick={() => void ask()}>Ask for a model draft</Button>
        <Button onClick={reload}>Refresh drafts</Button>
      </div>
      <Status message={message} />
      {drafts.status === "error" ? <ErrorState error={drafts.error} onRetry={reload} />
        : !list ? <Skeleton className="h-24" />
        : !list.length ? <p className="text-base text-ink-2">No drafts yet.</p>
        : (
          <ul className="flex flex-col gap-3" aria-label="Drafts">
            {list.map((draft, n) => (
              <DraftItem key={draft.run_id} draft={draft} number={list.length - n} busy={busy === draft.run_id}
                onAdopt={() => void act(draft, "adopt")} onDismiss={() => void act(draft, "dismiss")} onCancel={() => void act(draft, "cancel")} />
            ))}
          </ul>
        )}
    </Card>
  );
}
