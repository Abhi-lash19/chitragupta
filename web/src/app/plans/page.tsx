import type { Metadata } from "next";
import { PlansIndex } from "@/components/plan-list";

export const metadata: Metadata = { title: "Plans" };

export default function PlansPage() {
  return <PlansIndex />;
}
