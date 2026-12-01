"""Workflow engine: fixed steps, confirm gates, re-check only what changed. Rules decide; the LLM only explains."""
from __future__ import annotations

import datetime as dt
import json
from typing import Dict, List, Optional

from ..agents_fallback import capture
from ..agents_fallback.fixes import OWNER
from ..guardrails import (GuardrailError, assert_auto_approve_allowed, assert_can_read, assert_can_write,
                          assert_opp_owner, assert_owner, new_token)
from ..mocks.d365 import D365Faults
from ..rules.ruleset import RULESET
from ..store.meetings import MeetingStore
from .errors import SaveFailed, WorkflowError
from .meeting_capture import MeetingCapture

READY, FIX_NEEDED, NEEDS_APPROVAL = "Ready", "Fix needed", "Needs approval"
CHECKERS = ("configuration", "deal_checker")  # independent, so their Foundry calls run in parallel (spec 4.2)

REASON_RULES = {
    "DATA_ERROR": ["R1"], "MISSING_MCCA": ["R8"], "DHI_FLAG_UNRESOLVED": ["R11"],
    "PHASING_NONCOMPLIANT": ["R3"], "NONSTANDARD_TC": ["R9"], "MISSING_JUSTIFICATION": ["R10"],
    "PRICE_BELOW_LEP": ["R4"],
}


def _remap_ids(d: dict, id_map: Dict[str, str]) -> dict:
    out = dict(d)
    for k in ("bom_id", "flag_id"):
        if out.get(k) in id_map:
            out[k] = id_map[out[k]]
    return out


