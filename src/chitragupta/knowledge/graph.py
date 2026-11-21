"""The evolving knowledge graph (D-78 steps 3 and 5): concepts, evidence-backed relationships, owner feedback.

Built from what is already stored, in SQLite, by the organizer's background pass right after the passage index
catches up. No graph database, no provider call, no new embedding model:

- **Concepts** are terms found in the owner's saved posts, repositories and research extracts (single words and
  two-word phrases, stop words and generic words removed, light plural folding). A term becomes a concept once it
  appears in at least two sources and is not so common that it says nothing (more than a quarter of all sources).
  Every **mention** stores the exact span of source text it was found in, so a concept is always backed by quotable
  evidence.
- **Edges** link two saved items that share concepts and/or are close in meaning (the organizer's existing item
  vectors). Each edge stores which concepts both sides share, with a quote from each side, and the similarity.
  Similarity alone never asserts a relationship (on R2 unrelated pairs reach 0.69): it is shown as "similar".
  Relationship *types* come from the existing Prism typing (``connection_judgements``) or from the owner.
- **Feedback** (Confirm / Reject / Correct) on an edge, a concept or one item's mention of a concept is stored
  separately and survives every rebuild. A rejected edge is never shown, used for context or rediscovered; a
  rejected concept or mention is ignored everywhere; a correction replaces the relation or the concept's label.
  Feedback given on an older revision of an item is kept and marked outdated when that item changes.
- **Incremental**: only sources whose revision changed are re-read; a vanished source loses its mentions and
  edges (its feedback stays until owner erasure). Edges are recomputed only for items whose sources changed.
- **Discoveries** (step 5): when an item is new or changed, at most one strong, evidence-backed connection to an
  older item may be proposed, at most ``DISCOVERIES_PER_PASS`` per pass and never more than ``MAX_OPEN`` waiting;
  pairs the owner rejected, already judged or already proposed are never proposed again.

Notes, annotations, memories and credentials are never read here.
"""
from __future__ import annotations

from collections import Counter
import json
import math
import re
import secrets

from ..contracts import SafeError
from ..storage import now

KINDS = ("post", "readme", "evidence")
ITEM_KINDS = ("post", "readme")
TERMS_PER_SOURCE = 24
MIN_SOURCES = 2
GENERIC_SHARE = 0.08              # D-80: was 0.25; a term in more of the library than this names nothing specific
GENERIC_FLOOR = 8                 # with few sources, a term in up to 8 of them is still specific enough
BROAD_SHARE = 0.03                # above this share (and BROAD_FLOOR) a concept is a broad topic: weak evidence
BROAD_FLOOR = 6
RARITY_BASE = 50                  # specificity is measured as if the library had at least this many sources
BATCH_SOURCES = 40
EDGES_PER_ITEM = 8
SHARED_SHOWN = 4
QUOTE_CHARS = 220
# D-80 edge rules (calibrated on the owner's library copy; bge-small: unrelated same-domain pairs reach ~0.69).
# Evidence is the summed specificity of the concepts both items mention (a phrase counts 1.5×, a broad topic 0.25×).
STRONG_EVIDENCE = 1.2             # one specific phrase, or two specific words
SOME_EVIDENCE = 0.6
SIMILAR_WITH_EVIDENCE = 0.55            # with two or more specific terms (evidence >= 2 x STRONG_EVIDENCE)
SIMILAR_WITH_STRONG_EVIDENCE = 0.65     # with one: below this, every judged sample pair was unrelated
SIMILAR_WITH_SOME = 0.70
TOPIC_EVIDENCE = 0.1               # one shared broad topic (Kubernetes, system design)...
SIMILAR_SAME_TOPIC = 0.72         # ...with wording this close: the same topic, shown as such
SIMILAR_ALONE = 0.80              # meaning alone: shown as "similar in meaning", never as a relationship
STRONG_SIMILARITY = 0.68
DUPLICATE_SIMILARITY = 0.93       # with nearly the same terms: the same text saved twice or reposted
DUPLICATE_OVERLAP = 0.6
DISCOVERIES_PER_PASS = 3
MAX_OPEN = 10
RELATIONS = ("builds_on", "alternative_to", "contradicts", "same_idea", "uses", "related")
STRENGTHS = ("strong", "moderate", "weak")

_WORD = re.compile(r"[^\W_](?:[\w+#.'-]*[\w+#])?", re.UNICODE)
_APOSTROPHES = str.maketrans({"’": "'", "‘": "'", "ʼ": "'"})          # same length: offsets stay exact
_URL = re.compile(r"(?:https?://|www\.)\S+|\b[\w-]+(?:\.[\w-]+)+/\S*", re.IGNORECASE)
_FILE_OR_DOMAIN = re.compile(r"\.(com|org|net|io|dev|ai|app|co|sh|me|xyz|gg|so|ly|in|us|uk|tv|json|ya?ml|toml|txt|"
                             r"lock|cfg|ini|py|js|ts|tsx|jsx|exe|html?|png|jpe?g|gif|svg|pdf|zip|env)$")
# Words that are too general to be a concept on their own in a technical library, but name something specific inside
# a phrase ("system design", "remote job", "coding agents"). README and post boilerplate is in GENERIC instead.
WEAK = frozenset("""
code codes coding program programs programming programmer programmers developer developers development dev devs
engineer engineers engineering software system systems design designs data model models file files project projects
app apps application applications tool tools team teams job jobs skill skills hour hours million millions billion
scale source sources web page pages request requests building build builds learn learns learning course courses
guide guides tip tips resource resources beginner beginners question questions feature features service services
server servers user users agent agents prompt prompts workflow workflows process processes platform platforms product
products company companies business businesses interview interviews architecture performance framework frameworks
library libraries language languages test tests testing cloud database databases network networks memory cost costs
money price prices api apis state hooks hook access computer computers machine machines run runs runtime fast faster
slow simple complex easy hard modern production scale scaling stack stacks tutorial tutorials video videos blog blogs
article articles paper papers book books thread news update updates version versions release releases support
supports community engineering-team career careers role roles experience experiences company's developer's level
levels concept concepts pattern patterns principle principles practice practices method methods technique techniques
solution solutions problem issue issues error errors bug bugs fix fixes
windows window macos powershell ubuntu debian fedora wsl homebrew x86 x64 arm64 amd64 cpu gpu
""".split())
# Boilerplate phrases (README set-up sections, post filler) that say nothing about what two items are about.
GENERIC_PHRASES = frozenset({
    "api key", "api keys", "open source", "getting started", "pull request", "pull requests", "source code",
    "github repo", "github repository", "step by step", "free tier", "pro tip", "pro tips", "quick start",
    "use case", "use cases", "real world", "next level", "game changer", "full stack"})
