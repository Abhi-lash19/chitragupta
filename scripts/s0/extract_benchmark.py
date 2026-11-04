"""S0: extraction quality on the R3 public sources (networked development check; never part of the offline suite).

    python scripts/s0/extract_benchmark.py fetch    # GET each R3 URL once (app fetcher; PDFs via capped HTTPX) into tmp/s0/pages
    python scripts/s0/extract_benchmark.py score    # run the extractors in-process on the saved bodies and score them

Metrics per extractor (all on the R3 pages, which are public documentation, specifications and papers):
- quote recall: R3 claim quotes found word for word (the app's whitespace-tolerant `_find_quote`) in the text;
- main coverage: share of paragraphs inside <main>/<article> (>= 40 characters) present in the text;
- boilerplate leak: share of <nav>/<header>/<footer>/<aside> lines (>= 25 characters) present in the text;
- code kept: share of <pre> blocks whose first 60 characters are present.
Quality is measured in-process on the host: the S0 sandbox probes separately prove each extractor runs isolated.
"""
from html.parser import HTMLParser
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
TMP = ROOT / "tmp" / "s0"
PAGES = TMP / "pages"
R3 = ROOT / "tests" / "eval" / "r3_research.json"


def norm(text: str) -> str:
    return " ".join(text.split())


def fetch_all():
    import httpx
    from chitragupta.research import fetch
    PAGES.mkdir(parents=True, exist_ok=True)
    sources = {s["url"]: s for q in json.loads(R3.read_text(encoding="utf-8"))["questions"] for s in q["sources"]}
    log = []
    for url, source in sources.items():
        key = hashlib.sha256(url.encode()).hexdigest()[:16]
        if source["kind"] == "pdf":
            try:
                with httpx.Client(follow_redirects=True, timeout=30, trust_env=False) as client:
                    response = client.get(url, headers={"User-Agent": fetch.USER_AGENT})
                ok = response.status_code == 200 and len(response.content) <= 20 * 2**20
                entry = {"url": url, "outcome": "completed" if ok else f"http_{response.status_code}",
                         "content_type": response.headers.get("content-type", "").split(";")[0], "bytes": len(response.content),
                         "app_fetcher": "refused: unsupported_content (PDF)"}
                if ok:
                    (PAGES / f"{key}.bin").write_bytes(response.content)
            except httpx.HTTPError as error:
                entry = {"url": url, "outcome": "failed", "detail": type(error).__name__}
        else:
            current, hops, result = url, 0, None
            while hops <= 3:
                try:
                    result = fetch.fetch(current)
                except Exception as error:      # SafeError from target/address validation
                    result = None
                    entry = {"url": url, "outcome": "refused", "reason": getattr(error, "code", type(error).__name__)}
                    break
                if result.outcome == "redirect" and result.redirect_to:
                    current, hops = result.redirect_to, hops + 1
                    continue
                break
            if result is not None:
                entry = {"url": url, "outcome": result.outcome, "reason": result.reason, "redirects": hops,
                         "content_type": result.content_type, "bytes": len(result.body)}
                if result.outcome == "completed":
                    (PAGES / f"{key}.bin").write_bytes(result.body)
                    entry["charset"] = result.charset
        entry["key"], entry["kind"] = key, source["kind"]
        log.append(entry)
        print(json.dumps({k: entry.get(k) for k in ("outcome", "reason", "redirects", "content_type", "bytes")}), url[:70])
        time.sleep(0.5)
    (TMP / "pages.json").write_text(json.dumps(log, indent=1), encoding="utf-8")


class Regions(HTMLParser):
    """Collect text lines inside boilerplate containers, main-content blocks and <pre> blocks."""
    BOILER = {"nav", "header", "footer", "aside"}
    MAIN = {"main", "article"}
    BLOCK = {"p", "li", "pre", "h1", "h2", "h3", "h4", "td", "dd", "blockquote"}
    SKIP = {"script", "style", "noscript", "template", "svg"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack, self.boiler, self.main, self.pre = [], [], [], []
        self.buffer = None
        self.depth_skip = 0

    def _in(self, names):
        return any(tag in names for tag in self.stack)

    def handle_starttag(self, tag, attrs):
        if tag in ("br", "img", "hr", "meta", "link", "input", "wbr", "source"):
            return
        role = dict(attrs).get("role")
        self.stack.append("nav" if role in ("navigation", "banner", "contentinfo") else tag)
        if tag in self.SKIP:
            self.depth_skip += 1
        if tag in self.BLOCK and self.buffer is None:
            self.buffer = [tag, []]

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.depth_skip:
            self.depth_skip -= 1
        if self.buffer is not None and tag == self.buffer[0]:
            text = norm("".join(self.buffer[1]))
            if self._in(self.BOILER) and len(text) >= 25:
                self.boiler.append(text)
            elif self._in(self.MAIN) and len(text) >= 40:
                self.main.append(text)
            if tag == "pre" and len(text) >= 20 and not self._in(self.BOILER):
                self.pre.append(text[:60])
            self.buffer = None
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i] == tag or (tag in ("nav",) and self.stack[i] == "nav"):
                del self.stack[i:]
                break

    def handle_data(self, data):
        if self.buffer is not None and not self.depth_skip:
            self.buffer[1].append(data)


