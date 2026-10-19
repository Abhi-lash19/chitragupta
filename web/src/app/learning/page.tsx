import type { Metadata } from "next";
import { LearningIcon } from "@/components/icons";
import { Card, PageHeader } from "@/components/ui";

export const metadata: Metadata = { title: "Learning" };

export default function LearningPage() {
  return (
    <div data-ui-state="ready" className="flex flex-col gap-6">
      <PageHeader title="Learning" description="Automatic categories and short, evidence-aware cards." />
      <Card className="flex flex-col gap-4 md:flex-row md:items-start md:gap-6" aria-labelledby="learning-status">
        <div className="flex size-12 shrink-0 items-center justify-center rounded-full bg-accent-soft text-accent-strong"><LearningIcon /></div>
        <div className="flex flex-col gap-3">
          <h2 id="learning-status" className="text-xl font-semibold">Learning is not enabled</h2>
          <p className="reading-measure text-base text-ink-2">
            Nothing is sent to an AI provider and no categories or cards have been generated. Learning stays off until its
            provider, data sharing and budget are separately approved.
          </p>
          <ul className="reading-measure flex list-disc flex-col gap-1 pl-5 text-base text-ink-2">
            <li>Your library, search and triage work without it.</li>
            <li>Every item will be covered once learning is approved, including metadata-only items.</li>
            <li>Your own titles, intents and topics always take priority over generated labels.</li>
          </ul>
        </div>
      </Card>
    </div>
  );
}
