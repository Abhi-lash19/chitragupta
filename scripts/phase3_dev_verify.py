"""Thin entrypoint for the one-shot Dev verification ``phase3-final-synthetic-v1`` (plan 10.3 / D-70).

Prints only the aggregate receipt (no endpoint, token or row content).

    .venv\\Scripts\\python.exe scripts\\phase3_dev_verify.py
"""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from chitragupta.contracts import SafeError  # noqa: E402
from chitragupta.phase3_dev_verification import run_verification  # noqa: E402

if __name__ == "__main__":
    try:
        report = run_verification()
    except SafeError as error:
        print(json.dumps({"error": error.code}))
        raise SystemExit(1)
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["status"] == "PASS" else 1)
