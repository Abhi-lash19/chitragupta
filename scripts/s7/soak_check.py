"""S7 soak: mixed synthetic load on the real app for a fixed time, watching memory, threads and spend holds.

    python scripts/s7/soak_check.py [--minutes 30]     # prints JSON samples and a summary; ₹0

Offline: Sarvam and Prism are invented loopback stand-ins (``live_check.dry_run``), research fetches are refused,
and the content is the invented R1 library (300 items) indexed by the real local model. Each cycle asks a Learn
question, an Ask question (alternating answerable and "nothing saved"), runs a Home search and types one item's
connections. Plan S7 asks for 2 hours with backend peak ≤ 1.0 GiB; the run length used is reported as is.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).parent))

import live_check  # noqa: E402
import memory_check  # noqa: E402

CYCLE_SECONDS = 3.4
MINUTES = float(sys.argv[sys.argv.index("--minutes") + 1]) if "--minutes" in sys.argv else 30.0


def main():
    from fastapi.testclient import TestClient
    from chitragupta.api import create_app
    from chitragupta.api.settings import Settings
    from chitragupta.learn import sarvam
    from chitragupta.library import LibraryRepository
    from tests.helpers import envelope, record

    from chitragupta.learn import conversations
    loader = sarvam._values
    sarvam._values = lambda path: loader(path) | {sarvam.TRAINING: "opted_out"}   # stand-ins only; nothing is sent
    # The shared testing allowance is 400 requests in total (D-71), which the first soak used up in about six
    # minutes; every later Learn/Ask call was then correctly refused (budget_exhausted). Lifted in this process
    # only, so the soak keeps exercising answers; the stand-ins charge invented amounts and nothing is sent.
    conversations.REQUEST_CAP = 10**9
    conversations.BUDGET_CAP_MICROS = 10**12
    library = json.loads((ROOT / "tests" / "eval" / "r1_library.json").read_text(encoding="utf-8"))["items"]
    questions = json.loads((ROOT / "tests" / "eval" / "r1_questions.json").read_text(encoding="utf-8"))["questions"]
    folder = ROOT / "tmp" / "s7" / time.strftime("soak-%Y%m%d-%H%M%S")
    folder.mkdir(parents=True)
    if sys.platform == "win32":
        from chitragupta.windows_security import protect_private_path
        protect_private_path(folder)
    database = folder / "library.sqlite3"
    raw = json.dumps(envelope(*[record(700 + n, text=i["text"]) for n, i in enumerate(library)])).encode()
    with LibraryRepository(database) as repo:
        repo.migrate()
    app = create_app(settings=Settings(database, "owner", learn_provider="sarvam"))
    live_check.dry_run(app)
    samples, errors, cycles = [], {}, 0
    with TestClient(app, base_url=live_check.ORIGIN, client=("127.0.0.1", 50123)) as client:
        session = client.post("/api/v1/session", headers={"Origin": live_check.ORIGIN},
                              json={"launch_token": app.state.service.sessions.launch_token}).json()
        client.headers.update({"Origin": live_check.ORIGIN, "X-CSRF-Token": session["csrf_token"]})
        assert client.post("/api/v1/imports?expected_digest=" + hashlib.sha256(raw).hexdigest(),
                           headers={"Content-Type": "application/json"}, content=raw).status_code == 200
        ids = _ids(database)
        live_check.wait_for_index(client, database, len(library), timeout=1800)
        started = time.monotonic()
        next_sample = started
        while time.monotonic() - started < MINUTES * 60:
            cycle_started = time.monotonic()
            q = questions[cycles % len(questions)]
            item = ids[cycles % len(ids)]
            calls = [
                ("learn", lambda: client.post(f"/api/v1/items/{item}/learn/messages", json={"text": q["question"]})),
                ("ask", lambda: client.post("/api/v1/ask/messages", json={"text": q["question"], "general": False})),
                ("search", lambda: client.get("/api/v1/library-map/search", params={"q": q["question"][:120]})),
                ("classify", lambda: client.post(f"/api/v1/items/{item}/connections/classify")),
            ]
            for name, call in calls:
                response = call()
                if response.status_code != 200:
                    try:
                        code = response.json()["error"]["code"]     # the fixed envelope {"error": {"code": ...}}
                    except (ValueError, KeyError, TypeError):
                        code = None
                    key = f"{name}:{response.status_code}:{code}"
                    errors[key] = errors.get(key, 0) + 1
            if cycles % 25 == 24:                                # keep each conversation bounded
                client.delete(f"/api/v1/items/{item}/learn")
            cycles += 1
            # The app allows 60 writes a minute per session; a cycle has 3, so pace at about 53 a minute.
            time.sleep(max(0.0, cycle_started + CYCLE_SECONDS - time.monotonic()))
            if time.monotonic() >= next_sample:
                with LibraryRepository(database, readonly=True) as repo:
                    holds = repo.connection.execute("SELECT count(*) FROM learn_spend WHERE state='reserved'").fetchone()[0]
                samples.append({"minute": round((time.monotonic() - started) / 60, 1), "cycles": cycles,
                                "peak_mib": round(memory_check.peak_mib(), 1), "threads": threading.active_count(),
                                "open_holds": holds, "errors": sum(errors.values())})
                print(json.dumps(samples[-1]), flush=True)
                next_sample += 60
    with LibraryRepository(database, readonly=True) as repo:
        holds = repo.connection.execute("SELECT count(*) FROM learn_spend WHERE state='reserved'").fetchone()[0]
        calls = repo.connection.execute("SELECT count(*) FROM learn_spend").fetchone()[0]
    print(json.dumps({"minutes": MINUTES, "cycles": cycles, "requests": cycles * 4, "errors": errors,
                      "peak_mib": round(memory_check.peak_mib(), 1), "target_mib": 1024,
                      "threads_first_last": [samples[0]["threads"], samples[-1]["threads"]] if samples else None,
                      "open_holds_at_end": holds, "ledger_rows": calls}, indent=1))


def _ids(database) -> list[str]:
    from chitragupta.library import LibraryRepository
    with LibraryRepository(database, readonly=True) as repo:
        return [i["id"] for i in repo.list_items("owner", limit=50)["items"]]


if __name__ == "__main__":
    main()
