"""Chat front door: the conversation package understands the message; this posts its cards to the chat."""
from __future__ import annotations

from typing import List, Optional, Sequence

from ..guardrails import GuardrailError
from .conversation.catalogue import Catalogue
from .conversation.service import SCHEMA, ConversationService, StateStore
from .conversation.understand import KeywordUnderstander, ModelUnderstander
from .workflows import WorkflowError


class EngineAdapter:
    """The conversation package's Engine port over WorkflowEngine and the read-only Asker."""

    def __init__(self, engine, asker):
        self.engine, self.asker = engine, asker

    def precheck(self, user_id, quote_id, channel):
        return self.engine.precheck(user_id, quote_id, channel)

    def propose_fix(self, user_id, quote_id, fix_ids, channel):
        return self.engine.propose_fix(user_id, quote_id, fix_ids, channel)

    def submit(self, user_id, quote_id, override_reason, channel):
        return self.engine.submit(user_id, quote_id, override_reason, channel)

    def confirm(self, user_id, run_id, token, texts, reason, channel):
        return self.engine.confirm(user_id, run_id, token, texts, reason, channel)

    def explain_rejection(self, user_id, quote_id, channel):
        return self.engine.explain_rejection(user_id, quote_id, channel)

    def assess(self, quote_id):
        return self.engine.assess(quote_id)

    def ask(self, user_id, question):
        return self.asker.answer(user_id, question)

    def capture_meeting(self, user_id, text, source, channel):
        return self.engine.capture_meeting(user_id, text=text, source=source, channel=channel)


class DealsAdapter:
    """The Deals port: quote rows plus the owner, which lives on the opportunity."""

    def __init__(self, store):
        self.store = store

    def quotes_for(self, user_id: str) -> List[dict]:
        return [dict(q, sales_rep_id=user_id) for q in self.store.quotes_for(user_id)]

    def quote(self, quote_id: str) -> Optional[dict]:
        q = self.store.quote(quote_id)
        return dict(q, sales_rep_id=self.store.owner_of(quote_id)) if q else None


class ChatService:
    def __init__(self, conn, engine, store, bus, asker, llm, audit):
        conn.execute(SCHEMA)
        catalogue = Catalogue.load()
        self.bus = bus
        self.conversation = ConversationService(
            engine=EngineAdapter(engine, asker), deals=DealsAdapter(store), audit=audit,
            states=StateStore(conn), catalogue=catalogue,
            understander=ModelUnderstander(llm, catalogue, KeywordUnderstander(catalogue)),
            user_errors=(WorkflowError, GuardrailError, KeyError, ValueError, PermissionError))

    def handle(self, user_id: str, text: str, quote_id: Optional[str] = None, persona: str = "ae",
               attachments: Optional[Sequence[str]] = None) -> List[dict]:
        first = self.bus.post(user_id, "user", text)["id"]
        self._post(user_id, self.conversation.handle(user_id, persona, text, quote_id, attachments))
        return self.bus.messages(user_id, after=first - 1)

    def after_confirm(self, user_id: str, run_id: str, result: dict) -> None:
        self._post(user_id, self.conversation.after_confirm(user_id, run_id, result))

    def _post(self, user_id: str, cards: List[dict]) -> None:
        for c in cards:
            self.bus.post(user_id, "assistant", c.get("text") or "", c)