GENERIC = frozenset("""
add adds added adding remove removes removed removing keeps kept goes went takes took gives gave puts turns turned stays stayed changes changed picks picked lets helps helped tries tried
alternative alternatives approach wait waiting waits random zero event events task tasks stuck times way ways thing things work works worked working use used uses using usual usually step steps option options result results value values type types kinds sure true false yes allow allows allowed lets instead together whole twice three four five six ten hundred thousand percent once again etc
able about above across actually after again against ago ahead all almost alone along already also although always
amazing among amount another anyone anything anyway anywhere around asked away back bad based basically because
become becomes before begin behind being below best better between beyond big bit both bring build built but came
can cannot case cause certain change check clear close come comes coming common completely could course create
created current day days deal different does doing done down during each early easy either else end enough entire
especially even ever every everyone everything exactly example except feel few find first follow found free full
fully get gets getting give given gives going gone good got great guess half hand happen hard have having help here
high highly himself hit hold home hope huge idea ideas important include including instead interesting into issue
its itself just keep kind knew know known large last late later least less let level like likely line link list
little live long look looking looks lot lots love made main major make makes making many may maybe mean means might
mind minute minutes more most mostly much must myself near need needed needs never new next nice none nothing now
number often old once one ones only open order others otherwise out over own part past people perhaps person piece
place plan play point possible post posted posts pretty probably problem problems put quite rather read reading
real really reason recent right run said same saw say saying says second see seem seems seen set several shall share
short should show side simple simply since small something sometimes soon sort start started still stop stuff such
super sure take taken takes taking talk tell than thank thanks that's their them themselves then there these thing
things think thinking third this those though thought three through thus time times today together told too took
top total tried true try trying turn two type under until upon use used useful uses using usually very via want
wanted wants was way ways week weeks well went were what whatever when where whether which while whole whose why
will wish within without won't wonder word words work worked working works world worth would wow write wrong year
years yes yet yourself http https www com org html thread threads tweet tweets retweet follow followers today's
matter answer answers until unless keeps kept along whilst onto etc via per lol imo tbh btw thx
install installs installation installing installed setup usage license licensed licence mit contributing contribute
contributor contributors documentation docs doc readme readme.md license.md contributing.md changelog changelog.md
code_of_conduct.md env config configs configuration configure configured url urls host hosts click clicks example
examples demo demos quickstart getting npm npx pip yarn pnpm brew clone cloned repo repos repository repositories
star stars starred fork forks forked pull badge badges bookmark bookmarks bookmarked retweets repost reposts reply
replies comment comments dm dms bio here's there's it's you're i've i'll we're they're that's what's let's isn't
don't doesn't can't won't didn't wasn't aren't i'd you'll you've we've who's he's she's someone somebody anybody
everybody guys folks literally honestly seriously crazy insane wild massive insanely holy shit damn breaking dropped
drops launched launch launches introducing announced announcing available tomorrow yesterday month months seconds
figure nbsp amp quot everything's anything's nobody tonight morning night weekend daily weekly monthly yearly via
""".split())


def new_id() -> str:
    return secrets.token_hex(16)


def _stop() -> frozenset:
    from .retrieve import STOP
    return STOP | GENERIC


_COMMON: frozenset | None = None


def common_words() -> frozenset:
    """Ordinary English words (the embedding model's whole-word vocabulary; scripts/kq/common_words.py)."""
    global _COMMON
    if _COMMON is None:
        from pathlib import Path
        _COMMON = frozenset(Path(__file__).with_name("common_words.txt").read_text(encoding="utf-8").split())
    return _COMMON


def _single_ok(key: str, low: str, special: bool) -> bool:
    """A single word is a concept when it is written as a name (Linux, GPT-4, IAM) or is not ordinary English
    (kubernetes, sqlite, vllm). "budget", "default" or "harness" alone connect unrelated posts (D-80)."""
    if key in WEAK or _fold(key) in WEAK:
        return False
    common = common_words()
    return special or (low not in common and key not in common)


def _fold(word: str) -> str:
    """Light plural folding so "embeddings" and "embedding" meet; never on short or -ss/-us/-is words."""
    if len(word) >= 4 and word.endswith("s") and not word.endswith(("ss", "us", "is", "ics", "os")):
        return word[:-1]
    return word


def _special(surface: str, *, sentence_start: bool = False, shouting: bool = False) -> bool:
    """Likely a name: digits/symbols (GPT-4, C++, k8s), CamelCase, an acronym, or capitalised mid-sentence.
    A capital at the start of a sentence, or anywhere in text written in capitals, says nothing (D-80)."""
    if any(c.isdigit() or c in "+#." for c in surface):
        return True
    if shouting:
        return False
    if any(c.isupper() for c in surface[1:]):
        return True
    return surface[:1].isupper() and len(surface) > 1 and not sentence_start


def _sentence_start(text: str, start: int) -> bool:
    before = text[max(0, start - 3):start].rstrip(" \t\"'(*-“")
    return not before or before[-1] in ".!?:;\n•>|#"


def _shouting(text: str) -> bool:
    letters = [c for c in text if c.isalpha()]
    return len(letters) >= 20 and sum(c.isupper() for c in letters) > 0.6 * len(letters)


def _candidate(low: str, stop: frozenset) -> bool:
    return (len(low) >= 3 and any(c.isalpha() for c in low) and low not in stop and not low.startswith(("http", "www."))
            and "@" not in low and not _FILE_OR_DOMAIN.search(low))


def extract(text: str) -> dict[str, dict]:
    """Candidate concepts of one source: key -> {label, start, end, quote, weight}. Deterministic.

    Single words from ``WEAK`` (code, system, design…) only count inside a phrase; README and post boilerplate,
    contractions, file names and domains never count (D-80)."""
    text = text or ""
    stop = _stop()
    norm = text.translate(_APOSTROPHES)
    norm = _URL.sub(lambda m: " " * len(m.group(0)), norm)           # links are not concepts; offsets stay
    shouting = _shouting(norm)
    tokens = []
    for m in _WORD.finditer(norm):
        surface = m.group(0).strip(".'-")
        if not surface:
            continue
        low = surface.casefold()
        start = m.start() + m.group(0).index(surface)
        special = _special(surface, sentence_start=_sentence_start(norm, start), shouting=shouting)
        tokens.append((low, _fold(low) if _candidate(low, stop) else None, start, start + len(surface), special))
    score: Counter = Counter()
    first: dict[str, tuple[int, int, bool]] = {}
    for n, (low, key, start, end, special) in enumerate(tokens):
        if key is None:
            continue
        lower = not special and norm[start].isupper()      # a capital only because a sentence starts here
        if _single_ok(key, low, special):
            score[key] += 1.5 if special else 1.0
            first.setdefault(key, (start, end, lower))
        if n + 1 < len(tokens):
            _ns, nkey, nstart, nend, nspecial = tokens[n + 1]
            if nkey is not None and _joined(norm[end:nstart]):
                pair = f"{key} {nkey}"
                score[pair] += 1.6 * (1.3 if special or nspecial else 1.0)
                first.setdefault(pair, (start, nend, lower))
                if n + 2 < len(tokens):
                    _ts, tkey, tstart, tend, tspecial = tokens[n + 2]
                    if tkey is not None and _joined(norm[nend:tstart]):
                        triple = f"{pair} {tkey}"
                        score[triple] += 1.8 * (1.3 if special or tspecial else 1.0)
                        first.setdefault(triple, (start, tend, lower))
    out = {}
    for key, value in score.most_common(TERMS_PER_SOURCE * 2):
        if len(out) >= TERMS_PER_SOURCE or len(key) > 80 or key in GENERIC_PHRASES:
            continue
        start, end, lower = first[key]
        label = " ".join(text[start:end].split())[:80]
        if lower and not shouting:
            label = label[:1].lower() + label[1:]
        q_start, q_end = _window(text, start, end)
        out[key] = {"label": label.lower() if shouting else label, "start": q_start, "end": q_end,
                    "quote": text[q_start:q_end], "weight": round(value, 3)}
    return out


