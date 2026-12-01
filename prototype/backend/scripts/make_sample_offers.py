"""Generate the two synthetic Excel offers used in the demo."""
from __future__ import annotations

from io import BytesIO
from pathlib import Path

from openpyxl import Workbook

# One line (Supply Chain) is priced below its floor so the pre-check has something to find.
CHICAGO = (
    {"opp_id": "OPP-2025-00036", "contract_start": "2026-01-01", "term_years": 2},
    [("NX-ERP-FI-TNT", 8, 15), ("NX-ERP-SC-TNT", 6, 52), ("NX-HCM-EC-USR", 1500, 20)],
)
# Small upsell: pre-approved SKUs inside their bands, under the auto-approval limit.
MUNICH = (
    {"opp_id": "OPP-SYN-0001", "contract_start": "2026-01-01", "term_years": 1},
    [("NX-HCM-EC-USR", 200, 15), ("NX-HCM-OB-USR", 200, 15)],
)


def make_offer_bytes(meta: dict, lines: list) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Offer"
    ws.append(list(meta.keys()))
    ws.append(list(meta.values()))
    ws.append([])
    ws.append(["sku_id", "quantity", "discount_pct"])
    for line in lines:
        ws.append(list(line))
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


if __name__ == "__main__":
    out = Path(__file__).resolve().parents[2] / "sample-data"
    (out / "offer-chicago-manufacturing.xlsx").write_bytes(make_offer_bytes(*CHICAGO))
    (out / "offer-munich-tech-upsell.xlsx").write_bytes(make_offer_bytes(*MUNICH))
    print(f"Wrote 2 offers to {out}")
