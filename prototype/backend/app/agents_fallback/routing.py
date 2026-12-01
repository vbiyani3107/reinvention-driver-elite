"""Routing agent (fallback stand-in): auto-approve within policy, otherwise the DoA chain."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import List, Optional


@dataclass
class RouteDecision:
    outcome: str  # auto_approved | human
    reasons: List[str]
    chain: List[dict] = field(default_factory=list)
    expected_days: int = 0
    ooo_alternative: Optional[dict] = None

    def to_dict(self) -> dict:
        return asdict(self)


def route(bundle: dict, issues: List[dict], catalogue: dict, settings, directory, median_days: int) -> RouteDecision:
    header = bundle["header"]
    acv = header["total_acv_eur"] or 0
    limit = settings.auto_approve_acv_eur
    reasons: List[str] = []
    if acv >= limit:
        reasons.append(f"ACV €{acv:,.0f} is at or above the €{limit:,.0f} auto-approval limit")
    open_issues = [i for i in issues if i["severity"] in ("red", "amber")]
    if open_issues:
        reasons.append(f"{len(open_issues)} open issue(s) on the quote")
    active_skus = {l["sku_id"] for l in bundle["lines"]}
    open_flags = [f for f in bundle.get("flags") or [] if f["status"] == "Open" and f["severity"] in ("Blocker", "Warning")
                  and (not f["triggered_by_sku"] or f["triggered_by_sku"] in active_skus)]
    if open_flags:  # spec 5.4: a mitigation comment is enough for R11, not for auto-approval
        reasons.append(f"{len(open_flags)} DHI flag(s) still open: " + ", ".join(f["flag_code"] for f in open_flags))
    for l in bundle["lines"]:
        sku = catalogue.get(l["sku_id"]) or {}
        if not sku.get("pre_approved_config_eligible"):
            reasons.append(f"{l['product_name']} is not in the pre-approved catalogue")
        elif (l["discount_pct"] or 0) > (sku.get("pre_approved_discount_band_pct") or 0) + 1e-6:
            reasons.append(f"Discount on {l['product_name']} ({l['discount_pct']:g}%) is outside its pre-approved band "
                           f"({sku['pre_approved_discount_band_pct']:g}%)")
    if not reasons:
        return RouteDecision("auto_approved", ["Within policy: under the limit, no open issues, pre-approved products and discounts"])

    geography = (bundle.get("opp") or {}).get("geography") or "DACH"
    mu = directory.market_unit(geography)
    chain = [directory.person_card(mu["first"], "First Approver")]
    if acv >= settings.mu_cfo_acv_eur:
        chain.append(directory.person_card(mu["mu_cfo"], "MU CFO"))
    if acv >= settings.board_acv_eur:
        chain.append(directory.person_card("BOARD", "Board"))
    alternative = directory.person_card(mu["super"], "Super Approver") if directory.is_ooo(mu["first"]) else None
    return RouteDecision("human", reasons, chain, median_days, alternative)