def _joined(gap: str) -> bool:
    """Two words form a phrase only when nothing but a space or hyphen separates them (no punctuation)."""
    return len(gap) <= 2 and gap.strip(" -") == ""


def _window(text: str, start: int, end: int) -> tuple[int, int]:
    """A short span around [start, end) that stays inside one sentence where possible (exact source text)."""
    left = max(0, start - QUOTE_CHARS // 2)
    right = min(len(text), max(end, left + QUOTE_CHARS))
    for stop in (". ", "\n"):
        cut = text.rfind(stop, left, start)
        if cut != -1:
            left = cut + len(stop)
            break
    cut = min((c for c in (text.find(". ", end, right), text.find("\n", end, right)) if c != -1), default=-1)
    if cut != -1:
        right = cut + 1
    while left < start and text[left].isspace():
        left += 1
    while right > end and text[right - 1].isspace():
        right -= 1
    return left, right


# --- state ------------------------------------------------------------------------------------------------------

def total_sources(repo, owner) -> int:
    return repo._batch([("SELECT count(*) FROM graph_sources WHERE owner_id=?", (owner,))])[0][0][0]


def generic_limit(total: int) -> int:
    return max(GENERIC_FLOOR, int(total * GENERIC_SHARE))


def broad_limit(total: int) -> int:
    return max(BROAD_FLOOR, int(total * BROAD_SHARE))


def specificity(sources: int, total: int) -> float:
    """0–1: how rare a concept is in the library (inverse document frequency, as if there were at least
    ``RARITY_BASE`` sources so a small library does not make every term look common)."""
    base = max(total, RARITY_BASE)
    return max(0.0, min(1.0, math.log((base + 1) / (sources + 0.5)) / math.log(base + 1)))


def concept_weight(key: str, sources: int, total: int) -> float:
    """How much sharing this concept says about two items: specific phrases most, broad topics little."""
    weight = specificity(sources, total) * (1.5 if " " in key else 1.0)
    return round(weight * (0.25 if sources > broad_limit(total) else 1.0), 4)


def assess(evidence: float, similarity: float | None, *, duplicate: bool = False) -> tuple[str, str] | None:
    """(strength, kind) of a candidate connection, or None when it is too weak to show (D-80).

    kind: ``shared_concepts`` (both mention specific terms), ``similar`` (meaning only, never asserted as a
    relationship) or ``duplicate`` (the same text saved twice or reposted)."""
    if duplicate:
        return "strong", "duplicate"
    sim = similarity
    if evidence >= 2 * STRONG_EVIDENCE and (sim is None or sim >= SIMILAR_WITH_EVIDENCE):
        return "strong", "shared_concepts"            # several specific terms: little wording agreement needed
    if evidence >= STRONG_EVIDENCE and (sim is None or sim >= SIMILAR_WITH_STRONG_EVIDENCE):
        strong = sim is not None and sim >= STRONG_SIMILARITY
        return ("strong" if strong else "moderate"), "shared_concepts"
    if evidence >= SOME_EVIDENCE and sim is not None and sim >= SIMILAR_WITH_SOME:
        return "moderate", "shared_concepts"
    if evidence >= TOPIC_EVIDENCE and sim is not None and sim >= SIMILAR_SAME_TOPIC:
        return "weak", "same_topic"                    # the same subject; judged 2/5 meaningful on the owner's copy
    if sim is not None and sim >= SIMILAR_ALONE:
        return "weak", "similar"
    return None


def why_connected(kind: str, terms: list[str], similarity: float | None, *, rare: int | None = None) -> str:
    """One plain-English sentence on why two items are connected, from the stored evidence only (no model)."""
    quoted = ", ".join(f'"{t}"' for t in terms[:3])
    sim = f" (meaning similarity {similarity:.2f})" if similarity is not None else ""
    if kind == "duplicate":
        return f"These are almost the same text{sim}: probably one post saved twice or a repost."
    if kind == "similar" or not terms:
        return (f"Their wording is close in meaning{sim}, but they share no specific term, so this is a possible "
                f"link rather than an established relationship.")
    if kind == "same_topic":
        return (f"Both are about {quoted}, a topic in {rare or 'many'} of your saved sources, and their wording is "
                f"close{sim}: the same subject, not necessarily a direct link.")
    rarity = f", which only {rare} of your saved sources mention" if rare is not None and rare <= 12 else ""
    return f"Both discuss {quoted}{rarity}{sim}."


def feedback(repo, owner, target: str | None = None) -> dict[tuple[str, str, str], dict]:
    sql, args = "SELECT * FROM graph_feedback WHERE owner_id=?", [owner]
    if target:
        sql, args = sql + " AND target=?", [owner, target]
    return {(r["target"], r["a_id"], r["b_id"]): dict(r) for r in repo._batch([(sql, tuple(args))])[0]}


def rejected_concepts(repo, owner) -> set[str]:
    return {r[0] for r in repo._batch([("SELECT a_id FROM graph_feedback WHERE owner_id=? AND target='concept' "
                                        "AND action='rejected'", (owner,))])[0]}


def active_concepts(repo, owner) -> dict[str, dict]:
    """Concepts that currently count: in ≥ 2 sources, not generic, not rejected; label as corrected by the owner.
    Each carries its ``weight`` as connection evidence and whether it is a ``broad`` topic."""
    total = total_sources(repo, owner)
    limit = generic_limit(total)
    labels = {r[0]: r[1] for r in repo._batch([("SELECT a_id, label FROM graph_feedback WHERE owner_id=? AND "
                                                "target='concept' AND action='corrected'", (owner,))])[0]}
    rejected = rejected_concepts(repo, owner)
    kept = {r[0] for r in repo._batch([("SELECT a_id FROM graph_feedback WHERE owner_id=? AND target='concept' "
                                        "AND action IN ('confirmed','corrected')", (owner,))])[0]}
    rows = [r for r in repo._batch([("SELECT id, key, label, sources FROM graph_concepts WHERE owner_id=? AND "
                                     "sources BETWEEN ? AND ?", (owner, MIN_SOURCES, limit))])[0]
            if r["id"] not in rejected]
    hidden = _subsumed({r["key"]: (r["id"], r["sources"]) for r in rows}) - kept
    broad = broad_limit(total)
    return {r["id"]: {"id": r["id"], "key": r["key"], "label": labels.get(r["id"], r["label"]), "sources": r["sources"],
                      "weight": concept_weight(r["key"], r["sources"], total), "broad": r["sources"] > broad}
            for r in rows if r["id"] not in hidden}


def _subsumed(by_key: dict[str, tuple[str, int]]) -> set[str]:
    """Shorter concepts a longer one already covers: "readiness" and "probe" next to "readiness probe" when the
    phrase is in at least as many sources. They would only repeat the same evidence (and double-count it)."""
    hidden = set()
    for key, (_, sources) in by_key.items():
        words = key.split()
        for size in range(1, len(words)):
            for start in range(len(words) - size + 1):
                part = by_key.get(" ".join(words[start:start + size]))
                if part is not None and part[1] <= sources:
                    hidden.add(part[0])
    return hidden


def plan(repo, owner) -> tuple[list, list[tuple[str, str]]]:
    """(sources to (re)process, (kind, source_id) that vanished), from the passage index's notion of "current"."""
    from . import index
    current = {k: v for k, v in index.current_sources(repo, owner).items() if k[0] in KINDS}
    done = {(r["kind"], r["source_id"]): r["revision"] for r in repo._batch([
        ("SELECT kind, source_id, revision FROM graph_sources WHERE owner_id=?", (owner,))])[0]}
    todo = [ref for key, ref in current.items() if done.get(key) != ref.revision]
    todo.sort(key=lambda r: (KINDS.index(r.kind), r.source_id))
    return todo, [key for key in done if key not in current]


def has_pending(repo, owner) -> bool:
    todo, stale = plan(repo, owner)
    return bool(todo or stale)


def _drop_mentions(repo, owner, kind, source_id):
    concepts = [r[0] for r in repo._batch([("SELECT concept_id FROM graph_mentions WHERE owner_id=? AND kind=? AND "
                                            "source_id=?", (owner, kind, source_id))])[0]]
    steps = [("UPDATE graph_concepts SET sources=max(sources-1,0) WHERE owner_id=? AND id=?", (owner, c))
             for c in concepts]
    steps.append(("DELETE FROM graph_mentions WHERE owner_id=? AND kind=? AND source_id=?", (owner, kind, source_id)))
    repo._batch(steps)


def _drop_item(repo, owner, item_id):
    repo._batch([("DELETE FROM graph_edges WHERE owner_id=? AND (item_a=? OR item_b=?)", (owner, item_id, item_id)),
                 ("DELETE FROM graph_discoveries WHERE owner_id=? AND state='new' AND (item_a=? OR item_b=?)",
                  (owner, item_id, item_id))])


def write_sources(repo, owner, extracted: list[tuple], forget: list[tuple[str, str]]) -> list[str]:
    """Replace the mentions of each (ref, terms) and forget vanished sources, inside the caller's transaction.
    Re-checks each source is still current. Returns the items whose edges must be recomputed."""
    from . import index
    current = index.current_sources(repo, owner)
    at = now()
    touched: list[str] = []
    for kind, source_id in forget:
        if (kind, source_id) in current:
            continue
        row = repo._batch([("SELECT item_id FROM graph_sources WHERE owner_id=? AND kind=? AND source_id=?",
                            (owner, kind, source_id))])[0]
        _drop_mentions(repo, owner, kind, source_id)
        repo._batch([("DELETE FROM graph_sources WHERE owner_id=? AND kind=? AND source_id=?", (owner, kind, source_id))])
        if row and row[0]["item_id"]:
            _drop_item(repo, owner, row[0]["item_id"])
    for ref, terms in extracted:
        if current.get((ref.kind, ref.source_id)) != ref:
            continue                          # changed or gone since it was read: picked up again later
        _drop_mentions(repo, owner, ref.kind, ref.source_id)
        keys = list(terms)
        existing = {}
        for start in range(0, len(keys), 200):
            part = keys[start:start + 200]
            marks = ",".join("?" * len(part))
            existing |= {r["key"]: r["id"] for r in repo._batch([(
                f"SELECT key, id FROM graph_concepts WHERE owner_id=? AND key IN ({marks})", (owner, *part))])[0]}
        steps = []
        for key, term in terms.items():
            concept = existing.get(key)
            if concept is None:
                concept = new_id()
                steps.append(("INSERT INTO graph_concepts (owner_id, id, key, label, origin, sources, created_at) "
                              "VALUES (?,?,?,?, 'term', 0, ?)", (owner, concept, key, term["label"], at)))
            else:     # a concept no source mentions any more takes its next label fresh; ordinary case beats CAPS
                steps.append(("UPDATE graph_concepts SET label=? WHERE owner_id=? AND id=? AND (sources=0 OR "
                              "(label=upper(label) AND label<>lower(label) AND ?<>upper(?)))",
                              (term["label"], owner, concept, term["label"], term["label"])))
            steps += [("UPDATE graph_concepts SET sources=sources+1 WHERE owner_id=? AND id=?", (owner, concept)),
                      ("INSERT INTO graph_mentions VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                       (owner, concept, ref.kind, ref.source_id, ref.item_id, ref.session_id, ref.revision,
                        term["start"], term["end"], term["quote"][:400], term["weight"]))]
        steps.append(("INSERT INTO graph_sources VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(owner_id, kind, source_id) "
                      "DO UPDATE SET revision=excluded.revision, item_id=excluded.item_id, "
                      "session_id=excluded.session_id, terms=excluded.terms, updated_at=excluded.updated_at",
                      (owner, ref.kind, ref.source_id, ref.revision, ref.item_id, ref.session_id, len(terms), at)))
        repo._batch(steps)
        if ref.item_id and ref.kind in ITEM_KINDS:
            touched.append(ref.item_id)
    return touched


