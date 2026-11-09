"""How many connections judged meaningful in an earlier evaluation sample still exist after a change (D-80).

    .venv python scripts/kq/retention.py <earlier label> <later label> <comma-separated sample indexes judged meaningful>

Matches items by their text (both work copies hold the same library); reads only ignored ``tmp/kq`` files.
"""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts" / "kq"))


def main():
    from chitragupta.library import LibraryRepository
    from chitragupta.organize import store
    from evaluate import _texts
    earlier, later, good = sys.argv[1], sys.argv[2], [int(i) for i in sys.argv[3].split(",")]
    sample = json.loads((ROOT / "tmp" / "kq" / earlier / "samples.json").read_text(encoding="utf-8"))["edges"]
    with LibraryRepository(ROOT / "tmp" / "kq" / later / "work.sqlite3", readonly=True) as repo:
        owner = repo._batch([("SELECT DISTINCT owner_id FROM items", ())])[0][0][0]
        texts = _texts(repo, owner, store.visible(repo, owner))
        by_text = {t[:240]: i for i, t in texts.items()}
        kept = []
        for n in good:
            a, b = by_text.get(sample[n]["a"]), by_text.get(sample[n]["b"])
            row = repo._batch([("SELECT shared_json FROM graph_edges WHERE owner_id=? AND item_a=? AND item_b=?",
                                (owner, *sorted((a or "", b or ""))))])[0]
            kept.append((n, bool(row), json.loads(row[0][0]).get("strength") if row else None))
    print(json.dumps({"judged_meaningful": len(good), "kept": sum(k for _, k, _ in kept), "detail": kept}))


if __name__ == "__main__":
    main()
