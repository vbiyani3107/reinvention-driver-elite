from __future__ import annotations

import datetime as dt
import sqlite3
import statistics
from typing import Dict, List, Optional, Tuple

from .db import insert_rows

NUMERIC = {
    "quantity", "list_price_per_unit_eur", "lep_per_unit_eur", "net_price_per_unit_eur",
    "discount_pct", "year1_acv_eur", "total_acv_eur", "overage_rate_per_unit_eur",
    "total_tcv_eur", "days_in_approval", "approvals_count_this_version", "dhi_flag_count",
    "ml_approval_score", "quote_version", "list_price_eur", "lep_eur", "lep_pct_of_list",
    "standard_discount_ceiling_pct", "pre_approved_discount_band_pct", "ssp_published_eur",
    "overage_rate_eur", "estimated_acv_eur", "contract_years", "open_days",
    "renewal_risk_score", "days_since_submission",
}
BOOLEAN = {
    "is_lep_compliant", "is_auto_attached", "auto_attach_removal_requested", "phasing_applied",
    "ssp_documented", "marked_as_main", "pre_approved_config_eligible", "is_auto_attach_eligible",
    "fbs_assigned", "approver_ooo_flag", "is_synthetic", "removed",
}


def from_db(row: sqlite3.Row) -> dict:
    out = {}
    for key in row.keys():
        value = row[key]
        if value is None or value == "":
            out[key] = None
        elif key in BOOLEAN:
            out[key] = str(value).strip().upper() in ("TRUE", "1")
        elif key in NUMERIC:
            out[key] = float(value)
        else:
            out[key] = value
    return out


def to_db(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, float):
        return repr(round(value, 4))
    return str(value)


def term_years(header: dict) -> Optional[float]:
    try:
        start = dt.date.fromisoformat(header["contract_start_date"])
        end = dt.date.fromisoformat(header["contract_end_date"])
    except (TypeError, ValueError, KeyError):
        return None
    return (end - start).days / 365.25