# --- edges ------------------------------------------------------------------------------------------------------

def _pair(a: str, b: str) -> tuple[str, str]:
    return (a, b) if a < b else (b, a)


def _item_mentions(repo, owner, item_ids, active, rejected_mentions) -> dict[str, dict[str, dict]]:
    """item -> concept -> {quote, start, end} for active concepts (an item's own post/readme text only)."""
    out: dict[str, dict[str, dict]] = {}
    ids = list(dict.fromkeys(item_ids))
    for start in range(0, len(ids), 200):
        part = ids[start:start + 200]
        marks = ",".join("?" * len(part))
        for r in repo._batch([(f"SELECT item_id, concept_id, quote, start, \"end\", weight FROM graph_mentions "
                               f"WHERE owner_id=? AND kind IN ('post','readme') AND item_id IN ({marks})",
                               (owner, *part))])[0]:
            if r["concept_id"] in active and (r["concept_id"], r["item_id"]) not in rejected_mentions:
                out.setdefault(r["item_id"], {})[r["concept_id"]] = {"quote": r["quote"], "start": r["start"],
                                                                      "end": r["end"], "weight": r["weight"]}
    return out


def _unsubsumed(shared: set[str], active: dict) -> list[str]:
    """Shared concepts, most telling first, without those a longer shared phrase already contains ("system" and
    "design" next to "system design"): they would only repeat the same evidence."""
    keys = {c: active[c]["key"] for c in shared}
    out = [c for c in shared if not any(o != c and f" {keys[c]} " in f" {keys[o]} " for o in shared)]
    return sorted(out, key=lambda c: (-active[c]["weight"], active[c]["label"]))


