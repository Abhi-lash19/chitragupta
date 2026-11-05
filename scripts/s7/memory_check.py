"""S7: backend peak memory while the organizer backfills the passage index (plan S2: 1,300 items, peak ≤ 0.7 GiB).

    python scripts/s7/memory_check.py [--items 1300]     # prints JSON; scratch library under ignored tmp/s7/

The real app runs in this process with the real local embedding model. Learn is disabled and the organizer's paid
step is capped at 0, so nothing leaves the machine (₹0). Content: the invented R1 library (300 items) plus
deterministic invented filler posts. Peak = the process's peak working set (Windows) or max RSS (Linux), which
includes the model, the app and the test client.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import random
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))
ITEMS = int(sys.argv[sys.argv.index("--items") + 1]) if "--items" in sys.argv else 1300
WORDS = ("cache batch token latency queue retry index vector shard replica probe deploy rollout schema migration "
         "kernel thread memory buffer stream parser compiler graph model prompt agent search rank embed chunk").split()


def peak_mib() -> float:
    if sys.platform == "win32":
        import ctypes

        class Counters(ctypes.Structure):
            _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong),
                        ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t)] + \
                       [(f"x{i}", ctypes.c_size_t) for i in range(6)]
        from ctypes import wintypes
        counters = Counters()
        counters.cb = ctypes.sizeof(Counters)
        kernel32, psapi = ctypes.WinDLL("kernel32"), ctypes.WinDLL("psapi")
        kernel32.GetCurrentProcess.restype = wintypes.HANDLE          # a 64-bit pseudo-handle, not a C int
        psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
        psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
        if not psapi.GetProcessMemoryInfo(kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
            raise OSError("GetProcessMemoryInfo failed")              # never report a silent zero
        return counters.PeakWorkingSetSize / 2**20
    import resource
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024


def filler(n: int) -> str:
    rng = random.Random(n)
    paragraphs = ["Invented note: " + " ".join(rng.choice(WORDS) for _ in range(rng.randint(40, 160)))
                  for _ in range(rng.randint(1, 4))]
    return "\n\n".join(paragraphs)


def main():
    from fastapi.testclient import TestClient
    from chitragupta.ai import budgets
    from chitragupta.api import create_app
    from chitragupta.api.settings import Settings
    from chitragupta.library import LibraryRepository
    from tests.helpers import envelope, record

    library = json.loads((ROOT / "tests" / "eval" / "r1_library.json").read_text(encoding="utf-8"))["items"]
    texts = [i["text"] for i in library] + [filler(n) for n in range(max(ITEMS - len(library), 0))]
    folder = ROOT / "tmp" / "s7" / time.strftime("memory-%Y%m%d-%H%M%S")
    folder.mkdir(parents=True)
    if sys.platform == "win32":
        from chitragupta.windows_security import protect_private_path
        protect_private_path(folder)
    database = folder / "library.sqlite3"
    raw = json.dumps(envelope(*[record(900 + n, text=t) for n, t in enumerate(texts)])).encode()
    with LibraryRepository(database) as repo:
        repo.migrate()
        budgets.set_limits(repo, "owner", "organize", cap_micros=0, request_cap=0, run_cap_micros=None,
                           expected_version=0)
    before = peak_mib()
    app = create_app(settings=Settings(database, "owner", learn_provider="disabled"))
    started = time.monotonic()
    with TestClient(app, base_url="http://127.0.0.1:3000", client=("127.0.0.1", 50123)) as client:
        session = client.post("/api/v1/session", headers={"Origin": "http://127.0.0.1:3000"},
                              json={"launch_token": app.state.service.sessions.launch_token}).json()
        client.headers.update({"Origin": "http://127.0.0.1:3000", "X-CSRF-Token": session["csrf_token"]})
        assert client.post("/api/v1/imports?expected_digest=" + hashlib.sha256(raw).hexdigest(),
                           headers={"Content-Type": "application/json"}, content=raw).status_code == 200
        indexed = 0
        while time.monotonic() - started < 3600:
            client.get("/api/v1/library-map")           # Home reads wake the organizer's index pass
            with LibraryRepository(database, readonly=True) as repo:
                indexed, passages = repo.connection.execute(
                    "SELECT (SELECT count(*) FROM knowledge_sources WHERE owner_id='owner'), "
                    "(SELECT count(*) FROM passage_vectors)").fetchone()
            if indexed >= len(texts) and passages >= indexed:
                break
            time.sleep(2)
        seconds = round(time.monotonic() - started, 1)
        search = client.get("/api/v1/library-map/search", params={"q": "retry queue latency"}).json()
    print(json.dumps({"items": len(texts), "indexed_sources": indexed, "passages_with_vectors": passages,
                      "seconds": seconds, "meaning_used": search["meaning_used"],
                      "peak_mib_before_app": round(before, 1), "peak_mib": round(peak_mib(), 1),
                      "target_mib": 0.7 * 1024, "platform": sys.platform}, indent=1))


if __name__ == "__main__":
    main()
