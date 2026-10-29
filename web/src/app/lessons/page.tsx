import type { Metadata } from "next";
import { LessonIndex } from "@/components/lesson-list";

export const metadata: Metadata = { title: "Lessons" };

export default function LessonsPage() {
  return <LessonIndex />;
}
