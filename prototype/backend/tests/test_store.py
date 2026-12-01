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
