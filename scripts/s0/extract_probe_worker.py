"""S0 probe: can candidate extractors run inside Chitragupta's extraction sandboxes? (Not used by the app.)

Runs as the isolated worker itself: inside the Linux seccomp sandbox (Docker, ``python -I -S -B``) or the
Windows zero-capability AppContainer. Input on stdin: one JSON object
``{"site": <dir with third-party packages or null>, "sandbox": <path to sandbox_linux.py or null>,
"pages": [{"name", "content_type", "body_b64"}]}``. Output: one JSON line with, per page and extractor,
success, duration, text length and SHA-256, plus what happened after the sandbox was armed: modules imported
afterwards, and audited write-opens, sockets and process creation. Pages are invented by the S0 runner.

Mirrors ``research/sandbox_linux.py``: everything is imported and warmed up before the filter is installed.
"""
import base64
import hashlib
import importlib.util
import json
import sys
import time

request = json.loads(sys.stdin.buffer.read().decode("utf-8"))
if request.get("site"):
    sys.path.insert(0, request["site"])

loaded, errors = {}, {}
for name in ("lxml.html", "trafilatura", "readability", "pypdf"):
    try:
        __import__(name)
        loaded[name] = True
    except Exception as error:      # record, keep probing the others
        loaded[name] = False
        errors[name] = type(error).__name__ + ": " + str(error)[:200]

import io  # noqa: E402  (stdlib, before arming)

_spec = importlib.util.spec_from_file_location("extract_worker_s0", request["worker"])
stdlib_worker = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(stdlib_worker)


def run_trafilatura(body, fast):
    import trafilatura
    text = trafilatura.extract(body.decode("utf-8", "replace"), fast=fast, with_metadata=False,
                               include_comments=False, include_tables=True, deduplicate=False)
    return text or ""


def run_readability(body):
    from readability import Document
    import lxml.html
    summary = Document(body.decode("utf-8", "replace")).summary(html_partial=True)
    return lxml.html.fromstring(summary).text_content() if summary.strip() else ""


def run_pypdf(body):
    import pypdf
    reader = pypdf.PdfReader(io.BytesIO(body))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def extractors(page):
    if page["content_type"] == "application/pdf":
        return {"pypdf": lambda b: run_pypdf(b)} if loaded.get("pypdf") else {}
    out = {"stdlib": lambda b: stdlib_worker.extract(b, page["content_type"], "utf-8")["text"]}
    if loaded.get("trafilatura"):
        out["trafilatura"] = lambda b: run_trafilatura(b, False)       # with readability/justext fallbacks
        out["trafilatura_fast"] = lambda b: run_trafilatura(b, True)   # main algorithm only
    if loaded.get("readability"):
        out["readability"] = run_readability
    only = request.get("only")
    return {k: v for k, v in out.items() if not only or k in only}


pages = [dict(p, body=base64.b64decode(p["body_b64"])) for p in request["pages"]]
if loaded.get("trafilatura") and request.get("preload_stoplists", True):
    # justext lists its stoplist directory lazily; the seccomp filter refuses directory opens, so load it now.
    from trafilatura.external import jt_stoplist_init
    jt_stoplist_init()
# Warm-up before arming: the first (small, invented) page through every extractor loads lazy modules and data.
for page in pages[:1]:
    for function in extractors(page).values():
        try:
            function(page["body"])
        except Exception:
            pass

armed = {"value": False}
events = []


def audit(event, args):
    if not armed["value"]:
        return
    if event == "open":
        mode = args[1] if len(args) > 1 else None
        flags = args[2] if len(args) > 2 else 0
        writing = (isinstance(mode, str) and any(c in mode for c in "wax+")) or (isinstance(flags, int) and flags & 0o3)
        if writing:
            events.append(["write_open", str(args[0])[-80:]])
    elif event.startswith("socket.") or event in ("subprocess.Popen", "os.system", "os.exec", "os.posix_spawn",
                                                  "os.fork", "ctypes.dlopen"):
        events.append([event, str(args[:1])[:80]])
    elif event == "import":
        pass


sys.addaudithook(audit)
proof = None
if request.get("sandbox"):
    _sb = importlib.util.spec_from_file_location("sandbox_linux_s0", request["sandbox"])
    sandbox = importlib.util.module_from_spec(_sb)
    _sb.loader.exec_module(sandbox)
    before_modules = set(sys.modules)
    try:
        sandbox.install()
        proof = sandbox.evidence()
    except OSError as error:
        print(json.dumps({"error": "sandbox_install_failed", "detail": str(error)}))
        sys.exit(3)
else:
    before_modules = set(sys.modules)
armed["value"] = True
proof_events = len(events)          # the evidence() probes themselves are expected refusals

results = []
for page in pages:
    for name, function in extractors(page).items():
        started = time.perf_counter()
        try:
            text = function(page["body"])
            results.append({"page": page["name"], "extractor": name, "ok": True, "chars": len(text),
                            "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest()[:16],
                            "ms": round((time.perf_counter() - started) * 1000, 1)})
        except BaseException as error:  # noqa: BLE001 - every failure is evidence
            results.append({"page": page["name"], "extractor": name, "ok": False,
                            "error": type(error).__name__ + ": " + str(error)[:160],
                            "ms": round((time.perf_counter() - started) * 1000, 1)})

peak = None
try:
    import resource  # already imported by sandbox_linux on Linux
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024     # KiB on Linux -> MiB
except Exception:
    pass
print(json.dumps({"python": sys.version.split()[0], "platform": sys.platform, "loaded": loaded, "import_errors": errors,
                  "sandbox": proof, "post_arm_new_modules": sorted(set(sys.modules) - before_modules)[:40],
                  "post_arm_events": events[proof_events:][:40], "peak_rss_mib": peak, "results": results}))
