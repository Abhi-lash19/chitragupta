import type { Metadata } from "next";
import { KnowledgeView } from "@/components/knowledge-view";

export const metadata: Metadata = { title: "Knowledge" };

/** Concepts from what was saved, discoveries and the learning path (D-78). */
export default function KnowledgePage() {
  return <KnowledgeView />;
}
