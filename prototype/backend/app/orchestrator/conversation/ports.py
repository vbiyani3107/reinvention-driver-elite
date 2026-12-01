"""What the conversation layer needs from the rest of the app, and the shapes it passes around."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Protocol


@dataclass
class Intent:
    name: str
    slots: Dict[str, Any] = field(default_factory=dict)
    confidence: float = 1.0
    is_question: bool = False
    source: str = "keywords"  # llm | keywords | confirmed (the user said yes to it)

    def to_dict(self) -> dict:
        return {"name": self.name, "slots": dict(self.slots), "confidence": self.confidence,
                "is_question": self.is_question, "source": self.source}

    @classmethod
    def from_dict(cls, d: dict) -> "Intent":
        return cls(d["name"], dict(d.get("slots", {})), float(d.get("confidence", 1.0)),
                   bool(d.get("is_question", False)), d.get("source", "keywords"))


@dataclass
class Pending:
    """The one card that is waiting on the user (spec 6.1)."""
    kind: str                     # confirm | override | clarify | next_step | choose_deal | capture
    created_at: str               # ISO 8601 with time zone
    run_id: Optional[str] = None
    token: Optional[str] = None   # stays in the state table; never sent to the model
    quote_id: Optional[str] = None
    needs_text: List[str] = field(default_factory=list)  # fix ids that need text or a reason
    awaiting_text: bool = False
    intent: Optional[Intent] = None  # runs on "yes" (clarify, next_step) or with the chosen quote (choose_deal)

    def to_dict(self) -> dict:
        return {"kind": self.kind, "created_at": self.created_at, "run_id": self.run_id, "token": self.token,
                "quote_id": self.quote_id, "needs_text": list(self.needs_text), "awaiting_text": self.awaiting_text,
                "intent": self.intent.to_dict() if self.intent else None}

    @classmethod
    def from_dict(cls, d: dict) -> "Pending":
        return cls(d["kind"], d["created_at"], d.get("run_id"), d.get("token"), d.get("quote_id"),
                   list(d.get("needs_text", [])), bool(d.get("awaiting_text", False)),
                   Intent.from_dict(d["intent"]) if d.get("intent") else None)


@dataclass
class State:
    user_id: str
    current_quote: Optional[str] = None
    pending: Optional[Pending] = None
    queue: List[Intent] = field(default_factory=list)
    clarify_count: int = 0


class Engine(Protocol):
    """The Phase 1 WorkflowEngine. propose_fix → confirm {run_id, token, quote_id, items}; submit → status or override_needed.
    capture_meeting → capture_confirm {run_id, token, quote_id: None}, confirmed only by the card's own Confirm button."""
    def precheck(self, user_id: str, quote_id: str, channel: str) -> dict: ...
    def propose_fix(self, user_id: str, quote_id: str, fix_ids: List[str], channel: str) -> dict: ...
    def submit(self, user_id: str, quote_id: str, override_reason: Optional[str], channel: str) -> dict: ...
    def confirm(self, user_id: str, run_id: str, token: str, texts: Optional[Dict[str, str]],
                reason: Optional[str], channel: str) -> dict: ...
    def explain_rejection(self, user_id: str, quote_id: str, channel: str) -> dict: ...
    def assess(self, quote_id: str) -> dict: ...  # {"fixes": [Fix]}
    def ask(self, user_id: str, question: str) -> str: ...
    def capture_meeting(self, user_id: str, text: str, source: Optional[str], channel: str) -> dict: ...


class Deals(Protocol):
    """Quote rows with quote_id, opp_id, account_name, quote_version, quote_status, sales_rep_id."""
    def quotes_for(self, user_id: str) -> List[dict]: ...  # ordered by version
    def quote(self, quote_id: str) -> Optional[dict]: ...


class Model(Protocol):
    """The LLM_DEPLOYMENT model. complete() returns None on any failure."""
    available: bool
    def complete(self, system: str, prompt: str, max_tokens: int = 500) -> Optional[str]: ...


class Audit(Protocol):
    def record(self, **entry: Any) -> int: ...