def _term_overlap(repo, owner, a: str, b: str) -> float:
    """Jaccard overlap of every term two items mention (active or not): near 1 for the same text."""
    rows = repo._batch([("SELECT item_id, concept_id FROM graph_mentions WHERE owner_id=? AND kind IN ('post','readme') "
                         "AND item_id IN (?, ?)", (owner, a, b))])[0]
    terms = {a: set(), b: set()}
    for r in rows:
        terms[r[0]].add(r[1])
    union = terms[a] | terms[b]
    return len(terms[a] & terms[b]) / len(union) if union else 0.0


def edge_view(data: dict, similarity: float | None) -> dict:
    """strength, kind and a plain-English ``why`` for a stored edge (older rows get a conservative reading)."""
    shared = data.get("shared", [])
    kind = data.get("kind") or ("shared_concepts" if shared else "similar")
    strength = data.get("strength") or ("moderate" if shared else "weak")
    terms = data.get("terms") or [s["label"] for s in shared]
    return {"strength": strength, "kind": kind,
            "why": why_connected(kind, terms, similarity, rare=data.get("rarest"))}


def compute_edges(repo, owner, item_ids, model: str | None) -> list[str]:
    """Recompute every edge of the given items (inside the caller's transaction). Returns items that gained a new
    edge (for discovery)."""
    import numpy as np
    from ..organize import store
    from .retrieve import item_matrix
    live = store.visible(repo, owner)
    items = [i for i in dict.fromkeys(item_ids) if i in live]
    if not items:
        return []
    active = active_concepts(repo, owner)
    fb = feedback(repo, owner)
    rejected_mentions = {(a, b) for (t, a, b), f in fb.items() if t == "mention" and f["action"] == "rejected"}
    matrix_ids, matrix = item_matrix(repo, owner, model) if model else ([], None)
    position = {i: n for n, i in enumerate(matrix_ids)}
    at = now()
    gained = []
    for item in items:
        before = {(r[0], r[1]) for r in repo._batch([("SELECT item_a, item_b FROM graph_edges WHERE owner_id=? AND "
                                                      "(item_a=? OR item_b=?)", (owner, item, item))])[0]}
        mine = _item_mentions(repo, owner, [item], active, rejected_mentions).get(item, {})
        # Pairs the owner confirmed or corrected stay connected whatever the thresholds say.
        owned = {b if a == item else a for (t, a, b), f in fb.items()
                 if t == "edge" and item in (a, b) and f["action"] in ("confirmed", "corrected")} & set(live)
        partners: dict[str, list[str]] = {}
        concepts = list(mine)
        for start in range(0, len(concepts), 200):
            part = concepts[start:start + 200]
            marks = ",".join("?" * len(part))
            for r in repo._batch([(f"SELECT DISTINCT item_id, concept_id FROM graph_mentions WHERE owner_id=? AND "
                                   f"kind IN ('post','readme') AND concept_id IN ({marks}) AND item_id IS NOT NULL "
                                   f"AND item_id<>?", (owner, *part, item))])[0]:
                if r["item_id"] in live and (r["concept_id"], r["item_id"]) not in rejected_mentions:
                    partners.setdefault(r["item_id"], []).append(r["concept_id"])
        similarity: dict[str, float] = {}
        if matrix is not None and item in position:
            sims = matrix @ matrix[position[item]]
            for k in np.argsort(-sims)[:EDGES_PER_ITEM * 3]:
                other = matrix_ids[k]
                if other != item and other in live and sims[k] >= SIMILAR_ALONE:
                    similarity[other] = float(sims[k])
            for other in set(partners) | owned:
                if other in position and other not in similarity:
                    similarity[other] = float(sims[position[other]])
        theirs = _item_mentions(repo, owner, list(partners), active, rejected_mentions)
        candidates = []
        for other in set(partners) | set(similarity) | owned:
            a, b = _pair(item, other)
            if fb.get(("edge", a, b), {}).get("action") == "rejected":
                continue
            shared = _unsubsumed(set(partners.get(other, [])), active)
            sim = similarity.get(other)
            evidence_weight = round(sum(active[c]["weight"] for c in shared), 4)
            duplicate = sim is not None and sim >= DUPLICATE_SIMILARITY and \
                _term_overlap(repo, owner, item, other) >= DUPLICATE_OVERLAP
            verdict = assess(evidence_weight, sim, duplicate=duplicate)
            if verdict is None and other not in owned:
                continue
            strength, kind = verdict or ("moderate", "owner")
            score = round((sim if sim is not None else 0.5) + 0.15 * min(evidence_weight, 3.0), 4)
            evidence, seen = [], set()
            for c in shared:                  # one entry per distinct pair of quotes: no repeated evidence
                quote_a = (mine if a == item else theirs.get(other, {})).get(c, {}).get("quote")
                quote_b = (theirs.get(other, {}) if a == item else mine).get(c, {}).get("quote")
                if (quote_a, quote_b) in seen:
                    continue
                seen.add((quote_a, quote_b))
                evidence.append({"concept_id": c, "label": active[c]["label"], "quote_a": quote_a, "quote_b": quote_b})
                if len(evidence) >= SHARED_SHOWN:
                    break
            data = {"shared": evidence, "shared_count": len(shared), "terms": [active[c]["label"] for c in shared][:8],
                    "rarest": min((active[c]["sources"] for c in shared), default=None),
                    "evidence": evidence_weight, "strength": strength, "kind": kind}
            candidates.append((score, other, sim, data))
        # the owner's pairs are never cut; then strength, then score
        candidates.sort(key=lambda c: (c[1] not in owned, STRENGTHS.index(c[3]["strength"]), -c[0], c[1]))
        repo._batch([("DELETE FROM graph_edges WHERE owner_id=? AND (item_a=? OR item_b=?)", (owner, item, item))])
        steps = []
        for score, other, sim, data in candidates[:EDGES_PER_ITEM]:
            a, b = _pair(item, other)
            steps.append(("INSERT OR REPLACE INTO graph_edges VALUES (?,?,?,?,?,?,?,?,?)",
                          (owner, a, b, live[a], live[b], None if sim is None else round(sim, 4),
                           json.dumps(data, ensure_ascii=False)[:8000], score, at)))
        if steps:
            repo._batch(steps)
        after = {_pair(item, c[1]) for c in candidates[:EDGES_PER_ITEM]}
        if after - before:
            gained.append(item)
    return gained


# --- discoveries ---------------------------------------------------------------------------------------------------

