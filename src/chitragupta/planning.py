"""Pure revision selection and aggregate reporting shared by preview and commit."""
from dataclasses import dataclass
from .contracts import ImportEnvelope, ImportSummary, SourceRecord, digest, evidence_content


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
    issues: tuple[str, ...]


def plan(envelope: ImportEnvelope, current: dict[tuple[str, str], dict] | None = None) -> tuple[ImportSummary, list[RecordPlan]]:
    state = dict(current or {})
    summary = ImportSummary("dry_run", len(envelope.records))
    plans, seen_raw, identities = [], set(), set()
    for source in envelope.records:
        issues = set(source.issues)
        select = False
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
                elif contains(previous_evidence, incoming_evidence):
                    effect, select = "promoted", True
                elif contains(incoming_evidence, previous_evidence):
                    effect, outcome = "unchanged", "partial"
                    issues.add("poorer_observation")
                else:
                    effect = outcome = "conflict"
                    issues.add("revision_conflict")
                seen_raw.add(key)
            if select:
                state[identity] = item.content
            body_key = "text_bearing" if item.quality["body_state"] == "text_present" else "metadata_only"
            summary.quality[body_key] += 1
            enriched = item.quality["enriched_reported"]
            summary.quality["enriched" if enriched is True else "not_enriched" if enriched is False else "enrichment_unknown"] += 1
        summary.effects[effect] += 1
        summary.outcomes[outcome] += 1
        for issue in sorted(issues):
            summary.issues[issue] = summary.issues.get(issue, 0) + 1
        plans.append(RecordPlan(source, effect, outcome, select, tuple(sorted(issues))))
    summary.quality["unique_identities"] = len(identities)
    return summary, plans
