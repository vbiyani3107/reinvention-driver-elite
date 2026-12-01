from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Callable, Dict, Iterable, List, Optional

from ..store.deal_store import term_years
from .ruleset import RULESET


@dataclass
class Issue:
    rule_id: str
    severity: str  # "red" blocks a clean submit, "amber" needs attention
    title: str
    facts: dict = field(default_factory=dict)
    bom_id: Optional[str] = None
    sku_id: Optional[str] = None
    flag_id: Optional[str] = None

    @property
    def key(self) -> str:
        return f"{self.rule_id}:{self.bom_id or self.flag_id or 'quote'}"

    def to_dict(self) -> dict:
        d = asdict(self)
        d["key"] = self.key
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "Issue":
        return cls(d["rule_id"], d["severity"], d["title"], d.get("facts") or {}, d.get("bom_id"), d.get("sku_id"), d.get("flag_id"))


def r1_term(b: dict, cat: dict) -> List[Issue]:
    years = term_years(b["header"])
    if years is None or years <= 0:
        return [Issue("R1", "red", "Contract dates are missing or the end date is before the start date")]
    nearest = min(RULESET["allowed_terms_years"], key=lambda n: abs(years - n))
    if abs(years - nearest) > RULESET["term_tolerance_years"]:
        return [Issue("R1", "red", "Contract term is not 1, 2 or 3 years", {"years": round(years, 2)})]
    return []


def r3_phasing(b: dict, cat: dict) -> List[Issue]:
    lines = b["lines"]
    if not any(l["phasing_applied"] for l in lines):
        return []
    year1 = sum(l["year1_acv_eur"] or 0 for l in lines)
    total = sum(l["total_acv_eur"] or 0 for l in lines)
    if total <= 0:
        return []
    share = year1 / total
    minimum = RULESET["phasing_min_year1_share"]
    if share >= minimum:
        return []
    return [Issue("R3", "red", "Year 1 is below 50% of the total contract value", {
        "share": round(share, 4), "year1": round(year1, 2), "total": round(total, 2),
        "needed": round(minimum * total - year1, 2),
    })]


def r4_lep(b: dict, cat: dict) -> List[Issue]:
    out = []
    for l in b["lines"]:
        net, lep = l["net_price_per_unit_eur"] or 0, l["lep_per_unit_eur"] or 0
        if l["is_lep_compliant"] is False or net < lep - 1e-6:
            out.append(Issue("R4", "red", f"{l['product_name']} is priced below the floor price (LEP)", {
                "net": net, "lep": lep, "quantity": l["quantity"],
                "gap_eur": round(max(lep - net, 0) * (l["quantity"] or 0), 2),
            }, l["bom_id"], l["sku_id"]))
    return out


def r5_ssp(b: dict, cat: dict) -> List[Issue]:
    return [
        Issue("R5", "red", f"{l['product_name']} has no stand-alone selling price (needed for ASC 606)",
              {"license_model": l["license_model"]}, l["bom_id"], l["sku_id"])
        for l in b["lines"]
        if l["license_model"] in RULESET["ssp_required_models"] and not l["ssp_documented"]
    ]


def _flag_cleared(b: dict, code: str, sku_id: str) -> bool:
    return any(f["flag_code"] == code and f["triggered_by_sku"] == sku_id and f["status"] != "Open" for f in b["flags"])


def r6_auto_attach(b: dict, cat: dict) -> List[Issue]:
    return [
        Issue("R6", "amber", f"{l['product_name']} was added automatically and has no reason recorded", {}, l["bom_id"], l["sku_id"])
        for l in b["lines"]
        if l["is_auto_attached"] and not l.get("rationale") and not _flag_cleared(b, "DHI-C-003", l["sku_id"])
    ]


def r7_lifecycle(b: dict, cat: dict) -> List[Issue]:
    out = []
    for l in b["lines"]:
        status = l["product_lifecycle_status"]
        successor = (cat.get(l["sku_id"]) or {}).get("successor_sku_id")
        if status == "Deprecated":
            out.append(Issue("R7", "red", f"{l['product_name']} is deprecated", {"status": status, "successor": successor}, l["bom_id"], l["sku_id"]))
        elif status == "Sunset Notice":
            out.append(Issue("R7", "amber", f"{l['product_name']} is being retired (sunset notice)", {"status": status, "successor": successor}, l["bom_id"], l["sku_id"]))
    return out


def r8_mcca(b: dict, cat: dict) -> List[Issue]:
    h = b["header"]
    if h["t_and_c_type"] == "MCCA Fallback" and h["mcca_status"] != "Signed":
        return [Issue("R8", "red", "The MCCA is not signed", {"mcca_status": h["mcca_status"]})]
    return []


def r9_custom_terms(b: dict, cat: dict) -> List[Issue]:
    if b["header"]["t_and_c_type"] == "Custom":
        return [Issue("R9", "red", "Custom terms need Legal sign-off")]
    return []


def r10_discount(b: dict, cat: dict) -> List[Issue]:
    out = []
    for l in b["lines"]:
        ceiling = (cat.get(l["sku_id"]) or {}).get("standard_discount_ceiling_pct")
        discount = l["discount_pct"] or 0
        if ceiling is not None and discount > ceiling + 1e-6 and not l.get("justification"):
            out.append(Issue("R10", "red", f"Discount on {l['product_name']} is above the {ceiling:g}% ceiling without a justification",
                             {"discount": discount, "ceiling": ceiling}, l["bom_id"], l["sku_id"]))
    return out


def r11_open_flags(b: dict, cat: dict) -> List[Issue]:
    active_skus = {l["sku_id"] for l in b["lines"]}
    out = []
    for f in b["flags"]:
        if f["status"] != "Open":
            continue
        if f["triggered_by_sku"] and f["triggered_by_sku"] not in active_skus:
            continue  # the product the flag points at is no longer on the quote
        if f["severity"] == "Blocker":
            out.append(Issue("R11", "red", f"Open blocker {f['flag_code']}: {f['flag_description']}",
                             {"flag_code": f["flag_code"]}, sku_id=f["triggered_by_sku"], flag_id=f["flag_id"]))
        elif not f["mitigation_comment"]:
            out.append(Issue("R11", "amber", f"Flag {f['flag_code']} has no mitigation comment",
                             {"flag_code": f["flag_code"]}, sku_id=f["triggered_by_sku"], flag_id=f["flag_id"]))
    return out


RULES: Dict[str, Callable[[dict, dict], List[Issue]]] = {
    "R1": r1_term, "R3": r3_phasing, "R4": r4_lep, "R5": r5_ssp, "R6": r6_auto_attach,
    "R7": r7_lifecycle, "R8": r8_mcca, "R9": r9_custom_terms, "R10": r10_discount, "R11": r11_open_flags,
}


def check(bundle: dict, catalogue: dict, only: Optional[Iterable[str]] = None) -> List[Issue]:
    selected = list(only) if only else list(RULES)
    issues: List[Issue] = []
    for rule_id in selected:
        issues.extend(RULES[rule_id](bundle, catalogue))
    return issues
