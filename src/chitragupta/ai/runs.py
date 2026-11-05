"""BackgroundRuns: the shared mechanics of the in-process runners (plan S3, section 4.3).

One instance per runner gives it: a thread per run with its own cancel signal, a registry of live runs and their
open ledger holds (so recovery after a restart never charges a live hold early), ``stop_all`` for erasure and
shutdown, and short database helpers that take the service write lock (``txn`` adds a transaction; ``write``
retries a bounded number of times for writes that must not be lost, such as settling a charge).

Each runner keeps its own recovery semantics (Learn and Ask mark answers interrupted, research runs become
``interrupted/app_restarted``, the organizer resumes its job). Nothing here retries a provider call.
"""
from __future__ import annotations

import threading
import time

from ..contracts import SafeError


class Cancelled(Exception):
    """The run's cancel signal was set (erasure or shutdown) before a write."""


class BackgroundRuns:
    def __init__(self, service, name: str, *, max_active: int = 2):
        self.service, self.name, self.max_active = service, name, max_active
        self.lock = threading.Lock()
        self.holds: dict[str, set[str]] = {}            # run id -> open spend ids
        self.cancels: dict[str, threading.Event] = {}
        self.threads: dict[str, threading.Thread] = {}
        self.keys: dict[str, str] = {}                  # run id -> what it is about (one run per key)

    # --- registry -------------------------------------------------------------------------------------------
    def active_runs(self) -> set[str]:
        with self.lock:
            return set(self.holds)

    def active_spends(self) -> set[str]:
        with self.lock:
            return {spend for spends in self.holds.values() for spend in spends}

    def busy(self, key: str) -> bool:
        with self.lock:
            return key in self.keys.values()

    def register(self, run_id: str, key: str | None = None) -> threading.Event:
        """Mark a run live before its accepting transaction commits (refuses when full or the key is busy)."""
        with self.lock:
            if len(self.holds) >= self.max_active or (key is not None and key in self.keys.values()):
                raise SafeError("too_many_runs" if key is None or key not in self.keys.values() else "run_in_progress")
            self.holds[run_id] = set()
            if key is not None:
                self.keys[run_id] = key
            cancel = self.cancels[run_id] = threading.Event()
            return cancel

    def forget(self, run_id: str):
        with self.lock:
            self.holds.pop(run_id, None)
            self.cancels.pop(run_id, None)
            self.threads.pop(run_id, None)
            self.keys.pop(run_id, None)

    def hold(self, run_id: str, spend_id: str):
        with self.lock:
            self.holds.setdefault(run_id, set()).add(spend_id)

    def release(self, run_id: str, spend_id: str):
        with self.lock:
            self.holds.get(run_id, set()).discard(spend_id)

    def cancel(self, run_id: str) -> bool:
        with self.lock:
            event = self.cancels.get(run_id)
        if event is None:
            return False
        event.set()
        return True

    def stop_all(self):
        """Erasure or shutdown: signal every run (only signals: the caller may hold the write lock)."""
        with self.lock:
            for event in self.cancels.values():
                event.set()

    def join(self, timeout: float = 30):
        with self.lock:
            threads = list(self.threads.values())
        for thread in threads:
            thread.join(timeout)

    def spawn(self, run_id: str, target, *args):
        """Start the run's thread; ``target`` always ends by calling ``forget`` (done here in a finally)."""
        def body():
            try:
                target(*args)
            finally:
                self.forget(run_id)
        thread = threading.Thread(target=body, name=f"{self.name}-run", daemon=True)
        with self.lock:
            self.threads[run_id] = thread
        thread.start()
        return thread

    # --- database helpers -------------------------------------------------------------------------------------
    def write(self, action, cancel: threading.Event | None = None, *, attempts: int = 1, keep=("budget_exhausted",)):
        """``action(repo)`` under the service write lock. With ``attempts`` > 1, transient failures are retried
        (never ``keep`` codes, never after cancel)."""
        from ..dev_database import open_library
        last = None
        for attempt in range(attempts):
            try:
                with self.service.write_lock:
                    if cancel is not None and cancel.is_set():
                        raise Cancelled()
                    with open_library(self.service.settings) as repo:
                        return action(repo)
            except Cancelled:
                raise
            except SafeError as error:
                if error.code in keep or attempts == 1:
                    raise
                last = error
            except Exception as error:
                if attempts == 1:
                    raise
                last = error
            time.sleep(0.2 * (attempt + 1))
        raise SafeError("internal_error") from last

    def txn(self, action, cancel: threading.Event | None = None, **kwargs):
        def run(repo):
            with repo.transaction():
                return action(repo)
        return self.write(run, cancel, **kwargs)

    def read(self, action):
        from ..dev_database import open_library
        with open_library(self.service.settings, readonly=True) as repo:
            with repo.snapshot():
                return action(repo)
