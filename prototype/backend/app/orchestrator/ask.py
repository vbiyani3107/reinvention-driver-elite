"""W6: read-only questions. The LLM sees facts and returns text; it has no way to change anything."""
from __future__ import annotations

import json
import re

ASK_SYSTEM = (
    "Answer the seller's question using only the facts given. If the facts don't contain the answer, say so. "
    "Plain words, at most four sentences. You cannot change anything; for changes, tell them to ask you to check, "
    "fix or submit a quote."
)


class Asker:
    def __init__(self, store, llm):
        self.store, self.llm = store, llm

    def facts(self, user_id: str) -> dict:
        quotes = [{"quote_id": q["quote_id"], "account": q["account_name"], "version": int(q["quote_version"]),
                   "status": q["quote_status"], "license_model": q["license_model"], "acv_eur": q["total_acv_eur"],
                   "days_in_approval": q["days_in_approval"], "rejection_reason": q["rejection_reason_code"]}
                  for q in self.store.quotes_for(user_id)]
        opps = [{"opp_id": o["opp_id"], "account": o["account_name"], "stage": o["opp_stage"],
                 "estimated_acv_eur": o["estimated_acv_eur"]} for o in self.store.opportunities_for(user_id)]
        return {"quotes": quotes, "opportunities": opps}

    def answer(self, user_id: str, question: str) -> str:
        facts = self.facts(user_id)
        if self.llm.available:
            reply = self.llm.complete(ASK_SYSTEM, f"Facts (JSON):\n{json.dumps(facts, default=str)}\n\nQuestion: {question}", 400)
            if reply:
                return reply
        return self._basic(facts, question)

    @staticmethod
    def _basic(facts: dict, question: str) -> str:
        if re.search(r"stuck|waiting|longest|slow", question.lower()):
            waiting = sorted((q for q in facts["quotes"] if q["status"] == "Submitted"), key=lambda q: -(q["days_in_approval"] or 0))
            if not waiting:
                return "None of your quotes are waiting with an approver right now."
            return "Waiting with approvers: " + "; ".join(f"{q['account']} {q['quote_id']} ({q['days_in_approval'] or 0:.0f} days)" for q in waiting)
        listed = "; ".join(f"{q['account']} v{q['version']} {q['quote_id']}: {q['status']}" for q in facts["quotes"])
        return f"Your quotes: {listed}. (Basic mode: ask me to check, fix, submit or explain a quote.)"