def discover(repo, owner, triggers: list[str], *, limit: int = DISCOVERIES_PER_PASS) -> int:
    """Propose at most one connection per new/changed item, ``limit`` per pass, ``MAX_OPEN`` waiting in all.
    Only strong pairs with shared concepts on both sides qualify; feedback, judgements and earlier proposals block."""
    open_now = repo._batch([("SELECT count(*) FROM graph_discoveries WHERE owner_id=? AND state='new'", (owner,))])[0][0][0]
    room = min(limit, MAX_OPEN - open_now)
    if room <= 0 or not triggers:
        return 0
    from ..organize import store
    live = store.visible(repo, owner)
    fb = feedback(repo, owner, "edge")
    busy = {i for r in repo._batch([("SELECT item_a, item_b FROM graph_discoveries WHERE owner_id=? AND state='new'",
                                     (owner,))])[0] for i in r}
    at = now()
    best: dict[str, tuple] = {}              # trigger -> its most valuable qualifying pair
    for item in dict.fromkeys(triggers):
        if item not in live:
            continue
        for r in repo._batch([("SELECT * FROM graph_edges WHERE owner_id=? AND (item_a=? OR item_b=?)",
                               (owner, item, item))])[0]:
            other = r["item_b"] if r["item_a"] == item else r["item_a"]
            data = json.loads(r["shared_json"])
            evidence = [e for e in data["shared"] if e.get("quote_a") and e.get("quote_b")]
            if (not qualifies(data) or not evidence or other not in live
                    or ("edge", r["item_a"], r["item_b"]) in fb):
                continue
            known = repo._batch([
                ("SELECT 1 FROM graph_discoveries WHERE owner_id=? AND item_a=? AND item_b=?", (owner, r["item_a"], r["item_b"])),
                ("SELECT 1 FROM connection_judgements WHERE owner_id=? AND item_a=? AND item_b=?",
                 (owner, r["item_a"], r["item_b"]))])
            if known[0] or known[1]:
                continue
            value = r["score"] + _novelty(repo, owner, r["item_a"], r["item_b"])
            if item not in best or value > best[item][0]:
                best[item] = (value, r, evidence, data)
    made = 0
    for item, (value, r, evidence, data) in sorted(best.items(), key=lambda kv: (-kv[1][0], kv[0])):
        if made >= room:
            break
        if r["item_a"] in busy or r["item_b"] in busy:       # one open discovery per item: no near-repeats
            continue
        repo._batch([("INSERT INTO graph_discoveries VALUES (?,?,?,?,?,?,?, 'new', ?, ?)",
                      (owner, new_id(), r["item_a"], r["item_b"], item, r["score"],
                       json.dumps({"shared": evidence[:SHARED_SHOWN], "similarity": r["similarity"],
                                   "terms": data.get("terms", []), "rarest": data.get("rarest"),
                                   "strength": data.get("strength"), "kind": data.get("kind")},
                                  ensure_ascii=False)[:8000], at, at))])
        busy |= {r["item_a"], r["item_b"]}
        made += 1
    return made


def qualifies(data: dict) -> bool:
    """A discovery must be a strong, evidence-backed connection between different texts (not a repost)."""
    return data.get("strength") == "strong" and data.get("kind") == "shared_concepts" and \
        data.get("evidence", 0) >= STRONG_EVIDENCE


def still_qualifies(repo, owner, a: str, b: str) -> bool:
    """An open discovery is shown only while its connection still qualifies (rules, sources or feedback change)."""
    first, second = _pair(a, b)
    from .experience import read_relation
    try:
        current = read_relation(repo, owner, first, second)
    except SafeError:
        return False
    if current and current["body"]["status"] == "insufficient":
        return False
    row = repo._batch([("SELECT shared_json FROM graph_edges WHERE owner_id=? AND item_a=? AND item_b=?",
                        (owner, first, second))])[0]
    return bool(row) and qualifies(json.loads(row[0][0]))


def origin(repo, owner, item_id) -> tuple[str, str | None]:
    """(kind, author): a starred repository's owner or a post's author handle (for novelty, never shown)."""
    rows = repo._batch([("SELECT full_name FROM github_repos WHERE owner_id=? AND item_id=?", (owner, item_id)),
                        ("SELECT json_extract(r.content_json,'$.author.author') FROM items i JOIN item_revisions r ON "
                         "r.owner_id=i.owner_id AND r.id=i.current_revision_id WHERE i.owner_id=? AND i.id=?",
                         (owner, item_id))])
    if rows[0]:
        return "readme", (rows[0][0][0] or "").split("/")[0].casefold() or None
    author = (rows[1][0][0] or "").casefold() if rows[1] else ""
    return "post", author or None


def _novelty(repo, owner, a: str, b: str) -> float:
    """A post and a repository, or two authors, connect more than two posts by the same person."""
    (kind_a, author_a), (kind_b, author_b) = origin(repo, owner, a), origin(repo, owner, b)
    value = 0.15 if kind_a != kind_b else 0.0
    if author_a and author_a == author_b:
        value -= 0.2
    return value


# --- the background pass -------------------------------------------------------------------------------------------

def run_pending(read, write_txn, owner, cancelled, *, model: str | None, max_batches=10_000) -> dict:
    """Process changed sources in batches, recompute affected edges, then propose discoveries. ``read(fn)`` and
    ``write_txn(fn)`` run ``fn(repo)`` in a snapshot / a write transaction. No provider, no embedding."""
    from . import index
    processed = discovered = 0
    initial = read(lambda repo: total_sources(repo, owner)) == 0
    held: list[str] = []                   # first build of an existing library: propose the best pairs at the end
    for _ in range(max_batches):
        if cancelled():
            break
        todo, stale = read(lambda repo: plan(repo, owner))
        if not todo and not stale:
            break
        batch = todo[:BATCH_SOURCES]
        texts = read(lambda repo: index.read_texts(repo, owner, batch)) if batch else []
        extracted = [(t.ref, extract(t.text)) for t in texts]
        if cancelled():
            break
        room = DISCOVERIES_PER_PASS - discovered

        def apply(repo):
            touched = write_sources(repo, owner, extracted, stale)
            gained = compute_edges(repo, owner, touched, model)
            if initial:
                held.extend(gained)
                return len(extracted) + len(stale), 0
            return len(extracted) + len(stale), discover(repo, owner, gained, limit=room) if room > 0 else 0
        count, found = write_txn(apply)
        processed += count
        discovered += found
    if held and not cancelled():
        discovered += write_txn(lambda repo: discover(repo, owner, held, limit=DISCOVERIES_PER_PASS))
    return {"processed": processed, "discovered": discovered}


def rebuild_edges(repo, owner, model: str | None) -> int:
    """Recompute every item's edges (inside a transaction): used after feedback that changes what counts, so
    a rejected concept or mention stops connecting items at once. Bounded by the owner's live item count."""
    from ..organize import store
    items = list(store.visible(repo, owner))
    compute_edges(repo, owner, items, model)
    return len(items)


def erase(repo, owner) -> tuple[str, ...]:
    tables = ("learning_suggestions", "recommendation_feedback", "concept_progress", "graph_discoveries",
              "graph_feedback", "graph_edges", "graph_mentions", "graph_concepts", "graph_sources",
              "answer_citation_checks", "knowledge_explanations")
    repo._batch([(f"DELETE FROM {t} WHERE owner_id=?", (owner,)) for t in tables])
    return tables


# --- views ----------------------------------------------------------------------------------------------------------

