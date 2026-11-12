// Concept groups for the drawings (v2 prototype): weighted label propagation over the overview's links, computed in
// the browser from data the page already has. A group is a set of concepts that mostly link to each other; groups
// of fewer than three are left ungrouped. Deterministic: concepts are visited busiest first and ties keep the
// current label, so the same overview always gives the same groups.
import type { ConceptLink, ConceptNode } from "@/lib/api/types";

export function communities(nodes: ConceptNode[], links: ConceptLink[]): ConceptNode[][] {
  const label = new Map<string, string>();
  const near = new Map<string, [string, number][]>();
  for (const n of nodes) {
    label.set(n.id, n.id);
    near.set(n.id, []);
  }
  for (const l of links) {
    const a = near.get(l.a), b = near.get(l.b);
    if (a && b) {
      a.push([l.b, l.weight]);
      b.push([l.a, l.weight]);
    }
  }
  const order = [...nodes].sort((a, b) => b.sources - a.sources);
  for (let round = 0; round < 14; round++) {
    let changed = 0;
    for (const n of order) {
      const score = new Map<string, number>();
      for (const [m, w] of near.get(n.id)!) score.set(label.get(m)!, (score.get(label.get(m)!) ?? 0) + w);
      let best = label.get(n.id)!;
      let top = score.get(best) ?? 0;
      for (const [key, value] of score) {
        if (value > top + 1e-9) {
          top = value;
          best = key;
        }
      }
      if (best !== label.get(n.id)) {
        label.set(n.id, best);
        changed++;
      }
    }
    if (!changed) break;
  }
  const groups = new Map<string, ConceptNode[]>();
  for (const n of nodes) {
    const key = label.get(n.id)!;
    groups.set(key, [...(groups.get(key) ?? []), n]);
  }
  return [...groups.values()].filter((g) => g.length >= 3);
}

/** A link's strength on the prototype's 1-5 scale: real weights are shared-source counts and can be far larger. */
export function strength(weight: number, heaviest: number): number {
  return 1 + 4 * Math.min(1, Math.max(0, weight) / Math.max(1, heaviest));
}

/** A small seeded generator (mulberry32), so layouts and jitter are the same on every visit. */
export function seeded(seed: number): () => number {
  let state = seed | 0;
  return () => {
    state = (state + 0x6d2b79f5) | 0;
    let t = Math.imul(state ^ (state >>> 15), 1 | state);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
