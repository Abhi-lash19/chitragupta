import { redirect } from "next/navigation";

// Home moved to "/"; older links and bookmarks still arrive here.
export default function HomeRedirect() {
  redirect("/");
}
