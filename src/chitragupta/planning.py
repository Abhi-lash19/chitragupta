"""Pure revision selection and aggregate reporting shared by preview and commit."""
from dataclasses import dataclass
from .contracts import ImportEnvelope, ImportSummary, SourceRecord, digest, evidence_content


def prefer_observation(previous, incoming) -> bool:
    """Choose a compatible latest observation without discarding known coverage.

    Revisions determine evidence selection. This comparator is only for observations
    of that same evidence, including improved quality and capture provenance.
    """
    if previous is None:
        return True
    ranks = {"missing": 0, "null": 1, "empty": 2, "value": 3}
    old, new = previous.quality, incoming.quality
    old_states, new_states = old["field_states"], new["field_states"]
    if any(ranks[new_states.get(key, "missing")] < ranks[state] for key, state in old_states.items()):
        return False
    if old["enriched_reported"] is True and new["enriched_reported"] is not True:
        return False
    # Equal field-state counts can hide a structured URL lost from a still-nonempty
    # array. Preserve the strongest captured origin of every displayed link.
    origins = {"text_extracted": 0, "relationship": 1, "structured": 2}
    new_origins = {link["comparison_key"]: origins[link["origin"]] for link in incoming.content["links"]}
    if any(new_origins.get(link["comparison_key"], -1) < origins[link["origin"]]
           for link in previous.content["links"]):
        return False
    old_version, new_version = int(old["normalizer_version"]), int(new["normalizer_version"])
    # Newer rules may legitimately add warnings that older snapshots omitted.
    return new_version > old_version or (new_version == old_version and set(new["issues"]) <= set(old["issues"]))


def contains(old: object, new: object) -> bool:
    """True only if new preserves every nonempty value of old, including false/zero."""
    if old is None or old == "" or old == []:
        return True
    if type(old) is not type(new):
        return False
    if isinstance(old, dict):
        return isinstance(new, dict) and all(contains(value, new.get(key)) for key, value in old.items())
    if isinstance(old, list):
        return len(new) >= len(old) and all(contains(a, b) for a, b in zip(old, new))
    return old == new


@dataclass(frozen=True)
class RecordPlan:
    source: SourceRecord
    effect: str
    outcome: str
    select_revision: bool
    select_observation: bool
    issues: tuple[str, ...]


def plan(envelope: ImportEnvelope, current: dict[tuple[str, str], dict] | None = None,
         observations: dict | None = None, *, pinned: frozenset = frozenset()) -> tuple[ImportSummary, list[RecordPlan]]:
    state = dict(current or {})
    selected_observations = dict(observations or {})
    summary = ImportSummary("dry_run", len(envelope.records))
    plans, seen_raw, identities = [], set(), set()
    for source in envelope.records:
        issues = set(source.issues)
        select = False
        select_observation = False
        if source.item is None:
            effect, outcome = "quarantined", "quarantined"
        else:
            item = source.item
            identity = (item.namespace, item.external_id)
            identities.add(identity)
            key = (item.namespace, digest(source.raw))
            previous = state.get(identity)
            previous_evidence = evidence_content(previous) if previous is not None else None
            incoming_evidence = evidence_content(item.content)
            if key in seen_raw:
                effect = outcome = "duplicate"
            else:
                outcome = "partial" if issues else "accepted"
                if previous is None:
                    effect, select = "inserted", True
                elif previous_evidence == incoming_evidence:
                    effect = "unchanged"
                    select_observation = prefer_observation(selected_observations.get(identity), item)
                elif contains(previous_evidence, incoming_evidence):
                    if identity in pinned:
                        effect = outcome = "conflict"
                        issues.add("user_selected_revision")
                    else:
                        effect, select = "promoted", True
                elif contains(incoming_evidence, previous_evidence):
                    effect, outcome = "unchanged", "partial"
                    issues.add("poorer_observation")
                else:
                    effect = outcome = "conflict"
                    issues.add("revision_conflict")
                seen_raw.add(key)
            if select:
                select_observation = True
            if select_observation:
                state[identity] = item.content
                selected_observations[identity] = item
            body_key = "text_bearing" if item.quality["body_state"] == "text_present" else "metadata_only"
            summary.quality[body_key] += 1
            enriched = item.quality["enriched_reported"]
            summary.quality["enriched" if enriched is True else "not_enriched" if enriched is False else "enrichment_unknown"] += 1
        summary.effects[effect] += 1
        summary.outcomes[outcome] += 1
        for issue in sorted(issues):
            summary.issues[issue] = summary.issues.get(issue, 0) + 1
        plans.append(RecordPlan(source, effect, outcome, select, select_observation, tuple(sorted(issues))))
    summary.quality["unique_identities"] = len(identities)
    return summary, plans
