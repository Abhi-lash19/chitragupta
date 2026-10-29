import type { Metadata } from "next";
import { ResearchIndex } from "@/components/research-list";

export const metadata: Metadata = { title: "Research" };

export default function ResearchPage() {
  return <ResearchIndex />;
}
