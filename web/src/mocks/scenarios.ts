// Deterministic mock scenarios (plan section 4 catalog). Selected only in development via `?scenario=`.
import type { ErrorCode, ImportPreview, RecordOutcome } from "@/lib/api/types";

export const SCENARIOS = [
  "default", "empty", "loading", "unavailable", "unauthenticated", "forbidden", "rate-limited",
  "annotation-conflict", "revision-changed", "upload-too-large", "invalid-export", "import-in-progress",
  // Phase 3 learning and organization. "learning-active"/"learning-flaky" stand in for a separately started
  // `chitragupta learning-run` worker: queued work advances only there, and only on status reads.
  "learning-off", "learning-setup", "learning-queued", "learning-active", "learning-flaky", "topic-conflict",
  // Phase 3 M3/M4: lesson and tutor runs paused by a spending cap; a tutor turn whose first response is lost
  // after the server saved it (a retry with the same turn key must not duplicate it); memory never enabled.
  "lesson-budget", "lesson-flaky", "memory-off",
  // Phase 3 M5/M6: a server started without research fetching.
  "research-fetch-off",
  // Learn, Ask, connections and Research this (S4-S6). By default the mock never invents a model answer: Sarvam
  // reads as turned off. "ai-ready" answers with visibly invented text; "ai-failing" is set up but the provider
  // and limits refuse (and the first spending edit meets a change made elsewhere); "ai-training" lacks the
  // training opt-out line; "map-ready" has a small topic map so Home search can be exercised.
  "ai-ready", "ai-failing", "ai-training", "map-ready",
  // Knowledge graph (D-78): new or changed sources are still being added to the graph.
  "graph-pending",
  // A large invented concept map (about 370 concepts), only for graph layout and performance checks.
  "graph-large",
] as const;
export type Scenario = (typeof SCENARIOS)[number];

/** The Sarvam setup problem a scenario stands for (null: set up). */
export function aiIssue(scenario: Scenario): "learn_disabled" | "learn_training_unconfirmed" | null {
  if (scenario === "ai-ready" || scenario === "ai-failing") return null;
  return scenario === "ai-training" ? "learn_training_unconfirmed" : "learn_disabled";
}

/** Scenarios where every call fails with one fixed code. */
export const FAILING: Partial<Record<Scenario, ErrorCode>> = {
  unavailable: "database_unavailable",
  unauthenticated: "unauthenticated",
  forbidden: "csrf_failed",
  "rate-limited": "rate_limited",
};

export function isScenario(value: string | null): value is Scenario {
  return value !== null && (SCENARIOS as readonly string[]).includes(value);
}

const DIGEST = "4f6c1d2a9b8e7f60513a2c4d5e6f708192a3b4c5d6e7f8091a2b3c4d5e6f7081";
const QUARANTINE: RecordOutcome[] = [
  { ordinal: 41, outcome: "quarantined", effect: "quarantined", issues: ["wrong_field_type"], item_id: null },
  { ordinal: 207, outcome: "quarantined", effect: "quarantined", issues: ["identity_url_conflict"], item_id: null },
  { ordinal: 588, outcome: "quarantined", effect: "quarantined", issues: ["body_too_large"], item_id: null },
];

/** Fixed preview for an invented upload; the mock never parses file content. */
export function fixedPreview(withQuarantine: boolean): ImportPreview {
  const quarantined = withQuarantine ? QUARANTINE.length : 0;
  const records: RecordOutcome[] = [
    { ordinal: 0, outcome: "accepted", effect: "inserted", issues: [], item_id: null },
    { ordinal: 1, outcome: "partial", effect: "inserted", issues: ["missing_extended_metadata"], item_id: null },
    { ordinal: 2, outcome: "duplicate", effect: "unchanged", issues: [], item_id: null },
    { ordinal: 3, outcome: "conflict", effect: "conflict", issues: ["possible_truncation"], item_id: null },
    ...(withQuarantine ? QUARANTINE : []),
  ];
  return {
    file_digest: DIGEST,
    total: 620,
    outcomes: { accepted: 212, partial: 388 - quarantined, quarantined, duplicate: 14, conflict: 6 },
    effects: { inserted: 581 - quarantined, promoted: 4, unchanged: 29, duplicate: 0, conflict: 6, quarantined },
    quality: { text_bearing: 618, metadata_only: 2, enriched: 220, not_enriched: 400, enrichment_unknown: 0 },
    records,
  };
}
