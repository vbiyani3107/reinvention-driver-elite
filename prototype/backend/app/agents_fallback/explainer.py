"""Explainer (fallback stand-in): plain-language text from templates. The LLM may polish it, never change it."""
from __future__ import annotations

POLISH_SYSTEM = (
    "You rewrite short messages for a busy enterprise software seller. Use plain words and at most three sentences. "
    "Keep every number, product name, quote ID and person name exactly as given. Do not add facts."
)

# Why each check matters, using the counts from the sample data (playbook step 11).
WHY = {
    "R1": "11 past quotes were rejected for data errors such as dates and terms.",
    "R3": "7 past quotes were rejected for phasing.",
    "R4": "2 past quotes were rejected for prices below the floor; below-floor prices need senior escalation.",
    "R5": "Approvers asked for a missing SSP 11 times; ASC 606 needs one on consumption and overage lines.",
    "R6": "Customers question units they didn't ask for, so approvers want the reason.",
    "R7": "Retiring products can't be renewed later, so approvers push back.",
    "R8": "8 past quotes were rejected for a missing MCCA.",
    "R9": "6 past quotes were rejected for non-standard terms without Legal sign-off.",
    "R10": "5 past quotes were rejected for a missing justification.",
    "R11": "8 past quotes were rejected for unresolved flags.",
}


def _detail(issue: dict) -> str:
    x, rule = issue.get("facts") or {}, issue["rule_id"]
    if rule == "R3":
        return (f"Year 1 is {x['share']:.0%} of the total contract value (€{x['year1']:,.0f} of €{x['total']:,.0f}); "
                "the rule is at least 50%.")
    if rule == "R4":
        return f"{issue['title']}: €{x['net']:,.2f} per unit against a floor of €{x['lep']:,.2f}."
    if rule == "R1" and "years" in x:
        return f"The contract runs {x['years']} years; it must be 1, 2 or 3."
    return issue["title"] + "."


def _issue(d: dict) -> str:
    issue, fix = d["issue"], d.get("fix")
    parts = [_detail(issue), WHY.get(issue["rule_id"], "")]
    if fix:
        parts.append(("Fix: " if fix.get("changes") else "Needs you: ") + fix["summary"])
    return " ".join(p for p in parts if p)


def _route(r: dict) -> str:
    if r["outcome"] == "auto_approved":
        return ("Auto-approved within policy: it's under the limit, has no open issues, and every product and discount "
                "is in the pre-approved catalogue.")
    who = " → ".join(f"{c['name']} ({c['tier']})" for c in r["chain"])
    text = (f"Sent to {who}. Deals like this usually take about {r['expected_days']} days. "
            "Not auto-approved because: " + "; ".join(r["reasons"]) + ".")
    if r.get("ooo_alternative"):
        text += f" {r['chain'][0]['name']} is out of office; I can route it to {r['ooo_alternative']['name']} instead."
    return text


def _rejection(d: dict) -> str:
    text = f"Version {d['version']} ({d['quote_id']}) was rejected with reason {d['reason_code'] or 'none given'}."
    text += f" The approver wrote: \"{d['comments'][0]}\"" if d["comments"] else " The approver left no comment."
    if d["caught_by"]:
        text += " The pre-check would have flagged it before submit: " + "; ".join(d["caught_by"][:3]) + "."
    return text


def render(kind: str, data: dict) -> str:
    return {"issue": _issue, "route": _route, "rejection": _rejection}[kind](data)
