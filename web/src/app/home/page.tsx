import type { Metadata } from "next";
import { HomeDashboard } from "@/components/dashboard";

export const metadata: Metadata = { title: "Home" };

export default function HomePage() {
  return <HomeDashboard />;
}
