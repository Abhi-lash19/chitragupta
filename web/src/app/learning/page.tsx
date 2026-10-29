import type { Metadata } from "next";
import { LearningDashboard } from "@/components/learning-controls";

export const metadata: Metadata = { title: "Learning" };

export default function LearningPage() {
  return <LearningDashboard />;
}
