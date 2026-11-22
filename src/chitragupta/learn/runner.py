"""In-process answer runner: no worker command, no schedule, no blind retries.

A question (or a Continue) is accepted in one transaction: context, the first call's reservation, records.
One background thread then streams the answer. When a call stops at the per-call output limit, the thread
reserves and makes a continuation call for the same answer (at most ``MAX_CALLS`` in all), so a long answer
arrives as one seamless message. The start of each continuation is held back briefly and any text that
repeats what was already written is dropped. Every call is settled on its own ledger row. The text so far is
saved every few seconds, so a crash keeps it; the next Learn write marks that answer ``interrupted``, charges
its open holds in full, and Continue can resume it. The HTTP response only follows the thread, so closing or
refreshing the page never loses or duplicates an answer.
"""
from __future__ import annotations

from dataclasses import dataclass
import threading
import time
from typing import Callable, Iterator

from ..contracts import SafeError
from ..learning.openrouter import AI_ENV
from ..ai import prism
from . import conversations, sarvam

MAX_ACTIVE = 2              # concurrent answers in this process (one per conversation)
CALL_SECONDS = 150          # one provider call
ANSWER_SECONDS = 480        # all calls of one answer; a page whose proxied request times out reattaches
PING_SECONDS = 5
SAVE_ATTEMPTS = 3
CHECKPOINT_SECONDS = 3
HEAD_CHARS = 600            # continuation text held back until any overlap with written text is removed
BUDGET_CODES = ("budget_exhausted", "feature_budget_exhausted", "run_budget_exhausted")

FINISH_STATES = {
    "stop": ("complete", None), "length": ("interrupted", "output_limit"),
    "content_filter": ("interrupted", "content_filtered"), "stopped": ("interrupted", "stopped_by_you"),
    "timed_out": ("interrupted", "timed_out"), "answer_too_long": ("interrupted", "output_limit"),
}


@dataclass
class CallResult:
    reason: str | None          # the provider's finish reason (or a local stop/timeout)
    usage: object | None        # usage trusted as this call's final count
    failure: str | None
    executed: bool | None
    produced: bool              # any text arrived


