"""S0: run the extractor probe inside the real sandboxes with invented pages (no network, no app data).

    python scripts/s0/extract_probe.py windows   # zero-capability AppContainer, packages copied into the image
    python scripts/s0/extract_probe.py request   # write tmp/s0/probe-request.json for the Docker (Linux) run

The Linux run is started by the operator with the backend image, the network disabled and the probe packages
mounted read-only (see docs/learn-research-ask-plan.md, S0 results). Output: JSON on stdout.
"""
import base64
import json
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
TMP = ROOT / "tmp" / "s0"
WORKER = Path(__file__).with_name("extract_probe_worker.py")


def _pdf(text: str) -> bytes:
    """A minimal one-page PDF with one line of text and a correct cross-reference table."""
    stream = f"BT /F1 18 Tf 72 720 Td ({text}) Tj ET".encode("latin-1")
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
               b"/Resources << /Font << /F1 5 0 R >> >> >>",
               b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


ARTICLE = """<!doctype html><html><head><title>Invented article: tiny caches</title>
<meta property="article:published_time" content="2026-10-01T09:00:00Z"><script>var tracker = 1;</script></head>
<body><header><nav><a href="/">Home</a> <a href="/blog">Blog</a> <a href="/about">About us</a></nav></header>
<main><article><h1>Why the invented cache is small</h1>
<p>The invented cache keeps only the most recent forty entries, which keeps memory flat on small machines.</p>
<p>Each entry stores a key, a value and a timestamp, and old entries are evicted when the limit is reached.</p>
<pre><code>cache = TinyCache(limit=40)
cache.put("alpha", 1)</code></pre>
<table><tr><th>Limit</th><th>Memory</th></tr><tr><td>40</td><td>2 KB</td></tr></table>
<p>In practice the limit of forty entries was enough for every invented workload we measured.</p>
</article></main><aside>Subscribe to our invented newsletter for weekly tips.</aside>
<footer>Copyright 2026 Invented Example Ltd. All rights reserved. Privacy policy. Terms.</footer></body></html>"""

DOCS = """<!doctype html><html><head><title>Invented docs: configuration</title></head><body>
<div class="sidebar"><ul><li><a href="/a">Install</a></li><li><a href="/b">Configure</a></li><li><a href="/c">FAQ</a></li></ul></div>
<div class="content"><h1>Configuration</h1><p>Set the invented option timeout_seconds to bound every request.</p>
<h2>Defaults</h2><p>The default timeout is thirty seconds and it can be lowered to one second.</p>
<pre>timeout_seconds = 30</pre></div><div class="footer">Edit this page on an invented host.</div></body></html>"""

LARGE = "<html><body><main>" + "".join(
    f"<p>Invented paragraph number {i} repeats a calm sentence about measuring extraction speed.</p>"
    for i in range(16000)) + "</main></body></html>"

HOSTILE = "<html><body>" + "<div>" * 3000 + "deep text" + "</div>" * 3000 + \
          "<p title='" + "x" * 200000 + "'>attribute bomb</p><p>unclosed <b><i>tags & stray < signs" + "</body>"


def pages() -> list[dict]:
    raw = [("article", "text/html", ARTICLE.encode()), ("docs", "text/html", DOCS.encode()),
           ("large", "text/html", LARGE.encode()), ("hostile", "text/html", HOSTILE.encode()),
           ("text", "text/plain", b"Invented plain text line one.\nLine two."),
           ("pdf", "application/pdf", _pdf("Invented PDF text about tiny caches"))]
    return [{"name": n, "content_type": t, "body_b64": base64.b64encode(b).decode()} for n, t, b in raw]


def write_request():
    """One request per page, as production runs one worker process per page (each with its own 20 s CPU limit).
    The warm-up page (the article) precedes the page under test so lazy data loads happen before arming."""
    TMP.mkdir(parents=True, exist_ok=True)
    every = pages()
    common = {"site": "/s0site", "sandbox": "/opt/chitragupta/src/chitragupta/research/sandbox_linux.py",
              "worker": "/opt/chitragupta/src/chitragupta/research/extract_worker.py"}
    for page in every:
        request = dict(common, pages=[every[0], page] if page["name"] != "article" else [page])
        (TMP / f"probe-request-{page['name']}.json").write_text(json.dumps(request), encoding="utf-8")
        print(TMP / f"probe-request-{page['name']}.json")
    large = next(p for p in every if p["name"] == "large")
    for name in ("stdlib", "trafilatura", "trafilatura_fast", "readability"):    # one extractor per process
        request = dict(common, pages=[every[0], large], only=[name])
        (TMP / f"probe-request-large-{name}.json").write_text(json.dumps(request), encoding="utf-8")


def windows():
    sys.path.insert(0, str(ROOT / "src"))
    from chitragupta.learning.isolation import (AppContainer, Limits, create_runtime_image, create_scratch,
                                                run_worker)
    from uuid import uuid4
    site = TMP / "win-site"
    base = Path(tempfile.mkdtemp()).resolve()
    try:
        with AppContainer("chitragupta.s0probe." + uuid4().hex[:12]) as container:
            image = create_runtime_image(base / "image", container, {"probe.py": WORKER,
                                         "extract_worker.py": ROOT / "src" / "chitragupta" / "research" / "extract_worker.py"})
            shutil.copytree(site, image.root / "site")      # inherits the image's read/execute-only ACL
            request = {"site": str(image.root / "site"), "sandbox": None,
                       "worker": str(image.root / "app" / "extract_worker.py"), "pages": pages()}
            limits = Limits(wall_seconds=120.0, cpu_seconds=60.0, memory_bytes=512 * 2**20,
                            max_request_bytes=4 * 2**20, max_response_bytes=2 * 2**20)
            run = run_worker(image, "probe.py", json.dumps(request).encode(), container=container,
                             scratch=create_scratch(base / "scratch", container), limits=limits)
    finally:
        shutil.rmtree(base, ignore_errors=True)
    print(json.dumps({"exit_code": run.exit_code, "timed_out": run.timed_out, "oversized": run.oversized,
                      "elapsed_s": round(run.elapsed, 2), "token": str(run.token),
                      "stderr_tail": run.stderr.decode("utf-8", "replace")[-600:]}))
    print(run.stdout.decode("utf-8", "replace"))


if __name__ == "__main__":
    {"windows": windows, "request": write_request}[sys.argv[1]]()
