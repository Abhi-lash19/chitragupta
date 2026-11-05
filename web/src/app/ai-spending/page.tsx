import type { Metadata } from "next";
import { AiSpendingView } from "@/components/ai-spending";

export const metadata: Metadata = { title: "AI spending" };

/** The shared Sarvam allowance and the owner's limits per feature and per run (S3). */
export default function AiSpendingPage() {
  return <AiSpendingView />;
}
