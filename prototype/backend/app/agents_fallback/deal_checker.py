"""Deal checker agent (fallback stand-in): deal-level readiness. Rules R1, R5, R10, R11 (R8/R9 until the T&C agent)."""
from __future__ import annotations

from typing import List, Optional

from ..rules.engine import Issue
from . import fixes
from .fixes import Fix, line

RULES = ("R1", "R5", "R8", "R9", "R10", "R11")


def propose(issue: Issue, bundle: dict, catalogue: dict) -> Fix:
    r = issue.rule_id
    base = {"fix_id": issue.key, "rule_id": r}

    if r == "R1":
        return Fix(**base, bucket="ae_must_provide",
                   summary="Agree contract dates with the customer so the term is exactly 1, 2 or 3 years.", recheck=["R1"])
    if r == "R5":
        l = line(bundle, issue.bom_id)
        ssp = (catalogue.get(l["sku_id"]) or {}).get("ssp_published_eur")
        if ssp is not None:
            return Fix(**base, bucket="suggested", summary=f"Record the published SSP of €{ssp:,.2f} from the catalogue for {l['product_name']}.",
                       changes=[{"op": "update_line", "bom_id": l["bom_id"], "fields": {"ssp_documented": True}}], recheck=["R5"])
        if l["is_auto_attached"]:
            return Fix(**base, bucket="suggested", needs_reason=True,
                       summary=f"Remove {l['product_name']}: it was added automatically and has no published SSP.",
                       changes=[{"op": "remove_line", "bom_id": l["bom_id"], "reason": None}],
                       eur_effect=-(l["total_acv_eur"] or 0), recheck=["R3", "R5", "R6", "R11"])  # removal moves phasing
        return Fix(**base, bucket="ae_must_provide", summary=f"Ask Commercial Finance to publish an SSP for {l['product_name']}.", recheck=["R5"])
    if r == "R8":
        return Fix(**base, bucket="ae_must_provide", summary="Get the MCCA signed by the customer and attach it in CPQ.", recheck=["R8"])
    if r == "R9":
        return Fix(**base, bucket="ae_must_provide", summary="Get Legal sign-off for the custom terms and attach it.", recheck=["R9"])
    if r == "R10":
        l = line(bundle, issue.bom_id)
        return Fix(**base, bucket="ae_must_provide", needs_text=True,
                   summary=f"Write a justification for the {issue.facts['discount']:g}% discount on {l['product_name']}.",
                   changes=[{"op": "set_line_text", "bom_id": l["bom_id"], "field": "justification", "text": None}],
                   draft_text=(f"{issue.facts['discount']:g}% discount on {l['product_name']} (ceiling {issue.facts['ceiling']:g}%) "
                               "because <competitive situation>. Margin impact: <€ amount>."), recheck=["R10"])
    if r == "R11":
        return Fix(**base, bucket="ae_must_provide", needs_text=True,
                   summary=f"Add a mitigation comment for flag {issue.facts['flag_code']}.",
                   changes=[{"op": "set_flag_mitigation", "flag_id": issue.flag_id, "text": None}],
                   draft_text="Resolved: <what was done and where the evidence is attached>.", recheck=["R11"])
    raise ValueError(f"Rule {r} is not owned by the Deal checker agent")


def run(bundle: dict, catalogue: dict, only: Optional[List[str]] = None, issues: Optional[List[dict]] = None) -> dict:
    return fixes.run(RULES, propose, bundle, catalogue, only, issues)
