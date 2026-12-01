"""Test doubles for the conversation package. Ids are shaped like the real data; values are not the CSV rows."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Callable, List, Optional, Union

LARS = "AE-009"
HERO = "Q-2025-00033"      # Van der Berg Holdings v2, Rejected
HERO_V1 = "Q-2025-00031"   # Van der Berg Holdings v1, Rejected
MUNICH = "Q-2025-00050"    # Munich Tech GmbH v1, Draft
OTHER = "Q-2025-00001"     # another seller's quote (AE-021)
WORKING = "Q-2026-W0001"   # working version created by a confirmed fix

QUOTES = [
    {"quote_id": HERO_V1, "opp_id": "OPP-2025-00089", "account_name": "Van der Berg Holdings",
     "quote_version": "1", "quote_status": "Rejected", "sales_rep_id": LARS},
    {"quote_id": HERO, "opp_id": "OPP-2025-00089", "account_name": "Van der Berg Holdings",
     "quote_version": "2", "quote_status": "Rejected", "sales_rep_id": LARS},
    {"quote_id": MUNICH, "opp_id": "OPP-SYN-0001", "account_name": "Munich Tech GmbH",
     "quote_version": "1", "quote_status": "Draft", "sales_rep_id": LARS},
    {"quote_id": OTHER, "opp_id": "OPP-2025-00001", "account_name": "Chicago Manufacturing",
     "quote_version": "1", "quote_status": "Draft", "sales_rep_id": "AE-021"},
]
# Found by quote() but not listed by quotes_for(), like a fresh working version.
EXTRA = [{"quote_id": WORKING, "opp_id": "OPP-2025-00089", "account_name": "Van der Berg Holdings",
          "quote_version": "3", "quote_status": "Working", "sales_rep_id": LARS}]

FIXES = [
    {"fix_id": "R3:quote", "rule_id": "R3", "summary": "Rephase Year 1 to 50%",
     "changes": [{"op": "set_year1"}], "needs_text": False, "needs_reason": False},
    {"fix_id": "R7:BOM-00143", "rule_id": "R7", "summary": "Swap ERP Finance (Perpetual) for its successor",
     "changes": [{"op": "swap_sku"}], "needs_text": False, "needs_reason": False},
    {"fix_id": "R5:BOM-00142", "rule_id": "R5", "summary": "Remove the AI capacity unit",
     "changes": [{"op": "remove_line"}], "needs_text": False, "needs_reason": True},
    {"fix_id": "R11:FLAG-00073", "rule_id": "R11", "summary": "Add a mitigation for the Blocker flag",
     "changes": [], "needs_text": False, "needs_reason": False},
]


class FakeDeals:
    def quotes_for(self, user_id: str) -> List[dict]:
        return [q for q in QUOTES if q["sales_rep_id"] == user_id]

    def quote(self, quote_id: str) -> Optional[dict]:
        return next((q for q in QUOTES + EXTRA if q["quote_id"] == quote_id), None)


class FakeEngine:
    """Stands in for the Phase 1 WorkflowEngine. Records every call; cards follow the Engine port."""

    def __init__(self):
        self.calls: List[tuple] = []
        self.runs: dict = {}
        self.fail_confirm: Optional[Exception] = None

    @property
    def writes(self) -> List[tuple]:
        return [c for c in self.calls if c[0] in ("propose_fix", "submit", "confirm")]

    def _new_run(self, kind: str, quote_id: str, fix_ids=()) -> tuple:
        n = len(self.runs) + 1
        run_id, token = f"run-{n}", f"tok-{n}"
        self.runs[run_id] = {"token": token, "kind": kind, "quote_id": quote_id, "fix_ids": list(fix_ids)}
        return run_id, token

    def precheck(self, user_id, quote_id, channel):
        self.calls.append(("precheck", quote_id))
        return {"type": "issues", "quote_id": quote_id, "readiness": "Fix needed", "text": "4 issues"}

    def explain_rejection(self, user_id, quote_id, channel):
        self.calls.append(("explain_rejection", quote_id))
        return {"type": "text", "quote_id": quote_id, "text": "Rejected: PHASING_NONCOMPLIANT (R3)."}

    def ask(self, user_id, question):
        self.calls.append(("ask", question))
        return f"Answer to: {question}"

    def assess(self, quote_id):
        self.calls.append(("assess", quote_id))
        return {"fixes": FIXES}

    def propose_fix(self, user_id, quote_id, fix_ids, channel):
        self.calls.append(("propose_fix", quote_id, tuple(fix_ids)))
        run_id, token = self._new_run("fix", quote_id, fix_ids)
        items = [{"fix_id": f["fix_id"], "summary": f["summary"], "needs_text": f["needs_text"],
                  "needs_reason": f["needs_reason"]} for f in FIXES if f["fix_id"] in fix_ids]
        return {"type": "confirm", "kind": "fix", "run_id": run_id, "token": token, "quote_id": quote_id,
                "items": items, "text": "Confirm these changes?"}

    def submit(self, user_id, quote_id, override_reason, channel):
        self.calls.append(("submit", quote_id, override_reason))
        if quote_id == HERO and not override_reason:
            return {"type": "override_needed", "quote_id": quote_id,
                    "text": "3 red items are open. Give a reason to submit anyway."}
        return {"type": "status", "quote_id": quote_id, "outcome": "human",
                "text": "Sent to Jonas Weber (First Approver).", "override_reason": override_reason}

    def capture_meeting(self, user_id, text, source, channel):
        self.calls.append(("capture_meeting", source))  # a proposal, not a D365 write, so not in `writes`
        run_id, token = self._new_run("capture", None)
        return {"type": "capture_confirm", "run_id": run_id, "token": token, "quote_id": None,
                "text": "Here's what I found in your meeting summary."}

    def confirm(self, user_id, run_id, token, texts, reason, channel):
        self.calls.append(("confirm", run_id, token, dict(texts or {}), reason))
        if self.fail_confirm is not None:
            raise self.fail_confirm
        run = self.runs[run_id]
        if run["token"] != token:
            raise PermissionError("This confirmation was refused.")
        needed = [f["fix_id"] for f in FIXES if f["fix_id"] in run["fix_ids"] and (f["needs_text"] or f["needs_reason"])]
        if any(not (texts or {}).get(fix_id) for fix_id in needed):
            raise ValueError("A reason is needed for removing the AI unit.")
        return {"type": "issues", "quote_id": WORKING, "readiness": "Needs approval", "text": "Fixes applied."}


class FakeAudit:
    def __init__(self):
        self.entries: List[dict] = []

    def record(self, **entry) -> int:
        self.entries.append(entry)
        return len(self.entries)

    def steps(self) -> List[str]:
        return [e["step"] for e in self.entries]


class FakeModel:
    """Returns the given replies in order (or calls a function). Records every prompt it was sent."""

    def __init__(self, replies: Union[List[Optional[str]], Callable[[str], Optional[str]]], available: bool = True):
        self.replies, self.available = replies, available
        self.prompts: List[str] = []

    def complete(self, system: str, prompt: str, max_tokens: int = 500) -> Optional[str]:
        self.prompts.append(prompt)
        if callable(self.replies):
            return self.replies(prompt)
        return self.replies.pop(0) if self.replies else None


class Clock:
    def __init__(self):
        self.t = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        return self.t

    def advance(self, minutes: int) -> None:
        self.t += timedelta(minutes=minutes)
