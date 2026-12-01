from __future__ import annotations

import csv
import sqlite3
from pathlib import Path
from typing import Dict, List

CSV_TABLES = [
    "opportunity_pipeline", "quote_header", "bom_line_items", "dhi_flags",
    "approval_events", "renewal_risk_signals", "sku_catalogue", "kpi_benchmarks",
]
APP_TABLES = ["audit_log", "workflow_runs", "tasks", "chat_messages", "ooo", "conversation_state", "meeting_summaries"]

# Columns the app adds to the historical tables. Historical rows leave them empty.
EXTRA_COLUMNS: Dict[str, List[str]] = {
    "opportunity_pipeline": ["is_synthetic"],
    "quote_header": ["source_quote_id", "is_synthetic"],
    "bom_line_items": ["removed", "removed_reason", "justification", "rationale"],
    "dhi_flags": ["resolved_note"],
}

APP_SCHEMA = """
CREATE TABLE audit_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT, timestamp TEXT, actor TEXT, on_behalf_of TEXT,
  channel TEXT, gateway TEXT, workflow TEXT, step TEXT, quote_id TEXT, input TEXT, output TEXT,
  rule_set_version TEXT, confidence REAL, confirmed_by TEXT, reason TEXT);
CREATE TABLE workflow_runs (
  run_id TEXT PRIMARY KEY, user_id TEXT, workflow TEXT, quote_id TEXT, payload TEXT,
  token TEXT, status TEXT, channel TEXT, created_at TEXT);
CREATE TABLE tasks (
  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT, kind TEXT, quote_id TEXT,
  title TEXT, status TEXT, created_at TEXT);
CREATE TABLE chat_messages (
  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT, role TEXT, text TEXT,
  card TEXT, created_at TEXT);
CREATE TABLE ooo (person_id TEXT PRIMARY KEY, until TEXT);
-- Chat memory per user (conversation layer spec 6.1); dropped by the demo reset like the other app tables.
CREATE TABLE conversation_state (
  user_id TEXT PRIMARY KEY, current_quote TEXT, pending TEXT, queue TEXT,
  clarify_count INTEGER NOT NULL DEFAULT 0, updated_at TEXT NOT NULL);
-- Pasted or uploaded meeting summaries (stands in for Copilot/Graph, not D365).
CREATE TABLE meeting_summaries (
  meeting_id TEXT PRIMARY KEY, source TEXT, title TEXT, meeting_date TEXT,
  organizer_text TEXT, attendees TEXT, seller_id TEXT, filename TEXT, text TEXT, matched_opp_id TEXT,
  opp_id TEXT, quote_id TEXT, status TEXT, created_at TEXT);
"""


def _read_csv(path: Path) -> List[dict]:
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def insert_rows(conn: sqlite3.Connection, table: str, rows: List[dict]) -> None:
    for row in rows:
        keys = list(row.keys())
        conn.execute(
            f"INSERT INTO {table} ({', '.join(keys)}) VALUES ({', '.join('?' for _ in keys)})",
            [row[k] for k in keys],
        )


def _create_and_load(conn: sqlite3.Connection, table: str, rows: List[dict]) -> None:
    cols = list(rows[0].keys())
    cols += [c for c in EXTRA_COLUMNS.get(table, []) if c not in cols]
    conn.execute(f"CREATE TABLE {table} ({', '.join(c + ' TEXT' for c in cols)})")
    insert_rows(conn, table, rows)


def reset(conn: sqlite3.Connection, data_dir: Path, seed_dir: Path) -> None:
    """Drop everything and load the CSVs again. Used on every start and by the demo's Reset button."""
    for table in CSV_TABLES + APP_TABLES:
        conn.execute(f"DROP TABLE IF EXISTS {table}")
    for table in CSV_TABLES:
        _create_and_load(conn, table, _read_csv(Path(data_dir) / f"{table}.csv"))
    synthetic = Path(seed_dir) / "synthetic_opportunities.csv"
    if synthetic.exists():
        rows = [dict(r, is_synthetic="TRUE") for r in _read_csv(synthetic)]
        insert_rows(conn, "opportunity_pipeline", rows)
    conn.executescript(APP_SCHEMA)
    conn.commit()


def connect(db_path: str, data_dir: Path, seed_dir: Path) -> sqlite3.Connection:
    """Build a fresh database from the CSVs. In Azure this runs on every container start."""
    if db_path != ":memory:" and Path(db_path).exists():
        Path(db_path).unlink()
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    reset(conn, data_dir, seed_dir)
    return conn
