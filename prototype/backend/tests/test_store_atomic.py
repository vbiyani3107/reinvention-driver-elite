from __future__ import annotations

import sqlite3

import pytest

from app.agents_fallback.capture import build_quote
from app.mocks.d365 import D365Faults, D365Unavailable
from app.store.db import connect
from app.store.deal_store import DealStore

D365_TABLES = ("opportunity_pipeline", "quote_header", "bom_line_items", "dhi_flags", "approval_events")

NEW_OPP = {
    "account_name": "Halifax Robotics Ltd", "account_segment": "Enterprise", "geography": "Nordics",
    "deal_motion": "Net New", "product_line": "ERP", "estimated_acv_eur": 0.0, "contract_years": 1.0,
    "sales_rep_id": "AE-009", "close_date_target": None,
}


def counts(conn: sqlite3.Connection) -> dict:
    return {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchall()[0][0] for t in D365_TABLES}


def offer(opp_id: str) -> dict:
    return {"opp_id": opp_id, "contract_start": "2027-02-01", "term_years": 1,
            "lines": [{"sku_id": "NX-ERP-SC-TNT", "quantity": 2.0, "discount_pct": 0.0}]}


def test_atomic_rolls_back_opportunity_quote_and_lines(store):
    before = counts(store.conn)
    with pytest.raises(D365Unavailable):
        with store.atomic():
            opp_id = store.create_opportunity(NEW_OPP)
            qid = build_quote(store, offer(opp_id))
            store.update_header(qid, {"total_acv_eur": 1.0})
            store.apply_change(qid, {"op": "set_line_text", "bom_id": f"{qid}-L01",
                                     "field": "rationale", "text": "x"})
            store.add_event(qid, "Submitted", "AE", "AE-009")
            assert counts(store.conn)["quote_header"] == before["quote_header"] + 1
            raise D365Unavailable("simulated")
    assert counts(store.conn) == before
    assert store.opportunity(opp_id) is None
    assert store.quote(qid) is None
    assert not store.conn.in_transaction


def test_atomic_rolls_back_a_quote_on_an_existing_opportunity(store):
    before = counts(store.conn)
    with pytest.raises(RuntimeError, match="boom"):
        with store.atomic():
            build_quote(store, offer("OPP-2025-00055"))
            raise RuntimeError("boom")
    assert counts(store.conn) == before


def test_atomic_commits_on_success(store):
    before = counts(store.conn)
    with store.atomic():
        opp_id = store.create_opportunity(NEW_OPP)
        qid = build_quote(store, offer(opp_id))
    assert not store.conn.in_transaction
    after = counts(store.conn)
    assert after["opportunity_pipeline"] == before["opportunity_pipeline"] + 1
    assert after["quote_header"] == before["quote_header"] + 1
    assert after["bom_line_items"] == before["bom_line_items"] + 2  # Enterprise: the AI unit is auto-attached
    assert store.quote(qid)["opp_id"] == opp_id


def test_atomic_can_be_used_again_after_a_rollback(store):
    with pytest.raises(ValueError):
        with store.atomic():
            store.create_opportunity(NEW_OPP)
            raise ValueError("first try fails")
    with store.atomic():
        opp_id = store.create_opportunity(NEW_OPP)
    assert opp_id == "OPP-SYN-0002"
    assert store.opportunity(opp_id) is not None


def test_nested_atomic_is_refused(store):
    with pytest.raises(RuntimeError):
        with store.atomic():
            with store.atomic():
                pass
    assert not store.conn.in_transaction
    store.create_opportunity(NEW_OPP)
    assert store.opportunity("OPP-SYN-0002") is not None


def test_store_writes_still_commit_outside_atomic(tmp_path, settings):
    path = str(tmp_path / "deals.db")
    store = DealStore(connect(path, settings.data_dir, settings.seed_dir))
    other = sqlite3.connect(path)
    opp_id = store.create_opportunity(NEW_OPP)
    assert other.execute("SELECT COUNT(*) FROM opportunity_pipeline WHERE opp_id=?", (opp_id,)).fetchall()[0][0] == 1
    other.close()


def test_store_writes_do_not_commit_inside_atomic(tmp_path, settings):
    path = str(tmp_path / "deals.db")
    store = DealStore(connect(path, settings.data_dir, settings.seed_dir))
    other = sqlite3.connect(path)
    seen = lambda: counts(other)
    before = seen()
    with store.atomic():
        opp_id = store.create_opportunity(NEW_OPP)
        qid = build_quote(store, offer(opp_id))
        store.update_header(qid, {"total_acv_eur": 1.0})
        store.add_event(qid, "Submitted", "AE", "AE-009")
        assert seen() == before
    after = seen()
    assert after["opportunity_pipeline"] == before["opportunity_pipeline"] + 1
    assert after["quote_header"] == before["quote_header"] + 1
    assert after["approval_events"] == before["approval_events"] + 1
    other.close()


def test_a_commit_inside_atomic_is_reported_on_rollback(store, audit):
    with pytest.raises(RuntimeError, match="committed inside"):
        with store.atomic():
            store.create_opportunity(NEW_OPP)
            audit.record("AE-009", "W3", "not_allowed_here")
            raise ValueError("save failed")
    assert not store.conn.in_transaction


def test_create_opportunity_numbers_after_the_seed(store):
    opp_id = store.create_opportunity(NEW_OPP)
    assert opp_id == "OPP-SYN-0002"
    opp = store.opportunity(opp_id)
    assert opp["sales_rep_id"] == "AE-009"
    assert opp["is_synthetic"] is True
    assert opp["account_name"] == "Halifax Robotics Ltd"
    assert opp["opp_stage"] == "Qualification"
    assert opp["open_days"] == 0.0
    assert opp["fbs_assigned"] is False
    assert opp["close_date_target"] is None
    assert store.create_opportunity(dict(NEW_OPP, account_name="Other Co")) == "OPP-SYN-0003"
    assert opp_id in [o["opp_id"] for o in store.opportunities_for("AE-009")]


def test_create_opportunity_keeps_given_stage(store):
    opp_id = store.create_opportunity(dict(NEW_OPP, opp_stage="Proposal"))
    assert store.opportunity(opp_id)["opp_stage"] == "Proposal"


def test_all_quotes_and_opportunities_cover_every_owner(store):
    opps = store.opportunities()
    assert len(opps) == 121
    assert "OPP-SYN-0001" in {o["opp_id"] for o in opps}
    assert len({o["sales_rep_id"] for o in opps}) > 1
    quotes = store.all_quotes()
    assert len(quotes) == 85
    assert [q["quote_id"] for q in quotes] == sorted(q["quote_id"] for q in quotes)
    owners = {q["sales_rep_id"] for q in quotes}
    assert "AE-009" in owners and len(owners) > 1
    q33 = next(q for q in quotes if q["quote_id"] == "Q-2025-00033")
    assert q33["account_name"] and q33["sales_rep_id"] == store.owner_of("Q-2025-00033")


def test_d365_fault_is_one_shot():
    faults = D365Faults()
    assert faults.armed is False
    faults.check()
    faults.arm(True)
    assert faults.armed is True
    with pytest.raises(D365Unavailable, match="Demo controls"):
        faults.check()
    assert faults.armed is False
    faults.check()
    faults.arm(True)
    faults.arm(False)
    faults.check()
