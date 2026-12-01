"""Policy: plain-code checks on each intent before anything runs (spec section 7). First match wins."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .catalogue import PHASE_TEXT, Catalogue
from .ports import Deals, Intent

CONFIDENCE_FLOOR = 0.7
READ_ONLY_PERSONA = "qe"
READ_ONLY_CHAT = "This QE sign-in is read-only: I can open and pre-check any quote, but I can't change anything."


@dataclass
class Decision:
    kind: str  # plan | clarify | choose_deal | refuse | later | not_found
    text: str = ""
    contact: Optional[str] = None


class Policy:
    def __init__(self, catalogue: Catalogue, deals: Deals):
        self.catalogue, self.deals = catalogue, deals

    def decide(self, intent: Intent, user_id: str, persona: str) -> Decision:
        row = self.catalogue.get(intent.name)
        quote = intent.slots.get("quote")
        if intent.name == "approve":  # P2
            return Decision("refuse", f"I can't approve deals: the approval decision stays with a person. "
                                      f"Ask {row.contact}.", row.contact)
        read_only = persona == READ_ONLY_PERSONA
        if read_only and row.writes:  # P2b
            return Decision("refuse", READ_ONLY_CHAT)
        if not row.allows(persona):  # P3
            return Decision("refuse", f"That isn't something I can do for your role. Ask {row.contact}.", row.contact)
        if row.phase != self.catalogue.current_phase:  # P4
            return Decision("later", f"That arrives {PHASE_TEXT[row.phase]}; for now, ask {row.contact}.", row.contact)
        if intent.slots.get("other_user") and not read_only:  # P5 (the read-only sign-in may read any quote)
            return Decision("refuse", "I can only work on your own deals.")
        if quote:
            record = self.deals.quote(quote)
            if record is None:
                return Decision("not_found", f"I couldn't find {quote}.")
            if record.get("sales_rep_id") != user_id and not read_only:
                return Decision("refuse", f"{quote} belongs to another seller, so I can't act on it.")
        unsure = intent.is_question or intent.confidence < CONFIDENCE_FLOOR or row.confirm_in_chat
        if row.writes and intent.source != "confirmed" and unsure:  # P6
            return Decision("clarify", f"Do you want me to {row.label} {quote or 'it'} now?")
        if "quote" in row.required() and not quote:  # P7 (other missing slots are asked by the dispatcher)
            return Decision("choose_deal")
        return Decision("plan")  # P8