class Live:
    """One in-flight answer: text so far (including any earlier part), a final view once settled, a stop signal."""

    def __init__(self, turn: conversations.Turn):
        self.turn = turn
        self.chunks: list[str] = [turn.existing] if turn.existing else []
        self.size = len(turn.existing)
        self.spends = {turn.spend_id}       # this answer's open/settled calls (recovery never charges them early)
        self.final: dict | None = None
        self.cancel = threading.Event()
        self.condition = threading.Condition()

    @property
    def content(self) -> str:
        with self.condition:
            return "".join(self.chunks)

    def mark(self) -> tuple[str, int]:
        """Text so far and the position to follow from, read atomically (for starting or resuming a stream)."""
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
    """Learn answers (one conversation per saved item). ``store`` is the conversation module: Learn's own, or
    Ask My Library's (``ask.store``), which share every streaming, continuation, checkpoint and recovery rule."""
    store = conversations
    feature = "learn"

    def __init__(self, service):
        self.service = service
        self.lock = threading.Lock()
        self.active: dict[str, Live] = {}
        self.key_path = AI_ENV
        self.none_supported = True          # cleared if the account refuses reasoning_effort null
        # Tests substitute a provider over a mocked HTTP transport; production reads the key per question.
        self.provider_factory: Callable[[], object] = lambda: sarvam.SarvamChat(sarvam.load_secret(self.key_path))
        self.prism_factory: Callable[[], object] = lambda: prism.PrismClient(sarvam.load_secret(self.key_path))
        self.side_spends: set[str] = set()   # open holds of relevance checks made before an answer is accepted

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

    def snapshot_all(self) -> dict[str, dict]:
        """Every live answer's text so far, taken before a read so a just-finished answer is never misreported."""
        with self.lock:
            lives = list(self.active.items())
        return {answer_id: {"content": live.content} for answer_id, live in lives}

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

    def active_spends(self) -> set[str]:
        with self.lock:
            return {spend for live in self.active.values() for spend in live.spends} | set(self.side_spends)

    # --- saved context (S4): outside the write lock, before the question is accepted -------------------------
    def saved_context(self, owner: str, item_id: str, text: str, *, feature: str = "learn", max_selected: int = 5,
                      total_chars: int = 6000) -> list:
        """Other saved things Prism judges relevant to this question (labelled L1…), or [] when there are none,
        the question continues an answer, the index or model is not ready, or the check could not run. The check
        is one Prism call on the shared ledger; a refusal by a cap simply means no saved context."""
        from ..knowledge import context
        if self.setup_issue() is not None or not isinstance(text, str) or conversations.CONTINUE_INTENT.match(text):
            return []
        try:
            anchor, (indexed, vectors) = self._read(lambda repo: (
                conversations.learn_source(repo, owner, item_id).shown[:400], context.available(repo, owner, {item_id})))
            if not indexed:
                return []                       # nothing else is indexed yet: no model load, no Prism call
            query = text + " " + anchor[:300]
            vector = None
            embedder = self.service.organizer.embedder
            if vectors and embedder.issue() is None:
                try:
                    vector = embedder.query(query)
                except Exception:
                    vector = None
            hits, notes, via = self._read(lambda repo: self._candidates(repo, owner, query, vector, item_id))
            if not hits:
                return []
            answers = prism.call(self._txn, self.prism_factory, owner, state=context.gate_state(text, anchor),
                                 questions=prism.relevance_questions([context.prism_text(h) for h in hits]),
                                 feature=feature, step="relevance", hold=self._side_hold, release=self._side_release)
            return context.select(hits, prism.probabilities(answers, len(hits)), max_selected=max_selected,
                                  total_chars=total_chars, note_by_item=notes, via_by_item=via)
        except Exception:
            return []          # never blocks the answer itself; the reader simply sees no context chips

    @staticmethod
    def _candidates(repo, owner, query, vector, item_id):
        from ..knowledge import context
        from ..organize.embedder import TAG
        hits = context.candidates(repo, owner, query, query_vector=vector, model=TAG if vector is not None else None,
                                  exclude_items={item_id})
        hits, via = context.graph_expand(repo, owner, hits, [item_id], query=query)      # connected items, rejected pairs out
        return hits, context.notes(repo, owner, [h.item_id for h in hits]), via

    def _side_hold(self, spend_id):
        with self.lock:
            self.side_spends.add(spend_id)

    def _side_release(self, spend_id):
        with self.lock:
            self.side_spends.discard(spend_id)

    def _read(self, action):
        from ..dev_database import open_library
        with open_library(self.service.settings, readonly=True) as repo:
            with repo.snapshot():
                return action(repo)

    def _txn(self, action):
        def run(repo):
            with repo.transaction():
                return action(repo)
        return self._write(run, attempts=1)

    def recover(self, repo):
        """Orphaned answers become interrupted; open holds that no live run of any runner owns are charged."""
        with self.lock:
            answers = set(self.active)
        live = getattr(self.service, "live_spends", None)      # every runner shares the one allowance
        spends = live() if live is not None else self.active_spends()
        self.store.recover(repo, answers, spends | self.active_spends())

    # --- operations (called by the service under its write lock) ---------------------------------------
    def send(self, repo, owner: str, item_id: str, text: str, files: list[str] | None = None,
             context: list | None = None) -> Live:
        return self._begin(repo, lambda limit, provider, register: conversations.prepare(
            repo, owner, item_id, text, provider=provider.name, model=provider.model, call_limit=limit,
            register=register, files=files, context=context))

    def continue_answer(self, repo, owner: str, answer_id: str) -> Live:
        return self._begin(repo, lambda limit, provider, register: conversations.prepare_continue(
            repo, owner, answer_id, provider=provider.name, model=provider.model, call_limit=limit,
            register=register))

    def _begin(self, repo, prepare) -> Live:
        issue = self.setup_issue()
        if issue is not None:
            raise SafeError(issue)
        limit = sarvam.call_limit(self.key_path)
        provider = self.provider_factory()          # reads the key; nothing is written if this fails
        accepted: list[conversations.Turn] = []
        try:
            self.recover(repo)
            turn = prepare(limit, provider, lambda t: (self._register(t), accepted.append(t)))
        except BaseException:
            for t in accepted:
                self._forget(t.answer_id)            # the transaction rolled back: nothing is in flight
            provider.close()
            raise
        live = self.live(turn.answer_id)
        try:
            self._spawn(live, provider)
        except Exception:
            # Nothing was sent: settle at no charge, restore the answer's previous state and free the conversation.
            provider.close()
            self._settle(turn.spend_id, turn.reserved, CallResult(None, None, "internal_error", False, False))
            self._save(turn, turn.existing, "interrupted" if turn.existing else "failed", "internal_error")
            self._forget(turn.answer_id)
            raise SafeError("internal_error") from None
        return live

    def _spawn(self, live: Live, provider):
        threading.Thread(target=self._run, args=(live, provider), name="learn-answer", daemon=True).start()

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

    def _effort(self, continuing: bool) -> str:
        return sarvam.CONTINUATION_EFFORT if continuing and self.none_supported else sarvam.REASONING_EFFORT

    # --- the answer thread -----------------------------------------------------------------------------
    def _run(self, live: Live, provider):
        turn = live.turn
        spend_id, reserved, messages = turn.spend_id, turn.reserved, turn.messages
        continuing = turn.continuing
        effort = self._effort(continuing)
        deadline = time.monotonic() + ANSWER_SECONDS
        result, stopped, calls = None, None, 0
        try:
            while True:
                calls += 1
                result = self._call(live, provider, messages, effort, turn.call_limit, continuing, deadline)
                self._settle(spend_id, reserved, result)
                if (result.failure == "provider_rejected" and result.executed is False and not result.produced
                        and effort == sarvam.CONTINUATION_EFFORT):
                    self.none_supported = False      # refused null: continue with light reasoning instead
                    effort = sarvam.REASONING_EFFORT
                elif not (result.failure is None and result.reason == "length"):
                    break
                else:
                    continuing, effort = True, self._effort(True)
                if (calls >= conversations.MAX_CALLS or live.cancel.is_set() or time.monotonic() >= deadline
                        or live.size >= conversations.MAX_ANSWER_CHARS):
                    break
                try:
                    spend_id, reserved, messages = self._next_call(live)
                except SafeError as error:
                    stopped = error.code if error.code in BUDGET_CODES else "internal_error"
                    break
        except Exception:
            stopped = "internal_error"
        finally:
            provider.close()
        content = live.content
        if stopped is not None:
            state, why = ("interrupted" if content.strip() else "failed"), stopped
        elif result is None or result.failure is not None:
            state, why = ("interrupted" if content.strip() else "failed"), result.failure if result else "internal_error"
        elif result.reason in FINISH_STATES:
            state, why = FINISH_STATES[result.reason]
        else:
            state, why = ("interrupted" if content.strip() else "failed"), "incomplete_stream"
        if state == "complete" and not content.strip():
            state, why = "failed", "empty_answer"
        if live.cancel.is_set() and state == "interrupted" and why == "output_limit":
            why = "stopped_by_you"
        final = self._save(turn, content, state, why)
        if state == "complete" and turn.context and not final.get("save_failed"):
            # D-78: one Prism request on whether each cited excerpt supports its sentence (never blocks the answer).
            from ..knowledge import citations
            citations.check(self._txn, self.prism_factory, turn.owner, self.feature, turn.answer_id, content,
                            turn.context, hold=self._side_hold, release=self._side_release)
        live.close(final)
        self._forget(turn.answer_id)       # the next Home read indexes the new answer (S2)

    def _call(self, live: Live, provider, messages, effort, max_tokens, continuing, deadline) -> CallResult:
        reason = usage = final_usage = failure = None
        executed, produced = True, False
        held = [] if continuing else None          # a continuation's start, until overlap is removed
        written = live.content if continuing else ""
        saved_at = time.monotonic()
        stream = None
        try:
            stream = provider.stream(messages, max_tokens=max_tokens, cancel=live.cancel, reasoning_effort=effort,
                                     deadline=min(deadline, time.monotonic() + CALL_SECONDS))
            for kind, value in stream:
                if kind == "delta":
                    produced = True
                    if held is not None:
                        held.append(value)
                        if sum(map(len, held)) < HEAD_CHARS:
                            continue
                        value, held = conversations.join_continuation(written, "".join(held)), None
                    if not self._emit(live, value):
                        reason = "answer_too_long"
                        break
                    if time.monotonic() - saved_at >= CHECKPOINT_SECONDS:
                        self._checkpoint(live)
                        saved_at = time.monotonic()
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
        if held:
            if not self._emit(live, conversations.join_continuation(written, "".join(held))) and failure is None:
                reason = "answer_too_long"
        # A completed call's last usage is final. Otherwise only usage sent after a finish reason is trusted;
        # running counts before a cut could understate the cost, so the full reservation is charged instead.
        trusted = None if failure is not None else usage if reason == "stop" else final_usage
        return CallResult(reason, trusted, failure, executed, produced)

    @staticmethod
    def _emit(live: Live, text: str) -> bool:
        room = conversations.MAX_ANSWER_CHARS - live.size
        if len(text) > room:
            if room > 0:
                live.append(text[:room])
            return False
        if text:
            live.append(text)
        return True

    # --- persistence (each under the service write lock, in its own short transaction) ------------------
    def _write(self, action, attempts=SAVE_ATTEMPTS):
        from ..dev_database import open_library
        for attempt in range(attempts):
            try:
                with self.service.write_lock, open_library(self.service.settings) as repo:
                    return action(repo)
            except SafeError as error:
                if error.code in BUDGET_CODES or error.code == "context_too_large":
                    raise
            except Exception:
                pass
            time.sleep(0.2 * (attempt + 1))
        raise SafeError("internal_error")

    def _settle(self, spend_id, reserved, result: CallResult):
        try:
            self._write(lambda repo: conversations.settle_call(repo, spend_id, reserved, result.usage, result.executed))
        except SafeError:
            pass        # left reserved: the next recovery charges the full hold

    def _checkpoint(self, live: Live):
        try:
            self._write(lambda repo: self.store.checkpoint(repo, live.turn.owner, live.turn.answer_id, live.content),
                        attempts=1)
        except SafeError:
            pass

    def _next_call(self, live: Live):
        return self._write(lambda repo: self.store.next_call(repo, live.turn, live.content, live.spends.add))

    def _save(self, turn, content, state, reason) -> dict:
        def save(repo):
            self.store.finish(repo, turn, content=content, state=state, reason=reason)
            with repo.snapshot():
                refs = self.store.sources_of(repo, turn.owner, [turn.answer_id]).get(turn.answer_id)
                return {"answer": self.store.message_view(self.store.answer_row(repo, turn.owner, turn.answer_id),
                                                             {"content": content}, refs,
                                                             [c.ref() for c in turn.context]),
                        "budget": conversations.budget(repo)}
        try:
            return self._write(save)
        except SafeError:
            # Not saved: the row stays "streaming"; the next recovery marks it interrupted and charges open holds.
            return {"answer": None, "budget": None, "save_failed": True}
