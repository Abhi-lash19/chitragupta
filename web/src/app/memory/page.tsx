import type { Metadata } from "next";
import { MemoryDashboard } from "@/components/memory-entry";

export const metadata: Metadata = { title: "My memory" };

export default function MemoryPage() {
  return <MemoryDashboard />;
}
