// How a saved item is named and where it opens, shared by connections, concepts and discoveries.
import type { ItemSummary } from "./api/types";

export const itemTitle = (item: ItemSummary) => item.user_title ?? item.repo?.full_name ?? item.author_label ?? "Unknown author";
export const itemHref = (item: ItemSummary) => (item.source === "github" ? `/github/${item.id}` : `/items/${item.id}`);