def extractors():
    sys.path.insert(0, str(TMP / "win-site"))
    import io
    import lxml.html
    import pypdf
    from readability import Document
    import trafilatura
    from chitragupta.research import extract_worker

    def readability(body, _ct, charset):
        summary = Document(body.decode(charset or "utf-8", "replace")).summary(html_partial=True)
        return lxml.html.fromstring(summary).text_content() if summary.strip() else ""

    def traf(fast, recall=False):
        return lambda body, _ct, charset: trafilatura.extract(body.decode(charset or "utf-8", "replace"), fast=fast,
                                                             favor_recall=recall, include_comments=False,
                                                             include_tables=True, deduplicate=False) or ""
    html = {"stdlib": lambda b, ct, cs: extract_worker.extract(b, ct, cs)["text"], "trafilatura": traf(False),
            "trafilatura_fast": traf(True), "trafilatura_recall": traf(False, True), "readability": readability}
    pdf = {"pypdf": lambda b, _ct, _cs: "\n".join(p.extract_text() or "" for p in pypdf.PdfReader(io.BytesIO(b)).pages)}
    return html, pdf


def score():
    from chitragupta.research.assist import _find_quote
    log = json.loads((TMP / "pages.json").read_text(encoding="utf-8"))
    claims = {}
    for q in json.loads(R3.read_text(encoding="utf-8"))["questions"]:
        for c in q["claims"]:
            claims.setdefault(c["source"], []).append(c["quote"])
    html, pdf = extractors()
    totals, rows = {}, []
    for entry in log:
        path = PAGES / f"{entry['key']}.bin"
        if entry.get("outcome") != "completed" or not path.exists():
            continue
        body = path.read_bytes()
        is_pdf = entry["kind"] == "pdf"
        regions = Regions()
        if not is_pdf and entry.get("content_type") == "text/html":
            regions.feed(body.decode(entry.get("charset") or "utf-8", "replace"))
        for name, function in (pdf if is_pdf else html).items():
            started = time.perf_counter()
            try:
                text = function(body, entry.get("content_type") or "text/html", entry.get("charset"))
            except Exception as error:
                text = ""
                print("error", name, entry["url"][:60], type(error).__name__)
            ms = (time.perf_counter() - started) * 1000
            flat = norm(text)
            t = totals.setdefault(name, {"pages": 0, "empty": 0, "quotes": 0, "quotes_found": 0, "main": 0,
                                         "main_found": 0, "boiler": 0, "boiler_found": 0, "pre": 0, "pre_found": 0,
                                         "ms": []})
            t["pages"] += 1
            t["empty"] += not flat
            t["ms"].append(ms)
            for quote in claims.get(entry["url"], []):
                t["quotes"] += 1
                t["quotes_found"] += _find_quote(text, quote) is not None
            t["main"] += len(regions.main)
            t["main_found"] += sum(line in flat for line in regions.main)
            t["boiler"] += len(regions.boiler)
            t["boiler_found"] += sum(line in flat for line in regions.boiler)
            t["pre"] += len(regions.pre)
            t["pre_found"] += sum(norm(p) in flat for p in regions.pre)
            rows.append({"url": entry["url"], "extractor": name, "chars": len(text), "ms": round(ms, 1)})
    summary = {}
    for name, t in totals.items():
        ms = sorted(t["ms"])
        summary[name] = {"pages": t["pages"], "empty": t["empty"],
                         "quote_recall": f"{t['quotes_found']}/{t['quotes']}",
                         "main_coverage": round(t["main_found"] / t["main"], 3) if t["main"] else None,
                         "boilerplate_leak": round(t["boiler_found"] / t["boiler"], 3) if t["boiler"] else None,
                         "code_kept": round(t["pre_found"] / t["pre"], 3) if t["pre"] else None,
                         "ms_p50": round(ms[len(ms) // 2], 1), "ms_max": round(ms[-1], 1)}
    (TMP / "extract-benchmark.json").write_text(json.dumps({"summary": summary, "rows": rows}, indent=1), encoding="utf-8")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    {"fetch": fetch_all, "score": score}[sys.argv[1]]()
