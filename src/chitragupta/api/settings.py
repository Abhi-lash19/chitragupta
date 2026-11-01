"""Explicit local/Turso configuration: no credential lookup and no I/O."""
from dataclasses import dataclass, field
from pathlib import Path

from ..contracts import SafeError
from ..ingestion import local_path
from ..storage import context_value


@dataclass(frozen=True)
class Settings:
    database: Path | None
    owner_id: str = "local"
    host: str = "127.0.0.1"
    port: int = 8000
    frontend_port: int = 3000
    collection: str = "x-bookmarks"
    idle_seconds: int = 1800
    absolute_seconds: int = 28800
    backend: str = "local"
    remote: object = field(default=None, repr=False)
    # Phase 3: no provider unless explicitly configured. "fake" is offline, visibly labelled
    # orchestration evidence; a real provider needs an approved policy, credentials and isolation.
    # "openrouter" lets policies name it only once a route is pinned; this process never dispatches.
    learning_provider: str = "disabled"
    # Phase 3C: approved exact-URL fetches leave this machine only when the owner starts the server with
    # it enabled; even then every fetch needs a per-resource permission. Local backend only.
    research_fetch: bool = False
    # Learn: "sarvam" sends the owner's explicit questions about one post to Sarvam (key and zero-retention
    # confirmation read from the ignored local key file per question). "disabled" sends nothing.
    learn_provider: str = "disabled"

    def __post_init__(self):
        from ..libsql_compat import Phase1BConfig
        if self.backend == "local" and self.remote is None and self.database is not None:
            object.__setattr__(self, "database", local_path(self.database))
        elif self.backend != "turso" or self.database is not None or not isinstance(self.remote, Phase1BConfig):
            raise SafeError("invalid_configuration")
        context_value(self.owner_id)
        context_value(self.collection)
        if (self.host != "127.0.0.1" or any(type(p) is not int or not 1024 <= p <= 65535 for p in (self.port, self.frontend_port))
            or type(self.idle_seconds) is not int or type(self.absolute_seconds) is not int
            or not 1 <= self.idle_seconds <= self.absolute_seconds <= 86400
            or self.learning_provider not in ("disabled", "fake", "openrouter")
            or type(self.research_fetch) is not bool or (self.research_fetch and self.backend != "local")
            or self.learn_provider not in ("disabled", "sarvam") or (self.learn_provider != "disabled" and self.backend != "local")):
            raise SafeError("invalid_configuration")

    @property
    def hosts(self):
        return frozenset(f"{host}:{port}" for host in ("127.0.0.1", "localhost") for port in (self.port, self.frontend_port))

    @property
    def origins(self):
        return frozenset("http://" + host for host in self.hosts)
