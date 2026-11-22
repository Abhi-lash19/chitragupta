"""Advance only the invented browser demo README to exercise revision handling."""
import json
from pathlib import Path

from chitragupta.github import store
from chitragupta.library import LibraryRepository
from scripts.d82.check import OWNER
from scripts.d82.fixtures import README


def main():
    root = Path(__file__).resolve().parents[2] / "tmp/d82-repair-demo"
    path = root / "library.sqlite3"
    if not path.is_file():
        raise RuntimeError("Start the controlled demo first")
    # Resolve the invented repo by its fixture identity. Read no browser credentials.
    with LibraryRepository(path) as repo, repo.transaction():
        items = store.visible(repo, OWNER)
        if len(items) != 1:
            raise RuntimeError("Expected one invented demo repository")
        item, revision = next(iter(items.items()))
        row = store.revision_row(repo, OWNER, revision)
        if row["readme_text"] != README:
            raise RuntimeError("Expected the frozen demo README")
        import hashlib
        text = "A failed debit example in this revision rolls back both writes.\n\n" + README
        store.save_revision(repo, OWNER, item, json.loads(row["metadata_json"]),
                            {"state":"present","path":"README.md","sha":hashlib.sha1(text.encode()).hexdigest(),
                             "text":text,"truncated":False}, pushed=None)


if __name__ == "__main__":
    main()
