import type { Metadata } from "next";
import { HomeDashboard } from "@/components/dashboard";

export const metadata: Metadata = { title: "Home" };

/** The landing page: your posts organized by topic. Every saved post is also listed under All posts (/library). */
export default function HomePage() {
  return <HomeDashboard />;
}
