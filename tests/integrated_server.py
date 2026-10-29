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
    # Phase 3: the explicit offline fake provider lets 70-learning set a policy; no provider is ever contacted.
    return cli(["serve", "--database", str(database), "--port", str(args.api_port),
                "--frontend-port", str(args.frontend_port), "--learning-provider", "fake"])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