class WorkflowEngine:
    def __init__(self, store, gateway, audit, bus, directory, settings):
        self.store, self.gateway, self.audit = store, gateway, audit
        self.bus, self.directory, self.settings = bus, directory, settings
        self.meetings = MeetingStore(store.conn)
        self.d365 = D365Faults()
        self.capture = MeetingCapture(self, self.meetings, self.d365)

    # ---- shared ----------------------------------------------------------
    def _check(self, quote_id: str, only: Optional[List[str]] = None) -> List[dict]:
        return [i for a in CHECKERS for i in self.gateway.invoke(a, {"quote_id": quote_id, "only": only})["issues"]]

    def _fixes(self, quote_id: str, issues: List[dict]) -> List[dict]:
        return [f for a in CHECKERS for f in self.gateway.invoke(a, {"quote_id": quote_id, "issues": issues})["fixes"]]

    def assess(self, quote_id: str, only: Optional[List[str]] = None) -> dict:
        return self._complete(quote_id, self._check(quote_id, only), RULESET["version"])

    def _complete(self, quote_id: str, issues: List[dict], version: str) -> dict:
        fixes = self._fixes(quote_id, issues)
        route = self.gateway.invoke("routing", {"quote_id": quote_id, "issues": issues})
        return {"issues": issues, "fixes": fixes, "route": route, "rule_set_version": version}

    @staticmethod
    def readiness(assessment: dict) -> str:
        if assessment["issues"]:
            return FIX_NEEDED
        return READY if assessment["route"]["outcome"] == "auto_approved" else NEEDS_APPROVAL

    def _issues_card(self, quote_id: str, a: dict, extra: Optional[dict] = None) -> dict:
        fixes = {f["fix_id"]: f for f in a["fixes"]}
        explained = self._explanations(quote_id, a)
        items = []
        for issue in a["issues"]:
            fix = fixes.get(issue["key"])
            text = explained.get(issue["key"]) or self.gateway.invoke(
                "explainer", {"kind": "issue", "data": {"issue": issue, "fix": fix}})["text"]
            items.append({"key": issue["key"], "rule_id": issue["rule_id"], "severity": issue["severity"],
                          "title": issue["title"], "text": text, "bom_id": issue.get("bom_id"), "fix": fix})
        gateway = "foundry" if explained else ("none" if not a["issues"] else "fallback")
        h = self.store.quote(quote_id)
        card = {"type": "issues", "quote_id": quote_id, "quote_status": h["quote_status"],
                "version": int(h["quote_version"]), "status": self.readiness(a), "issues": items, "route": a["route"],
                "gateway": gateway}
        card.update(extra or {})
        return card

    def _explanations(self, quote_id: str, a: dict) -> Dict[str, str]:
        """Wording from the Foundry agents: one call per checking agent, in parallel.
        Empty when Foundry can't answer; the Explainer templates fill the gap."""
        fixes = {f["fix_id"]: f for f in a["fixes"]}
        requests = []
        for agent in CHECKERS:
            mine = [i for i in a["issues"] if OWNER.get(i["rule_id"]) == agent]
            if mine:
                requests.append((agent, {"quote_id": quote_id, "issues": mine,
                                         "fixes": [fixes[i["key"]] for i in mine if i["key"] in fixes]}))
        out: Dict[str, str] = {}
        for reply in self.gateway.explain_many(requests):
            if reply:
                out.update(reply["explanations"])
        return out

    def _run_row(self, run_id: str):
        return self.store.conn.execute("SELECT * FROM workflow_runs WHERE run_id=?", (run_id,)).fetchone()

    def _writer(self, user_id: str, workflow: str, quote_id: Optional[str], channel: str) -> None:
        """Refuse a read-only sign-in before any write path starts, and record the refusal."""
        try:
            assert_can_write(self.directory, user_id)
        except GuardrailError as e:
            self.audit.record(actor=user_id, on_behalf_of=user_id, channel=channel, workflow=workflow,
                              step="read_only_refused", quote_id=quote_id, reason=str(e))
            raise

    # ---- W1 pre-check ----------------------------------------------------
    def precheck(self, user_id: str, quote_id: str, channel: str = "gui") -> dict:
        assert_can_read(self.store, self.directory, user_id, quote_id)
        a = self.assess(quote_id)
        card = self._issues_card(quote_id, a)
        self.audit.record(actor="orchestrator", on_behalf_of=user_id, channel=channel, workflow="W1", step="precheck",
                          quote_id=quote_id, output={"status": card["status"], "issues": [i["key"] for i in a["issues"]]},
                          rule_set_version=a["rule_set_version"], confidence=1.0, gateway=card["gateway"])
        return card

    # ---- W2 apply fix ----------------------------------------------------
    def propose_fix(self, user_id: str, quote_id: str, fix_ids: List[str], channel: str = "gui") -> dict:
        self._writer(user_id, "W2", quote_id, channel)
        assert_owner(self.store, user_id, quote_id)
        a = self.assess(quote_id)
        chosen = [f for f in a["fixes"] if f["fix_id"] in set(fix_ids)]
        if not chosen:
            raise WorkflowError("Those fixes no longer apply. Run the pre-check again to see what's open.")
        applicable = [f for f in chosen if f["changes"]]
        manual = [f["summary"] for f in chosen if not f["changes"]]
        if not applicable:
            raise WorkflowError("These need a person or a document, so I can't change them for you: " + " ".join(manual))
        run_id, token = new_token()[:12], new_token()
        payload = {"fix_ids": [f["fix_id"] for f in applicable], "issues": a["issues"]}
        self.store.conn.execute(
            "INSERT INTO workflow_runs VALUES (?,?,?,?,?,?,?,?,?)",
            (run_id, user_id, "W2", quote_id, json.dumps(payload), token, "awaiting_confirm", channel,
             dt.datetime.now().isoformat(timespec="seconds")),
        )
        self.store.conn.commit()
        self.audit.record(actor="orchestrator", on_behalf_of=user_id, channel=channel, workflow="W2", step="proposed",
                          quote_id=quote_id, output=payload["fix_ids"], rule_set_version=a["rule_set_version"], confidence=1.0)
        items = [{k: f[k] for k in ("fix_id", "summary", "eur_effect", "needs_text", "needs_reason", "draft_text")} for f in applicable]
        return {"type": "confirm", "run_id": run_id, "token": token, "quote_id": quote_id, "items": items,
                "manual": manual, "text": "I'll make these changes in CPQ. Confirm?"}

    def confirm(self, user_id: str, run_id: str, token: str, texts: Optional[Dict[str, str]] = None,
                reason: Optional[str] = None, channel: str = "gui") -> dict:
        row = self._run_row(run_id)
        self._writer(user_id, "W2", row["quote_id"] if row else None, channel)
        if row is None or row["workflow"] != "W2" or row["status"] != "awaiting_confirm":
            raise WorkflowError("This confirmation has expired. Ask me again.")
        if row["user_id"] != user_id or row["token"] != token:
            self.audit.record(actor=user_id, on_behalf_of=row["user_id"], channel=channel, workflow="W2",
                              step="confirm_refused", quote_id=row["quote_id"], reason="token or user mismatch")
            raise GuardrailError("Only the person who was asked can confirm this change.")
        quote_id = row["quote_id"]
        assert_owner(self.store, user_id, quote_id)
        payload, texts = json.loads(row["payload"]), texts or {}
        fresh = {f["fix_id"]: f for f in self.assess(quote_id)["fixes"]}
        fixes = [fresh[fid] for fid in payload["fix_ids"] if fid in fresh]
        for f in fixes:
            given = (texts.get(f["fix_id"]) or "").strip()
            if f["needs_text"] and not given:
                raise WorkflowError(f"Please add the text for: {f['summary']}")
            if f["needs_reason"] and not (given or (reason or "").strip()):
                raise WorkflowError(f"Please give a reason for: {f['summary']}")

        working_id, id_map = self.store.ensure_working(quote_id)
        if working_id != quote_id:
            self.audit.record(actor="orchestrator", on_behalf_of=user_id, channel=channel, workflow="W2",
                              step="working_version_created", quote_id=working_id, input={"source_quote_id": quote_id},
                              confirmed_by=user_id)
        applied, rechecks = [], set()
        for f in sorted(fixes, key=lambda f: f["rule_id"] == "R3"):  # rephasing last: it depends on the other lines
            rechecks.update(f["recheck"])
            text = (texts.get(f["fix_id"]) or reason or "").strip() or None
            if f["rule_id"] == "R3":
                f = self._fresh_fix(working_id, "R3")
                if f is None or not f["changes"]:
                    continue
                changes = f["changes"]
            else:
                changes = [self._fill(_remap_ids(c, id_map), text) for c in f["changes"]]
            for c in changes:
                self.store.apply_change(working_id, c)
            self.audit.record(actor=f"agent:{OWNER[f['rule_id']]}", on_behalf_of=user_id, channel=channel, workflow="W2",
                              step="fix_applied", quote_id=working_id, input={"fix_id": f["fix_id"], "changes": changes},
                              output={"summary": f["summary"], "eur_effect": f["eur_effect"]},
                              rule_set_version=RULESET["version"], confidence=1.0, confirmed_by=user_id, reason=text)
            applied.append(f["summary"])
        self.store.conn.execute("UPDATE workflow_runs SET status='done' WHERE run_id=?", (run_id,))
        # Other pending proposals were built against lines that have just changed.
        self.store.conn.execute(
            "UPDATE workflow_runs SET status='expired' WHERE status='awaiting_confirm' AND quote_id IN (?, ?)",
            (quote_id, working_id))
        self.store.conn.commit()

        # Re-run only the affected rules; keep the earlier results for the rest.
        new_issues = self._check(working_id, sorted(rechecks))
        kept = []
        for issue in payload["issues"]:
            if issue["rule_id"] not in rechecks:
                moved = _remap_ids(issue, id_map)
                moved["key"] = f"{moved['rule_id']}:{moved.get('bom_id') or moved.get('flag_id') or 'quote'}"
                kept.append(moved)
        a = self._complete(working_id, kept + new_issues, RULESET["version"])
        return self._issues_card(working_id, a, {
            "applied": applied, "rechecked": sorted(rechecks),
            "source_quote_id": quote_id if working_id != quote_id else None,
        })

    def _fresh_fix(self, quote_id: str, rule_id: str) -> Optional[dict]:
        issues = self._check(quote_id, [rule_id])
        if not issues:
            return None
        return self._fixes(quote_id, issues)[0]

    @staticmethod
    def _fill(change: dict, text: Optional[str]) -> dict:
        if change["op"] in ("set_line_text", "set_flag_mitigation"):
            change["text"] = text
        if change["op"] == "remove_line":
            change["reason"] = text
        return change

    # ---- W4 submit and route ---------------------------------------------
    def submit(self, user_id: str, quote_id: str, override_reason: Optional[str] = None, channel: str = "gui") -> dict:
        self._writer(user_id, "W4", quote_id, channel)
        assert_owner(self.store, user_id, quote_id)
        if self.store.quote(quote_id)["quote_status"] in ("Submitted", "Approved"):
            raise WorkflowError(f"{quote_id} is already {self.store.quote(quote_id)['quote_status'].lower()}.")
        working_id, _ = self.store.ensure_working(quote_id)
        a = self.assess(working_id)
        red = [i for i in a["issues"] if i["severity"] == "red"]
        override_reason = (override_reason or "").strip() or None
        if red and not override_reason:
            return {"type": "override_needed", "quote_id": working_id, "issues": [i["title"] for i in red],
                    "text": f"{len(red)} red item(s) are still open. You can still submit, but I need your reason; the approver will see it."}
        route = a["route"]
        if route["outcome"] == "auto_approved":
            self._auto_approve(user_id, working_id, route, channel)
        else:
            first = route["chain"][0]
            self.store.update_header(working_id, {"quote_status": "Submitted", "submission_date": dt.date.today().isoformat(),
                                                  "first_approver_id": first["person_id"]})
            self.store.add_event(working_id, "Submitted", "AE", user_id, override_reason)
            self.directory.send_mail(first["person_id"], f"Decision needed: {working_id}",
                                     f"A quote is waiting for your decision. Seller's note: {override_reason or 'none'}.")
            if route.get("ooo_alternative"):
                alt = route["ooo_alternative"]
                self.bus.nudge(user_id, "approver_ooo", working_id,
                               f"{first['name']} is out of office. Route {working_id} to {alt['name']} (Super Approver) instead?",
                               {"type": "reroute", "quote_id": working_id, "to": alt})
        spoken = self.gateway.explain("routing", {"quote_id": working_id, "route": route})
        text = spoken["text"] if spoken else self.gateway.invoke("explainer", {"kind": "route", "data": route, "polish": True})["text"]
        self.audit.record(actor="agent:routing", on_behalf_of=user_id, channel=channel, workflow="W4", step="routed",
                          quote_id=working_id, output=route, rule_set_version=a["rule_set_version"], confidence=1.0,
                          confirmed_by=user_id, reason=override_reason)
        return {"type": "status", "quote_id": working_id, "outcome": route["outcome"], "text": text,
                "route": route, "override_reason": override_reason}

    def _auto_approve(self, user_id: str, quote_id: str, route: dict, channel: str) -> None:
        try:
            assert_auto_approve_allowed(self.store.quote(quote_id), route, self.settings)
        except GuardrailError as e:
            self.audit.record(actor="agent:routing", on_behalf_of=user_id, channel=channel, workflow="W4",
                              step="auto_approve_blocked", quote_id=quote_id, reason=str(e))
            raise
        today = dt.date.today().isoformat()
        self.store.update_header(quote_id, {"quote_status": "Approved", "submission_date": today,
                                            "approval_date": today, "days_in_approval": 0.0})
        self.store.add_event(quote_id, "Submitted", "AE", user_id)
        self.store.add_event(quote_id, "Approved", "Routing Agent", "AGENT-ROUTING", "Auto-approved within policy.")

    def reroute(self, user_id: str, quote_id: str, to_person_id: str, channel: str = "gui") -> dict:
        self._writer(user_id, "W4", quote_id, channel)
        assert_owner(self.store, user_id, quote_id)
        if self.store.quote(quote_id)["quote_status"] != "Submitted":
            raise WorkflowError(f"{quote_id} isn't waiting with an approver.")
        name = self.directory.person_card(to_person_id, "")["name"]
        self.store.update_header(quote_id, {"first_approver_id": to_person_id})
        self.store.add_event(quote_id, "Comment Added", "AE", user_id, f"Rerouted to {name}: approver out of office.")
        self.directory.send_mail(to_person_id, f"Decision needed: {quote_id}", "Rerouted to you while the first approver is out of office.")
        self.audit.record(actor=user_id, on_behalf_of=user_id, channel=channel, workflow="W4", step="rerouted",
                          quote_id=quote_id, output={"to": to_person_id}, confirmed_by=user_id)
        return {"type": "text", "quote_id": quote_id, "text": f"Done. {name} has {quote_id} now."}

    # ---- W3 offer → quote ------------------------------------------------
    def offer_to_quote(self, user_id: str, content: bytes, channel: str = "gui") -> dict:
        self._writer(user_id, "W3", None, channel)
        try:
            offer = capture.parse_offer(content)
        except capture.OfferError as e:
            raise WorkflowError(str(e))
        assert_opp_owner(self.store, user_id, offer["opp_id"])
        try:
            with self.store.atomic():
                quote_id = self.gateway.invoke("capture", {"offer": offer})["quote_id"]
                self.d365.check()
        except capture.OfferError as e:
            raise WorkflowError(str(e))
        except Exception as e:
            self.audit.record(actor="agent:capture", on_behalf_of=user_id, channel=channel, workflow="W3",
                              step="save_failed", reason=f"{type(e).__name__}: {e}"[:300],
                              output={"kept_for_retry": False})
            raise SaveFailed("D365 didn't accept the save, so nothing was saved. Upload the offer again.") from e
        self.audit.record(actor="agent:capture", on_behalf_of=user_id, channel=channel, workflow="W3",
                          step="draft_created", quote_id=quote_id, input={"opp_id": offer["opp_id"], "lines": len(offer["lines"])},
                          confirmed_by=user_id, reason="Seller uploaded the offer")
        card = self.precheck(user_id, quote_id, channel)
        built = f"Built draft quote {quote_id} with {len(self.store.lines(quote_id))} lines from your offer."
        spoken = self._draft_words(quote_id)
        card["text"] = f"{built} {spoken}" if spoken else built
        return card

    def _draft_words(self, quote_id: str) -> Optional[str]:
        """The Capture agent's sentence about a new draft, or None when Foundry can't answer."""
        spoken = self.gateway.explain("capture", {"quote_id": quote_id, "lines": [
            {k: l[k] for k in ("sku_id", "product_name", "quantity", "discount_pct", "is_auto_attached")}
            for l in self.store.lines(quote_id)]})
        return spoken["text"] if spoken else None

    # ---- W3 meeting summary → quote (addendum §7) -------------------------
    def capture_meeting(self, user_id: str, text: Optional[str] = None, source: Optional[str] = None,
                        filename: Optional[str] = None, content: Optional[bytes] = None, channel: str = "gui") -> dict:
        return self.capture.propose(user_id, text=text, source=source, filename=filename, content=content,
                                    channel=channel)

    def confirm_capture(self, user_id: str, run_id: str, token: str, choices: dict, channel: str = "gui") -> dict:
        return self.capture.confirm(user_id, run_id, token, choices, channel)

    def discard_capture(self, user_id: str, run_id: str, token: str, channel: str = "gui") -> dict:
        return self.capture.discard(user_id, run_id, token, channel)

    # ---- W5 explain rejection --------------------------------------------
    def explain_rejection(self, user_id: str, quote_id: str, channel: str = "gui") -> dict:
        assert_can_read(self.store, self.directory, user_id, quote_id)
        h = self.store.quote(quote_id)
        if h["quote_status"] != "Rejected":
            raise WorkflowError(f"{quote_id} wasn't rejected (status: {h['quote_status']}).")
        comments = [e["comment_text"] for e in self.store.events(quote_id) if e["event_type"] == "Rejected" and e["comment_text"]]
        issues = self._check(quote_id)
        data = {"quote_id": quote_id, "version": int(h["quote_version"]), "reason_code": h["rejection_reason_code"],
                "comments": comments, "caught_by": [i["title"] for i in issues if i["severity"] == "red"],
                "matching_rules": REASON_RULES.get(h["rejection_reason_code"] or "", [])}
        text = self.gateway.invoke("explainer", {"kind": "rejection", "data": data, "polish": True})["text"]
        self.audit.record(actor="agent:deal_checker", on_behalf_of=user_id, channel=channel, workflow="W5",
                          step="explained", quote_id=quote_id, output=data)
        return {"type": "text", "quote_id": quote_id, "text": text}

    # ---- demo: approver out of office ------------------------------------
    def simulate_ooo(self, person_id: str, on: bool) -> List[str]:
        self.directory.set_ooo(person_id, on)
        self.audit.record(actor="demo", workflow="demo", step="ooo_on" if on else "ooo_off", input={"person_id": person_id})
        if not on:
            return []
        nudged = []
        rows = self.store.conn.execute(
            "SELECT quote_id FROM quote_header WHERE quote_status='Submitted' AND first_approver_id=? AND quote_id LIKE 'Q-2026-W%'",
            (person_id,),
        ).fetchall()
        for (qid,) in rows:
            bundle = self.store.bundle(qid)
            alt = self.directory.person_card(self.directory.market_unit(bundle["opp"]["geography"])["super"], "Super Approver")
            name = self.directory.person_card(person_id, "")["name"]
            self.bus.nudge(bundle["opp"]["sales_rep_id"], "approver_ooo", qid,
                           f"{name} is out of office until Monday and {qid} is waiting with them. Route it to {alt['name']} (Super Approver)?",
                           {"type": "reroute", "quote_id": qid, "to": alt})
            nudged.append(qid)
        return nudged
