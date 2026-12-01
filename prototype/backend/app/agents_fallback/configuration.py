"""Configuration agent (fallback stand-in): the quote lines themselves. Rules R3, R4, R6, R7."""
from __future__ import annotations

from typing import List, Optional

from ..rules.engine import Issue
from . import fixes
from .fixes import Fix, line

RULES = ("R3", "R4", "R6", "R7")


def _rephase(issue: Issue, bundle: dict, base: dict) -> Fix:
    needed = issue.facts["needed"] + 1.0  # one euro over the line, so rounding never leaves it at 49.99%
    phased = [l for l in bundle["lines"] if l["phasing_applied"]]
    headroom = {l["bom_id"]: (l["total_acv_eur"] or 0) - (l["year1_acv_eur"] or 0) for l in phased}
    room = sum(headroom.values())
    if room < needed:
        return Fix(**base, bucket="ae_must_provide",
                   summary="Year 1 can't reach 50% by moving value between years; the deal structure needs to change.",
                   recheck=["R3"])
    changes = [
        {"op": "set_year1", "bom_id": l["bom_id"],
         "year1_acv_eur": round((l["year1_acv_eur"] or 0) + needed * headroom[l["bom_id"]] / room, 2)}
        for l in phased if headroom[l["bom_id"]] > 0
    ]
    return Fix(**base, bucket="suggested", summary=f"Move €{needed:,.0f} into year 1 so it reaches 50% of the total.",
               changes=changes, eur_effect=round(needed, 2), recheck=["R3"])


def propose(issue: Issue, bundle: dict, catalogue: dict) -> Fix:
    r = issue.rule_id
    base = {"fix_id": issue.key, "rule_id": r}

    if r == "R3":
        return _rephase(issue, bundle, base)
    if r == "R4":
        l = line(bundle, issue.bom_id)
        net, lep = l["net_price_per_unit_eur"] or 0, l["lep_per_unit_eur"] or 0
        if net >= lep:
            return Fix(**base, bucket="housekeeping", summary=f"{l['product_name']} is already at or above the floor; mark it compliant.",
                       changes=[{"op": "update_line", "bom_id": l["bom_id"], "fields": {"is_lep_compliant": True}}], recheck=["R4"])
        ratio = lep / net if net else 1.0
        fields = {
            "net_price_per_unit_eur": lep,
            "discount_pct": round((1 - lep / l["list_price_per_unit_eur"]) * 100, 2),
            "is_lep_compliant": True,
            "year1_acv_eur": round((l["year1_acv_eur"] or 0) * ratio, 2),
            "total_acv_eur": round((l["total_acv_eur"] or 0) * ratio, 2),
        }
        return Fix(**base, bucket="suggested", summary=f"Raise {l['product_name']} to the floor price of €{lep:,.2f} per unit.",
                   changes=[{"op": "update_line", "bom_id": l["bom_id"], "fields": fields}],
                   eur_effect=issue.facts["gap_eur"], recheck=["R3", "R4", "R10"])  # line value changes, so phasing can move
    if r == "R6":
        l = line(bundle, issue.bom_id)
        return Fix(**base, bucket="ae_must_provide", needs_text=True,
                   summary=f"Record why {l['product_name']} stays on the quote, or remove it.",
                   changes=[{"op": "set_line_text", "bom_id": l["bom_id"], "field": "rationale", "text": None}],
                   draft_text=f"Customer confirmed they need {l['product_name']} (call on <date>).", recheck=["R6"])
    if r == "R7":
        l = line(bundle, issue.bom_id)
        successor = issue.facts.get("successor")
        if successor and successor in catalogue:
            new = catalogue[successor]
            effect = (new["list_price_eur"] - (l["list_price_per_unit_eur"] or 0)) * (1 - (l["discount_pct"] or 0) / 100) * (l["quantity"] or 0)
            return Fix(**base, bucket="suggested", summary=f"Swap {l['product_name']} for its successor {new['product_name']}.",
                       changes=[{"op": "swap_sku", "bom_id": l["bom_id"], "sku_id": successor}],
                       eur_effect=round(effect, 2), recheck=["R3", "R4", "R5", "R7", "R10", "R11"])
        return Fix(**base, bucket="ae_must_provide", summary=f"Replace {l['product_name']}; it has no successor in the catalogue.", recheck=["R7"])
    raise ValueError(f"Rule {r} is not owned by the Configuration agent")


def run(bundle: dict, catalogue: dict, only: Optional[List[str]] = None, issues: Optional[List[dict]] = None) -> dict:
    return fixes.run(RULES, propose, bundle, catalogue, only, issues)
