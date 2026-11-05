"""Broker side of isolated extraction (plan M5 "isolated HTML extraction", E4).

Untrusted page bytes are parsed only inside an isolated worker; nothing third-party touches them:

- Windows: a fresh zero-capability AppContainer (``learning.isolation``) running ``extract_worker.py`` from a
  hash-verified standard-library image.
- Linux x86-64 (the Docker image): a separate interpreter (``sandbox_linux.py``) that locks itself down with
  resource limits and a seccomp filter (no network, exec, process control or file writes) before it reads the
  page, and must prove those refusals in its output.

Anywhere else, and on any isolation failure, timeout, oversize or malformed output, extraction is a fixed
refusal, never a fallback to in-process parsing.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from ..contracts import SafeError
from . import fetch

EXTRACTOR = "chitragupta-stdlib-html"
EXTRACTOR_VERSION = "2"           # 2: <head> ends implicitly (pages that omit </head> keep their text)
WORKER = Path(__file__).with_name("extract_worker.py")


@dataclass(frozen=True)
class Extract:
    title: str
    text: str
    truncated: bool
    skipped: int
    digest: str              # SHA-256 of the extracted text (what is cited), not of the page
    extractor: str = EXTRACTOR
    extractor_version: str = EXTRACTOR_VERSION


charset_of = fetch.charset_of


def _isolated(request: bytes) -> bytes:
    from ..learning.isolation import (AppContainer, IsolationUnavailable, Limits, TokenEvidence, _LOW_INTEGRITY,
                                      create_runtime_image, create_scratch, run_worker)
    from uuid import uuid4
    base = Path(tempfile.mkdtemp()).resolve()
    limits = Limits(wall_seconds=30.0, cpu_seconds=20.0, max_request_bytes=fetch.MAX_BYTES + 1024,
                    max_response_bytes=1024 * 1024)
    try:
        with AppContainer("chitragupta.extract." + uuid4().hex[:16]) as container:
            image = create_runtime_image(base / "image", container, {"extract.py": WORKER})
            run = run_worker(image, "extract.py", request, container=container,
                             scratch=create_scratch(base / "scratch", container), limits=limits)
    except IsolationUnavailable:
        raise SafeError("isolation_unavailable") from None
    except OSError:
        raise SafeError("isolation_unavailable") from None
    finally:
        shutil.rmtree(base, ignore_errors=True)
    if run.token != TokenEvidence(True, 0, _LOW_INTEGRITY):
        raise SafeError("isolation_unavailable")
    if run.timed_out or run.oversized or run.exit_code != 0:
        raise SafeError("extraction_failed")
    return run.stdout


LINUX_WORKER = Path(__file__).with_name("sandbox_linux.py")
LINUX_PROOF = {"seccomp": 2, "no_new_privs": 1, "network_denied": True, "write_denied": True}
MAX_OUTPUT = 4 * 1024 * 1024              # the worker's own file-size limit bounds its output too


def _isolated_linux(request: bytes) -> bytes:
    """Run the self-sandboxing worker; its stdin/stdout are anonymous temporary files (no pipe deadlock, and
    the worker's file-size limit caps what it can return)."""
    import os
    import subprocess
    import sys
    with tempfile.TemporaryFile() as stdin, tempfile.TemporaryFile() as stdout:
        stdin.write(request)
        stdin.seek(0)
        try:
            run = subprocess.run([sys.executable, "-I", "-S", "-B", str(LINUX_WORKER)], stdin=stdin, stdout=stdout,
                                 stderr=subprocess.DEVNULL, env={"LC_ALL": "C.UTF-8"}, cwd="/", close_fds=True,
                                 timeout=30)
        except subprocess.TimeoutExpired:
            raise SafeError("extraction_failed") from None
        except OSError:
            raise SafeError("isolation_unavailable") from None
        if run.returncode == 3:
            raise SafeError("isolation_unavailable")         # the sandbox could not be established
        if run.returncode != 0 or os.fstat(stdout.fileno()).st_size > MAX_OUTPUT:
            raise SafeError("extraction_failed")
        stdout.seek(0)
        output = stdout.read()
    try:
        value = json.loads(output.decode("utf-8"))
        proof = value.pop("sandbox")
    except (ValueError, KeyError, TypeError, UnicodeDecodeError, AttributeError):
        raise SafeError("extraction_failed") from None
    if proof != LINUX_PROOF:
        raise SafeError("isolation_unavailable")
    return json.dumps(value, ensure_ascii=False).encode("utf-8")


def default_runner():
    """The isolated worker for this platform, or a runner that always refuses."""
    import platform
    import sys
    if sys.platform == "win32":
        return _isolated
    if sys.platform == "linux" and platform.machine() in ("x86_64", "AMD64"):
        return _isolated_linux

    def unavailable(_request: bytes) -> bytes:
        raise SafeError("isolation_unavailable")
    return unavailable


def extract(body: bytes, content_type: str, charset: str | None = None, *, runner=None) -> Extract:
    runner = runner or default_runner()
    if content_type not in fetch.ALLOWED_TYPES or not isinstance(body, bytes) or len(body) > fetch.MAX_BYTES:
        raise SafeError("extraction_failed")
    header = json.dumps({"content_type": content_type, "charset": charset}).encode() + b"\n"
    try:
        value = json.loads(runner(header + body).decode("utf-8"))
        title, text = value["title"], value["text"]
        truncated, skipped = value["truncated"], value["skipped"]
        if not (isinstance(title, str) and isinstance(text, str) and type(truncated) is bool
                and type(skipped) is int and len(title) <= 300 and len(text) <= 200_000):
            raise ValueError
    except (ValueError, KeyError, TypeError, UnicodeDecodeError):
        raise SafeError("extraction_failed") from None
    return Extract(title, text, truncated, skipped, hashlib.sha256(text.encode("utf-8")).hexdigest())