class DealStore:
    """Reads and writes deals. In the demo this is "D365 CPQ/CRM"."""

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn
        self._catalogue: Optional[Dict[str, dict]] = None

    # ---- reads -----------------------------------------------------------
    def _all(self, sql: str, args: tuple = ()) -> List[dict]:
        return [from_db(r) for r in self.conn.execute(sql, args).fetchall()]

    def _one(self, sql: str, args: tuple = ()) -> Optional[dict]:
        row = self.conn.execute(sql, args).fetchone()
        return from_db(row) if row else None

    def catalogue(self) -> Dict[str, dict]:
        if self._catalogue is None:
            self._catalogue = {r["sku_id"]: r for r in self._all("SELECT * FROM sku_catalogue")}
        return self._catalogue

    def opportunity(self, opp_id: str) -> Optional[dict]:
        return self._one("SELECT * FROM opportunity_pipeline WHERE opp_id=?", (opp_id,))

    def opportunities_for(self, user_id: str) -> List[dict]:
        return self._all("SELECT * FROM opportunity_pipeline WHERE sales_rep_id=? ORDER BY opp_id", (user_id,))

    def quote(self, quote_id: str) -> Optional[dict]:
        return self._one("SELECT * FROM quote_header WHERE quote_id=?", (quote_id,))

    def quotes_for(self, user_id: str) -> List[dict]:
        return self._all(
            """SELECT q.*, o.account_name, o.account_segment, o.geography
               FROM quote_header q JOIN opportunity_pipeline o ON o.opp_id = q.opp_id
               WHERE o.sales_rep_id = ?
               ORDER BY o.account_name, CAST(q.quote_version AS REAL)""",
            (user_id,),
        )

    def lines(self, quote_id: str, include_removed: bool = False) -> List[dict]:
        rows = self._all("SELECT * FROM bom_line_items WHERE quote_id=? ORDER BY bom_id", (quote_id,))
        return rows if include_removed else [r for r in rows if not r.get("removed")]

    def flags(self, quote_id: str) -> List[dict]:
        return self._all("SELECT * FROM dhi_flags WHERE quote_id=? ORDER BY flag_id", (quote_id,))

    def events(self, quote_id: str) -> List[dict]:
        return self._all("SELECT * FROM approval_events WHERE quote_id=? ORDER BY timestamp, event_id", (quote_id,))

    def owner_of(self, quote_id: str) -> Optional[str]:
        row = self.conn.execute(
            "SELECT o.sales_rep_id FROM quote_header q JOIN opportunity_pipeline o ON o.opp_id=q.opp_id WHERE q.quote_id=?",
            (quote_id,),
        ).fetchone()
        return row[0] if row else None

    def bundle(self, quote_id: str) -> dict:
        header = self.quote(quote_id)
        if header is None:
            raise KeyError(quote_id)
        return {
            "header": header,
            "lines": self.lines(quote_id),
            "flags": self.flags(quote_id),
            "opp": self.opportunity(header["opp_id"]),
        }

    def median_approval_days(self) -> int:
        days = [
            r["days_since_submission"]
            for r in self._all("SELECT days_since_submission FROM approval_events WHERE event_type='Approved'")
            if r["days_since_submission"] is not None
        ]
        return int(round(statistics.median(days))) if days else 5

    # ---- writes ----------------------------------------------------------
    def _next_quote_id(self) -> str:
        n = self.conn.execute("SELECT COUNT(*) FROM quote_header WHERE quote_id LIKE 'Q-2026-W%'").fetchone()[0]
        return f"Q-2026-W{n + 1:04d}"

    def _next_version(self, opp_id: str) -> int:
        top = self.conn.execute(
            "SELECT MAX(CAST(quote_version AS REAL)) FROM quote_header WHERE opp_id=?", (opp_id,)
        ).fetchone()[0]
        return int(top or 0) + 1

    def create_quote(self, header: dict, lines: List[dict], flags: Optional[List[dict]] = None) -> str:
        qid = self._next_quote_id()
        h = dict(header, quote_id=qid, quote_version=float(self._next_version(header["opp_id"])), quote_status="Draft")
        insert_rows(self.conn, "quote_header", [{k: to_db(v) for k, v in h.items()}])
        for i, line in enumerate(lines, 1):
            row = dict(line, bom_id=f"{qid}-L{i:02d}", quote_id=qid)
            insert_rows(self.conn, "bom_line_items", [{k: to_db(v) for k, v in row.items()}])
        for i, flag in enumerate(flags or [], 1):
            row = dict(flag, flag_id=f"{qid}-F{i:02d}", quote_id=qid)
            insert_rows(self.conn, "dhi_flags", [{k: to_db(v) for k, v in row.items()}])
        self.conn.commit()
        return qid

    def ensure_working(self, quote_id: str) -> Tuple[str, Dict[str, str]]:
        """Return a Draft version to edit. Historical quotes are copied, never changed."""
        header = self.quote(quote_id)
        if header is None:
            raise KeyError(quote_id)
        if header["quote_status"] == "Draft":
            return quote_id, {}
        lines = self.lines(quote_id, include_removed=True)
        flags = self.flags(quote_id)
        existing = self.conn.execute(
            "SELECT quote_id FROM quote_header WHERE source_quote_id=? AND quote_status='Draft'", (quote_id,)
        ).fetchone()
        if existing:
            new_id = existing[0]
        else:
            new_header = dict(
                header, source_quote_id=quote_id, submission_date=None, approval_date=None,
                days_in_approval=None, rejection_reason_code=None, approvals_count_this_version=0.0,
                ml_approval_score=None, marked_as_main=True,
            )
            new_id = self.create_quote(new_header, lines, flags)
        id_map: Dict[str, str] = {}
        for old, new in zip(lines, self.lines(new_id, include_removed=True)):
            id_map[old["bom_id"]] = new["bom_id"]
        for old, new in zip(flags, self.flags(new_id)):
            id_map[old["flag_id"]] = new["flag_id"]
        return new_id, id_map

    def _update(self, table: str, key_col: str, key: str, fields: dict, quote_id: Optional[str]) -> None:
        sets = ", ".join(f"{k}=?" for k in fields)
        args = [to_db(v) for v in fields.values()] + [key]
        sql = f"UPDATE {table} SET {sets} WHERE {key_col}=?"
        if quote_id is not None:
            sql += " AND quote_id=?"
            args.append(quote_id)
        if self.conn.execute(sql, args).rowcount == 0:
            raise KeyError(f"{key} not found on {quote_id or table}")

    def update_header(self, quote_id: str, fields: dict) -> None:
        self._update("quote_header", "quote_id", quote_id, fields, None)
        self.conn.commit()

    def apply_change(self, quote_id: str, change: dict) -> None:
        op = change.get("op")
        if op == "update_line":
            self._update("bom_line_items", "bom_id", change["bom_id"], change["fields"], quote_id)
        elif op == "set_year1":
            self._update("bom_line_items", "bom_id", change["bom_id"], {"year1_acv_eur": change["year1_acv_eur"]}, quote_id)
        elif op == "remove_line":
            self._update("bom_line_items", "bom_id", change["bom_id"], {"removed": True, "removed_reason": change["reason"]}, quote_id)
        elif op == "set_line_text":
            if change["field"] not in ("justification", "rationale"):
                raise ValueError(f"Field {change['field']} cannot be set as text")
            self._update("bom_line_items", "bom_id", change["bom_id"], {change["field"]: change["text"]}, quote_id)
        elif op == "set_flag_mitigation":
            self._update("dhi_flags", "flag_id", change["flag_id"], {"mitigation_comment": change["text"], "status": "Mitigated"}, quote_id)
        elif op == "swap_sku":
            self._swap_sku(quote_id, change["bom_id"], change["sku_id"])
        else:
            raise ValueError(f"Unknown change op: {op}")
        self.conn.commit()

    def _swap_sku(self, quote_id: str, bom_id: str, new_sku_id: str) -> None:
        line = self._one("SELECT * FROM bom_line_items WHERE bom_id=? AND quote_id=?", (bom_id, quote_id))
        if line is None:
            raise KeyError(f"{bom_id} not found on {quote_id}")
        sku = self.catalogue()[new_sku_id]
        years = max(1, round(term_years(self.quote(quote_id)) or 1))
        net = sku["list_price_eur"] * (1 - (line["discount_pct"] or 0) / 100)
        total = net * (line["quantity"] or 0) * years
        share = (line["year1_acv_eur"] / line["total_acv_eur"]) if line["total_acv_eur"] else 1 / years
        self._update("bom_line_items", "bom_id", bom_id, {
            "sku_id": new_sku_id,
            "product_name": sku["product_name"],
            "product_family": sku["product_family"],
            "unit_metric": sku["unit_metric"],
            "list_price_per_unit_eur": sku["list_price_eur"],
            "lep_per_unit_eur": sku["lep_eur"],
            "net_price_per_unit_eur": round(net, 4),
            "is_lep_compliant": net >= sku["lep_eur"] - 1e-6,
            "license_model": sku["license_model"],
            "overage_rate_per_unit_eur": sku["overage_rate_eur"],
            "ssp_documented": sku["ssp_published_eur"] is not None,
            "product_lifecycle_status": sku["product_lifecycle_status"],
            "sku_generation": "Current",
            "year1_acv_eur": round(total * share, 2),
            "total_acv_eur": round(total, 2),
        }, quote_id)

    def add_event(self, quote_id: str, event_type: str, actor_role: str, actor_id: str, comment: Optional[str] = None) -> None:
        n = self.conn.execute("SELECT COUNT(*) FROM approval_events").fetchone()[0]
        insert_rows(self.conn, "approval_events", [{
            "event_id": f"EVT-W{n + 1:05d}", "quote_id": quote_id, "event_type": event_type,
            "actor_role": actor_role, "actor_id": actor_id,
            "timestamp": dt.datetime.now().isoformat(timespec="seconds"),
            "days_since_submission": "", "comment_text": comment or "", "approver_ooo_flag": "FALSE",
        }])
        self.conn.commit()
