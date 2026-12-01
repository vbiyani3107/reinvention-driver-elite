from __future__ import annotations

from app.store.db import connect


def test_loads_all_csvs_and_app_tables(settings):
    conn = connect(settings.db_path, settings.data_dir, settings.seed_dir)
    count = lambda t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
    assert count("quote_header") == 85
    assert count("bom_line_items") == 355
    assert count("sku_catalogue") == 66
    assert count("opportunity_pipeline") == 121  # 120 from the brief + 1 synthetic
    for table in ("audit_log", "workflow_runs", "tasks", "chat_messages", "ooo"):
        assert count(table) == 0


def test_extra_columns_exist_and_are_empty_for_history(settings):
    conn = connect(settings.db_path, settings.data_dir, settings.seed_dir)
    row = conn.execute("SELECT removed, justification FROM bom_line_items WHERE bom_id='BOM-00142'").fetchone()
    assert row["removed"] is None and row["justification"] is None
    syn = conn.execute("SELECT is_synthetic FROM opportunity_pipeline WHERE opp_id='OPP-SYN-0001'").fetchone()
    assert syn["is_synthetic"] == "TRUE"

def test_reset_restores_the_sample_data(settings):
    from app.store.db import reset

    conn = connect(settings.db_path, settings.data_dir, settings.seed_dir)
    conn.execute("DELETE FROM quote_header")
    conn.execute("INSERT INTO tasks (user_id, kind, title, status) VALUES ('AE-009', 'x', 'x', 'open')")
    reset(conn, settings.data_dir, settings.seed_dir)
    assert conn.execute("SELECT COUNT(*) FROM quote_header").fetchone()[0] == 85
    assert conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0] == 0


import pytest

HERO = "Q-2025-00033"


def test_typed_bundle_for_hero_quote(store):
    b = store.bundle(HERO)
    assert b["header"]["total_acv_eur"] == 218221.0
    assert b["opp"]["account_name"] == "Van der Berg Holdings"
    ai = next(l for l in b["lines"] if l["bom_id"] == "BOM-00142")
    assert ai["is_auto_attached"] is True and ai["ssp_documented"] is False
    assert store.owner_of(HERO) == "AE-009"
    with pytest.raises(KeyError):
        store.bundle("Q-NOPE")


def test_quotes_for_lars(store):
    ids = [q["quote_id"] for q in store.quotes_for("AE-009")]
    assert ids == ["Q-2025-00028", "Q-2025-00033", "Q-2025-00008", "Q-2025-00009"]


def test_ensure_working_copies_without_touching_history(store):
    new_id, id_map = store.ensure_working(HERO)
    assert new_id == "Q-2026-W0001"
    w = store.quote(new_id)
    assert w["quote_status"] == "Draft" and w["quote_version"] == 5.0 and w["source_quote_id"] == HERO
    assert id_map["BOM-00142"].startswith(new_id) and id_map["FLAG-00073"].startswith(new_id)
    assert store.quote(HERO)["quote_status"] == "Rejected"
    again, again_map = store.ensure_working(HERO)
    assert again == new_id and again_map == id_map  # reuses the open working version
    assert store.ensure_working(new_id) == (new_id, {})


def test_change_ops(store):
    qid, m = store.ensure_working(HERO)
    store.apply_change(qid, {"op": "remove_line", "bom_id": m["BOM-00142"], "reason": "Customer declined"})
    assert all(l["bom_id"] != m["BOM-00142"] for l in store.lines(qid))
    removed = next(l for l in store.lines(qid, include_removed=True) if l["bom_id"] == m["BOM-00142"])
    assert removed["removed"] is True and removed["removed_reason"] == "Customer declined"

    store.apply_change(qid, {"op": "swap_sku", "bom_id": m["BOM-00143"], "sku_id": "NX-ERP-FI-TNT"})
    swapped = next(l for l in store.lines(qid) if l["bom_id"] == m["BOM-00143"])
    assert swapped["sku_id"] == "NX-ERP-FI-TNT" and swapped["license_model"] == "Subscription"
    assert swapped["product_lifecycle_status"] == "Active"
    assert swapped["net_price_per_unit_eur"] == pytest.approx(18000 * (1 - 0.1312), rel=1e-4)

    store.apply_change(qid, {"op": "set_flag_mitigation", "flag_id": m["FLAG-00073"], "text": "SSP schedule attached"})
    flag = next(f for f in store.flags(qid) if f["flag_id"] == m["FLAG-00073"])
    assert flag["status"] == "Mitigated"

    with pytest.raises(ValueError):
        store.apply_change(qid, {"op": "drop_table"})
    with pytest.raises(KeyError):
        store.apply_change(qid, {"op": "set_year1", "bom_id": "BOM-00001", "year1_acv_eur": 1.0})  # other quote's line


def test_median_approval_days(store):
    assert store.median_approval_days() == 5
