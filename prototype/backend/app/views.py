"""Read models for Lars's four views and the QE tester's all-quotes list. Nothing here writes."""
from __future__ import annotations

import datetime as dt
from typing import List

from .guardrails import GuardrailError

ALL_QUOTES_SQL = """SELECT q.*, o.account_name, o.sales_rep_id
                    FROM quote_header q JOIN opportunity_pipeline o ON o.opp_id = q.opp_id
                    ORDER BY q.quote_id"""


def all_quotes_view(store, directory, user_id: str) -> List[dict]:
    if not directory.is_read_only(user_id):
        raise GuardrailError("Only the QE tester sign-in can list every quote. Your own quotes are under My deals.")
    rows = []
    for q in store._all(ALL_QUOTES_SQL):
        owner = q["sales_rep_id"]
        rows.append({
            "quote_id": q["quote_id"], "opp_id": q["opp_id"], "account": q["account_name"],
            "owner_id": owner, "owner_name": (directory.user(owner) or {}).get("name", owner),
            "version": int(q["quote_version"]), "quote_status": q["quote_status"],
            "license_model": q["license_model"], "acv_eur": q["total_acv_eur"],
        })
    return rows


def deals_view(store, engine, user_id: str) -> List[dict]:
    rows = []
    for q in store.quotes_for(user_id):
        a = engine.assess(q["quote_id"])
        open_states = ("Draft", "Rejected")
        rows.append({
            "quote_id": q["quote_id"], "opp_id": q["opp_id"], "account": q["account_name"],
            "version": int(q["quote_version"]), "quote_status": q["quote_status"], "license_model": q["license_model"],
            "acv_eur": q["total_acv_eur"], "open_issues": len(a["issues"]),
            "red_issues": sum(1 for i in a["issues"] if i["severity"] == "red"),
            "readiness": engine.readiness(a) if q["quote_status"] in open_states else q["quote_status"],
            "source_quote_id": q.get("source_quote_id"),
        })
    return rows


def tasks_view(store, engine, bus, user_id: str) -> List[dict]:
    latest = {}
    for q in store.quotes_for(user_id):  # ordered by version, so the last one per opportunity wins
        latest[q["opp_id"]] = q
    tasks = []
    for q in latest.values():
        if q["quote_status"] not in ("Draft", "Rejected"):
            continue
        a = engine.assess(q["quote_id"])
        if a["issues"]:
            tasks.append({"kind": "fix_needed", "quote_id": q["quote_id"], "source": "pre-check",
                          "title": f"{q['account_name']}: {len(a['issues'])} issue(s) to fix before submitting v{int(q['quote_version'])}"})
    return tasks + [dict(t, source="nudge") for t in bus.tasks(user_id)]


def processes_view(store, directory, user_id: str) -> List[dict]:
    today, out = dt.date.today(), []
    for q in store.quotes_for(user_id):
        if q["quote_status"] not in ("Submitted", "Approved", "Rejected"):
            continue
        live = q["quote_id"].startswith("Q-2026-W") and q["submission_date"]
        days = (today - dt.date.fromisoformat(q["submission_date"])).days if live else q["days_in_approval"]
        with_whom = directory.person_card(q["first_approver_id"], "")["name"] if q["quote_status"] == "Submitted" and q["first_approver_id"] else None
        out.append({
            "quote_id": q["quote_id"], "account": q["account_name"], "version": int(q["quote_version"]),
            "quote_status": q["quote_status"], "with_whom": with_whom, "days": days,
            "expected_days": store.median_approval_days(),
            "events": [{k: e[k] for k in ("event_type", "actor_role", "actor_id", "timestamp", "comment_text")}
                       for e in store.events(q["quote_id"])],
        })
    return out
