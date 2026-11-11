import { redirect } from "next/navigation";

// The review inbox moved into Saved (v2); older links still arrive here.
export default async function ReviewRedirect({ searchParams }: { searchParams: Promise<{ status?: string | string[] }> }) {
  const { status } = await searchParams;
  redirect(status === "unsorted" ? "/library?view=review&status=unsorted" : "/library?view=review");
}
