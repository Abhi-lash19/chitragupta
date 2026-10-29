"use client";
import type { ListQuery } from "@/lib/api/types";
import { CATEGORY_IDS, CATEGORY_LABELS } from "@/lib/format";
import { CheckboxField, SelectField, TextField } from "./ui";

export type Filters = Pick<ListQuery, "workflow" | "intent" | "body_state" | "has_conflict" | "topic" | "category" | "label_origin" | "include_removed" | "sort">;

export const DEFAULT_FILTERS: Filters = { sort: "imported_desc", include_removed: false };

/** Filters set in the panel; the workflow view is chosen with its own always-visible control. */
export function activeFilterCount(filters: Filters): number {
  return [filters.intent, filters.body_state, filters.has_conflict ?? undefined, filters.topic, filters.category, filters.label_origin,
          filters.include_removed || undefined].filter((v) => v !== undefined && v !== null && v !== "").length
    + (filters.sort && filters.sort !== "imported_desc" ? 1 : 0);
}

export function LibraryFilters({ filters, onChange }: { filters: Filters; onChange: (next: Filters) => void }) {
  const set = (patch: Partial<Filters>) => onChange({ ...filters, ...patch });
  return (
    <div className="flex flex-col gap-4">
      <SelectField label="Sort by" value={filters.sort ?? "imported_desc"}
        onChange={(e) => set({ sort: e.target.value as Filters["sort"] })}
        options={[["imported_desc", "Recently imported"], ["published_desc", "Recently published"]]} />
      <SelectField label="Intent" value={filters.intent ?? ""}
        onChange={(e) => set({ intent: (e.target.value || undefined) as Filters["intent"] })}
        options={[["", "All intents"], ["unset", "Not set"], ["learn", "Learn"], ["research", "Research"], ["try", "Try"],
                  ["opportunity", "Opportunity"], ["reference", "Reference"]]} />
      <SelectField label="Category" value={filters.category ?? ""}
        onChange={(e) => set({ category: (e.target.value || undefined) as Filters["category"] })}
        options={[["", "All categories"], ...CATEGORY_IDS.map((id): [string, string] => [id, CATEGORY_LABELS[id]!])]} />
      <SelectField label="Labels set by" value={filters.label_origin ?? ""}
        onChange={(e) => set({ label_origin: (e.target.value || undefined) as Filters["label_origin"] })}
        options={[["", "You or AI"], ["manual", "You"], ["suggested", "AI suggestion"]]} />
      <SelectField label="Content" value={filters.body_state ?? ""}
        onChange={(e) => set({ body_state: (e.target.value || undefined) as Filters["body_state"] })}
        options={[["", "All items"], ["text_present", "With text"], ["metadata_only", "Metadata only"]]} />
      <SelectField label="Conflicts" value={filters.has_conflict === undefined || filters.has_conflict === null ? "" : String(filters.has_conflict)}
        onChange={(e) => set({ has_conflict: e.target.value === "" ? undefined : e.target.value === "true" })}
        options={[["", "Any"], ["true", "Has conflicting revisions"], ["false", "No conflicts"]]} />
      <TextField label="Topic" value={filters.topic ?? ""} maxLength={40} placeholder="for example: search"
        onChange={(e) => set({ topic: e.target.value.trim() || undefined })} />
      <CheckboxField label="Show removed items" checked={Boolean(filters.include_removed)}
        onChange={(e) => set({ include_removed: e.target.checked })} />
    </div>
  );
}
