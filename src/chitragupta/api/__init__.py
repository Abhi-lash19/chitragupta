"""Phase 2 HTTP contract and explicitly configured local API (M1/M4).

Importing this package performs no I/O. `create_app()` builds the application
without opening a database, binding a socket or reading credentials.
"""
from .app import create_app

__all__ = ["create_app"]
