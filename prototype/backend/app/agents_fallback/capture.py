"""Capture agent (fallback stand-in): Excel offer → draft quote. Draft only; nothing is submitted."""
from __future__ import annotations

import datetime as dt
from collections import Counter
from io import BytesIO

AUTO_ATTACH_SKU = "NX-AI-CAP-ENT"
AUTO_ATTACH_QTY = 10000.0


class OfferError(ValueError):
    pass


def parse_offer(content: bytes) -> dict:
    from openpyxl import load_workbook

    try:
        ws = load_workbook(BytesIO(content), data_only=True).active
    except Exception as e:  # openpyxl raises several types for bad files
        raise OfferError("The file is not a readable Excel workbook.") from e
    rows = list(ws.iter_rows(values_only=True))
    if len(rows) < 4:
        raise OfferError("The offer sheet is incomplete: expected the header block and a line table.")
    meta = dict(zip(rows[0], rows[1]))
    for key in ("opp_id", "contract_start", "term_years"):
        if not meta.get(key):
            raise OfferError(f"The offer is missing '{key}' in row 2.")
    head = rows[3]
    lines = []
    for r in rows[4:]:
        if not r or r[0] is None:
            continue
        rec = dict(zip(head, r))
        lines.append({"sku_id": str(rec["sku_id"]).strip(), "quantity": float(rec["quantity"]),
                      "discount_pct": float(rec.get("discount_pct") or 0)})
    if not lines:
        raise OfferError("The offer has no product lines.")
    start = meta["contract_start"]
    start = start.date().isoformat() if isinstance(start, dt.datetime) else str(start)
    return {"opp_id": str(meta["opp_id"]), "contract_start": start, "term_years": int(meta["term_years"]), "lines": lines}


def _line(sku: dict, quantity: float, discount: float, years: int, auto: bool) -> dict:
    net = sku["list_price_eur"] * (1 - discount / 100)
    annual = net * quantity
    return {
        "sku_id": sku["sku_id"], "product_name": sku["product_name"], "product_family": sku["product_family"],
        "unit_metric": sku["unit_metric"], "quantity": quantity, "list_price_per_unit_eur": sku["list_price_eur"],
        "lep_per_unit_eur": sku["lep_eur"], "net_price_per_unit_eur": round(net, 4), "discount_pct": discount,
        "is_lep_compliant": net >= sku["lep_eur"] - 1e-6, "is_auto_attached": auto,
        "auto_attach_removal_requested": False, "phasing_applied": False,
        "year1_acv_eur": round(annual, 2), "total_acv_eur": round(annual * years, 2),
        "license_model": sku["license_model"], "overage_rate_per_unit_eur": sku["overage_rate_eur"],
        "ssp_documented": sku["ssp_published_eur"] is not None,
        "product_lifecycle_status": sku["product_lifecycle_status"], "sku_generation": "Current",
    }


def build_quote(store, offer: dict) -> str:
    cat = store.catalogue()
    opp = store.opportunity(offer["opp_id"])
    if opp is None:
        raise OfferError(f"Unknown opportunity {offer['opp_id']}.")
    unknown = [l["sku_id"] for l in offer["lines"] if l["sku_id"] not in cat]
    if unknown:
        raise OfferError("Unknown SKU(s) in the offer: " + ", ".join(unknown))
    years = offer["term_years"]
    lines = [_line(cat[l["sku_id"]], l["quantity"], l["discount_pct"], years, False) for l in offer["lines"]]
    if opp["account_segment"] == "Enterprise":  # mock CPQ behaviour: AI capacity is auto-attached to enterprise deals
        lines.append(_line(cat[AUTO_ATTACH_SKU], AUTO_ATTACH_QTY, 0.0, years, True))
    start = dt.date.fromisoformat(offer["contract_start"])
    end = start.replace(year=start.year + years) - dt.timedelta(days=1)
    header = {
        "opp_id": opp["opp_id"], "deal_motion": opp["deal_motion"], "marked_as_main": True,
        "contract_start_date": start.isoformat(), "contract_end_date": end.isoformat(),
        "close_date": opp["close_date_target"],
        "total_acv_eur": round(sum(l["year1_acv_eur"] for l in lines), 2),
        "total_tcv_eur": round(sum(l["total_acv_eur"] for l in lines), 2),
        "currency": "EUR", "license_model": Counter(l["license_model"] for l in lines).most_common(1)[0][0],
        "mcca_status": "Signed", "t_and_c_type": "Standard",
        "approvals_count_this_version": 0.0, "dhi_flag_count": 0.0, "is_synthetic": True,
    }
    return store.create_quote(header, lines)
