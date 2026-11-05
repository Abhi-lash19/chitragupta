"""Test-only harness for the integrated M5 browser run; never a product entry point.

    python -m tests.integrated_server --api-port 8100 --frontend-port 3200

Creates a private disposable directory, migrates an empty local library database through the explicit
`migrate` command and writes two invented exports beside it: synthetic-620 and a re-import variant with
three edited bodies that become conflicting revisions. It then runs the real `chitragupta serve` path in
this process: verify-only startup, loopback bind, one worker, no access log, a one-time launch token on
stdout. Synthetic data only; nothing is fetched and nothing is written inside the repository. Sarvam and
GitHub are loopback stand-ins with invented keys; the owner's key and token files are never read.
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
    """Loopback stand-in for Sarvam's streamed chat completions and Prism (test-only, invented answers).

    A question containing "FAIL" gets HTTP 500. Otherwise the answer is streamed in pieces with short pauses
    and states how many earlier questions the request carried, so a browser test can prove follow-ups keep
    their context. Usage is reported like the real API (prompt/completion tokens).
    """
    calls = 0

    def log_message(self, *_args):   # never log request content
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/v2/systemone" and self.headers.get("api-subscription-key") == MOCK_KEY:
            # Prism (relevance and other typed questions): every candidate judged unrelated, so answers stay
            # context-free and deterministic; the saved-context path itself is covered by the Python suites.
            reply = {"answers": {key: {"type": "noul", "noul": 0.04} for key in body["questions"]},
                     "usage": {"input_tokens": 300, "output_tokens": 0}}
            data = json.dumps(reply).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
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
    keys.write_text(f"SARVAM_API_KEY={MOCK_KEY}\nSARVAM_DATA_RETENTION=none\nSARVAM_TRAINING=opted_out\n", encoding="utf-8")
    sarvam.BASE_URL = f"http://127.0.0.1:{server.server_address[1]}/v1"
    runner.AI_ENV = keys


MOCK_GITHUB_TOKEN = "ghp_e2e_invented_token_not_a_secret"
MOCK_COMMIT = "e2e0000000000000000000000000000000000e2e"
MOCK_REPOS = [   # invented repositories (loopback only); the second has no README
    {"id": 7001, "name": "planloop", "description": "Agents that plan and call tools in a loop", "topics": ["agents", "llm"],
     "language": "Python", "readme": "# planloop\n\nAn invented agent framework: a planner calls tools and retries failed steps.",
     "files": {"src/planloop/planner.py": "def plan(goal):\n    \"\"\"Split a goal into steps.\"\"\"\n    return [goal]\n",
               "pyproject.toml": "[project]\nname = \"planloop\"\n"}},
    {"id": 7002, "name": "shipit", "description": "Deploy containers to Kubernetes with one command", "topics": ["kubernetes"],
     "language": "Go", "readme": None, "files": {}},
    {"id": 7003, "name": "sqltune", "description": "Index advice for PostgreSQL queries", "topics": ["postgres", "database"],
     "language": "Rust", "readme": "# sqltune\n\nSuggests PostgreSQL indexes from slow query logs.", "files": {}},
]


class MockGitHub(BaseHTTPRequestHandler):
    """Loopback stand-in for api.github.com (test-only, invented repositories): stars, READMEs with ETags,
    commits, trees and file contents, so the browser can exercise sync, README display and repository Learn."""
    base = ""

    def log_message(self, *_args):
        pass

    def _json(self, status, payload, headers=()):
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("x-ratelimit-remaining", "4999")
        self.send_header("x-ratelimit-reset", "1893456000")
        for name, value in headers:
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        import base64
        import hashlib
        from urllib.parse import unquote, urlparse
        if self.headers.get("Authorization") != "Bearer " + MOCK_GITHUB_TOKEN:
            return self._json(401, {"message": "Bad credentials"})
        path = unquote(urlparse(self.path).path)
        if path == "/user/starred":
            return self._json(200, [{"starred_at": f"2026-10-0{3 - i}T08:00:00Z", "repo": {
                "id": r["id"], "name": r["name"], "full_name": f"e2e-octo/{r['name']}", "owner": {"login": "e2e-octo"},
                "html_url": f"https://github.com/e2e-octo/{r['name']}", "description": r["description"],
                "homepage": None, "language": r["language"], "topics": r["topics"], "license": {"spdx_id": "MIT"},
                "archived": False, "fork": False, "default_branch": "main", "private": False,
                "created_at": "2025-01-01T00:00:00Z", "pushed_at": "2026-09-01T00:00:00Z",
                "stargazers_count": 42, "forks_count": 3}} for i, r in enumerate(MOCK_REPOS)])
        parts = path.split("/")
        repo = next((r for r in MOCK_REPOS if parts[2:4] == ["e2e-octo", r["name"]]), None)
        if repo is None:
            return self._json(404, {"message": "Not Found"})
        if parts[4:5] == ["readme"]:
            if repo["readme"] is None:
                return self._json(404, {"message": "Not Found"})
            sha = hashlib.sha1(repo["readme"].encode()).hexdigest()
            if self.headers.get("If-None-Match") == f'"{sha}"':
                self.send_response(304)
                self.end_headers()
                return None
            return self._json(200, {"path": "README.md", "sha": sha, "encoding": "base64",
                                    "content": base64.b64encode(repo["readme"].encode()).decode()},
                              headers=[("ETag", f'"{sha}"')])
        if parts[4:5] == ["commits"]:
            body = MOCK_COMMIT.encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return None
        if parts[4:6] == ["git", "trees"]:
            return self._json(200, {"truncated": False, "tree": [{"path": p, "type": "blob", "size": len(t)}
                                                                 for p, t in repo["files"].items()]})
        if parts[4:5] == ["contents"]:
            text = repo["files"].get("/".join(parts[5:]))
            if text is None:
                return self._json(404, {"message": "Not Found"})
            return self._json(200, {"type": "file", "path": "/".join(parts[5:]), "size": len(text), "encoding": "base64",
                                    "sha": hashlib.sha1(text.encode()).hexdigest(),
                                    "content": base64.b64encode(text.encode()).decode()})
        return self._json(404, {"message": "Not Found"})


def start_mock_github(root: Path):
    """GitHub Stars talks to the loopback mock with an invented token; the owner's real token file is never read."""
    import chitragupta.github.client as client
    import chitragupta.github.sync as sync
    server = ThreadingHTTPServer(("127.0.0.1", 0), MockGitHub)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    token = root / "e2e-github-token.local"
    token.write_text(f"GITHUB_STARS_TOKEN={MOCK_GITHUB_TOKEN}\n", encoding="utf-8")
    client.API = sync.API = f"http://127.0.0.1:{server.server_address[1]}"
    sync.TOKEN_ENV = token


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
    start_mock_github(root)
    # Phase 3: the explicit offline fake provider lets 70-learning set a policy; no provider is ever contacted.
    return cli(["serve", "--database", str(database), "--port", str(args.api_port),
                "--frontend-port", str(args.frontend_port), "--learning-provider", "fake"])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
