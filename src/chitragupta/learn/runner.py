"""In-process answer runner: no worker command, no schedule, no retries.

A question is accepted in one transaction (context, reservation, records), then one background thread
streams the answer from the provider and settles it. The HTTP response only follows that thread, so
closing or refreshing the page does not lose or duplicate the answer; reopening the post resumes it.
A process exit leaves the row ``streaming``; the next Learn write marks it ``interrupted`` and charges
its reservation in full (the provider may have run it).
"""
from __future__ import annotations

import threading
import time
from typing import Callable, Iterator

from ..contracts import SafeError
from ..learning.openrouter import AI_ENV
from . import conversations, sarvam

MAX_ACTIVE = 2              # concurrent answers in this process (one per conversation)
DEADLINE_SECONDS = 100      # below the web proxy's 120 s request limit
PING_SECONDS = 5
SAVE_ATTEMPTS = 3

FINISH_STATES = {
    "stop": ("complete", None), "length": ("interrupted", "output_limit"),
    "content_filter": ("interrupted", "content_filtered"), "stopped": ("interrupted", "stopped_by_you"),
    "timed_out": ("interrupted", "timed_out"), "answer_too_long": ("interrupted", "output_limit"),
}


class Live:
    """One in-flight answer: text so far, a final view once settled, and a stop signal."""

    def __init__(self, turn: conversations.Turn):
        self.turn = turn
        self.chunks: list[str] = []
        self.size = 0
        self.final: dict | None = None
        self.cancel = threading.Event()
        self.condition = threading.Condition()

    @property
    def content(self) -> str:
        with self.condition:
            return "".join(self.chunks)

    def mark(self) -> tuple[str, int]:
        """Text so far and the position to follow from, read atomically (for resuming a stream)."""
        with self.condition:
            return "".join(self.chunks), len(self.chunks)

    def append(self, text: str):
        with self.condition:
            self.chunks.append(text)
            self.size += len(text)
            self.condition.notify_all()

    def close(self, final: dict):
        with self.condition:
            self.final = final
            self.condition.notify_all()

    def follow(self, start: int = 0) -> Iterator[tuple[str, object]]:
        """Deltas from chunk ``start`` onwards, keep-alive pings, then the final view."""
        index = start
        while True:
            with self.condition:
                if index >= len(self.chunks) and self.final is None:
                    self.condition.wait(PING_SECONDS)
                pending, index = self.chunks[index:], len(self.chunks)
                final = self.final if index >= len(self.chunks) else None
            if pending:
                yield "delta", "".join(pending)
            elif final is None:
                yield "ping", None
            if final is not None:
                yield "done", final
                return