def relation_for(fb: dict | None, judgement: dict | None) -> tuple[str | None, str | None]:
    """(relation, origin) shown for a pair: the owner's correction or confirmation wins over Prism's typing."""
    if fb and fb["action"] == "corrected" and fb.get("relation"):
        return fb["relation"], "owner"
    if judgement and judgement.get("relation") and judgement["relation"] != "unrelated":
        return judgement["relation"], "model"
    if fb and fb["action"] == "confirmed":
        return "related", "owner"
    return None, None


def neighbours(repo, owner, item_id) -> list[dict]:
    """The item's graph edges (best first), with feedback, Prism typing and outdated flags; rejected hidden."""
    from ..organize import store
    live = store.visible(repo, owner)
    if item_id not in live:
        raise SafeError("not_found")
    fb = feedback(repo, owner, "edge")
    out = []
    for r in repo._batch([("SELECT * FROM graph_edges WHERE owner_id=? AND (item_a=? OR item_b=?) "
                           "ORDER BY score DESC", (owner, item_id, item_id))])[0]:
        other = r["item_b"] if r["item_a"] == item_id else r["item_a"]
        if other not in live:
            continue
        f = fb.get(("edge", r["item_a"], r["item_b"]))
        if f and f["action"] == "rejected":
            continue
        judged = repo._batch([("SELECT relation, confidence FROM connection_judgements WHERE owner_id=? AND item_a=? "
                               "AND item_b=?", (owner, r["item_a"], r["item_b"]))])[0]
        relation, origin = relation_for(f, dict(judged[0]) if judged else None)
        data = json.loads(r["shared_json"])
        outdated = bool(f) and (f.get("revision_a"), f.get("revision_b")) != (live[r["item_a"]], live[r["item_b"]])
        out.append({"item_id": other, "score": r["score"], "similarity": r["similarity"], "shared": data["shared"],
                    "shared_count": data["shared_count"], "relation": relation, "relation_origin": origin,
                    "feedback": f["action"] if f else None, "feedback_outdated": outdated}
                   | edge_view(data, r["similarity"]))
    out.sort(key=lambda e: (STRENGTHS.index(e["strength"]), -e["score"]))
    return out


def graph_context(repo, owner, anchors: list[str], *, limit: int = 3) -> dict[str, str]:
    """Items connected to the anchors that may help a Learn/Ask answer: item -> how ("builds_on (owner)").
    Owner-confirmed or corrected edges first, then Prism-typed related pairs, then strong evidence-backed edges.
    Rejected pairs never appear."""
    from ..organize import store
    live = store.visible(repo, owner)
    fb = feedback(repo, owner, "edge")
    ranked: list[tuple[int, float, str, str]] = []
    for anchor in anchors:
        if anchor not in live:
            continue
        for e in neighbours(repo, owner, anchor):
            if e["item_id"] in anchors:
                continue
            if e["relation_origin"] == "owner":
                tier = 0
            elif e["relation_origin"] == "model":
                tier = 1
            elif e["strength"] == "strong" and e["kind"] == "shared_concepts":
                tier = 2
            else:
                continue
            via = f"{e['relation'] or 'related'} ({'owner' if tier == 0 else 'model' if tier == 1 else 'graph'})"
            ranked.append((tier, -e["score"], e["item_id"], via[:40]))
    out: dict[str, str] = {}
    for _tier, _score, item, via in sorted(ranked):
        if item not in out:
            out[item] = via
        if len(out) >= limit:
            break
    return out


def rejected_partners(repo, owner, item_id) -> set[str]:
    rows = repo._batch([("SELECT a_id, b_id FROM graph_feedback WHERE owner_id=? AND target='edge' AND action='rejected' "
                         "AND (a_id=? OR b_id=?)", (owner, item_id, item_id))])[0]
    return {r[1] if r[0] == item_id else r[0] for r in rows}


def item_concepts(repo, owner, item_id, *, limit: int = 10) -> list[dict]:
    """Active concepts an item mentions (best first) with the quote they were found in and the owner's progress."""
    active = active_concepts(repo, owner)
    fb = feedback(repo, owner, "mention")
    progress = {r[0]: r[1] for r in repo._batch([("SELECT concept_id, status FROM concept_progress WHERE owner_id=?",
                                                  (owner,))])[0]}
    rows = repo._batch([("SELECT concept_id, quote, weight FROM graph_mentions WHERE owner_id=? AND item_id=? AND "
                         "kind IN ('post','readme') ORDER BY weight DESC", (owner, item_id))])[0]
    out = []
    for r in rows:
        c = active.get(r["concept_id"])
        if c is None or ("mention", r["concept_id"], item_id) in fb and \
                fb[("mention", r["concept_id"], item_id)]["action"] == "rejected":
            continue
        out.append({"id": c["id"], "label": c["label"], "sources": c["sources"], "quote": r["quote"],
                    "progress": progress.get(c["id"])})
        if len(out) >= limit:
            break
    return out


def concept(repo, owner, concept_id) -> dict:
    """One concept: the items and research extracts that mention it (with quotes) and co-mentioned concepts."""
    from ..organize import store
    rows = repo._batch([("SELECT * FROM graph_concepts WHERE owner_id=? AND id=?", (owner, concept_id))])[0]
    if not rows:
        raise SafeError("not_found")
    active = active_concepts(repo, owner)
    fb = feedback(repo, owner)
    live = store.visible(repo, owner)
    row = rows[0]
    label = active.get(concept_id, {}).get("label") or row["label"]
    mentions = []
    for m in repo._batch([("SELECT * FROM graph_mentions WHERE owner_id=? AND concept_id=? ORDER BY weight DESC LIMIT 60",
                           (owner, concept_id))])[0]:
        if m["item_id"] and m["item_id"] not in live:
            continue
        f = fb.get(("mention", concept_id, m["item_id"] or m["source_id"]))
        if f and f["action"] == "rejected":
            continue
        mentions.append({"kind": m["kind"], "source_id": m["source_id"], "item_id": m["item_id"],
                         "session_id": m["session_id"], "quote": m["quote"]})
        if len(mentions) >= 20:
            break
    related = co_mentioned(repo, owner, [concept_id], active).most_common(10)
    progress = repo._batch([("SELECT status FROM concept_progress WHERE owner_id=? AND concept_id=?",
                             (owner, concept_id))])[0]
    f = fb.get(("concept", concept_id, ""))
    return {"id": concept_id, "label": label, "sources": row["sources"], "active": concept_id in active,
            "feedback": f["action"] if f else None, "progress": progress[0][0] if progress else None,
            "mentions": mentions,
            "related": [{"id": c, "label": active[c]["label"], "shared_sources": n} for c, n in related]}


