"""Test-only harness for the integrated M5 browser run; never a product entry point.

    python -m tests.integrated_server --api-port 8100 --frontend-port 3200

Creates a private disposable directory, migrates an empty local library database through the explicit
`migrate` command and writes two invented exports beside it: synthetic-620 and a re-import variant with
three edited bodies that become conflicting revisions. It then runs the real `chitragupta serve` path in
this process: verify-only startup, loopback bind, one worker, no access log, a one-time launch token on
stdout. Synthetic data only; nothing is fetched and nothing is written inside the repository.
"""
import argparse
import copy
import json
import os
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from chitragupta.cli import main as cli
from tests.synthetic620 import export_payload

CONFLICT_SUFFIX = "\n\nEdited after export: a synthetic conflicting revision."


def reimport_variant(payload: dict, count: int = 3) -> dict:
    """The same export with `count` text bodies edited, so a second import records conflicts."""
    changed = copy.deepcopy(payload)
    edited = 0
    for row in changed["tweets"]:
        if row["text"] and len(row["text"]) < 400 and "\n" not in row["text"]:
            row["text"] += CONFLICT_SUFFIX
            edited += 1
            if edited == count:
                break
    return changed


class MockSarvam(BaseHTTPRequestHandler):
    """Loopback stand-in for Sarvam's streamed chat completions (test-only, invented answers).

    A question containing "FAIL" gets HTTP 500. Otherwise the answer is streamed in pieces with short pauses
    and states how many earlier questions the request carried, so a browser test can prove follow-ups keep
    their context. Usage is reported like the real API (prompt/completion tokens).
    """
    calls = 0

    def log_message(self, *_args):   # never log request content
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        MockSarvam.calls += 1
        if self.path != "/v1/chat/completions" or self.headers.get("api-subscription-key") != MOCK_KEY:
            self.send_response(401)
            self.end_headers()
            return
        from chitragupta.organize.decide import INSTRUCTIONS as ORGANIZE
        if body["messages"][0]["content"] == ORGANIZE:   # library-map decisions: each post's first choice
            posts = json.loads(body["messages"][1]["content"].split("<posts>\n", 1)[1].split("\n</posts>", 1)[0])
            reply = json.dumps({"decisions": [{"post": p["post"], "topics": p["choices"][:1]} for p in posts]})
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Connection", "close")
            self.end_headers()
            self._event({"choices": [{"index": 0, "delta": {"content": reply}, "finish_reason": None}]})
            self._event({"choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]})
            self._event({"choices": [], "usage": {"prompt_tokens": 1200, "completion_tokens": 90, "total_tokens": 1290,
                                                  "completion_tokens_details": {"reasoning_tokens": 20}}})
            self.wfile.write(b"data: [DONE]\n\n")
            self.wfile.flush()
            return
        from chitragupta.learn.conversations import CONTINUE_INSTRUCTION
        questions = [m["content"] for m in body["messages"] if m["role"] == "user"]
        continuing = questions[-1] == CONTINUE_INSTRUCTION
        asked = questions[-2] if continuing else questions[-1]
        if "FAIL" in questions[-1]:
            self.send_response(500)
            self.end_headers()
            return
        finish = "stop"
        if continuing:   # "LONG": the automatic continuation; "CUT": the owner's Continue
            pieces = ["Part B finishes the long answer." if "LONG" in asked else "…and here is the rest."]
        elif "LONG" in asked:
            pieces, finish = ["Part A starts a long answer. ", "It stops at the per-call limit."], "length"
        elif "CUT" in asked:
            pieces, finish = ["This answer is cut off "], None   # the stream ends with no finish reason
        else:
            earlier = len(questions) - 1
            pieces = [f"Mock answer {MockSarvam.calls}. ", "The post says this is a synthetic example. ",
                      f"Beyond the post: I can see {earlier} earlier question{'s' if earlier != 1 else ''}",
                      f" (last: {questions[-2]})." if earlier else "."]
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Connection", "close")
        self.end_headers()
        for piece in pieces:
            self._event({"choices": [{"index": 0, "delta": {"content": piece}, "finish_reason": None}]})
            time.sleep(PIECE_SECONDS)
        if finish is None:
            return
        self._event({"choices": [{"index": 0, "delta": {}, "finish_reason": finish}]})
        self._event({"choices": [], "usage": {"prompt_tokens": 400, "completion_tokens": 120, "total_tokens": 520,
                                              "completion_tokens_details": {"reasoning_tokens": 30}}})
        self.wfile.write(b"data: [DONE]\n\n")
        self.wfile.flush()

    def _event(self, data):
        self.wfile.write(f"data: {json.dumps(data)}\n\n".encode())
        self.wfile.flush()


MOCK_KEY = "sk_e2e_invented_key_not_a_secret"
PIECE_SECONDS = 0.15   # pause between streamed pieces; a restart check slows it to kill the server mid-answer


def start_mock_sarvam(root: Path):
    """Learn talks to the loopback mock with an invented key; the owner's real key file is never read."""
    import chitragupta.learn.runner as runner
    import chitragupta.learn.sarvam as sarvam
    server = ThreadingHTTPServer(("127.0.0.1", 0), MockSarvam)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    keys = root / "e2e-ai-keys.local"
    keys.write_text(f"SARVAM_API_KEY={MOCK_KEY}\nSARVAM_DATA_RETENTION=none\n", encoding="utf-8")
    sarvam.BASE_URL = f"http://127.0.0.1:{server.server_address[1]}/v1"
    runner.AI_ENV = keys


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="integrated_server")
    parser.add_argument("--api-port", type=int, required=True)
    parser.add_argument("--frontend-port", type=int, required=True)
    args = parser.parse_args(argv)
    root = Path(tempfile.mkdtemp(prefix="chitragupta-e2e-"))
    if os.name == "nt":
        from chitragupta.windows_security import protect_private_path
        protect_private_path(root)
    database = root / "library.sqlite3"
    payload = export_payload()
    (root / "synthetic-620.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    (root / "synthetic-620-reimport.json").write_text(json.dumps(reimport_variant(payload), ensure_ascii=False), encoding="utf-8")
    if cli(["migrate", "--database", str(database)]) != 0:
        return 2
    print(f"E2E directory: {root}", flush=True)
    start_mock_sarvam(root)
    # Phase 3: the explicit offline fake provider lets 70-learning set a policy; no provider is ever contacted.
    return cli(["serve", "--database", str(database), "--port", str(args.api_port),
                "--frontend-port", str(args.frontend_port), "--learning-provider", "fake"])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
