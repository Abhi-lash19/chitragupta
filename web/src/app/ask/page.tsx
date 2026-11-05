import type { Metadata } from "next";
import { AskView } from "@/components/ask-view";

export const metadata: Metadata = { title: "Ask" };

/** Ask My Library (S5): one question across everything saved, with cited answers. */
export default function AskPage() {
  return <AskView />;
}
