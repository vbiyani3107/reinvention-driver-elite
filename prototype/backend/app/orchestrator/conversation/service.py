"""Chat front door: message → intents → policy → workflow, with typed confirms and a queue of actions."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Callable, List, Optional, Sequence, Tuple, Type

from .catalogue import Catalogue
from .policy import Decision, Policy
from .ports import Audit, Deals, Engine, Intent, Pending, State
from .understand import control, looks_like_meeting_text, meeting_source_hint, resolve

CHANNEL = "chat"
PASTE_OR_UPLOAD = "Paste the summary or your notes here, or upload the file under Submit a deal → Meeting summary."
OFFER_TEXT = ("Upload the Excel offer or a meeting summary under Submit a deal, or paste the meeting summary or "
              "your notes here. I'll build the draft quote and check it.")
USE_THE_CARD = "Use Confirm on the card above: it needs your choices."

SCHEMA = """CREATE TABLE IF NOT EXISTS conversation_state (
  user_id TEXT PRIMARY KEY, current_quote TEXT, pending TEXT, queue TEXT,
  clarify_count INTEGER NOT NULL DEFAULT 0, updated_at TEXT NOT NULL)"""


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def text_card(text: str, **extra) -> dict:
    return {"type": "text", "text": text, **extra}


def yes_no(kind: str, text: str) -> dict:
    return {"type": kind, "text": text,
            "options": [{"label": "Yes", "message": "yes"}, {"label": "No", "message": "no"}]}


class StateStore:
    """One row per user (spec 6.1), in the app's SQLite database."""

    def __init__(self, conn, now: Callable[[], datetime] = utcnow):
        self.conn, self.now = conn, now

    def load(self, user_id: str) -> State:
        row = self.conn.execute("SELECT current_quote, pending, queue, clarify_count FROM conversation_state "
                                "WHERE user_id = ?", (user_id,)).fetchone()
        if row is None:
            return State(user_id)
        return State(user_id, row[0], Pending.from_dict(json.loads(row[1])) if row[1] else None,
                     [Intent.from_dict(d) for d in json.loads(row[2] or "[]")], int(row[3]))

    def save(self, state: State) -> None:
        self.conn.execute("DELETE FROM conversation_state WHERE user_id = ?", (state.user_id,))
        self.conn.execute(
            "INSERT INTO conversation_state (user_id, current_quote, pending, queue, clarify_count, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (state.user_id, state.current_quote, json.dumps(state.pending.to_dict()) if state.pending else None,
             json.dumps([i.to_dict() for i in state.queue]), state.clarify_count, self.now().isoformat()))
        self.conn.commit()