def co_mentioned(repo, owner, concept_ids, active) -> Counter:
    """Other active concepts mentioned in the same sources as any of ``concept_ids`` (count of shared sources)."""
    counts: Counter = Counter()
    ids = list(concept_ids)
    if not ids:
        return counts
    marks = ",".join("?" * len(ids))
    for r in repo._batch([(f"SELECT b.concept_id, count(DISTINCT b.kind || b.source_id) n FROM graph_mentions a "
                           f"JOIN graph_mentions b ON b.owner_id=a.owner_id AND b.kind=a.kind AND b.source_id=a.source_id "
                           f"WHERE a.owner_id=? AND a.concept_id IN ({marks}) AND b.concept_id NOT IN ({marks}) "
                           f"GROUP BY b.concept_id", (owner, *ids, *ids))])[0]:
        if r[0] in active:
            counts[r[0]] = r[1]
    return counts


def overview(repo, owner, *, limit: int = 40) -> dict:
    """The graph's most mentioned concepts and how they co-occur (for the Knowledge page's map). Links are capped
    at three per concept (at least 120, at most 1,200), strongest first."""
    active = active_concepts(repo, owner)
    top = sorted(active.values(), key=lambda c: (-c["sources"], c["label"]))[:limit]
    ids = [c["id"] for c in top]
    links = []
    if ids:
        marks = ",".join("?" * len(ids))
        for r in repo._batch([(f"SELECT a.concept_id ca, b.concept_id cb, count(DISTINCT a.kind || a.source_id) n "
                               f"FROM graph_mentions a JOIN graph_mentions b ON b.owner_id=a.owner_id AND b.kind=a.kind "
                               f"AND b.source_id=a.source_id AND a.concept_id < b.concept_id WHERE a.owner_id=? "
                               f"AND a.concept_id IN ({marks}) AND b.concept_id IN ({marks}) GROUP BY ca, cb HAVING n>=2 "
                               f"ORDER BY n DESC LIMIT ?", (owner, *ids, *ids, max(120, min(1200, 3 * len(ids)))))])[0]:
            links.append({"a": r[0], "b": r[1], "weight": r[2]})
    progress = {r[0]: r[1] for r in repo._batch([("SELECT concept_id, status FROM concept_progress WHERE owner_id=?",
                                                  (owner,))])[0]}
    counts = repo._batch([("SELECT count(*) FROM graph_edges WHERE owner_id=?", (owner,)),
                          ("SELECT count(*) FROM graph_sources WHERE owner_id=?", (owner,))])
    return {"concepts": [{"id": c["id"], "label": c["label"], "sources": c["sources"], "progress": progress.get(c["id"])}
                         for c in top],
            "links": links, "edges": counts[0][0][0], "sources": counts[1][0][0], "concept_count": len(active)}


def set_feedback(repo, owner, target: str, a_id: str, b_id: str, action: str | None, *, relation: str | None = None,
                 label: str | None = None) -> None:
    """Record (or with ``action=None`` clear) the owner's feedback, inside the caller's transaction."""
    from ..library import identifier
    from ..organize import store
    if target not in ("edge", "concept", "mention") or action not in (None, "confirmed", "rejected", "corrected"):
        raise SafeError("invalid_request")
    a_id = identifier(a_id)
    b_id = identifier(b_id) if target != "concept" else ""
    live = store.visible(repo, owner)
    rev_a = rev_b = None
    if target == "edge":
        if a_id == b_id or a_id not in live or b_id not in live:
            raise SafeError("not_found")
        a_id, b_id = _pair(a_id, b_id)
        rev_a, rev_b = live[a_id], live[b_id]
    else:
        if not repo._batch([("SELECT 1 FROM graph_concepts WHERE owner_id=? AND id=?", (owner, a_id))])[0]:
            raise SafeError("not_found")
        if target == "mention":
            if b_id not in live:
                raise SafeError("not_found")
            rev_b = live[b_id]
    if action == "corrected":
        if target == "edge" and relation not in RELATIONS:
            raise SafeError("invalid_request")
        if target == "concept":
            label = " ".join((label or "").split())
            if not 1 <= len(label) <= 80:
                raise SafeError("invalid_request")
        if target == "mention":
            raise SafeError("invalid_request")
    else:
        relation = label = None
    if action is None:
        repo._batch([("DELETE FROM graph_feedback WHERE owner_id=? AND target=? AND a_id=? AND b_id=?",
                      (owner, target, a_id, b_id))])
        return
    at = now()
    repo._batch([("INSERT INTO graph_feedback VALUES (?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(owner_id, target, a_id, b_id) "
                  "DO UPDATE SET action=excluded.action, relation=excluded.relation, label=excluded.label, "
                  "revision_a=excluded.revision_a, revision_b=excluded.revision_b, updated_at=excluded.updated_at",
                  (owner, target, a_id, b_id, action, relation if target == "edge" else None,
                   label if target == "concept" else None, rev_a, rev_b, at, at))])
    if target == "edge":
        state = {"confirmed": "useful", "corrected": "useful", "rejected": "not_useful"}[action]
        repo._batch([("UPDATE graph_discoveries SET state=?, updated_at=? WHERE owner_id=? AND item_a=? AND item_b=? "
                      "AND state='new'", (state, at, owner, a_id, b_id))])


def shared_sources(repo, owner, a_id, b_id, *, limit: int = 12) -> dict:
    """Evidence for one line of the concept map: the saved sources that mention both concepts, each with the exact
    text each concept was found in. ``shared`` counts every such source the way the map's link weight does;
    ``sources`` lists at most ``limit`` of them (strongest mentions first). Read-only; owner-scoped; a source whose
    mention of either concept the owner rejected, or an item no longer in the library, is left out of the list."""
    from ..organize import store
    found = {r["id"]: dict(r) for r in repo._batch([(
        "SELECT id, label FROM graph_concepts WHERE owner_id=? AND id IN (?,?)", (owner, a_id, b_id))])[0]}
    if a_id == b_id or a_id not in found or b_id not in found:
        raise SafeError("not_found")
    active = active_concepts(repo, owner)
    rows = repo._batch([(
        "SELECT a.kind, a.source_id, a.item_id, a.session_id, a.quote quote_a, b.quote quote_b, "
        "a.weight + b.weight w FROM graph_mentions a JOIN graph_mentions b ON b.owner_id=a.owner_id "
        "AND b.kind=a.kind AND b.source_id=a.source_id AND b.concept_id=? WHERE a.owner_id=? AND a.concept_id=? "
        "ORDER BY w DESC, a.source_id", (b_id, owner, a_id))])[0]
    live = store.visible(repo, owner)
    fb = feedback(repo, owner, "mention")
    seen, listed, shared = set(), [], 0
    for r in rows:
        key = (r["kind"], r["source_id"])
        if key in seen:
            continue
        seen.add(key)
        shared += 1
        if r["item_id"] and r["item_id"] not in live:
            continue
        source = r["item_id"] or r["source_id"]
        if any((f := fb.get(("mention", c, source))) and f["action"] == "rejected" for c in (a_id, b_id)):
            continue
        if len(listed) < limit:
            listed.append({"kind": r["kind"], "item_id": r["item_id"], "session_id": r["session_id"],
                           "quote_a": r["quote_a"], "quote_b": r["quote_b"]})

    def side(cid):
        return {"id": cid, "label": active.get(cid, {}).get("label") or found[cid]["label"]}
    return {"a": side(a_id), "b": side(b_id), "shared": shared, "sources": listed}
