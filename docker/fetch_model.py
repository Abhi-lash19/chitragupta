"""Image build step: download the pinned embedding model files and verify them against the pinned SHA-256.

The repository, revision and digests come from ``chitragupta.organize.embedder`` (the single source of truth
the running app verifies again before loading). Any mismatch fails the build. Public files only; no token.
"""
import hashlib
from pathlib import Path
import sys
import urllib.request

from chitragupta.organize.embedder import FILES, REPO, REVISION

target = Path(sys.argv[1]) / REPO / "snapshots" / REVISION
target.mkdir(parents=True, exist_ok=True)
repo_id = REPO.removeprefix("models--").replace("--", "/")
for name, expected in FILES.items():
    url = f"https://huggingface.co/{repo_id}/resolve/{REVISION}/{name}"
    request = urllib.request.Request(url, headers={"User-Agent": "chitragupta-image-build"})
    digest = hashlib.sha256()
    with urllib.request.urlopen(request, timeout=120) as response, open(target / name, "wb") as out:
        for block in iter(lambda: response.read(1 << 20), b""):
            digest.update(block)
            out.write(block)
    if digest.hexdigest() != expected:
        sys.exit(f"embedding model file {name} does not match its pinned SHA-256")
    print(f"verified {name}")
