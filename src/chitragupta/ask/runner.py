"""Ask My Library runner: Learn's in-process answer runner over the library-wide conversation store.

Context: the question (plus the previous question, so follow-ups like "what about the second one?" retrieve the
right things) is matched against the passage index; one Prism request keeps only what genuinely helps (P ≥ 0.5),
at most 2 passages per item and 10 in all. Nothing kept means no model call: the stored answer says nothing saved
covers it, and the owner may ask for a labelled general answer instead.
"""
from __future__ import annotations

from ..ai import prism
from ..contracts import SafeError
from ..learn import conversations as learn
from ..learn.runner import LearnRunner, Live
from . import store

CANDIDATES = 20
MAX_SELECTED = 10
TOTAL_CHARS = 12_000


class AskRunner(LearnRunner):
    store = store
    feature = "ask"

    def saved_context(self, owner: str, conversation_id: str | None, text: str, **_ignored) -> list:
        from ..knowledge import context
        from ..organize.embedder import TAG
        if self.setup_issue() is not None or not isinstance(text, str):
            return []
        try:
            previous, (indexed, vectors) = self._read(lambda repo: (_previous_question(repo, owner, conversation_id),
                                                                   context.available(repo, owner)))
            if previous and learn.CONTINUE_INTENT.match(text):
                return []
            if not indexed:
                return []                       # nothing is indexed yet: the honest answer is "nothing saved"
            query = text if not previous else text + " " + previous[:300]
            vector = None
            embedder = self.service.organizer.embedder
            if vectors and embedder.issue() is None:
                try:
                    vector = embedder.query(query)
                except Exception:
                    vector = None

            def gather(repo):
                hits = context.candidates(repo, owner, query, query_vector=vector,
                                          model=TAG if vector is not None else None, limit=CANDIDATES, per_item=2)
                anchors = list(dict.fromkeys(h.item_id for h in hits if h.item_id))[:3]
                hits, via = context.graph_expand(repo, owner, hits, anchors, query=query, limit=CANDIDATES,
                                                  drop_rejected=False)
                return hits, context.notes(repo, owner, [h.item_id for h in hits]), via
            hits, notes, via = self._read(gather)
            if not hits:
                return []
            state = context.gate_state(text if not previous else f"{text}\n(Earlier question: {previous[:300]})", None)
            answers = prism.call(self._txn, self.prism_factory, owner, state=state,
                                 questions=prism.relevance_questions([context.prism_text(h) for h in hits]),
                                 feature="ask", step="relevance", hold=self._side_hold, release=self._side_release)
            return context.select(hits, prism.probabilities(answers, len(hits)), max_selected=MAX_SELECTED,
                                  total_chars=TOTAL_CHARS, note_by_item=notes, via_by_item=via)
        except Exception:
            return None          # the check could not run: the caller reports it instead of claiming "nothing"

    def send(self, repo, owner: str, conversation_id: str | None, text: str, context: list | None = None,
             general: bool = False) -> Live:
        if context is None and not general:
            raise SafeError("search_unavailable")         # the relevance check failed: never claim "nothing saved"
        continuing = bool(conversation_id) and bool(learn.CONTINUE_INTENT.match(text or ""))
        if not general and not context and not continuing:
            issue = self.setup_issue()
            if issue is not None:
                raise SafeError(issue)
            self.recover(repo)
            turn = store.prepare(repo, owner, conversation_id, text, context=[], record_only=True)
            live = Live(turn)
            with repo.snapshot():
                answer = store.message_view(store.answer_row(repo, owner, turn.answer_id), None, None, [])
                live.close({"answer": answer, "budget": learn.budget(repo)})
            return live
        return self._begin(repo, lambda limit, provider, register: store.prepare(
            repo, owner, conversation_id, text, provider=provider.name, model=provider.model, call_limit=limit,
            register=register, context=context or [], general=general))

    def continue_answer(self, repo, owner: str, answer_id: str) -> Live:
        return self._begin(repo, lambda limit, provider, register: store.prepare_continue(
            repo, owner, answer_id, provider=provider.name, model=provider.model, call_limit=limit, register=register))


def _previous_question(repo, owner, conversation_id) -> str | None:
    if not conversation_id:
        return None
    rows = repo._batch([("SELECT content FROM library_messages WHERE owner_id=? AND conversation_id=? AND role='user' "
                         "ORDER BY ordinal DESC LIMIT 1", (owner, conversation_id))])[0]
    return rows[0][0] if rows else None
