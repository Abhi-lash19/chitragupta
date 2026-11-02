"""Where the local key files and the embedding model live.

A checkout uses the Git-ignored files at the repository root and the ignored ``tmp/phase3-models`` cache.
A container has no repository root: Docker Compose mounts the same key files read-only as secrets and the
image carries the verified model, and these environment variables name their absolute paths. Only paths are
configured here; the files are still read and validated by their own loaders, never logged or printed.
"""
from __future__ import annotations

import os
from pathlib import Path

from .contracts import SafeError

REPO_ROOT = Path(__file__).resolve().parents[2]
AI_ENV_VARIABLE = "CHITRAGUPTA_AI_ENV_FILE"
GITHUB_ENV_VARIABLE = "CHITRAGUPTA_GITHUB_ENV_FILE"
MODELS_VARIABLE = "CHITRAGUPTA_MODELS_DIR"


def configured(variable: str, default: Path) -> Path:
    """The absolute path named by ``variable``, or ``default`` when it is unset or empty."""
    value = os.environ.get(variable, "").strip()
    if not value:
        return default
    path = Path(value)
    if not path.is_absolute():
        raise SafeError("invalid_configuration")
    return path