class LearnRunner:
    def __init__(self, service):
        self.service = service
        self.lock = threading.Lock()
        self.active: dict[str, Live] = {}
        self.key_path = AI_ENV
        # Tests substitute a provider over a mocked HTTP transport; production reads the key per question.
        self.provider_factory: Callable[[], object] = lambda: sarvam.SarvamChat(sarvam.load_secret(self.key_path))

    # --- configuration ---------------------------------------------------------------------------------
    def setup_issue(self) -> str | None:
        settings = self.service.settings
        if settings.learn_provider != "sarvam" or settings.backend != "local":
            return "learn_disabled"
        return sarvam.setup_issue(self.key_path)

    def setup(self) -> dict:
        issue = self.setup_issue()
        return {"provider": sarvam.NAME, "model": sarvam.MODEL, "ready": issue is None, "issue": issue}

    # --- registry --------------------------------------------------------------------------------------
    def live(self, answer_id: str) -> Live | None:
        with self.lock:
            return self.active.get(answer_id)

    def snapshot(self, answer_id: str) -> dict | None:
        live = self.live(answer_id)
        return None if live is None else {"content": live.content}

    def conversation_active(self, conversation_id: str) -> bool:
        with self.lock:
            return any(l.turn.conversation_id == conversation_id for l in self.active.values())

    def _register(self, turn: conversations.Turn):
        with self.lock:
            if any(l.turn.conversation_id == turn.conversation_id for l in self.active.values()) \
                    or len(self.active) >= MAX_ACTIVE:
                raise SafeError("answer_in_progress")
            self.active[turn.answer_id] = Live(turn)

    def _forget(self, answer_id: str):
        with self.lock:
            self.active.pop(answer_id, None)

    def recover(self, repo):
        with self.lock:
            answers = set(self.active)
            spends = {l.turn.spend_id for l in self.active.values()}
        conversations.recover(repo, answers, spends)

    # --- operations (called by the service under its write lock) ---------------------------------------
    def send(self, repo, owner: str, item_id: str, text: str) -> Live:
        issue = self.setup_issue()
        if issue is not None:
            raise SafeError(issue)
        provider = self.provider_factory()          # reads the key; nothing is written if this fails
        accepted: list[conversations.Turn] = []
        try:
            self.recover(repo)
            turn = conversations.prepare(repo, owner, item_id, text, provider=provider.name, model=provider.model,
                                         register=lambda t: (self._register(t), accepted.append(t)))
        except BaseException:
            for t in accepted:
                self._forget(t.answer_id)            # the transaction rolled back: nothing is in flight
            provider.close()
            raise
        live = self.live(turn.answer_id)
        try:
            self._spawn(live, provider)
        except Exception:
            # Nothing was sent: record the failure at no charge and free the conversation.
            provider.close()
            self._save(turn, "", "failed", "internal_error", None, False)
            self._forget(turn.answer_id)
            raise SafeError("internal_error") from None
        return live

    def _spawn(self, live: Live, provider):
        threading.Thread(target=self._run, args=(live, provider), name="learn-answer", daemon=True).start()

    def snapshot_all(self) -> dict[str, dict]:
        """Every live answer's text so far, taken before a read so a just-finished answer is never misreported."""
        with self.lock:
            lives = list(self.active.items())
        return {answer_id: {"content": live.content} for answer_id, live in lives}

    def stop_all(self):
        """Erasure: stop every answer in flight. Their charges still settle (at the worst case)."""
        with self.lock:
            for live in self.active.values():
                live.cancel.set()

    def stop(self, owner: str, answer_id: str) -> bool:
        live = self.live(answer_id)
        if live is None or live.turn.owner != owner:
            return False
        live.cancel.set()
        return True

    # --- the answer thread -----------------------------------------------------------------------------
    def _run(self, live: Live, provider):
        turn = live.turn
        usage, reason, failure, executed = None, None, None, True
        final_usage = None          # usage that arrived after a finish reason: the provider's own final count
        stream = None
        try:
            stream = provider.stream(turn.messages, max_tokens=sarvam.MAX_OUTPUT_TOKENS, cancel=live.cancel,
                                     deadline=time.monotonic() + DEADLINE_SECONDS)
            for kind, value in stream:
                if kind == "delta":
                    if live.size + len(value) > conversations.MAX_ANSWER_CHARS:
                        reason = "answer_too_long"
                        break
                    live.append(value)
                elif kind == "usage":
                    usage = value
                    if reason is not None:
                        final_usage = value
                elif kind == "finish":
                    reason = value
                    if value in ("stopped", "timed_out"):
                        break
        except sarvam.ProviderFailure as error:
            failure, executed = error.code, error.executed
        except Exception:
            failure, executed = "internal_error", None
        finally:
            if stream is not None:
                stream.close()
            provider.close()
        content = live.content
        if failure is not None:
            state, why = ("interrupted" if content else "failed"), failure
        elif reason in FINISH_STATES:
            state, why = FINISH_STATES[reason]
        else:
            state, why = ("interrupted" if content else "failed"), "incomplete_stream"
        if state == "complete" and not content.strip():
            state, why = "failed", "empty_answer"
        # A completed stream's last usage is final. Otherwise only usage sent after a finish reason is trusted;
        # running counts before a cut could understate the cost, so the full reservation is charged instead.
        trusted = usage if state == "complete" or why == "empty_answer" else final_usage
        if failure is not None:
            trusted = None
        final = self._save(turn, content, state, why, trusted, executed)
        live.close(final)
        self._forget(turn.answer_id)

    def _save(self, turn, content, state, reason, usage, executed) -> dict:
        from ..dev_database import open_library
        for attempt in range(SAVE_ATTEMPTS):
            try:
                with self.service.write_lock, open_library(self.service.settings) as repo:
                    conversations.finish(repo, turn, content=content, state=state, reason=reason, usage=usage,
                                         executed=executed)
                    with repo.snapshot():
                        return {"answer": conversations.message_view(conversations.answer_row(repo, turn.owner, turn.answer_id),
                                                                     {"content": content}),
                                "budget": conversations.budget(repo)}
            except Exception:
                time.sleep(0.2 * (attempt + 1))
        # Not saved: the row stays "streaming" and is charged in full by the next recovery.
        return {"answer": None, "budget": None, "save_failed": True}
