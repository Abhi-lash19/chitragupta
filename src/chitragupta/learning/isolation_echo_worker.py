"""Isolation preflight worker: echo one bounded nonce (standard library only, runs in the AppContainer)."""
import json
import sys

message = json.loads(sys.stdin.buffer.readline(4096))
sys.stdout.buffer.write((json.dumps({"nonce": str(message["nonce"])[:64]}) + "\n").encode())  # binary: no CRLF