class ConversationService:
    def __init__(self, *, engine: Engine, deals: Deals, audit: Audit, states: StateStore, catalogue: Catalogue,
                 understander, now: Callable[[], datetime] = utcnow,
                 user_errors: Tuple[Type[BaseException], ...] = (ValueError, PermissionError, KeyError),
                 ttl: timedelta = timedelta(minutes=30)):
        self.engine, self.deals, self.audit, self.states = engine, deals, audit, states
        self.catalogue, self.understander, self.now = catalogue, understander, now
        self.policy = Policy(catalogue, deals)
        self.user_errors, self.ttl = user_errors, ttl

    # ---- entry points ----

    def handle(self, user_id: str, persona: str, text: str, quote_id: Optional[str] = None,
               attachments: Optional[Sequence[str]] = None) -> List[dict]:
        """One chat message. `attachments` is file text: it is never read here, so it can't create an intent."""
        state = self.states.load(user_id)
        if quote_id:
            state.current_quote = quote_id
        try:
            cards = self._handle(state, persona, text)
        except self.user_errors as e:
            state.pending = None
            cards = [text_card(f"I couldn't find {e.args[0]}." if isinstance(e, KeyError) else str(e))]
            cards += self._drop_queue(state)
        self.states.save(state)
        return cards

    def after_confirm(self, user_id: str, run_id: str, result: dict) -> List[dict]:
        """Call after a confirm from either channel, so the next queued action is offered."""
        state = self.states.load(user_id)
        pending = state.pending
        if pending is not None and pending.run_id != run_id:
            return []
        state.pending = None
        cards = self._settle(state, result, pending.quote_id if pending else None)
        self.states.save(state)
        return cards

    def preview(self, user_id: str, persona: str, text: str,
                quote_id: Optional[str] = None) -> Tuple[List[Intent], Optional[Decision]]:
        """Read-only: how a message is understood and what policy says about its first intent. For tests and evals."""
        state = self.states.load(user_id)
        if quote_id:
            state.current_quote = quote_id
        meeting = self._prepass(text)
        intents = [meeting] if meeting else self._interpret(state, text)
        return intents, self.policy.decide(intents[0], user_id, persona) if intents else None

    # ---- one message ----

    def _handle(self, state: State, persona: str, text: str) -> List[dict]:
        expired = self._drop_expired(state)
        word = control(text)
        if word == "cancel":
            return self._cancel(state)
        if word == "confirm":
            if state.pending is None:
                return [text_card("This confirmation has expired. Ask me again." if expired
                                  else "Nothing is waiting for your confirmation.")]
            return self._yes(state, persona)
        meeting = self._prepass(text)
        if meeting is not None:
            state.pending, state.queue, state.clarify_count = None, [], 0
            self._audit(state, "understood", input=f"<meeting text, {len(text.splitlines())} lines>",
                        output=[{"name": meeting.name, "source": meeting.source}], confidence=meeting.confidence)
            return self._step(state, persona, meeting)
        pending = state.pending
        if pending is not None and pending.awaiting_text:
            return self._take_text(state, text)
        if pending is not None and pending.kind == "choose_deal":
            refs = resolve(text, state.user_id, self.deals)
            if refs.how in ("id", "account"):
                state.pending = None
                pending.intent.slots.pop("candidates", None)
                pending.intent.slots["quote"] = refs.quote
                return self._step(state, persona, pending.intent)
        return self._understand(state, persona, text)

    @staticmethod
    def _prepass(text: str) -> Optional[Intent]:
        """A pasted summary is data for Capture: it never reaches the understanders (conversation spec 7)."""
        if not looks_like_meeting_text(text):
            return None
        return Intent("capture_meeting", {"meeting_text": text}, 1.0, False, "keywords")

    def _interpret(self, state: State, text: str) -> List[Intent]:
        refs = resolve(text, state.user_id, self.deals, state.current_quote)
        summary = {"current_quote": state.current_quote,
                   "pending": state.pending.kind if state.pending else None,
                   "queue": [i.name for i in state.queue]}
        intents = self.understander.understand(text, summary)
        for n, intent in enumerate(intents):
            if refs.other_user:
                intent.slots["other_user"] = refs.other_user
            if "question" in self.catalogue.get(intent.name).slots:
                intent.slots.setdefault("question", text)
            if intent.slots.get("quote"):
                continue
            if n == 0 and refs.candidates:
                intent.slots["candidates"] = refs.candidates
            elif refs.quote and (n == 0 or refs.how != "context"):
                intent.slots["quote"] = refs.quote  # later steps get the current quote when they start
        return intents

    def _understand(self, state: State, persona: str, text: str) -> List[dict]:
        intents = self._interpret(state, text)
        if not intents:
            return self._unclear(state)
        state.clarify_count = 0
        self._audit(state, "understood", input=text, output=[i.to_dict() for i in intents],
                    confidence=min(i.confidence for i in intents))
        state.queue = intents[1:]  # a new request replaces any earlier queue
        cards: List[dict] = []
        if state.queue:
            plan = ", then ".join(self.catalogue.get(i.name).label for i in intents)
            cards.append(text_card(f"I'll do {len(intents)} things: {plan}. I'll check with you before each change."))
            self._audit(state, "queued", output=[i.name for i in state.queue])
        return cards + self._step(state, persona, intents[0])

    def _step(self, state: State, persona: str, intent: Intent) -> List[dict]:
        decision = self.policy.decide(intent, state.user_id, persona)
        quote = intent.slots.get("quote")
        if decision.kind in ("refuse", "later", "not_found"):
            step = "contact_named" if decision.kind == "later" else "refused"
            self._audit(state, step, quote_id=quote, output={"intent": intent.name, "contact": decision.contact},
                        reason=decision.text)
            return [text_card(decision.text, contact=decision.contact)] + self._drop_queue(state)
        if decision.kind == "clarify":
            sure = Intent(intent.name, dict(intent.slots), 1.0, False, "confirmed")
            state.pending = self._pending("clarify", quote_id=quote, intent=sure)
            self._audit(state, "clarified", quote_id=quote, output={"intent": intent.name},
                        reason="write asked as a question or low confidence")
            return [yes_no("clarify", decision.text)]
        if decision.kind == "choose_deal":
            state.pending = self._pending("choose_deal", intent=intent)
            return [self._choose_deal(state.user_id, intent.slots.get("candidates"))]
        if quote:
            state.current_quote = quote
        card = self._dispatch(state, persona, intent)
        return [card] + self._settle(state, card, None)

    # ---- waiting cards ----

    def _yes(self, state: State, persona: str) -> List[dict]:
        pending = state.pending
        if pending.kind == "confirm":
            if pending.needs_text:
                pending.awaiting_text = True
                return [text_card("What reason should I record for this change?")]
            state.pending = None
            result = self.engine.confirm(state.user_id, pending.run_id, pending.token, None, None, CHANNEL)
            return [result] + self._settle(state, result, pending.quote_id)
        if pending.kind == "override":
            return [text_card("Tell me the reason for submitting with open issues, and I'll record it.")]
        if pending.kind == "capture":
            return [text_card(USE_THE_CARD)]
        if pending.kind in ("clarify", "next_step"):
            state.pending = None
            return self._step(state, persona, pending.intent)
        return [text_card("Pick a deal from the list above, or type its quote id.")]

    def _take_text(self, state: State, text: str) -> List[dict]:
        pending, state.pending = state.pending, None
        if pending.kind == "override":
            card = self.engine.submit(state.user_id, pending.quote_id, text, CHANNEL)
            return [card] + self._settle(state, card, None)
        texts = {fix_id: text for fix_id in pending.needs_text}
        result = self.engine.confirm(state.user_id, pending.run_id, pending.token, texts, text, CHANNEL)
        return [result] + self._settle(state, result, pending.quote_id)

    def _settle(self, state: State, card: dict, source_quote: Optional[str]) -> List[dict]:
        """After a card is shown: remember what it waits for, or offer the next queued action."""
        new_quote = card.get("quote_id")
        if new_quote:
            if source_quote and new_quote != source_quote:  # a fix made a new working version
                for queued in state.queue:
                    if queued.slots.get("quote") == source_quote:
                        queued.slots["quote"] = new_quote
            state.current_quote = new_quote
        if card.get("type") == "confirm":
            needs = [i["fix_id"] for i in card.get("items", []) if i.get("needs_text") or i.get("needs_reason")]
            state.pending = self._pending("confirm", run_id=card["run_id"], token=card["token"],
                                          quote_id=new_quote, needs_text=needs)
            return []
        if card.get("type") == "override_needed":
            state.pending = self._pending("override", quote_id=new_quote, awaiting_text=True)
            return []
        if card.get("type") == "capture_confirm":
            state.pending = self._pending("capture", run_id=card["run_id"], token=card["token"])
            return []
        if card.get("type") == "choose_fix" or not state.queue:
            return []
        queued = state.queue.pop(0)
        if not queued.slots.get("quote") and state.current_quote:
            queued.slots["quote"] = state.current_quote
        sure = Intent(queued.name, queued.slots, 1.0, False, "confirmed")
        state.pending = self._pending("next_step", quote_id=sure.slots.get("quote"), intent=sure)
        label = self.catalogue.get(sure.name).label
        return [yes_no("next_step", f"Next: {label} {sure.slots.get('quote') or 'it'}?")]

    def _cancel(self, state: State) -> List[dict]:
        if state.pending is None and not state.queue:
            return [text_card("There's nothing to cancel.")]
        self._audit(state, "cancelled", output={"pending": state.pending.kind if state.pending else None,
                                                "queue": [i.name for i in state.queue]})
        state.pending, state.queue = None, []
        return [text_card("Cancelled. Nothing more will run.")]

    def _unclear(self, state: State) -> List[dict]:
        state.clarify_count += 1
        if state.clarify_count >= 2:
            state.clarify_count = 0
            contact = self.catalogue.default_contact
            self._audit(state, "contact_named", output={"contact": contact}, reason="unclear twice")
            return [text_card(f"I'm still not sure what you need. {contact} can help with this deal.",
                              contact=contact)]
        self._audit(state, "clarified", reason="unclear")
        return [{"type": "clarify", "text": "I didn't catch that. What would you like to do?",
                 "options": [{"label": "Check a quote", "message": "will this pass?"},
                             {"label": "What can you do?", "message": "help"}]}]

    def _drop_queue(self, state: State) -> List[dict]:
        if not state.queue:
            return []
        skipped = ", ".join(self.catalogue.get(i.name).label for i in state.queue)
        state.queue = []
        return [text_card(f"I stopped there. Not done: {skipped}.")]

    def _drop_expired(self, state: State) -> bool:
        pending = state.pending
        if pending is not None and self.now() - datetime.fromisoformat(pending.created_at) > self.ttl:
            state.pending = None
            return True
        return False

    # ---- running an intent ----

    def _dispatch(self, state: State, persona: str, intent: Intent) -> dict:
        user, quote, name = state.user_id, intent.slots.get("quote"), intent.name
        if name == "precheck":
            return self.engine.precheck(user, quote, CHANNEL)
        if name == "explain_rejection":
            return self.engine.explain_rejection(user, quote, CHANNEL)
        if name == "submit":
            return self.engine.submit(user, quote, intent.slots.get("override_reason"), CHANNEL)
        if name == "apply_fix":
            return self._fix(user, quote, intent.slots.get("fix_kinds") or [])
        if name == "capture_meeting":
            text = intent.slots.get("meeting_text")
            if not text:
                return text_card(PASTE_OR_UPLOAD)
            return self.engine.capture_meeting(user, text, meeting_source_hint(text), CHANNEL)
        if name == "offer":
            return text_card(OFFER_TEXT)
        if name == "help":
            return self._help(persona)
        if name == "contact":
            return self._contact(state, intent.slots.get("question", ""))
        if name == "out_of_scope":
            return text_card('I help with your deals: checking, fixing, submitting and explaining quotes. '
                             'Type "help" to see what I can do.')
        return text_card(self.engine.ask(user, intent.slots.get("question", "")))

    def _fix(self, user: str, quote: str, kinds: List[str]) -> dict:
        fixes = [f for f in self.engine.assess(quote)["fixes"] if f.get("changes")]
        chosen = fixes if "all" in kinds else [
            f for f in fixes
            if f["rule_id"] in kinds or ("remove" in kinds and any(c["op"] == "remove_line" for c in f["changes"]))]
        if not chosen:
            return {"type": "choose_fix", "quote_id": quote, "text": "Which fix should I prepare?",
                    "options": [{"fix_id": f["fix_id"], "summary": f["summary"]} for f in fixes]}
        return self.engine.propose_fix(user, quote, [f["fix_id"] for f in chosen], CHANNEL)

    def _help(self, persona: str) -> dict:
        lines = [f'• {r.description} Try: "{r.samples[0]}"'
                 for r in self.catalogue.available(persona) if r.workflow and r.samples]
        return text_card("Here's what I can do for you now:\n" + "\n".join(lines))

    def _contact(self, state: State, question: str) -> dict:
        topic = self.catalogue.match_keywords(question, skip={"contact", "help", "approve"})
        contact = topic.contact if topic else self.catalogue.default_contact
        self._audit(state, "contact_named", input=question, output={"contact": contact})
        return text_card(f"For that, ask {contact}.", contact=contact)

    def _choose_deal(self, user: str, candidates: Optional[List[str]]) -> dict:
        latest = {}
        for q in self.deals.quotes_for(user):  # ordered by version: keep the latest per opportunity
            latest[q["opp_id"]] = q
        options = [q for q in latest.values() if not candidates or q["quote_id"] in candidates]
        return {"type": "choose_deal", "text": "Which deal do you mean?",
                "options": [{"quote_id": q["quote_id"], "message": q["quote_id"],
                             "label": f"{q['account_name']} v{int(q['quote_version'])} ({q['quote_status']})"}
                            for q in options]}

    # ---- helpers ----

    def _pending(self, kind: str, **fields) -> Pending:
        return Pending(kind, self.now().isoformat(), **fields)

    def _audit(self, state: State, step: str, **entry) -> None:
        self.audit.record(actor="orchestrator", on_behalf_of=state.user_id, channel=CHANNEL,
                          workflow="conversation", step=step, **entry)
