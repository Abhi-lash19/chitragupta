"""D-69 real-bookmark OpenRouter canary: owner-selected posts, two pinned routes, one day, hard caps.

The owner amended D-68 (decision D-69) for this evaluation only. At most 12 posts listed by ID in
the ignored ``tmp/canary-selection.txt`` (written once by ``select``, a deterministic choice among
the export's first 40 records, as the owner later allowed) are read from the owner's copied export
in ignored ``tmp/``. Only the post text and three quality flags are sent (no handle, title, URL,
media, IDs or timestamps), to OpenRouter and one pinned upstream per run. Every request keeps
the exact pin, ``allow_fallbacks: false``, ``data_collection: deny`` and ``max_price`` 0, and any
reported cost other than zero halts the model. The ledger is charged *before* each request and
is never reset: 2 endpoint checks and 24 inferences per model, two windows at least an hour apart,
on 2026-10-29 UTC only (``CANARY_DAY``), with concurrency 1 and no retry. Results stay in ignored local files for
the owner's review; this module prints aggregates only, never source text, outputs or IDs.
General activation is untouched: ``openrouter.PINNED_ROUTE`` stays ``None``.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import html
import json
import os
from pathlib import Path
import re
import stat
import sys
import time

from ..contracts import SafeError
from ..ingestion import read_export
from . import openrouter
from .cards import resolve
from .context import SourceRevision, card_request
from .contracts import ContractError, card_outcome

REPO = Path(__file__).resolve().parents[3]
TMP = REPO / "tmp"
EXPORT = TMP / "x_bookmarks.json"
SELECTION = TMP / "canary-selection.txt"
LEDGER = TMP / "canary-openrouter-2026-10-29.json"
RESULTS = TMP / "canary-openrouter"
CANARY_DAY = date(2026, 10, 29)   # D-69 as amended by the owner (moved from 2026-10-30)
SELECT_FROM_FIRST = 40            # D-69 amendment: automatic selection only among the export's first 40 records
MAX_POSTS, MAX_CHECKS, MAX_INFERENCE, WINDOWS = 12, 2, 24, (1, 2)
WINDOW_GAP = timedelta(hours=1)
WINDOW_SECONDS, REQUEST_RESERVE_SECONDS = 600.0, 35.0
MAX_INPUT_TOKENS = 4000          # conservative UTF-8-byte bound per request (instructions included)
MAX_SELECTION_BYTES = 4096
ROUTES = {
    "xing": openrouter.Route(
        "xingchen-agi/xing4.0-29b-a4b:free", "phala", "Phala", zdr=True, reasoning_off=True,
        served_aliases=("xingchen-agi/xing4.0-29b-a4b-20261015", "xingchen-agi/xing4.0-29b-a4b-20261015:free")),
    # D-69: the owner accepts unknown Nvidia retention/training terms; ZDR is off for this route only.
    "nemotron": openrouter.Route(
        "nvidia/nemotron-3.5-super-vl:free", "nvidia", "Nvidia", zdr=False, reasoning_off=True,
        served_aliases=("nvidia/nemotron-3.5-super-vl-20261015", "nvidia/nemotron-3.5-super-vl-20261015:free")),
}
END_WINDOW = frozenset({"rate_limited"})
HALT_MODEL = frozenset({"rejected", "uncertain", "not_sent", "cancelled"})
_REPARSE = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)


def private_path(path: Path, *, root: Path = TMP) -> Path:
    """Plan 10.1.1 checks: inside ``tmp``, a regular file, no link or reparse point on the way."""
    root, path = Path(root), Path(path)
    path = path if path.is_absolute() else REPO / path
    try:
        relative = path.relative_to(root)
    except ValueError:
        raise SafeError("private_path_outside_tmp") from None
    current = root
    for part in ("", *relative.parts):
        current = current / part if part else current
        try:
            info = os.lstat(current)
        except OSError:
            raise SafeError("private_path_unavailable") from None
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & _REPARSE or part in ("..", "."):
            raise SafeError("private_path_unsafe")
    if not stat.S_ISREG(info.st_mode):
        raise SafeError("private_path_unsafe")
    return current


def read_selection(path: Path = SELECTION, *, root: Path = TMP) -> list[str]:
    path = private_path(path, root=root)
    if path.stat().st_size > MAX_SELECTION_BYTES:
        raise SafeError("selection_invalid")
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except (OSError, UnicodeError):
        raise SafeError("selection_invalid") from None
    ids = [line.strip() for line in lines if line.strip() and not line.strip().startswith("#")]
    if (not 1 <= len(ids) <= MAX_POSTS or len(set(ids)) != len(ids)
            or any(not re.fullmatch(r"[0-9]{1,25}", i) for i in ids)):
        raise SafeError("selection_invalid")
    return ids


def load_posts(ids: list[str], export: Path = EXPORT, *, root: Path = TMP) -> list[SourceRevision]:
    """Only the selected posts, minimised to text and quality flags, in selection order."""
    envelope = read_export(private_path(export, root=root))
    items = {}
    for record in envelope.records:
        if record.item is not None and record.item.external_id in ids:
            items.setdefault(record.item.external_id, record.item)
    if set(items) != set(ids):
        raise SafeError("selection_not_found")
    return [_minimise(items[external_id], n) for n, external_id in enumerate(ids, 1)]


def _minimise(item, n) -> SourceRevision:
    body_state = item.quality["body_state"]
    language = item.content.get("language")
    return SourceRevision(revision_id=f"selection-{n}", body_state=body_state,
                          text=item.original_text if body_state == "text_present" else None,
                          truncated=bool(item.quality.get("possible_truncation")),
                          language=language if isinstance(language, str) else None)


def _estimate(post: SourceRevision) -> int | None:
    try:
        return card_request(post).input_token_estimate
    except SafeError:
        return None


def select_representative(export: Path = EXPORT, *, root: Path = TMP) -> list[str]:
    """Deterministic choice of ≤ 12 posts among the first 40 valid-or-not records (D-69 amendment).

    Eligible: a valid record within the input bound. At most one metadata-only post (it tests abstention
    and discloses no text); the rest are text posts spread evenly from shortest to longest. Output is in
    export order. Nothing about the posts is printed; the IDs go only to the ignored selection file.
    """
    envelope = read_export(private_path(export, root=root))
    eligible = []
    for ordinal, record in enumerate(envelope.records[:SELECT_FROM_FIRST]):
        if record.item is None:
            continue
        post = _minimise(record.item, ordinal)
        size = _estimate(post)
        if size is not None and size <= MAX_INPUT_TOKENS:
            eligible.append((ordinal, record.item.external_id, post))
    metadata = [e for e in eligible if e[2].body_state != "text_present"][:1]
    texts = sorted((e for e in eligible if e[2].body_state == "text_present"), key=lambda e: (len(e[2].text), e[0]))
    want = MAX_POSTS - len(metadata)
    if len(texts) > want:
        texts = [texts[round(i * (len(texts) - 1) / (want - 1))] for i in range(want)] if want > 1 else texts[:1]
    chosen = sorted({e[0]: e for e in metadata + texts}.values())
    if not chosen:
        raise SafeError("selection_not_found")
    return [external_id for _, external_id, _ in chosen]


def write_selection(selection: Path = SELECTION, export: Path = EXPORT, *, root: Path = TMP) -> int:
    """Create the ignored selection file once; an existing selection is never overwritten."""
    ids = select_representative(export, root=root)
    selection = selection if selection.is_absolute() else REPO / selection
    if selection.parent != Path(root):
        raise SafeError("private_path_outside_tmp")
    with open(selection, "x", encoding="utf-8") as stream:
        stream.write("\n".join(ids) + "\n")
    return len(ids)


# --- Durable ledger (charged before every request, never reset) -------------

def _load(ledger: Path) -> dict:
    if not ledger.exists():
        return {"version": 1, "day": CANARY_DAY.isoformat(), "models": {}}
    value = json.loads(private_path(ledger, root=ledger.parent).read_text(encoding="utf-8"))
    if value.get("version") != 1 or value.get("day") != CANARY_DAY.isoformat():
        raise SafeError("canary_ledger_invalid")
    return value


def _save(ledger: Path, value: dict) -> None:
    staging = ledger.with_name(ledger.name + ".staging")
    with open(staging, "w", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(staging, ledger)


def _iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def run(model: str, window: int, *, now=None, clock=time.monotonic, transport=None, isolation_check=None,
        secret=None, root: Path = TMP, export: Path = EXPORT, selection: Path = SELECTION,
        ledger: Path = LEDGER, results: Path = RESULTS) -> dict:
    """One window for one model: local checks, one endpoint check, then at most 12 card requests."""
    now = now or datetime.now(timezone.utc)
    if model not in ROUTES or window not in WINDOWS:
        raise SafeError("invalid_request")
    if now.astimezone(timezone.utc).date() != CANARY_DAY:
        raise SafeError("canary_not_today")
    route = ROUTES[model]
    book = _load(ledger)
    state = book["models"].setdefault(model, {"checks": 0, "inference": 0, "halted": None, "windows": {}})
    if state["halted"] or str(window) in state["windows"] or state["checks"] >= MAX_CHECKS:
        raise SafeError("canary_window_unavailable")
    if window == 2:
        first = state["windows"].get("1")
        if first is None or now < datetime.fromisoformat(first["started"].replace("Z", "+00:00")) + WINDOW_GAP:
            raise SafeError("canary_window_too_early")
    # Everything local happens before any request: a bad selection or export sends nothing.
    posts = load_posts(read_selection(selection, root=root), export, root=root)
    requests = []
    for post in posts:
        try:
            request = card_request(post)
        except SafeError as error:
            requests.append((post, None, error.code))
            continue
        too_large = request.input_token_estimate > MAX_INPUT_TOKENS
        requests.append((post, None if too_large else request, "context_too_large" if too_large else None))
    started = clock()
    record = {"started": _iso(now), "status": "running", "requests": 0}
    state["windows"][str(window)] = record
    state["checks"] += 1
    _save(ledger, book)                                   # charge the endpoint check before it is sent
    rows, adapter = [], None
    try:
        try:
            adapter, evidence = openrouter.activate(route, at=now, secret=secret, transport=transport,
                                                    isolation_check=isolation_check)
        except SafeError as error:
            record["status"] = state["halted"] = f"activation:{error.code}"
            return _finish(ledger, book, results, model, window, rows, record)
        record["evidence"] = evidence.digest
        for n, (post, request, local) in enumerate(requests, 1):
            if local:
                rows.append({"index": n, "outcome": "not_sent", "reason": local})
                continue
            if state["inference"] >= MAX_INFERENCE:
                record["status"] = "inference_cap"
                break
            if clock() - started > WINDOW_SECONDS - REQUEST_RESERVE_SECONDS:
                record["status"] = "window_time_cap"
                break
            state["inference"] += 1
            record["requests"] += 1
            _save(ledger, book)                           # charge before the request leaves
            sent = clock()
            result = adapter.dispatch(request)
            rows.append(_row(n, post, result, round((clock() - sent) * 1000)))
            if result.outcome in HALT_MODEL:
                record["status"] = state["halted"] = f"halted:{result.outcome}:{result.reason}"
                break
            if result.outcome in END_WINDOW:
                record["status"] = f"ended:{result.reason}"
                break
        else:
            record["status"] = "completed"
        return _finish(ledger, book, results, model, window, rows, record)
    finally:
        if adapter is not None:
            adapter.close()


def _row(n, post: SourceRevision, result, latency_ms) -> dict:
    outcome, card, reason = card_outcome(result)
    if card is not None:
        try:
            resolve(card, text=post.text, body_state=post.body_state, truncated=post.truncated)
        except ContractError as error:
            outcome, reason = "invalid_output", error.code
    usage = result.usage
    return {"index": n, "outcome": outcome, "reason": reason, "latency_ms": latency_ms,
            "served_model": result.served_model,
            "usage": None if usage is None else [usage.input_tokens, usage.output_tokens],
            "card": card.model_dump() if card is not None and outcome == "completed" else None}


def _finish(ledger, book, results, model, window, rows, record) -> dict:
    record["ended"] = _iso(datetime.now(timezone.utc))
    _save(ledger, book)
    results.mkdir(exist_ok=True)
    with open(results / f"{model}-w{window}.json", "x", encoding="utf-8") as stream:
        json.dump({"model": ROUTES[model].model, "upstream": ROUTES[model].upstream_name, "window": window,
                   "status": record["status"], "rows": rows}, stream, ensure_ascii=False, indent=1)
    return {"model": model, "window": window, "status": record["status"], "requests": record["requests"],
            "outcomes": _count(r["outcome"] for r in rows)}


# --- Aggregates for the agent; full detail only in the owner's local review page ----

def _count(values) -> dict:
    counts: dict = {}
    for value in values:
        key = "none" if value is None else str(value)
        counts[key] = counts.get(key, 0) + 1
    return dict(sorted(counts.items()))


def _percentile(values, fraction):
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, max(0, round(fraction * len(ordered) + 0.5) - 1))] if ordered else None


def summary(results: Path = RESULTS) -> dict:
    """Non-identifying metrics per model: no text, titles, topics, quotes or post indices."""
    report = {}
    for model in ROUTES:
        rows, statuses = [], []
        for window in WINDOWS:
            path = results / f"{model}-w{window}.json"
            if path.exists():
                data = json.loads(path.read_text(encoding="utf-8"))
                rows += data["rows"]
                statuses.append(data["status"])
        sent = [r for r in rows if "latency_ms" in r]
        valid = [r for r in sent if r["outcome"] == "completed"]
        cards = [r["card"]["card"] for r in valid]
        claims = [c for card in cards for c in card["claims"]]
        report[model] = {
            "windows": statuses, "requests": len(sent),
            "valid": len(valid), "valid_rate": round(len(valid) / len(sent), 3) if sent else None,
            "outcomes": _count(f"{r['outcome']}:{r['reason']}" for r in rows),
            "abstained": sum(c["abstained"] for c in cards),
            "claims_per_card": round(len(claims) / len(cards), 2) if cards else None,
            "claim_labels": _count(c["label"] for c in claims),
            "cited_source_reports": sum(bool(c["citations"]) for c in claims if c["label"] == "source_report"),
            "limitations": _count(x for c in cards for x in c["limitations"]),
            "categories": _count(x for r in valid for x in r["card"]["categorization"]["categories"]),
            "intents": _count(r["card"]["categorization"]["intent"] for r in valid),
            "latency_ms_p50": _percentile([r["latency_ms"] for r in sent], 0.5),
            "latency_ms_p95": _percentile([r["latency_ms"] for r in sent], 0.95),
            "tokens_in": sum(r["usage"][0] for r in sent if r.get("usage")),
            "tokens_out": sum(r["usage"][1] for r in sent if r.get("usage")),
            "served_models": _count(r.get("served_model") for r in sent),
        }
    return report


def review_page(*, root: Path = TMP, export: Path = EXPORT, selection: Path = SELECTION,
                results: Path = RESULTS, out: Path | None = None) -> Path:
    """The owner's local side-by-side page (post text + both models' cards). The agent never reads it."""
    posts = load_posts(read_selection(selection, root=root), export, root=root)
    outputs = {}
    for model in ROUTES:
        for window in WINDOWS:
            path = results / f"{model}-w{window}.json"
            if path.exists():
                for row in json.loads(path.read_text(encoding="utf-8"))["rows"]:
                    outputs.setdefault((row["index"], model), []).append((window, row))
    e = html.escape
    parts = ["<!doctype html><meta charset='utf-8'><title>Canary review</title>",
             "<style>body{font:14px system-ui;margin:16px}td{vertical-align:top;border:1px solid #ccc;padding:6px}"
             "pre{white-space:pre-wrap;margin:0}</style>",
             "<h1>OpenRouter canary review (local, private)</h1><p>Score each card 0–3 for usefulness and clarity; "
             "flag any invented quote, wrong citation, sensitive-profile statement or permission issue (plan 10.5).</p>"
             "<table><tr><th>#</th><th>Post</th>" + "".join(f"<th>{e(m)}</th>" for m in ROUTES) + "</tr>"]
    for n, post in enumerate(posts, 1):
        cells = []
        for model in ROUTES:
            entries = outputs.get((n, model), [])
            cells.append("<td>" + "<hr>".join(
                f"<b>window {w}: {e(r['outcome'])} ({e(str(r.get('reason')))})</b>"
                + (f"<pre>{e(json.dumps(r['card'], ensure_ascii=False, indent=1))}</pre>" if r.get("card") else "")
                for w, r in entries) + "</td>")
        parts.append(f"<tr><td>{n}</td><td><pre>{e(post.text or '(no text)')}</pre></td>{''.join(cells)}</tr>")
    parts.append("</table>")
    out = out or results / "review.html"
    out.write_text("".join(parts), encoding="utf-8")
    return out


def check(*, root: Path = TMP, export: Path = EXPORT, selection: Path = SELECTION) -> dict:
    """Local only, no network: path checks, selection and export parse; aggregates only."""
    envelope = read_export(private_path(export, root=root))
    report = {"export_records": len(envelope.records),
              "export_valid": sum(r.item is not None for r in envelope.records)}
    try:
        posts = load_posts(read_selection(selection, root=root), export, root=root)
    except SafeError as error:
        return {**report, "selection": error.code}
    sizes = []
    for post in posts:
        try:
            sizes.append(card_request(post).input_token_estimate)
        except SafeError:
            sizes.append(None)
    return {**report, "selection": "ok", "selected": len(posts),
            "body_states": _count(p.body_state for p in posts),
            "truncated": sum(p.truncated for p in posts),
            "over_input_bound": sum(s is None or s > MAX_INPUT_TOKENS for s in sizes)}


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        if argv[:1] == ["check"] and len(argv) == 1:
            print(json.dumps(check(), sort_keys=True))
        elif argv[:1] == ["select"] and len(argv) == 1:
            try:
                print(json.dumps({"selected": write_selection()}))
            except FileExistsError:
                print(json.dumps({"error": "selection_exists"}))
                return 1
        elif argv[:1] == ["run"] and len(argv) == 3 and argv[2] in ("1", "2"):
            print(json.dumps(run(argv[1], int(argv[2])), sort_keys=True))
        elif argv[:1] == ["summary"] and len(argv) == 1:
            print(json.dumps(summary(), sort_keys=True, indent=1))
        elif argv[:1] == ["review"] and len(argv) == 1:
            print("review page written to the ignored canary results folder:", review_page().name)
        else:
            print("usage: python -m chitragupta.learning.canary check | select | run {xing|nemotron} {1|2} "
                  "| summary | review")
            return 2
    except SafeError as error:
        print(json.dumps({"error": error.code}))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
