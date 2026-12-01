# Deal Assistant Phase 1 (Lars): Foundry-first Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deploy Lars's conversation-first deal workspace to Azure with one command (`azd up`). One Container App serves the API and the web page. Four Microsoft Foundry agents write the plain-language text. The rules, fixes, routing and guardrails run as code on the Appendix A data.

**Architecture:** A FastAPI backend loads the CSVs into SQLite on every start; this stands in for D365. A deterministic workflow engine (W1–W6) runs the rules, builds fixes, routes quotes and enforces confirm gates. It calls agents through one `AgentGateway`:
- `invoke()` always returns the structured result from the fallback stand-ins (the rules), so no number ever comes from a model.
- `explain()` asks the Foundry agent that owns those rules (`nexlara-configuration`, `nexlara-deal-checker`, `nexlara-routing`, `nexlara-capture`) to word the result. The app checks the reply and falls back to template text if Foundry can't answer.

The conversation layer (`app/orchestrator/conversation/`, its own plan: `2026-12-01-conversation-layer.md`) turns chat text into workflow calls: the Azure OpenAI deployment reads the message, keywords cover basic mode, and plain-code policy decides what may run. A React (Vite) front end, built into the same image, renders the same cards in the GUI and the chat. Bicep and `azd` create one Container App, a registry, a managed identity and logs, and give the identity two roles on the existing Foundry resource.

**Tech Stack:** Python 3.11, FastAPI 0.128.8, SQLite (stdlib), openpyxl 3.1.5, pytest 8.4.2, azure-identity 1.26.0, azure-ai-projects 2.4.0, openai 2.48.0; React 18.3.1, Vite 5.4.11, Vitest 2.1.8; Bicep, Azure Developer CLI, Azure Container Apps, Microsoft Foundry Agent Service.

**Spec:** `docs/superpowers/specs/2026-12-01-deal-assistant-design.md` (supersedes `2026-12-01-deal-assistant-phase1.md`, the local plan).

**Depends on:** `docs/superpowers/plans/2026-12-01-conversation-layer.md` must be built before Task 9, which imports its package (`app/orchestrator/conversation/`). It needs nothing from this plan, so it can be built any time before Task 9.

## Global Constraints

- **No local app.** Never start uvicorn, a Vite dev server or a local demo. The only local runs are unit tests and the deploy commands in Task 17.
- **Keep `azd up` working** after every task that touches `prototype/`, `infra/`, `scripts/` or `azure.yaml`.
- **`.env` at the repo root holds the Azure and Foundry settings.** Never print its values, paste them into chat, commit them or copy them into a file. Refer to names only. Only `scripts/env_from_dotenv.py` reads it, and it never copies a key or secret. The image build never sees it (the `.dockerignore` allow-list).
- **No keys in the deployed app.** It uses its user-assigned managed identity (`AZURE_CLIENT_ID`) for Foundry and the model.
- **The rules decide, the agents explain.** Agents only return wording. Issues, fixes, € effects and routing come from code. Agents are defined in `prototype/foundry/` and deployed by `deploy_agents.py`, never edited in the portal.
- Runs on `data/appendix-sample-data/` CSVs. Historical rows are never modified; edits go to a new working version (`Q-2026-W0001`, …).
- Agent proposes, a person confirms: no write to a quote without a confirmation token from its owner. Models have no write path.
- An AE can act only on quotes of opportunities where `sales_rep_id` is their user id.
- Auto-approve only if ACV < `AUTO_APPROVE_ACV_EUR` (default 250000), no open red/amber issue, no open Blocker or Warning DHI flag (spec 5.4, even when the flag has a mitigation comment), every line is `pre_approved_config_eligible` and inside `pre_approved_discount_band_pct`. An auto-approval at or above the limit is refused by a guardrail and logged.
- Warn, don't block: submitting with open red issues needs an override reason, which is logged and sent with the submission.
- Every workflow step writes an `audit_log` row: actor, on_behalf_of, channel, gateway, workflow, step, quote_id, input, output, rule_set_version, confidence, confirmed_by, reason.
- Nothing hard-deleted: line removal sets `removed=TRUE` plus `removed_reason`.
- No Foundry and no model (as in every unit test) means "basic" mode; the whole demo path must still work.
- `AGENTS_ENABLED=false` → workflow and chat endpoints return 503; views stay readable.
- Rule set version string: `v1`.
- Python code uses `from __future__ import annotations` and `typing` (matches the existing code style). Repo-root `scripts/` use the standard library only.
- All money in EUR; plain-language copy, no jargon without an explanation.

## File structure

```
.dockerignore                        allow-list for the image build (never .env)
azure.yaml                           azd: one service (app) and three hooks
infra/
  main.bicep                         app resource group + modules
  app.bicep                          registry, identity, logs, Container Apps environment, Container App
  foundry-roles.bicep                two role assignments on the existing Foundry resource
  main.parameters.json               reads the azd environment
scripts/
  env_from_dotenv.py                 .env → azd environment (allowed names only)
  check_prereqs.py                   spec 10.3 checks (pre-provision hook)
  hooks/preprovision.sh, postprovision.sh, postdeploy.sh
.github/workflows/ci.yml             tests and front-end build
prototype/
  Dockerfile                         front-end build stage + Python image
  README.md                          deploy and test instructions (modify)
  foundry/
    agents/<code key>.json           Foundry name, model setting, task
    instructions/<code key>.md       agent instructions
  sample-data/
    approvers.json                   users, approvers, market units (synthetic)
    synthetic_opportunities.csv      Munich Tech upsell opportunity (synthetic)
    offer-chicago-manufacturing.xlsx generated by script
    offer-munich-tech-upsell.xlsx    generated by script
  backend/
    requirements.txt, pytest.ini
    app/
      config.py                      Settings from env, AGENT_NAMES
      main.py                        uvicorn entry: app = create_app()
      api.py                         FastAPI routes, service wiring, static web page
      views.py                       My deals / My tasks / My processes read models
      audit.py                       append-only audit log
      guardrails.py                  ownership, tokens, DoA check
      llm.py                         Azure OpenAI client with graceful failure
      foundry_client.py              the only code that calls the Foundry Agent Service
      store/db.py                    CSV → SQLite loader, reset, app tables
      store/deal_store.py            typed reads, working versions, change ops
      rules/ruleset.py, rules/engine.py   rule set v1 (R1, R3–R11)
      agents_fallback/               fixes.py, configuration.py, deal_checker.py, routing.py, capture.py, explainer.py
      gateway/base.py, fallback.py, foundry.py
      mocks/m365.py                  Directory: people, OOO, mailbox
      orchestrator/events.py, workflows.py, ask.py, chat.py
      orchestrator/conversation/      built by docs/superpowers/plans/2026-12-01-conversation-layer.md
    scripts/
      make_sample_offers.py, replay.py, deploy_agents.py, smoke_test.py
    tests/                           one file per task (see each task)
  frontend/
    package.json, package-lock.json, vite.config.js, index.html
    src/main.jsx, App.jsx, api.js, actions.js, styles.css
    src/components/Card.jsx, StatusPill.jsx, Card.test.jsx
    src/chat/ChatPanel.jsx
    src/views/MyTasks.jsx, MyDeals.jsx, MyProcesses.jsx, SubmitDeal.jsx, DealDetail.jsx, AuditLog.jsx, DemoControls.jsx
```

Backend test commands run from `prototype/backend` with the virtualenv at `prototype/backend/.venv` (Python 3.11). Tasks 1–16 never touch Azure; Task 17 is the first deploy.

---

### Task 1: Backend scaffold, seed data and CSV loader

**Files:**
- Create: `prototype/backend/requirements.txt`, `prototype/backend/pytest.ini`, `prototype/backend/app/__init__.py`, `prototype/backend/app/config.py`, `prototype/backend/app/store/__init__.py`, `prototype/backend/app/store/db.py`
- Create: `prototype/sample-data/approvers.json`, `prototype/sample-data/synthetic_opportunities.csv`
- Create: `prototype/backend/tests/conftest.py`, `prototype/backend/tests/test_store.py`, `prototype/backend/tests/test_config.py`
- Modify: `.gitignore` (add `*.db`, `prototype/frontend/dist/`)

**Interfaces:**
- Produces: `Settings` dataclass, `load_settings()`, `AGENT_NAMES` (code key → Foundry agent name) and `_backends(raw, default)` in `app.config`; `connect(db_path: str, data_dir: Path, seed_dir: Path) -> sqlite3.Connection`, `insert_rows(conn, table: str, rows: list[dict]) -> None` and `reset(conn, data_dir: Path, seed_dir: Path) -> None` (drop and reload everything) in `app.store.db`. The connection uses `sqlite3.Row`. Tables: the eight CSV tables (all TEXT columns, with extra columns from `EXTRA_COLUMNS`) plus `audit_log` (with a `gateway` column), `workflow_runs`, `tasks`, `chat_messages`, `ooo`.
- Test fixture `settings` (in-memory DB, LLM off) in `tests/conftest.py`.

- [ ] **Step 1: Create the virtualenv and requirements**

**`prototype/backend/requirements.txt`**
```text
fastapi==0.128.8
uvicorn==0.39.0
python-multipart==0.0.20
openpyxl==3.1.5
httpx==0.28.1
pytest==8.4.2
azure-identity==1.26.0
azure-ai-projects==2.4.0
openai==2.48.0
```

**`prototype/backend/pytest.ini`**
```ini
[pytest]
testpaths = tests
pythonpath = .
```

Run:
```bash
cd prototype/backend && python3.11 -m venv .venv && .venv/bin/pip install -q -r requirements.txt
```
Expected: installs without errors.

Append to `.gitignore` at the repo root (`.venv/`, `node_modules/` and `.env*` are already there):
```text
*.db
prototype/frontend/dist/
```

- [ ] **Step 2: Add seed data (synthetic, marked as such)**

**`prototype/sample-data/approvers.json`**
```json
{
  "_note": "Synthetic. Stands in for the M365 directory and approver calendars. All names are fictional.",
  "users": [
    {"user_id": "AE-009", "name": "Lars Brandt", "role": "Account Executive", "phase": 1},
    {"user_id": "GCF-DACH", "name": "Mia Hoffmann", "role": "GCF Manager", "phase": 2},
    {"user_id": "FIN-VP", "name": "Priya Nair", "role": "VP Commercial Finance", "phase": 3},
    {"user_id": "CRO", "name": "Sasha Lindqvist", "role": "Chief Revenue Officer", "phase": 3},
    {"user_id": "CRE-01", "name": "Renewal Executive", "role": "Contract Renewal Executive", "phase": 4}
  ],
  "people": {
    "APPR-005": {"name": "Jonas Weber", "role": "First Approver"},
    "APPR-002": {"name": "Katrin Vogel", "role": "Super Approver"},
    "APPR-008": {"name": "Emily Carter", "role": "First Approver"},
    "APPR-006": {"name": "Daan de Vries", "role": "First Approver"},
    "APPR-009": {"name": "Sofia Lund", "role": "First Approver"},
    "APPR-003": {"name": "Liam Walsh", "role": "First Approver"},
    "APPR-001": {"name": "Noah Brooks", "role": "Super Approver"},
    "CFO-DACH": {"name": "Stefan Roth", "role": "MU CFO"},
    "CFO-NA": {"name": "Grace Miller", "role": "MU CFO"},
    "CFO-BNL": {"name": "Anouk Peeters", "role": "MU CFO"},
    "CFO-NORD": {"name": "Erik Holm", "role": "MU CFO"},
    "CFO-ANZ": {"name": "Ruby Clarke", "role": "MU CFO"},
    "BOARD": {"name": "Board", "role": "Board"}
  },
  "market_units": {
    "DACH": {"first": "APPR-005", "super": "APPR-002", "mu_cfo": "CFO-DACH"},
    "North America": {"first": "APPR-008", "super": "APPR-001", "mu_cfo": "CFO-NA"},
    "Benelux": {"first": "APPR-006", "super": "APPR-002", "mu_cfo": "CFO-BNL"},
    "Nordics": {"first": "APPR-009", "super": "APPR-002", "mu_cfo": "CFO-NORD"},
    "ANZ": {"first": "APPR-003", "super": "APPR-001", "mu_cfo": "CFO-ANZ"}
  }
}
```

**`prototype/sample-data/synthetic_opportunities.csv`**
```text
opp_id,account_name,account_segment,geography,deal_motion,product_line,estimated_acv_eur,contract_years,opp_stage,sales_rep_id,fbs_assigned,open_days,close_date_target,renewal_risk_score
OPP-SYN-0001,Munich Tech GmbH,Corporate,DACH,Upsell,HCM,20000,1,Proposal,AE-009,False,5,2026-12-19,
```

- [ ] **Step 3: Write the failing test**

**`prototype/backend/tests/conftest.py`**
```python
from __future__ import annotations

import pytest

from app.config import Settings


@pytest.fixture
def settings() -> Settings:
    return Settings(db_path=":memory:", llm_provider="none")
```

**`prototype/backend/tests/test_store.py`**
```python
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
```

**`prototype/backend/tests/test_config.py`**
```python
from __future__ import annotations

from app.config import AGENT_NAMES, _backends, load_settings


def test_backends_default_and_overrides():
    assert _backends("", "foundry") == {k: "foundry" for k in AGENT_NAMES}
    b = _backends("deal_checker=fallback, nope=foundry, routing=bogus", "foundry")
    assert b["deal_checker"] == "fallback" and b["routing"] == "foundry" and "nope" not in b


def test_settings_from_the_container_environment(monkeypatch):
    monkeypatch.setenv("FOUNDRY_PROJECT_ENDPOINT", "https://example.services.ai.azure.com/api/projects/demo")
    monkeypatch.setenv("AZURE_OPENAI_ENDPOINT", "https://example.openai.azure.com/")
    monkeypatch.setenv("LLM_DEPLOYMENT", "chat")
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    s = load_settings()
    assert s.llm_provider == "azure_openai"
    assert set(s.agent_backends.values()) == {"foundry"}


def test_settings_without_azure_are_basic(monkeypatch):
    for name in ("FOUNDRY_PROJECT_ENDPOINT", "AZURE_OPENAI_ENDPOINT", "LLM_DEPLOYMENT", "LLM_PROVIDER", "AGENT_BACKENDS"):
        monkeypatch.delenv(name, raising=False)
    s = load_settings()
    assert s.llm_provider == "none" and set(s.agent_backends.values()) == {"fallback"}
```

- [ ] **Step 4: Run test to verify it fails**

Run: `cd prototype/backend && .venv/bin/pytest tests/test_store.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app'`

- [ ] **Step 5: Write the implementation**

**`prototype/backend/app/__init__.py`**
```python
```

**`prototype/backend/app/store/__init__.py`**
```python
```

**`prototype/backend/app/config.py`**
```python
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Optional

ROOT = Path(__file__).resolve().parents[3]

# Code key → Foundry agent name (docs/agents/README.md). Phase 1 agents only.
AGENT_NAMES: Dict[str, str] = {
    "capture": "nexlara-capture",
    "configuration": "nexlara-configuration",
    "deal_checker": "nexlara-deal-checker",
    "routing": "nexlara-routing",
}


def _backends(raw: str, default: str) -> Dict[str, str]:
    """Every agent starts on `default`; overrides look like "deal_checker=fallback"."""
    out = {name: default for name in AGENT_NAMES}
    for part in filter(None, (p.strip() for p in raw.split(","))):
        name, _, backend = (x.strip() for x in part.partition("="))
        if name in out and backend in ("foundry", "fallback"):
            out[name] = backend
    return out


@dataclass
class Settings:
    data_dir: Path = ROOT / "data" / "appendix-sample-data"
    seed_dir: Path = ROOT / "prototype" / "sample-data"
    frontend_dist: Path = ROOT / "prototype" / "frontend" / "dist"
    db_path: str = ":memory:"
    agents_enabled: bool = True
    llm_provider: str = "none"  # none | azure_openai
    llm_deployment: str = ""
    azure_openai_endpoint: Optional[str] = None  # the v1 address, ending in /openai/v1
    azure_client_id: Optional[str] = None  # the app's user-assigned managed identity in Azure
    foundry_project_endpoint: Optional[str] = None
    foundry_timeout_s: float = 20.0
    agent_backends: Dict[str, str] = field(default_factory=dict)  # code key → foundry | fallback
    auto_approve_acv_eur: float = 250_000
    mu_cfo_acv_eur: float = 1_000_000  # assumption: not in the brief, which ties MU CFO to margin and billing terms (spec open question 2)
    board_acv_eur: float = 2_000_000  # assumption: not in the brief (spec open question 2)


def load_settings() -> Settings:
    s = Settings()
    s.db_path = os.getenv("RDE_DB_PATH", s.db_path)
    s.agents_enabled = os.getenv("AGENTS_ENABLED", "true").lower() != "false"
    s.azure_openai_endpoint = os.getenv("AZURE_OPENAI_ENDPOINT") or None
    s.llm_deployment = os.getenv("LLM_DEPLOYMENT", "")
    default_provider = "azure_openai" if s.azure_openai_endpoint and s.llm_deployment else "none"
    s.llm_provider = os.getenv("LLM_PROVIDER") or default_provider
    s.azure_client_id = os.getenv("AZURE_CLIENT_ID") or None
    s.foundry_project_endpoint = os.getenv("FOUNDRY_PROJECT_ENDPOINT") or None
    s.foundry_timeout_s = float(os.getenv("FOUNDRY_TIMEOUT_S", s.foundry_timeout_s))
    s.agent_backends = _backends(os.getenv("AGENT_BACKENDS", ""), "foundry" if s.foundry_project_endpoint else "fallback")
    s.auto_approve_acv_eur = float(os.getenv("AUTO_APPROVE_ACV_EUR", s.auto_approve_acv_eur))
    return s
```

**`prototype/backend/app/store/db.py`**
```python
from __future__ import annotations

import csv
import sqlite3
from pathlib import Path
from typing import Dict, List

CSV_TABLES = [
    "opportunity_pipeline", "quote_header", "bom_line_items", "dhi_flags",
    "approval_events", "renewal_risk_signals", "sku_catalogue", "kpi_benchmarks",
]
APP_TABLES = ["audit_log", "workflow_runs", "tasks", "chat_messages", "ooo", "conversation_state"]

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
```

- [ ] **Step 6: Run test to verify it passes**

Run: `cd prototype/backend && .venv/bin/pytest tests/test_store.py tests/test_config.py -v`
Expected: 6 passed

- [ ] **Step 7: Commit**

```bash
git add .gitignore prototype/sample-data prototype/backend
git commit -m "feat(prototype): backend scaffold, seed data and CSV loader"
```

---

### Task 2: DealStore: typed reads, working versions, change operations

**Files:**
- Create: `prototype/backend/app/store/deal_store.py`
- Modify: `prototype/backend/tests/conftest.py` (add `store` fixture)
- Test: `prototype/backend/tests/test_store.py` (append)

**Interfaces:**
- Consumes: `connect`, `insert_rows` (Task 1).
- Produces in `app.store.deal_store`:
  - `term_years(header: dict) -> Optional[float]`
  - `class DealStore(conn)` with methods:
    - `catalogue() -> dict[sku_id, dict]`
    - `opportunity(opp_id)`, `opportunities_for(user_id)`
    - `quote(quote_id) -> Optional[dict]`
    - `quotes_for(user_id) -> list[dict]` (header + `account_name`, `account_segment`, `geography`, ordered by account then version)
    - `lines(quote_id, include_removed=False)`, `flags(quote_id)`, `events(quote_id)`
    - `owner_of(quote_id) -> Optional[str]`
    - `bundle(quote_id) -> {"header","lines","flags","opp"}` (raises `KeyError`)
    - `median_approval_days() -> int`
    - `create_quote(header, lines, flags=None) -> str`
    - `ensure_working(quote_id) -> tuple[str, dict[old_id, new_id]]`
    - `apply_change(quote_id, change: dict)`, where `op` is one of `update_line`, `set_year1`, `remove_line`, `set_line_text`, `set_flag_mitigation`, `swap_sku`
    - `update_header(quote_id, fields)`
    - `add_event(quote_id, event_type, actor_role, actor_id, comment=None)`
  - Values come back typed: numbers as `float`, `TRUE`/`FALSE` as `bool`, empty strings as `None`.

- [ ] **Step 1: Write the failing tests**

Append to **`prototype/backend/tests/conftest.py`**:
```python
from app.store.db import connect
from app.store.deal_store import DealStore


@pytest.fixture
def store(settings) -> DealStore:
    return DealStore(connect(settings.db_path, settings.data_dir, settings.seed_dir))
```

Append to **`prototype/backend/tests/test_store.py`**:
```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd prototype/backend && .venv/bin/pytest tests/test_store.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.store.deal_store'`

- [ ] **Step 3: Write the implementation**

**`prototype/backend/app/store/deal_store.py`**
```python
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
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd prototype/backend && .venv/bin/pytest tests/test_store.py -v`
Expected: 8 passed

- [ ] **Step 5: Commit**

```bash
git add prototype/backend
git commit -m "feat(prototype): DealStore with working versions and change ops"
```

---

### Task 3: Rules tool (rule set v1) and replay

**Files:**
- Create: `prototype/backend/app/rules/__init__.py`, `prototype/backend/app/rules/ruleset.py`, `prototype/backend/app/rules/engine.py`, `prototype/backend/scripts/replay.py`
- Test: `prototype/backend/tests/test_rules.py`

**Interfaces:**
- Consumes: `DealStore.bundle`, `DealStore.catalogue`, `term_years` (Task 2).
- Produces in `app.rules.engine`:
  - `@dataclass Issue(rule_id, severity: "red"|"amber", title, facts: dict, bom_id=None, sku_id=None, flag_id=None)`
  - `.key` property: `f"{rule_id}:{bom_id or flag_id or 'quote'}"`
  - `.to_dict()`, which includes `key`
  - `Issue.from_dict(d)`
  - `check(bundle: dict, catalogue: dict, only: Optional[Iterable[str]] = None) -> List[Issue]`
  - `RULES: Dict[str, Callable]`
- Produces `app.rules.ruleset.RULESET` (dict, `version="v1"`).
- Produces `replay(store) -> dict` in `scripts/replay.py`.

There is no R2 ("totals add up"). In the synthetic data, header ACV never reconciles with the BOM lines, so that rule would flag every quote (spec section 5.3 note).

- [ ] **Step 1: Write the failing tests**

**`prototype/backend/tests/test_rules.py`**
```python
from __future__ import annotations

import pytest

from app.rules.engine import Issue, check

HERO = "Q-2025-00033"


def keys(issues):
    return {(i.rule_id, i.severity, i.bom_id or i.flag_id) for i in issues}


def test_hero_quote_issues(store):
    issues = check(store.bundle(HERO), store.catalogue())
    assert keys(issues) == {
        ("R3", "red", None),
        ("R5", "red", "BOM-00142"),
        ("R7", "amber", "BOM-00143"),
        ("R11", "red", "FLAG-00073"),
    }
    phasing = next(i for i in issues if i.rule_id == "R3")
    assert phasing.facts["share"] == pytest.approx(0.2172, abs=1e-3)
    assert phasing.key == "R3:quote"


def test_only_runs_selected_rules(store):
    issues = check(store.bundle(HERO), store.catalogue(), only=["R5"])
    assert {i.rule_id for i in issues} == {"R5"}


def test_issue_round_trip():
    i = Issue("R4", "red", "x", {"net": 1.0}, bom_id="B1", sku_id="S1")
    assert Issue.from_dict(i.to_dict()) == i
    assert i.to_dict()["key"] == "R4:B1"


def test_mcca_and_custom_terms_rules(store):
    b = store.bundle(HERO)
    b["header"] = dict(b["header"], t_and_c_type="MCCA Fallback", mcca_status="Not Signed")
    assert {i.rule_id for i in check(b, store.catalogue(), only=["R8"])} == {"R8"}
    b["header"] = dict(b["header"], t_and_c_type="Custom")
    assert {i.rule_id for i in check(b, store.catalogue(), only=["R9"])} == {"R9"}


def test_removed_or_justified_lines_are_ignored(store):
    b = store.bundle(HERO)
    b["lines"] = [l for l in b["lines"] if l["bom_id"] != "BOM-00143"]  # sunset line gone
    rules = {i.rule_id for i in check(b, store.catalogue())}
    assert "R7" not in rules and "R11" not in rules  # flag points at a SKU no longer on the quote


def test_replay_over_rejected_quotes(store):
    from scripts.replay import replay

    report = replay(store)
    assert report["rejected"] == 49
    assert report["rejected_with_red_issue"] >= REPLAY_MIN_CAUGHT
    assert report["rule_set_version"] == "v1"
```

Add at the top of the test file, below the imports:
```python
# Measured on rule set v1 (see Task 3 Step 4). Update only if the rules change.
REPLAY_MIN_CAUGHT = 44
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd prototype/backend && .venv/bin/pytest tests/test_rules.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.rules'`

- [ ] **Step 3: Write the implementation**

**`prototype/backend/app/rules/__init__.py`**
```python
```

**`prototype/backend/app/rules/ruleset.py`**
```python
"""Rule set v1. Commercial Finance owns these values (Phase 3 adds a screen for them)."""

RULESET = {
    "version": "v1",
    "allowed_terms_years": [1, 2, 3],
    "term_tolerance_years": 0.05,
    "phasing_min_year1_share": 0.5,
    "ssp_required_models": ["Consumption", "Subscription+Overage"],
}
```

**`prototype/backend/app/rules/engine.py`**
```python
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
```

**`prototype/backend/scripts/__init__.py`**
```python
```

**`prototype/backend/scripts/replay.py`**
```python
"""Replay every historical quote through rule set v1 and print what the pre-check finds."""
from __future__ import annotations

from collections import Counter

from app.config import Settings
from app.rules.engine import check
from app.rules.ruleset import RULESET
from app.store.db import connect
from app.store.deal_store import DealStore


def replay(store: DealStore) -> dict:
    cat = store.catalogue()
    rows = store._all("SELECT quote_id, quote_status FROM quote_header WHERE quote_id NOT LIKE 'Q-2026-W%'")
    by_status: Counter = Counter()
    caught: Counter = Counter()
    rule_hits: Counter = Counter()
    for r in rows:
        issues = check(store.bundle(r["quote_id"]), cat)
        by_status[r["quote_status"]] += 1
        if any(i.severity == "red" for i in issues):
            caught[r["quote_status"]] += 1
        rule_hits.update({i.rule_id for i in issues})
    return {
        "rule_set_version": RULESET["version"],
        "rejected": by_status["Rejected"],
        "rejected_with_red_issue": caught["Rejected"],
        "approved": by_status["Approved"],
        "approved_with_red_issue": caught["Approved"],
        "quotes_hit_per_rule": dict(sorted(rule_hits.items())),
    }


if __name__ == "__main__":
    s = Settings()
    for k, v in replay(DealStore(connect(":memory:", s.data_dir, s.seed_dir))).items():
        print(f"{k}: {v}")
```

- [ ] **Step 4: Run the replay and the tests**

Run: `cd prototype/backend && .venv/bin/python -m scripts.replay`
Expected output starts with:
```text
rule_set_version: v1
rejected: 49
rejected_with_red_issue: 44
```
This is our honest replay number. The playbook's "41 of 49 preventable" counts reason codes; the rules engine flags at least one red issue on 44 of the 49 rejected quotes. Many approved quotes also have red issues, because some were approved through relationships, as the brief says. If your number differs, set `REPLAY_MIN_CAUGHT` in `tests/test_rules.py` to the measured value and note it in the commit message.

Run: `cd prototype/backend && .venv/bin/pytest tests/test_rules.py -v`
Expected: 6 passed

- [ ] **Step 5: Commit**

```bash
git add prototype/backend
git commit -m "feat(prototype): compliance rules engine v1 and replay script"
```

---

### Task 4: Configuration and Deal checker agents: issues, fix buckets and proposed changes

Two checking agents share one Fix schema (`docs/agents/README.md`, rule ownership). Each calls the rules tool with only its own rules:
- **Configuration agent** owns R3, R4, R6 and R7 (`docs/agents/configuration.md`).
- **Deal checker agent** owns R1, R5, R10 and R11, and flags R8/R9 as "AE must provide" until the T&C agent exists (`docs/agents/deal-checker.md`).

**Files:**
- Create: `prototype/backend/app/agents_fallback/__init__.py`, `prototype/backend/app/agents_fallback/fixes.py`, `prototype/backend/app/agents_fallback/configuration.py`, `prototype/backend/app/agents_fallback/deal_checker.py`
- Test: `prototype/backend/tests/test_fix_agents.py`

**Interfaces:**
- Consumes: `Issue`, `check` (Task 3); `DealStore` (Task 2).
- Produces in `app.agents_fallback.fixes`:
  - `@dataclass Fix(fix_id, rule_id, bucket, summary, changes: list[dict], eur_effect: Optional[float], recheck: list[str], needs_text: bool, needs_reason: bool, draft_text: Optional[str])` with `.to_dict()`. `bucket` is `"housekeeping"`, `"suggested"` or `"ae_must_provide"`.
  - `OWNER: dict[rule_id, agent]` and `run(rules, propose, bundle, catalogue, only=None, issues=None) -> {"issues", "fixes", "rule_set_version"}`. With `issues` given, it builds fixes for this agent's issues only and does not re-check.
- Produces in `app.agents_fallback.configuration` and `app.agents_fallback.deal_checker`: `RULES`, `propose(issue: Issue, bundle: dict, catalogue: dict) -> Fix` and `run(bundle, catalogue, only=None, issues=None) -> dict`.
  - `fix_id == issue.key`
  - Change dicts use the `DealStore.apply_change` ops. For `remove_line`, `set_line_text` and `set_flag_mitigation`, the text or reason is left `None` and filled at confirm time.
  - **Any fix that changes a line's value (raise to LEP, swap, remove) also re-checks R3**, because Year 1's share of the total moves with it. Without this, a rephase confirmed first and a swap or removal confirmed later would leave phasing red but shown as green.

- [ ] **Step 1: Write the failing tests**

**`prototype/backend/tests/test_fix_agents.py`**
```python
from __future__ import annotations

import pytest

from app.agents_fallback import configuration, deal_checker
from app.agents_fallback.fixes import OWNER
from app.rules.engine import check

HERO = "Q-2025-00033"


def fixes_for(store, quote_id):
    b, cat = store.bundle(quote_id), store.catalogue()
    out = {}
    for agent in (configuration, deal_checker):
        out.update({f["fix_id"]: f for f in agent.run(b, cat)["fixes"]})
    return out


def test_each_agent_checks_only_its_own_rules(store):
    b, cat = store.bundle(HERO), store.catalogue()
    assert {i["key"] for i in configuration.run(b, cat)["issues"]} == {"R3:quote", "R7:BOM-00143"}
    assert {i["key"] for i in deal_checker.run(b, cat)["issues"]} == {"R5:BOM-00142", "R11:FLAG-00073"}
    assert set(configuration.RULES) | set(deal_checker.RULES) == set(OWNER)
    assert not set(configuration.RULES) & set(deal_checker.RULES)
    assert configuration.run(b, cat, only=["R5"])["issues"] == []


def test_hero_fix_buckets(store):
    f = fixes_for(store, HERO)
    assert f["R3:quote"]["bucket"] == "suggested"
    assert f["R5:BOM-00142"]["bucket"] == "suggested" and f["R5:BOM-00142"]["needs_reason"]  # remove auto-attached AI unit
    assert f["R5:BOM-00142"]["changes"] == [{"op": "remove_line", "bom_id": "BOM-00142", "reason": None}]
    assert f["R7:BOM-00143"]["changes"] == [{"op": "swap_sku", "bom_id": "BOM-00143", "sku_id": "NX-ERP-FI-TNT"}]
    assert f["R11:FLAG-00073"]["bucket"] == "ae_must_provide" and f["R11:FLAG-00073"]["needs_text"]


def test_line_value_fixes_recheck_phasing(store):
    f = fixes_for(store, HERO)
    assert "R3" in f["R7:BOM-00143"]["recheck"] and "R3" in f["R5:BOM-00142"]["recheck"]


def test_given_issues_are_split_by_owner(store):
    b, cat = store.bundle(HERO), store.catalogue()
    issues = [i.to_dict() for i in check(b, cat)]
    assert [f["fix_id"] for f in configuration.run(b, cat, issues=issues)["fixes"]] == ["R3:quote", "R7:BOM-00143"]


def test_rephase_reaches_fifty_percent(store):
    b = store.bundle(HERO)
    fix = fixes_for(store, HERO)["R3:quote"]
    qid, m = store.ensure_working(HERO)
    for c in fix["changes"]:
        store.apply_change(qid, dict(c, bom_id=m[c["bom_id"]]))
    assert not [i for i in check(store.bundle(qid), store.catalogue(), only=["R3"])]
    assert fix["eur_effect"] == pytest.approx(0.5 * 216345.63 - 46998.27 + 1, abs=1.0)
    assert b["header"]["quote_status"] == "Rejected"  # history untouched


def test_price_below_lep_fix(store):
    b = store.bundle(HERO)
    line = dict(b["lines"][0], net_price_per_unit_eur=4000.0, is_lep_compliant=False)  # LEP is 4060
    b["lines"] = [line] + b["lines"][1:]
    issue = next(i for i in check(b, store.catalogue(), only=["R4"]))
    fix = configuration.propose(issue, b, store.catalogue())
    assert fix.bucket == "suggested"
    assert fix.changes[0]["fields"]["net_price_per_unit_eur"] == 4060.0
    assert fix.eur_effect == pytest.approx(60.0)
    assert "R3" in fix.recheck
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd prototype/backend && .venv/bin/pytest tests/test_fix_agents.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.agents_fallback'`

- [ ] **Step 3: Write the implementation**

**`prototype/backend/app/agents_fallback/__init__.py`**
```python
```

**`prototype/backend/app/agents_fallback/fixes.py`**
```python
"""Shared Fix schema for the checking agents. Rule ownership: docs/agents/README.md."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Callable, List, Optional

from ..rules.engine import Issue, check
from ..rules.ruleset import RULESET

OWNER = {
    "R3": "configuration", "R4": "configuration", "R6": "configuration", "R7": "configuration",
    "R1": "deal_checker", "R5": "deal_checker", "R10": "deal_checker", "R11": "deal_checker",
    "R8": "deal_checker", "R9": "deal_checker",  # move to the T&C agent after day 180
}


@dataclass
class Fix:
    fix_id: str
    rule_id: str
    bucket: str  # housekeeping | suggested | ae_must_provide
    summary: str
    changes: List[dict] = field(default_factory=list)
    eur_effect: Optional[float] = None
    recheck: List[str] = field(default_factory=list)
    needs_text: bool = False
    needs_reason: bool = False
    draft_text: Optional[str] = None

    def to_dict(self) -> dict:
        return asdict(self)


def line(bundle: dict, bom_id: str) -> dict:
    return next(l for l in bundle["lines"] if l["bom_id"] == bom_id)


def run(rules, propose: Callable[[Issue, dict, dict], Fix], bundle: dict, catalogue: dict,
        only: Optional[List[str]] = None, issues: Optional[List[dict]] = None) -> dict:
    """Check this agent's own rules (or take the issues given) and build one fix per issue."""
    if issues is None:
        mine = [r for r in rules if only is None or r in only]
        found = check(bundle, catalogue, mine) if mine else []
    else:
        found = [Issue.from_dict(d) for d in issues if d["rule_id"] in rules]
    return {"issues": [i.to_dict() for i in found],
            "fixes": [propose(i, bundle, catalogue).to_dict() for i in found],
            "rule_set_version": RULESET["version"]}
```

**`prototype/backend/app/agents_fallback/configuration.py`**
```python
"""Configuration agent (fallback stand-in): the quote lines themselves. Rules R3, R4, R6, R7."""
from __future__ import annotations

from typing import List, Optional

from ..rules.engine import Issue
from . import fixes
from .fixes import Fix, line

RULES = ("R3", "R4", "R6", "R7")


def _rephase(issue: Issue, bundle: dict, base: dict) -> Fix:
    needed = issue.facts["needed"] + 1.0  # one euro over the line, so rounding never leaves it at 49.99%
    phased = [l for l in bundle["lines"] if l["phasing_applied"]]
    headroom = {l["bom_id"]: (l["total_acv_eur"] or 0) - (l["year1_acv_eur"] or 0) for l in phased}
    room = sum(headroom.values())
    if room < needed:
        return Fix(**base, bucket="ae_must_provide",
                   summary="Year 1 can't reach 50% by moving value between years; the deal structure needs to change.",
                   recheck=["R3"])
    changes = [
        {"op": "set_year1", "bom_id": l["bom_id"],
         "year1_acv_eur": round((l["year1_acv_eur"] or 0) + needed * headroom[l["bom_id"]] / room, 2)}
        for l in phased if headroom[l["bom_id"]] > 0
    ]
    return Fix(**base, bucket="suggested", summary=f"Move €{needed:,.0f} into year 1 so it reaches 50% of the total.",
               changes=changes, eur_effect=round(needed, 2), recheck=["R3"])


def propose(issue: Issue, bundle: dict, catalogue: dict) -> Fix:
    r = issue.rule_id
    base = {"fix_id": issue.key, "rule_id": r}

    if r == "R3":
        return _rephase(issue, bundle, base)
    if r == "R4":
        l = line(bundle, issue.bom_id)
        net, lep = l["net_price_per_unit_eur"] or 0, l["lep_per_unit_eur"] or 0
        if net >= lep:
            return Fix(**base, bucket="housekeeping", summary=f"{l['product_name']} is already at or above the floor; mark it compliant.",
                       changes=[{"op": "update_line", "bom_id": l["bom_id"], "fields": {"is_lep_compliant": True}}], recheck=["R4"])
        ratio = lep / net if net else 1.0
        fields = {
            "net_price_per_unit_eur": lep,
            "discount_pct": round((1 - lep / l["list_price_per_unit_eur"]) * 100, 2),
            "is_lep_compliant": True,
            "year1_acv_eur": round((l["year1_acv_eur"] or 0) * ratio, 2),
            "total_acv_eur": round((l["total_acv_eur"] or 0) * ratio, 2),
        }
        return Fix(**base, bucket="suggested", summary=f"Raise {l['product_name']} to the floor price of €{lep:,.2f} per unit.",
                   changes=[{"op": "update_line", "bom_id": l["bom_id"], "fields": fields}],
                   eur_effect=issue.facts["gap_eur"], recheck=["R3", "R4", "R10"])  # line value changes, so phasing can move
    if r == "R6":
        l = line(bundle, issue.bom_id)
        return Fix(**base, bucket="ae_must_provide", needs_text=True,
                   summary=f"Record why {l['product_name']} stays on the quote, or remove it.",
                   changes=[{"op": "set_line_text", "bom_id": l["bom_id"], "field": "rationale", "text": None}],
                   draft_text=f"Customer confirmed they need {l['product_name']} (call on <date>).", recheck=["R6"])
    if r == "R7":
        l = line(bundle, issue.bom_id)
        successor = issue.facts.get("successor")
        if successor and successor in catalogue:
            new = catalogue[successor]
            effect = (new["list_price_eur"] - (l["list_price_per_unit_eur"] or 0)) * (1 - (l["discount_pct"] or 0) / 100) * (l["quantity"] or 0)
            return Fix(**base, bucket="suggested", summary=f"Swap {l['product_name']} for its successor {new['product_name']}.",
                       changes=[{"op": "swap_sku", "bom_id": l["bom_id"], "sku_id": successor}],
                       eur_effect=round(effect, 2), recheck=["R3", "R4", "R5", "R7", "R10", "R11"])
        return Fix(**base, bucket="ae_must_provide", summary=f"Replace {l['product_name']}; it has no successor in the catalogue.", recheck=["R7"])
    raise ValueError(f"Rule {r} is not owned by the Configuration agent")


def run(bundle: dict, catalogue: dict, only: Optional[List[str]] = None, issues: Optional[List[dict]] = None) -> dict:
    return fixes.run(RULES, propose, bundle, catalogue, only, issues)
```

**`prototype/backend/app/agents_fallback/deal_checker.py`**
```python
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
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd prototype/backend && .venv/bin/pytest tests/test_fix_agents.py -v`
Expected: 6 passed

- [ ] **Step 5: Commit**

```bash
git add prototype/backend
git commit -m "feat(prototype): configuration and deal checker agents with shared fix buckets"
```

---

### Task 5: Directory mock (M365), Routing agent and guardrails

**Files:**
- Create: `prototype/backend/app/mocks/__init__.py`, `prototype/backend/app/mocks/m365.py`, `prototype/backend/app/agents_fallback/routing.py`, `prototype/backend/app/guardrails.py`
- Modify: `prototype/backend/tests/conftest.py` (add `directory` fixture)
- Test: `prototype/backend/tests/test_routing.py`

**Interfaces:**
- Consumes: `DealStore` (Task 2), `Settings` (Task 1).
- Produces:
  - `Directory(conn, approvers_path)` with:
    - `.users`, `.people`, `.market_units`, `.outbox`
    - `market_unit(geo) -> dict`
    - `person_card(person_id, tier) -> {"tier","person_id","name"}`
    - `is_ooo(pid) -> bool`, `set_ooo(pid, on: bool) -> None`
    - `send_mail(to, subject, body) -> dict`
  - `RouteDecision(outcome: "auto_approved"|"human", reasons: list[str], chain: list[dict], expected_days: int, ooo_alternative: Optional[dict])` with `.to_dict()`
  - `route(bundle, issues: list[dict], catalogue, settings, directory, median_days) -> RouteDecision`
  - `GuardrailError`
  - `assert_owner(store, user_id, quote_id)`, `assert_opp_owner(store, user_id, opp_id)`
  - `new_token() -> str`
  - `assert_auto_approve_allowed(header, decision: dict, settings)`

- [ ] **Step 1: Write the failing tests**

Append to **`prototype/backend/tests/conftest.py`**:
```python
from app.mocks.m365 import Directory


@pytest.fixture
def directory(store, settings) -> Directory:
    return Directory(store.conn, settings.seed_dir / "approvers.json")
```

**`prototype/backend/tests/test_routing.py`**
```python
from __future__ import annotations

import pytest

from app.agents_fallback.routing import route
from app.guardrails import GuardrailError, assert_auto_approve_allowed, assert_owner


def test_hero_with_issues_goes_to_first_approver(store, settings, directory):
    b = store.bundle("Q-2025-00033")
    issues = [{"severity": "red"}]
    d = route(b, issues, store.catalogue(), settings, directory, 5)
    assert d.outcome == "human"
    assert d.chain == [{"tier": "First Approver", "person_id": "APPR-005", "name": "Jonas Weber"}]
    assert any("not in the pre-approved catalogue" in r for r in d.reasons)
    assert d.expected_days == 5


def test_clean_catalogue_deal_under_limit_is_auto_approved(store, settings, directory):
    b = store.bundle("Q-2025-00033")
    hr = next(l for l in b["lines"] if l["sku_id"] == "NX-ERP-HR-TNT")  # eligible, 18.71% inside 22.8% band
    b["lines"] = [hr]
    d = route(b, [], store.catalogue(), settings, directory, 5)
    assert d.outcome == "auto_approved" and d.chain == []


def test_open_warning_flag_blocks_auto_approval(store, settings, directory):
    b = store.bundle("Q-2025-00033")
    hr = next(l for l in b["lines"] if l["sku_id"] == "NX-ERP-HR-TNT")
    flag = {"flag_code": "DHI-OP-002", "severity": "Warning", "status": "Open", "triggered_by_sku": None,
            "mitigation_comment": "Customer aware"}
    b["lines"], b["flags"] = [hr], [flag]
    d = route(b, [], store.catalogue(), settings, directory, 5)
    assert d.outcome == "human" and any("DHI-OP-002" in r for r in d.reasons)


def test_large_deal_adds_cfo_and_board(store, settings, directory):
    b = store.bundle("Q-2025-00033")
    b["header"] = dict(b["header"], total_acv_eur=2_500_000.0)
    tiers = [c["tier"] for c in route(b, [], store.catalogue(), settings, directory, 5).chain]
    assert tiers == ["First Approver", "MU CFO", "Board"]


def test_out_of_office_proposes_super_approver(store, settings, directory):
    directory.set_ooo("APPR-005", True)
    d = route(store.bundle("Q-2025-00033"), [{"severity": "red"}], store.catalogue(), settings, directory, 5)
    assert d.ooo_alternative["name"] == "Katrin Vogel"
    directory.set_ooo("APPR-005", False)
    assert not directory.is_ooo("APPR-005")


def test_guardrails(store, settings):
    assert_owner(store, "AE-009", "Q-2025-00033")
    with pytest.raises(GuardrailError):
        assert_owner(store, "AE-021", "Q-2025-00033")
    with pytest.raises(GuardrailError):
        assert_auto_approve_allowed({"total_acv_eur": 300000.0}, {"outcome": "auto_approved"}, settings)
    assert_auto_approve_allowed({"total_acv_eur": 20000.0}, {"outcome": "auto_approved"}, settings)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd prototype/backend && .venv/bin/pytest tests/test_routing.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.mocks'`

- [ ] **Step 3: Write the implementation**

**`prototype/backend/app/mocks/__init__.py`**
```python
```

**`prototype/backend/app/mocks/m365.py`**
```python
"""Mock of the Microsoft 365 pieces we need: people, out-of-office, mail."""
from __future__ import annotations

import datetime as dt
import json
import sqlite3
from pathlib import Path
from typing import Dict, List


class Directory:
    def __init__(self, conn: sqlite3.Connection, approvers_path: Path):
        data = json.loads(Path(approvers_path).read_text(encoding="utf-8"))
        self.conn = conn
        self.users: List[dict] = data["users"]
        self.people: Dict[str, dict] = data["people"]
        self.market_units: Dict[str, dict] = data["market_units"]
        self.outbox: List[dict] = []

    def market_unit(self, geography: str) -> dict:
        return self.market_units.get(geography) or self.market_units["DACH"]

    def person_card(self, person_id: str, tier: str) -> dict:
        return {"tier": tier, "person_id": person_id, "name": self.people.get(person_id, {}).get("name", person_id)}

    def is_ooo(self, person_id: str) -> bool:
        return self.conn.execute("SELECT 1 FROM ooo WHERE person_id=?", (person_id,)).fetchone() is not None

    def set_ooo(self, person_id: str, on: bool) -> None:
        self.conn.execute("DELETE FROM ooo WHERE person_id=?", (person_id,))
        if on:
            self.conn.execute("INSERT INTO ooo (person_id, until) VALUES (?, ?)", (person_id, "next Monday"))
        self.conn.commit()

    def send_mail(self, to: str, subject: str, body: str) -> dict:
        msg = {"to": to, "subject": subject, "body": body, "sent_at": dt.datetime.now().isoformat(timespec="seconds")}
        self.outbox.append(msg)
        return msg
```

**`prototype/backend/app/agents_fallback/routing.py`**
```python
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
```

**`prototype/backend/app/guardrails.py`**
```python
"""Rules no agent, prompt or button can get around."""
from __future__ import annotations

import secrets


class GuardrailError(Exception):
    pass


def assert_owner(store, user_id: str, quote_id: str) -> None:
    owner = store.owner_of(quote_id)
    if owner is None:
        raise KeyError(quote_id)
    if owner != user_id:
        raise GuardrailError(f"{user_id} can only act on their own quotes; {quote_id} belongs to {owner}.")


def assert_opp_owner(store, user_id: str, opp_id: str) -> None:
    opp = store.opportunity(opp_id)
    if opp is None:
        raise KeyError(opp_id)
    if opp["sales_rep_id"] != user_id:
        raise GuardrailError(f"{user_id} can only build quotes on their own opportunities; {opp_id} belongs to {opp['sales_rep_id']}.")


def new_token() -> str:
    return secrets.token_urlsafe(16)


def assert_auto_approve_allowed(header: dict, decision: dict, settings) -> None:
    if decision.get("outcome") != "auto_approved":
        raise GuardrailError("Routing did not approve this quote automatically.")
    if (header.get("total_acv_eur") or 0) >= settings.auto_approve_acv_eur:
        raise GuardrailError("Auto-approval at or above the DoA limit is not allowed.")
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd prototype/backend && .venv/bin/pytest tests/test_routing.py -v`
Expected: 6 passed

- [ ] **Step 5: Commit**

```bash
git add prototype/backend
git commit -m "feat(prototype): routing agent, M365 directory mock and guardrails"
```

---

### Task 6: Capture agent (was Quote Prep) and sample Excel offers

**Files:**
- Create: `prototype/backend/app/agents_fallback/capture.py`, `prototype/backend/scripts/make_sample_offers.py`
- Create (generated): `prototype/sample-data/offer-chicago-manufacturing.xlsx`, `prototype/sample-data/offer-munich-tech-upsell.xlsx`
- Test: `prototype/backend/tests/test_capture.py`

**Interfaces:**
- Consumes: `DealStore.create_quote`, `DealStore.catalogue`, `DealStore.opportunity` (Task 2).
- Produces:
  - `OfferError(ValueError)`
  - `parse_offer(content: bytes) -> {"opp_id","contract_start","term_years","lines":[{"sku_id","quantity","discount_pct"}]}`
  - `build_quote(store, offer: dict) -> str` (quote id)
  - `make_offer_bytes(meta: dict, lines: list) -> bytes`
- **Offer sheet layout:** row 1 is headers `opp_id, contract_start, term_years` and row 2 is their values. Row 4 is headers `sku_id, quantity, discount_pct` and lines start at row 5.
- **Mock CPQ:** Enterprise-segment deals get `NX-AI-CAP-ENT` (10,000 units, list price) auto-attached.

- [ ] **Step 1: Write the failing tests**

**`prototype/backend/tests/test_capture.py`**
```python
from __future__ import annotations

import pytest

from app.agents_fallback.capture import OfferError, build_quote, parse_offer
from app.rules.engine import check
from scripts.make_sample_offers import CHICAGO, MUNICH, make_offer_bytes


def test_parse_round_trip():
    offer = parse_offer(make_offer_bytes(*CHICAGO))
    assert offer["opp_id"] == "OPP-2025-00036" and offer["term_years"] == 2
    assert offer["lines"][1] == {"sku_id": "NX-ERP-SC-TNT", "quantity": 6.0, "discount_pct": 52.0}


def test_chicago_offer_builds_enterprise_quote_with_auto_attach(store):
    qid = build_quote(store, parse_offer(make_offer_bytes(*CHICAGO)))
    lines = store.lines(qid)
    assert [l["sku_id"] for l in lines][-1] == "NX-AI-CAP-ENT" and lines[-1]["is_auto_attached"]
    header = store.quote(qid)
    assert header["quote_status"] == "Draft" and header["total_acv_eur"] > 250000
    assert header["contract_end_date"] == "2027-12-31"
    rules = {(i.rule_id, i.sku_id) for i in check(store.bundle(qid), store.catalogue())}
    assert ("R4", "NX-ERP-SC-TNT") in rules and ("R5", "NX-AI-CAP-ENT") in rules


def test_munich_offer_is_clean(store):
    qid = build_quote(store, parse_offer(make_offer_bytes(*MUNICH)))
    assert check(store.bundle(qid), store.catalogue()) == []
    assert all(not l["is_auto_attached"] for l in store.lines(qid))


def test_bad_offers():
    with pytest.raises(OfferError):
        parse_offer(b"not excel")
    with pytest.raises(OfferError):
        parse_offer(make_offer_bytes({"opp_id": "OPP-2025-00036", "contract_start": "2026-01-01", "term_years": 2}, []))


def test_unknown_sku(store):
    offer = parse_offer(make_offer_bytes({"opp_id": "OPP-2025-00036", "contract_start": "2026-01-01", "term_years": 1},
                                         [("NX-NOPE", 1, 0)]))
    with pytest.raises(OfferError, match="NX-NOPE"):
        build_quote(store, offer)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd prototype/backend && .venv/bin/pytest tests/test_capture.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.agents_fallback.capture'`

- [ ] **Step 3: Write the implementation**

**`prototype/backend/app/agents_fallback/capture.py`**
```python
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
```

**`prototype/backend/scripts/make_sample_offers.py`**
```python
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
```

- [ ] **Step 4: Run tests, then generate the offers**

Run: `cd prototype/backend && .venv/bin/pytest tests/test_capture.py -v`
Expected: 5 passed

Run: `cd prototype/backend && .venv/bin/python -m scripts.make_sample_offers`
Expected: `Wrote 2 offers to .../prototype/sample-data`

- [ ] **Step 5: Commit**

```bash
git add prototype/backend prototype/sample-data
git commit -m "feat(prototype): quote prep agent and synthetic Excel offers"
```

---

### Task 7: Explainer, LLM client, audit log and the gateway (fallback + Foundry)

The rules decide and the agents explain (spec 4.2). `invoke()` always answers from the fallback stand-ins, so every number comes from code. `explain()` asks the Foundry agent that owns those rules to word the result, checks the reply, and returns `None` when Foundry can't give a usable answer. The templates then fill the gap.

**Files:**
- Create: `prototype/backend/app/agents_fallback/explainer.py`, `prototype/backend/app/llm.py`, `prototype/backend/app/audit.py`, `prototype/backend/app/foundry_client.py`
- Create: `prototype/backend/app/gateway/__init__.py`, `prototype/backend/app/gateway/base.py`, `prototype/backend/app/gateway/fallback.py`, `prototype/backend/app/gateway/foundry.py`
- Modify: `prototype/backend/tests/conftest.py` (add `audit`, `llm`, `gateway` fixtures)
- Test: `prototype/backend/tests/test_gateway.py`

**Interfaces:**
- Consumes: Tasks 2–6; `AGENT_NAMES` (Task 1).
- Produces:
  - **Explainer:** `render(kind: "issue"|"route"|"rejection", data: dict) -> str` and `POLISH_SYSTEM: str`.
  - **LLM:** `LLMClient(provider, deployment, endpoint=None, credential=None)` with `.available` (a client is configured), `.mode` (`"llm"`/`"basic"`; `"basic"` after any failed call), `.probe(ttl_s=300) -> str` (one tiny real call at most every `ttl_s` seconds, then returns `.mode`) and `.complete(system, prompt, max_tokens=500) -> Optional[str]`. It never raises. It calls the model deployment through the OpenAI v1 API (`OpenAI(base_url=AZURE_OPENAI_ENDPOINT)`, the address ending in `/openai/v1`, no API version) with the managed identity's token.
  - **Audit:** `Audit(conn)` with `.record(actor, workflow, step, quote_id=None, on_behalf_of=None, channel="system", input=None, output=None, rule_set_version=None, confidence=None, confirmed_by=None, reason=None, gateway=None) -> int` and `.entries(quote_id=None, user_id=None) -> list[dict]` (input/output parsed from JSON, newest last).
  - **Foundry client:** `FoundryAgents(endpoint, credential).run(agent_name, text, timeout_s) -> str` and `parse_json(text) -> dict` (raises `ValueError`).
  - **Gateway:** `AgentGateway` with `invoke(agent, payload) -> dict`, `explain(agent, payload) -> Optional[dict]`, `explain_many([(agent, payload)]) -> list[Optional[dict]]`; `AgentUnavailable`; `AGENTS`.
  - `FallbackGateway(store, directory, settings, llm)`: `invoke` payloads per agent:

    | Agent | Input | Output |
    |---|---|---|
    | `configuration` | `{"quote_id", "only"?}` or `{"quote_id", "issues"}` | `{"issues", "fixes", "rule_set_version"}` for R3, R4, R6, R7 |
    | `deal_checker` | same | same, for R1, R5, R8–R11 |
    | `routing` | `{"quote_id", "issues"}` | RouteDecision dict |
    | `capture` | `{"offer"}` | `{"quote_id"}` |
    | `explainer` (skill, not an agent) | `{"kind", "data", "polish"?}` | `{"text"}` |

  - `FoundryGateway(fallback, client, names, backends, audit, timeout_s=20.0)`, with `.live`. `explain` payloads and replies (spec 4.2):

    | Agent | `explain` payload | Checked reply |
    |---|---|---|
    | `configuration`, `deal_checker` | `{"quote_id", "issues", "fixes"}` | `{"explanations": {issue key: text}, "summary", "gateway": "foundry"}` |
    | `routing` | `{"quote_id", "route"}` | `{"text", "gateway": "foundry"}` |
    | `capture` | `{"quote_id", "lines"}` | `{"text", "gateway": "foundry"}` |

  - `TASKS` (code key → task name sent to the agent) and `check_reply(agent, reply, payload) -> dict` in `app.gateway.foundry`. A reply is refused if it isn't JSON, explains an issue key it wasn't sent, or is longer than `MAX_TEXT` characters. A refusal, timeout or error is logged as `gateway/fallback` and returns `None`.

- [ ] **Step 1: Write the failing tests**

Append to **`prototype/backend/tests/conftest.py`**:
```python
from app.audit import Audit
from app.config import AGENT_NAMES
from app.gateway.fallback import FallbackGateway
from app.gateway.foundry import FoundryGateway
from app.llm import LLMClient


@pytest.fixture
def audit(store) -> Audit:
    return Audit(store.conn)


@pytest.fixture
def llm() -> LLMClient:
    return LLMClient("none", "")


@pytest.fixture
def gateway(store, directory, settings, llm, audit) -> FoundryGateway:
    """No Foundry client: every call answers from the fallback stand-ins, as in basic mode."""
    return FoundryGateway(FallbackGateway(store, directory, settings, llm), None, AGENT_NAMES, {}, audit)
```

**`prototype/backend/tests/test_gateway.py`**
```python
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from app.agents_fallback.explainer import render
from app.config import AGENT_NAMES
from app.foundry_client import parse_json
from app.gateway.fallback import FallbackGateway
from app.gateway.foundry import FoundryGateway
from app.llm import LLMClient

HERO = "Q-2025-00033"
ISSUE = {"key": "R3:quote", "rule_id": "R3", "severity": "red",
         "title": "Year 1 is below 50% of the total contract value", "facts": {"share": 0.2172}}


class FakeAgents:
    """Stands in for the Foundry project: returns a fixed reply, or raises."""

    def __init__(self, reply=None, error=None):
        self.reply, self.error, self.calls = reply, error, []

    def run(self, agent_name, text, timeout_s):
        self.calls.append((agent_name, json.loads(text)))
        if self.error:
            raise self.error
        return self.reply


def foundry(store, directory, settings, llm, audit, client, backends=None):
    backends = {k: "foundry" for k in AGENT_NAMES} if backends is None else backends
    return FoundryGateway(FallbackGateway(store, directory, settings, llm), client, AGENT_NAMES, backends, audit)


def test_checking_agents_through_gateway(gateway):
    outs = [gateway.invoke(a, {"quote_id": HERO}) for a in ("configuration", "deal_checker")]
    assert all(o["rule_set_version"] == "v1" for o in outs)
    issues = [i for o in outs for i in o["issues"]]
    assert {i["key"] for i in issues} == {"R3:quote", "R5:BOM-00142", "R7:BOM-00143", "R11:FLAG-00073"}
    assert {f["fix_id"] for o in outs for f in o["fixes"]} == {i["key"] for i in issues}
    assert gateway.invoke("routing", {"quote_id": HERO, "issues": issues})["outcome"] == "human"
    assert gateway.live is False


def test_invoke_never_calls_foundry(store, directory, settings, llm, audit):
    client = FakeAgents(error=AssertionError("invoke must not call Foundry"))
    gw = foundry(store, directory, settings, llm, audit, client)
    assert gw.invoke("configuration", {"quote_id": HERO})["issues"]
    assert client.calls == [] and gw.live is True


def test_explain_returns_checked_agent_text(store, directory, settings, llm, audit):
    reply = '```json\n{"explanations": {"R3:quote": "Year 1 is 22% of the total; it needs 50%."}, "summary": "One fix."}\n```'
    client = FakeAgents(reply)
    gw = foundry(store, directory, settings, llm, audit, client)
    out = gw.explain("configuration", {"quote_id": HERO, "issues": [ISSUE], "fixes": []})
    assert out == {"explanations": {"R3:quote": "Year 1 is 22% of the total; it needs 50%."},
                   "summary": "One fix.", "gateway": "foundry"}
    name, sent = client.calls[0]
    assert name == "nexlara-configuration" and sent["task"] == "explain_issues" and sent["issues"][0]["key"] == "R3:quote"


def test_reply_about_other_issues_is_refused_and_audited(store, directory, settings, llm, audit):
    gw = foundry(store, directory, settings, llm, audit, FakeAgents('{"explanations": {"R9:quote": "made up"}}'))
    assert gw.explain("configuration", {"quote_id": HERO, "issues": [ISSUE], "fixes": []}) is None
    last = audit.entries()[-1]
    assert (last["workflow"], last["step"], last["gateway"]) == ("gateway", "fallback", "fallback")
    assert "R9:quote" in last["output"]["error"]


def test_timeout_and_pinned_fallback(store, directory, settings, llm, audit):
    slow = foundry(store, directory, settings, llm, audit, FakeAgents(error=TimeoutError("slow")))
    assert slow.explain("routing", {"quote_id": HERO, "route": {}}) is None
    healthy = FakeAgents('{"text": "Sent to Jonas Weber."}')
    pinned = foundry(store, directory, settings, llm, audit, healthy, {"routing": "fallback"})
    assert pinned.explain("routing", {"quote_id": HERO, "route": {}}) is None and healthy.calls == []


def test_explain_many_keeps_order(store, directory, settings, llm, audit):
    gw = foundry(store, directory, settings, llm, audit, FakeAgents('{"text": "ok"}'))
    out = gw.explain_many([("routing", {"quote_id": HERO, "route": {}}), ("capture", {"quote_id": HERO, "lines": []})])
    assert [o["text"] for o in out] == ["ok", "ok"]


def test_parse_json():
    assert parse_json('Here you go: {"text": "a"} thanks') == {"text": "a"}
    with pytest.raises(ValueError):
        parse_json("no json here")


def test_explainer_templates_keep_numbers():
    text = render("issue", {
        "issue": {"rule_id": "R3", "title": "Year 1 is below 50%", "facts": {"share": 0.2172, "year1": 46998.27, "total": 216345.63}},
        "fix": {"summary": "Move €61,175 into year 1 so it reaches 50% of the total.", "changes": [{"op": "set_year1"}]},
    })
    assert "22%" in text and "€46,998" in text and "Fix: Move €61,175" in text
    route = render("route", {"outcome": "human", "reasons": ["X is not in the pre-approved catalogue"],
                             "chain": [{"tier": "First Approver", "name": "Jonas Weber", "person_id": "APPR-005"}],
                             "expected_days": 5, "ooo_alternative": None})
    assert "Jonas Weber (First Approver)" in route and "about 5 days" in route


def test_llm_client_without_azure_is_basic(llm):
    assert llm.mode == "basic" and llm.probe() == "basic" and llm.complete("s", "p") is None
    assert LLMClient("azure_openai", "chat", None).mode == "basic"  # no endpoint, no credential


class FakeCredential:
    def get_token(self, *scopes, **kw):
        return SimpleNamespace(token="t", expires_on=9_999_999_999)


class FakeCompletions:
    """Stands in for the model deployment: answers "OK", or fails like a wrong address or deployment name."""

    def __init__(self, fail: bool):
        self.fail, self.calls = fail, 0

    def create(self, **kw):
        self.calls += 1
        if self.fail:
            raise RuntimeError("Error code: 404 - Resource not found")
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="OK"))])


def fake_llm(fail: bool):
    llm, completions = LLMClient("none", "chat"), FakeCompletions(fail)
    llm._client = SimpleNamespace(chat=SimpleNamespace(completions=completions))
    return llm, completions


def test_llm_client_uses_the_v1_endpoint_as_given():
    endpoint = "https://example.openai.azure.com/openai/v1"
    llm = LLMClient("azure_openai", "chat", endpoint, FakeCredential())
    assert llm.available and str(llm._client.base_url).rstrip("/") == endpoint


def test_probe_reports_basic_when_the_model_does_not_answer():
    llm, calls = fake_llm(fail=True)
    assert llm.available and llm.probe() == "basic" and calls.calls == 1


def test_probe_reports_llm_and_is_cached():
    llm, calls = fake_llm(fail=False)
    assert llm.probe() == "llm" and llm.probe() == "llm" and calls.calls == 1
    assert llm.probe(ttl_s=0) == "llm" and calls.calls == 2


def test_a_failed_call_switches_to_basic_and_a_good_one_switches_back():
    llm, calls = fake_llm(fail=True)
    assert llm.complete("s", "p") is None and llm.mode == "basic"
    calls.fail = False
    assert llm.complete("s", "p") == "OK" and llm.mode == "llm"


def test_audit_round_trip(audit):
    audit.record(actor="agent:deal_checker", workflow="W1", step="precheck", quote_id="Q1", on_behalf_of="AE-009",
                 channel="chat", output={"status": "Fix needed"}, rule_set_version="v1", confidence=1.0, gateway="foundry")
    e = audit.entries(quote_id="Q1")[0]
    assert e["output"] == {"status": "Fix needed"} and e["channel"] == "chat" and e["gateway"] == "foundry"
    assert audit.entries(user_id="AE-009")[0]["id"] == e["id"]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd prototype/backend && .venv/bin/pytest tests/test_gateway.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.audit'`

- [ ] **Step 3: Write the implementation**

**`prototype/backend/app/agents_fallback/explainer.py`**
```python
"""Explainer (fallback stand-in): plain-language text from templates. The LLM may polish it, never change it."""
from __future__ import annotations

POLISH_SYSTEM = (
    "You rewrite short messages for a busy enterprise software seller. Use plain words and at most three sentences. "
    "Keep every number, product name, quote ID and person name exactly as given. Do not add facts."
)

# Why each check matters, using the counts from the sample data (playbook step 11).
WHY = {
    "R1": "11 past quotes were rejected for data errors such as dates and terms.",
    "R3": "7 past quotes were rejected for phasing.",
    "R4": "2 past quotes were rejected for prices below the floor; below-floor prices need senior escalation.",
    "R5": "Approvers asked for a missing SSP 11 times; ASC 606 needs one on consumption and overage lines.",
    "R6": "Customers question units they didn't ask for, so approvers want the reason.",
    "R7": "Retiring products can't be renewed later, so approvers push back.",
    "R8": "8 past quotes were rejected for a missing MCCA.",
    "R9": "6 past quotes were rejected for non-standard terms without Legal sign-off.",
    "R10": "5 past quotes were rejected for a missing justification.",
    "R11": "8 past quotes were rejected for unresolved flags.",
}


def _detail(issue: dict) -> str:
    x, rule = issue.get("facts") or {}, issue["rule_id"]
    if rule == "R3":
        return (f"Year 1 is {x['share']:.0%} of the total contract value (€{x['year1']:,.0f} of €{x['total']:,.0f}); "
                "the rule is at least 50%.")
    if rule == "R4":
        return f"{issue['title']}: €{x['net']:,.2f} per unit against a floor of €{x['lep']:,.2f}."
    if rule == "R1" and "years" in x:
        return f"The contract runs {x['years']} years; it must be 1, 2 or 3."
    return issue["title"] + "."


def _issue(d: dict) -> str:
    issue, fix = d["issue"], d.get("fix")
    parts = [_detail(issue), WHY.get(issue["rule_id"], "")]
    if fix:
        parts.append(("Fix: " if fix.get("changes") else "Needs you: ") + fix["summary"])
    return " ".join(p for p in parts if p)


def _route(r: dict) -> str:
    if r["outcome"] == "auto_approved":
        return ("Auto-approved within policy: it's under the limit, has no open issues, and every product and discount "
                "is in the pre-approved catalogue.")
    who = " → ".join(f"{c['name']} ({c['tier']})" for c in r["chain"])
    text = (f"Sent to {who}. Deals like this usually take about {r['expected_days']} days. "
            "Not auto-approved because: " + "; ".join(r["reasons"]) + ".")
    if r.get("ooo_alternative"):
        text += f" {r['chain'][0]['name']} is out of office; I can route it to {r['ooo_alternative']['name']} instead."
    return text


def _rejection(d: dict) -> str:
    text = f"Version {d['version']} ({d['quote_id']}) was rejected with reason {d['reason_code'] or 'none given'}."
    text += f" The approver wrote: \"{d['comments'][0]}\"" if d["comments"] else " The approver left no comment."
    if d["caught_by"]:
        text += " The pre-check would have flagged it before submit: " + "; ".join(d["caught_by"][:3]) + "."
    return text


def render(kind: str, data: dict) -> str:
    return {"issue": _issue, "route": _route, "rejection": _rejection}[kind](data)
```

**`prototype/backend/app/llm.py`**
```python
"""Model calls for the intent router, W6 answers and polishing. Any failure returns None, so callers fall back to basic mode."""
from __future__ import annotations

import time
from typing import Optional

PROBE_TTL_S = 300.0


class LLMClient:
    def __init__(self, provider: str, deployment: str, endpoint: Optional[str] = None, credential=None):
        self.provider = provider
        self.deployment = deployment
        self._client = None
        self._last_ok: Optional[bool] = None
        self._probed_at: Optional[float] = None
        if provider == "azure_openai" and endpoint and deployment and credential is not None:
            try:
                from azure.identity import get_bearer_token_provider
                from openai import OpenAI

                # endpoint must be the v1 address ending in /openai/v1 (AZURE_OPENAI_ENDPOINT as Foundry shows it).
                self._client = OpenAI(
                    base_url=endpoint,
                    api_key=get_bearer_token_provider(credential, "https://cognitiveservices.azure.com/.default"),
                )
            except Exception:  # missing package or bad settings: basic mode
                self._client = None

    @property
    def available(self) -> bool:
        return self._client is not None

    @property
    def mode(self) -> str:
        return "llm" if self.available and self._last_ok is not False else "basic"

    def probe(self, ttl_s: float = PROBE_TTL_S) -> str:
        """One tiny real call at most every ttl_s seconds, so health says whether the model answers, not just whether it is configured."""
        now = time.monotonic()
        if self.available and (self._probed_at is None or now - self._probed_at > ttl_s):
            self._probed_at = now
            self.complete("Reply with OK.", "ping", max_tokens=16)
        return self.mode

    def complete(self, system: str, prompt: str, max_tokens: int = 500) -> Optional[str]:
        if not self.available:
            return None
        try:
            r = self._client.chat.completions.create(
                model=self.deployment, max_completion_tokens=max_tokens, timeout=20,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            )
        except Exception:
            self._last_ok = False
            return None
        self._last_ok = True
        text = (r.choices[0].message.content or "").strip()
        return text or None
```

**`prototype/backend/app/audit.py`**
```python
"""Append-only audit log: every action from the GUI, the chat and the agents."""
from __future__ import annotations

import datetime as dt
import json
import sqlite3
from typing import List, Optional


class Audit:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def record(self, actor: str, workflow: str, step: str, quote_id: Optional[str] = None,
               on_behalf_of: Optional[str] = None, channel: str = "system", input=None, output=None,
               rule_set_version: Optional[str] = None, confidence: Optional[float] = None,
               confirmed_by: Optional[str] = None, reason: Optional[str] = None,
               gateway: Optional[str] = None) -> int:
        dump = lambda v: None if v is None else json.dumps(v, default=str)
        cur = self.conn.execute(
            """INSERT INTO audit_log (timestamp, actor, on_behalf_of, channel, gateway, workflow, step, quote_id,
               input, output, rule_set_version, confidence, confirmed_by, reason)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (dt.datetime.now().isoformat(timespec="seconds"), actor, on_behalf_of, channel, gateway, workflow, step,
             quote_id, dump(input), dump(output), rule_set_version, confidence, confirmed_by, reason),
        )
        self.conn.commit()
        return cur.lastrowid

    def entries(self, quote_id: Optional[str] = None, user_id: Optional[str] = None) -> List[dict]:
        sql, args = "SELECT * FROM audit_log WHERE 1=1", []
        if quote_id:
            sql += " AND quote_id=?"
            args.append(quote_id)
        if user_id:
            sql += " AND on_behalf_of=?"
            args.append(user_id)
        out = []
        for row in self.conn.execute(sql + " ORDER BY id", args).fetchall():
            entry = dict(row)
            for key in ("input", "output"):
                entry[key] = json.loads(entry[key]) if entry[key] else None
            out.append(entry)
        return out
```

**`prototype/backend/app/foundry_client.py`**
```python
"""The only code that talks to the Foundry Agent Service. Tests replace it with a fake."""
from __future__ import annotations

import json
from typing import Optional


class FoundryAgents:
    def __init__(self, endpoint: str, credential):
        from azure.ai.projects import AIProjectClient

        self.project = AIProjectClient(endpoint=endpoint, credential=credential)

    def run(self, agent_name: str, text: str, timeout_s: float) -> str:
        """Send one message to the named agent and return its reply text."""
        with self.project.get_openai_client(agent_name=agent_name) as client:
            response = client.with_options(timeout=timeout_s).responses.create(input=text)
        return response.output_text


def parse_json(text: Optional[str]) -> dict:
    """Agents are told to reply with JSON only; tolerate a code fence or a stray sentence around it."""
    if not text or "{" not in text or "}" not in text:
        raise ValueError("agent reply is not JSON")
    value = json.loads(text[text.index("{"): text.rindex("}") + 1])
    if not isinstance(value, dict):
        raise ValueError("agent reply is not a JSON object")
    return value
```

**`prototype/backend/app/gateway/__init__.py`**
```python
```

**`prototype/backend/app/gateway/base.py`**
```python
"""The one way the orchestrator talks to agents, wherever they run."""
from __future__ import annotations

from typing import List, Optional, Tuple

AGENTS = ("capture", "configuration", "deal_checker", "routing")  # Phase 1 agents (docs/agents/README.md)
SKILLS = ("explainer",)  # shared skill with templates, not an agent


class AgentUnavailable(Exception):
    pass


class AgentGateway:
    def invoke(self, agent: str, payload: dict) -> dict:
        """The agent's structured result (issues, fixes, route, draft). Always from the rules."""
        raise NotImplementedError

    def explain(self, agent: str, payload: dict) -> Optional[dict]:
        """Plain-language text from the agent, or None when only the templates can answer."""
        return self.explain_many([(agent, payload)])[0]

    def explain_many(self, requests: List[Tuple[str, dict]]) -> List[Optional[dict]]:
        return [None for _ in requests]
```

**`prototype/backend/app/gateway/fallback.py`**
```python
"""Fallback stand-ins for the agents: the rules, fix builders and templates, running inside the app.

They produce every number the app shows. The Foundry agents only add the wording (gateway/foundry.py).
"""
from __future__ import annotations

from ..agents_fallback import capture, configuration, deal_checker, explainer, routing
from .base import AgentGateway


class FallbackGateway(AgentGateway):
    def __init__(self, store, directory, settings, llm):
        self.store, self.directory, self.settings, self.llm = store, directory, settings, llm

    def invoke(self, agent: str, payload: dict) -> dict:
        handler = getattr(self, f"_{agent}", None)
        if handler is None:
            raise KeyError(f"Unknown agent {agent}")
        return handler(payload)

    def _configuration(self, p: dict) -> dict:
        return configuration.run(self.store.bundle(p["quote_id"]), self.store.catalogue(), p.get("only"), p.get("issues"))

    def _deal_checker(self, p: dict) -> dict:
        return deal_checker.run(self.store.bundle(p["quote_id"]), self.store.catalogue(), p.get("only"), p.get("issues"))

    def _routing(self, p: dict) -> dict:
        decision = routing.route(self.store.bundle(p["quote_id"]), p["issues"], self.store.catalogue(),
                                 self.settings, self.directory, self.store.median_approval_days())
        return decision.to_dict()

    def _capture(self, p: dict) -> dict:
        return {"quote_id": capture.build_quote(self.store, p["offer"])}

    def _explainer(self, p: dict) -> dict:
        text = explainer.render(p["kind"], p["data"])
        if p.get("polish") and self.llm.available:
            text = self.llm.complete(explainer.POLISH_SYSTEM, text, max_tokens=300) or text
        return {"text": text}
```

**`prototype/backend/app/gateway/foundry.py`**
```python
"""Microsoft Foundry agents write the plain-language text; the rules keep every number.

invoke() always answers from the fallback stand-ins (the rules). explain() asks the Foundry agent that owns
those rules to word the result, checks the reply, and returns None if Foundry can't give a usable answer.
"""
from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, List, Optional, Tuple

from ..foundry_client import parse_json
from .base import AgentGateway

TASKS = {"configuration": "explain_issues", "deal_checker": "explain_issues",
         "routing": "explain_route", "capture": "explain_draft"}
MAX_TEXT = 600  # characters per explanation


def check_reply(agent: str, reply: dict, payload: dict) -> dict:
    if TASKS[agent] == "explain_issues":
        expected = {i["key"] for i in payload.get("issues") or []}
        explanations = reply.get("explanations")
        if not isinstance(explanations, dict) or not explanations:
            raise ValueError("reply has no explanations")
        unknown = sorted(set(explanations) - expected)
        if unknown:
            raise ValueError(f"explanations for issues that weren't sent: {unknown}")
        clean = {k: v.strip() for k, v in explanations.items() if isinstance(v, str) and v.strip()}
        if any(len(v) > MAX_TEXT for v in clean.values()):
            raise ValueError("an explanation is too long")
        return {"explanations": clean, "summary": str(reply.get("summary") or "").strip()}
    text = reply.get("text")
    if not isinstance(text, str) or not text.strip() or len(text) > 2 * MAX_TEXT:
        raise ValueError("reply has no usable text")
    return {"text": text.strip()}


class FoundryGateway(AgentGateway):
    def __init__(self, fallback: AgentGateway, client, names: Dict[str, str], backends: Dict[str, str],
                 audit, timeout_s: float = 20.0):
        self.fallback, self.client, self.names = fallback, client, names
        self.backends, self.audit, self.timeout_s = backends, audit, timeout_s

    @property
    def live(self) -> bool:
        return self.client is not None and "foundry" in self.backends.values()

    def invoke(self, agent: str, payload: dict) -> dict:
        return self.fallback.invoke(agent, payload)

    def explain_many(self, requests: List[Tuple[str, dict]]) -> List[Optional[dict]]:
        results: List[Optional[dict]] = [None for _ in requests]
        todo = [(n, a, p) for n, (a, p) in enumerate(requests)
                if self.client is not None and self.backends.get(a) == "foundry"]
        if not todo:
            return results
        # Calls run in parallel; the audit log is written afterwards, on this thread only.
        with ThreadPoolExecutor(max_workers=len(todo)) as pool:
            futures = {n: pool.submit(self._ask, a, p) for n, a, p in todo}
        for n, agent, payload in todo:
            out, error = futures[n].result()
            if error:
                self.audit.record(actor="orchestrator", workflow="gateway", step="fallback",
                                  quote_id=payload.get("quote_id"), output={"agent": agent, "error": error},
                                  gateway="fallback")
            else:
                results[n] = out
        return results

    def _ask(self, agent: str, payload: dict) -> Tuple[Optional[dict], Optional[str]]:
        try:
            message = json.dumps(dict(payload, task=TASKS[agent]), default=str)
            raw = self.client.run(self.names[agent], message, self.timeout_s)
            return dict(check_reply(agent, parse_json(raw), payload), gateway="foundry"), None
        except Exception as e:  # any Foundry, network or reply problem means the templates answer
            return None, f"{type(e).__name__}: {e}"[:300]
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd prototype/backend && .venv/bin/pytest tests/test_gateway.py -v`
Expected: 14 passed

- [ ] **Step 5: Commit**

```bash
git add prototype/backend
git commit -m "feat(prototype): explainer, Azure OpenAI client, audit log and Foundry gateway with fallback"
```

---

### Task 8: Workflow engine (W1–W5), event bus, nudges

**Files:**
- Create: `prototype/backend/app/orchestrator/__init__.py`, `prototype/backend/app/orchestrator/events.py`, `prototype/backend/app/orchestrator/workflows.py`
- Modify: `prototype/backend/tests/conftest.py` (add `bus`, `engine` fixtures)
- Test: `prototype/backend/tests/test_workflows.py`, `prototype/backend/tests/test_foundry_explanations.py`

**Interfaces:**
- Consumes: everything from Tasks 2–7.
- Produces:
  - `EventBus(conn)` with:
    - `post(user_id, role, text, card=None) -> dict`
    - `messages(user_id, after=0) -> list[dict]` (`id, role, text, card, created_at`)
    - `add_task(user_id, kind, quote_id, title)`, `tasks(user_id) -> list[dict]`
    - `nudge(user_id, kind, quote_id, text, card=None) -> dict`
  - `WorkflowError(Exception)`
  - Cards a person reads (pre-check, fix result, submit, new draft) get their wording from the Foundry agents through `gateway.explain` / `explain_many`; views and re-checks never call agents.
  - `WorkflowEngine(store, gateway, audit, bus, directory, settings)` with:
    - `assess(quote_id, only=None) -> {"issues","fixes","route","rule_set_version"}`
    - `readiness(assessment) -> "Ready"|"Fix needed"|"Needs approval"` (staticmethod)
    - `precheck(user_id, quote_id, channel="gui") -> issues card`
    - `propose_fix(user_id, quote_id, fix_ids, channel="gui") -> confirm card`
    - `confirm(user_id, run_id, token, texts=None, reason=None, channel="gui") -> issues card`
    - `submit(user_id, quote_id, override_reason=None, channel="gui") -> status card | override_needed card`
    - `reroute(user_id, quote_id, to_person_id, channel="gui") -> text card`
    - `offer_to_quote(user_id, content: bytes, channel="gui") -> issues card`
    - `explain_rejection(user_id, quote_id, channel="gui") -> text card`
    - `simulate_ooo(person_id, on: bool) -> list[quote_id]`
- **Card shapes** (shared by the GUI and the chat):
  - `issues`: `{type, quote_id, quote_status, version, status, issues:[{key, rule_id, severity, title, text, bom_id, fix}], route, gateway ("foundry" | "fallback" | "none"), applied?, rechecked?, source_quote_id?, text?}`
  - `confirm`: `{type, run_id, token, quote_id, items:[{fix_id, summary, eur_effect, needs_text, needs_reason, draft_text}], manual:[str], text}`
  - `status`: `{type, quote_id, outcome, text, route, override_reason}`
  - `override_needed`: `{type, quote_id, issues:[str], text}`
  - `reroute`: `{type, quote_id, to:{tier, person_id, name}}`
  - `text`: `{type, text, quote_id?}`

- [ ] **Step 1: Write the failing tests**

Append to **`prototype/backend/tests/conftest.py`**:
```python
from app.orchestrator.events import EventBus
from app.orchestrator.workflows import WorkflowEngine


@pytest.fixture
def bus(store) -> EventBus:
    return EventBus(store.conn)


@pytest.fixture
def engine(store, gateway, audit, bus, directory, settings) -> WorkflowEngine:
    return WorkflowEngine(store, gateway, audit, bus, directory, settings)
```

**`prototype/backend/tests/test_workflows.py`**
```python
from __future__ import annotations

import pytest

from app.guardrails import GuardrailError
from app.orchestrator.workflows import WorkflowError
from scripts.make_sample_offers import CHICAGO, MUNICH, make_offer_bytes

LARS, HERO = "AE-009", "Q-2025-00033"


def fix_hero(engine):
    card = engine.propose_fix(LARS, HERO, ["R3:quote", "R7:BOM-00143", "R5:BOM-00142"])
    assert card["type"] == "confirm" and len(card["items"]) == 3
    return engine.confirm(LARS, card["run_id"], card["token"], texts={"R5:BOM-00142": "Customer doesn't need AI capacity in year 1"})


def test_precheck_card(engine, audit):
    card = engine.precheck(LARS, HERO)
    assert card["status"] == "Fix needed" and card["version"] == 2
    assert {i["key"] for i in card["issues"]} == {"R3:quote", "R5:BOM-00142", "R7:BOM-00143", "R11:FLAG-00073"}
    assert all(i["text"] for i in card["issues"])
    assert audit.entries(quote_id=HERO)[-1]["step"] == "precheck"


def test_confirm_applies_only_after_token_and_rechecks_only_affected(engine, store, audit):
    card = fix_hero(engine)
    wid = card["quote_id"]
    assert wid == "Q-2026-W0001" and card["source_quote_id"] == HERO
    assert card["issues"] == [] and card["status"] == "Needs approval"  # CX line is outside the catalogue
    assert card["rechecked"] == ["R10", "R11", "R3", "R4", "R5", "R6", "R7"]
    assert store.quote(HERO)["quote_status"] == "Rejected"
    applied = [e for e in audit.entries(quote_id=wid) if e["step"] == "fix_applied"]
    assert len(applied) == 3 and all(e["confirmed_by"] == LARS for e in applied)


def test_line_fix_after_rephase_rechecks_phasing(engine):
    # Rephase first, then swap and remove in a second confirm: Year 1 drops to about 43%, so phasing must come back.
    card = engine.propose_fix(LARS, HERO, ["R3:quote"])
    wid = engine.confirm(LARS, card["run_id"], card["token"])["quote_id"]
    keys = {i["rule_id"]: i["key"] for i in engine.precheck(LARS, wid)["issues"]}
    assert "R3" not in keys
    card = engine.propose_fix(LARS, wid, [keys["R7"], keys["R5"]])
    after = engine.confirm(LARS, card["run_id"], card["token"], reason="Customer doesn't need AI capacity in year 1")
    assert "R3" in after["rechecked"]
    phasing = [i for i in after["issues"] if i["rule_id"] == "R3"]
    assert phasing and phasing[0]["fix"]["bucket"] == "suggested"


def test_confirm_refuses_wrong_token_or_user(engine, audit):
    card = engine.propose_fix(LARS, HERO, ["R3:quote"])
    with pytest.raises(GuardrailError):
        engine.confirm(LARS, card["run_id"], "forged-token")
    with pytest.raises(GuardrailError):
        engine.confirm("AE-021", card["run_id"], card["token"])
    assert [e["step"] for e in audit.entries(quote_id=HERO)].count("confirm_refused") == 2
    engine.confirm(LARS, card["run_id"], card["token"])
    with pytest.raises(WorkflowError):  # a token works once
        engine.confirm(LARS, card["run_id"], card["token"])


def test_remove_needs_a_reason(engine):
    card = engine.propose_fix(LARS, HERO, ["R5:BOM-00142"])
    assert card["items"][0]["needs_reason"]
    with pytest.raises(WorkflowError):
        engine.confirm(LARS, card["run_id"], card["token"])


def test_other_ae_cannot_act(engine):
    with pytest.raises(GuardrailError):
        engine.precheck("AE-021", HERO)


def test_submit_hero_after_fixes_routes_to_jonas(engine, directory):
    wid = fix_hero(engine)["quote_id"]
    status = engine.submit(LARS, wid)
    assert status["type"] == "status" and status["outcome"] == "human"
    assert "Jonas Weber" in status["text"]
    assert directory.outbox[-1]["to"] == "APPR-005"
    with pytest.raises(WorkflowError):
        engine.submit(LARS, wid)  # already submitted


def test_submit_with_red_issue_needs_override(engine, store):
    out = engine.submit(LARS, HERO)
    assert out["type"] == "override_needed" and len(out["issues"]) == 3
    status = engine.submit(LARS, out["quote_id"], override_reason="Customer signs Friday; SSP follows from Finance")
    assert status["outcome"] == "human"
    assert store.events(out["quote_id"])[-1]["comment_text"].startswith("Customer signs Friday")


def test_offer_to_quote_and_auto_approval(engine, store):
    munich = engine.offer_to_quote(LARS, make_offer_bytes(*MUNICH))
    assert munich["status"] == "Ready" and munich["issues"] == []
    status = engine.submit(LARS, munich["quote_id"])
    assert status["outcome"] == "auto_approved"
    assert store.quote(munich["quote_id"])["quote_status"] == "Approved"

    chicago = engine.offer_to_quote(LARS, make_offer_bytes(*CHICAGO))
    assert chicago["status"] == "Fix needed"
    assert {i["rule_id"] for i in chicago["issues"]} >= {"R4", "R5", "R10"}


def test_auto_approve_above_limit_is_blocked_and_logged(engine, store, audit):
    chicago = engine.offer_to_quote(LARS, make_offer_bytes(*CHICAGO))
    fake = {"outcome": "auto_approved", "reasons": [], "chain": [], "expected_days": 0, "ooo_alternative": None}
    with pytest.raises(GuardrailError):
        engine._auto_approve(LARS, chicago["quote_id"], fake, "gui")
    assert audit.entries(quote_id=chicago["quote_id"])[-1]["step"] == "auto_approve_blocked"
    assert store.quote(chicago["quote_id"])["quote_status"] == "Draft"


def test_explain_rejection(engine):
    card = engine.explain_rejection(LARS, HERO)
    assert "PHASING_NONCOMPLIANT" in card["text"] and "31%" in card["text"]  # approver's own comment
    with pytest.raises(WorkflowError):
        engine.explain_rejection(LARS, engine.offer_to_quote(LARS, make_offer_bytes(*MUNICH))["quote_id"])


def test_ooo_nudges_and_reroute(engine, bus, store):
    wid = fix_hero(engine)["quote_id"]
    engine.submit(LARS, wid)
    assert engine.simulate_ooo("APPR-005", True) == [wid]
    nudge = bus.messages(LARS)[-1]
    assert nudge["card"]["type"] == "reroute" and nudge["card"]["to"]["name"] == "Katrin Vogel"
    assert bus.tasks(LARS)[-1]["kind"] == "approver_ooo"
    engine.reroute(LARS, wid, "APPR-002")
    assert store.quote(wid)["first_approver_id"] == "APPR-002"
```

**`prototype/backend/tests/test_foundry_explanations.py`**
```python
"""The workflow engine with Foundry agents answering: wording from the agents, numbers from the rules."""
from __future__ import annotations

import json

import pytest

from app.config import AGENT_NAMES
from app.gateway.fallback import FallbackGateway
from app.gateway.foundry import FoundryGateway
from app.orchestrator.workflows import WorkflowEngine

LARS, HERO = "AE-009", "Q-2025-00033"
HERO_KEYS = {"R3:quote", "R5:BOM-00142", "R7:BOM-00143", "R11:FLAG-00073"}


class ScriptedAgents:
    """Answers the way the agent instructions ask, so the engine can be tested without Foundry."""

    def __init__(self):
        self.calls = []

    def run(self, agent_name, text, timeout_s):
        payload = json.loads(text)
        self.calls.append(agent_name)
        if payload["task"] == "explain_issues":
            return json.dumps({"explanations": {i["key"]: f"Agent says: {i['title']}" for i in payload["issues"]},
                               "summary": "ok"})
        return json.dumps({"text": "Agent says: routed."})


class DownAgents:
    def run(self, agent_name, text, timeout_s):
        raise TimeoutError("Foundry did not answer")


def engine_with(client, store, directory, settings, llm, audit, bus):
    gw = FoundryGateway(FallbackGateway(store, directory, settings, llm), client, AGENT_NAMES,
                        {k: "foundry" for k in AGENT_NAMES}, audit)
    return WorkflowEngine(store, gw, audit, bus, directory, settings)


def test_precheck_uses_agent_wording(store, directory, settings, llm, audit, bus):
    client = ScriptedAgents()
    card = engine_with(client, store, directory, settings, llm, audit, bus).precheck(LARS, HERO)
    assert card["gateway"] == "foundry" and {i["key"] for i in card["issues"]} == HERO_KEYS
    assert all(i["text"].startswith("Agent says:") for i in card["issues"])
    assert sorted(client.calls) == ["nexlara-configuration", "nexlara-deal-checker"]
    assert audit.entries(quote_id=HERO)[-1]["gateway"] == "foundry"


def test_submit_uses_routing_agent_wording(store, directory, settings, llm, audit, bus):
    engine = engine_with(ScriptedAgents(), store, directory, settings, llm, audit, bus)
    card = engine.propose_fix(LARS, HERO, ["R3:quote", "R7:BOM-00143", "R5:BOM-00142"])
    wid = engine.confirm(LARS, card["run_id"], card["token"], reason="Customer doesn't need AI capacity")["quote_id"]
    status = engine.submit(LARS, wid)
    assert status["outcome"] == "human" and status["text"] == "Agent says: routed."


def test_foundry_down_falls_back_per_call(store, directory, settings, llm, audit, bus):
    card = engine_with(DownAgents(), store, directory, settings, llm, audit, bus).precheck(LARS, HERO)
    assert card["gateway"] == "fallback" and all(i["text"] for i in card["issues"])
    assert [e["step"] for e in audit.entries() if e["workflow"] == "gateway"] == ["fallback", "fallback"]


def test_views_never_call_agents(store, directory, settings, llm, audit, bus):
    deals_view = pytest.importorskip("app.views", reason="app/views.py arrives with Task 10").deals_view

    client = ScriptedAgents()
    deals_view(store, engine_with(client, store, directory, settings, llm, audit, bus), LARS)
    assert client.calls == []
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd prototype/backend && .venv/bin/pytest tests/test_workflows.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.orchestrator'`

- [ ] **Step 3: Write the implementation**

**`prototype/backend/app/orchestrator/__init__.py`**
```python
```

**`prototype/backend/app/orchestrator/events.py`**
```python
"""Chat messages, tasks and nudges. The assistant speaks first when something changes."""
from __future__ import annotations

import datetime as dt
import json
import sqlite3
from typing import List, Optional


def _now() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


class EventBus:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def post(self, user_id: str, role: str, text: str, card: Optional[dict] = None) -> dict:
        cur = self.conn.execute(
            "INSERT INTO chat_messages (user_id, role, text, card, created_at) VALUES (?,?,?,?,?)",
            (user_id, role, text, json.dumps(card, default=str) if card else None, _now()),
        )
        self.conn.commit()
        return {"id": cur.lastrowid, "role": role, "text": text, "card": card}

    def messages(self, user_id: str, after: int = 0) -> List[dict]:
        rows = self.conn.execute(
            "SELECT id, role, text, card, created_at FROM chat_messages WHERE user_id=? AND id>? ORDER BY id",
            (user_id, after),
        ).fetchall()
        return [dict(r, card=json.loads(r["card"]) if r["card"] else None) for r in rows]

    def add_task(self, user_id: str, kind: str, quote_id: Optional[str], title: str) -> None:
        self.conn.execute(
            "INSERT INTO tasks (user_id, kind, quote_id, title, status, created_at) VALUES (?,?,?,?, 'open', ?)",
            (user_id, kind, quote_id, title, _now()),
        )
        self.conn.commit()

    def tasks(self, user_id: str) -> List[dict]:
        rows = self.conn.execute("SELECT * FROM tasks WHERE user_id=? AND status='open' ORDER BY id", (user_id,)).fetchall()
        return [dict(r) for r in rows]

    def nudge(self, user_id: str, kind: str, quote_id: Optional[str], text: str, card: Optional[dict] = None) -> dict:
        self.add_task(user_id, kind, quote_id, text)
        return self.post(user_id, "assistant", text, card)
```

**`prototype/backend/app/orchestrator/workflows.py`**
```python
"""Workflow engine: fixed steps, confirm gates, re-check only what changed. Rules decide; the LLM only explains."""
from __future__ import annotations

import datetime as dt
import json
from typing import Dict, List, Optional

from ..agents_fallback import capture
from ..agents_fallback.fixes import OWNER
from ..guardrails import (GuardrailError, assert_auto_approve_allowed, assert_opp_owner, assert_owner, new_token)
from ..rules.ruleset import RULESET

READY, FIX_NEEDED, NEEDS_APPROVAL = "Ready", "Fix needed", "Needs approval"
CHECKERS = ("configuration", "deal_checker")  # independent, so their Foundry calls run in parallel (spec 4.2)

REASON_RULES = {
    "DATA_ERROR": ["R1"], "MISSING_MCCA": ["R8"], "DHI_FLAG_UNRESOLVED": ["R11"],
    "PHASING_NONCOMPLIANT": ["R3"], "NONSTANDARD_TC": ["R9"], "MISSING_JUSTIFICATION": ["R10"],
    "PRICE_BELOW_LEP": ["R4"],
}


class WorkflowError(Exception):
    """Something the person needs to hear in plain words."""


def _remap_ids(d: dict, id_map: Dict[str, str]) -> dict:
    out = dict(d)
    for k in ("bom_id", "flag_id"):
        if out.get(k) in id_map:
            out[k] = id_map[out[k]]
    return out


class WorkflowEngine:
    def __init__(self, store, gateway, audit, bus, directory, settings):
        self.store, self.gateway, self.audit = store, gateway, audit
        self.bus, self.directory, self.settings = bus, directory, settings

    # ---- shared ----------------------------------------------------------
    def _check(self, quote_id: str, only: Optional[List[str]] = None) -> List[dict]:
        return [i for a in CHECKERS for i in self.gateway.invoke(a, {"quote_id": quote_id, "only": only})["issues"]]

    def _fixes(self, quote_id: str, issues: List[dict]) -> List[dict]:
        return [f for a in CHECKERS for f in self.gateway.invoke(a, {"quote_id": quote_id, "issues": issues})["fixes"]]

    def assess(self, quote_id: str, only: Optional[List[str]] = None) -> dict:
        return self._complete(quote_id, self._check(quote_id, only), RULESET["version"])

    def _complete(self, quote_id: str, issues: List[dict], version: str) -> dict:
        fixes = self._fixes(quote_id, issues)
        route = self.gateway.invoke("routing", {"quote_id": quote_id, "issues": issues})
        return {"issues": issues, "fixes": fixes, "route": route, "rule_set_version": version}

    @staticmethod
    def readiness(assessment: dict) -> str:
        if assessment["issues"]:
            return FIX_NEEDED
        return READY if assessment["route"]["outcome"] == "auto_approved" else NEEDS_APPROVAL

    def _issues_card(self, quote_id: str, a: dict, extra: Optional[dict] = None) -> dict:
        fixes = {f["fix_id"]: f for f in a["fixes"]}
        explained = self._explanations(quote_id, a)
        items = []
        for issue in a["issues"]:
            fix = fixes.get(issue["key"])
            text = explained.get(issue["key"]) or self.gateway.invoke(
                "explainer", {"kind": "issue", "data": {"issue": issue, "fix": fix}})["text"]
            items.append({"key": issue["key"], "rule_id": issue["rule_id"], "severity": issue["severity"],
                          "title": issue["title"], "text": text, "bom_id": issue.get("bom_id"), "fix": fix})
        gateway = "foundry" if explained else ("none" if not a["issues"] else "fallback")
        h = self.store.quote(quote_id)
        card = {"type": "issues", "quote_id": quote_id, "quote_status": h["quote_status"],
                "version": int(h["quote_version"]), "status": self.readiness(a), "issues": items, "route": a["route"],
                "gateway": gateway}
        card.update(extra or {})
        return card

    def _explanations(self, quote_id: str, a: dict) -> Dict[str, str]:
        """Wording from the Foundry agents: one call per checking agent, in parallel.
        Empty when Foundry can't answer; the Explainer templates fill the gap."""
        fixes = {f["fix_id"]: f for f in a["fixes"]}
        requests = []
        for agent in CHECKERS:
            mine = [i for i in a["issues"] if OWNER.get(i["rule_id"]) == agent]
            if mine:
                requests.append((agent, {"quote_id": quote_id, "issues": mine,
                                         "fixes": [fixes[i["key"]] for i in mine if i["key"] in fixes]}))
        out: Dict[str, str] = {}
        for reply in self.gateway.explain_many(requests):
            if reply:
                out.update(reply["explanations"])
        return out

    def _run_row(self, run_id: str):
        return self.store.conn.execute("SELECT * FROM workflow_runs WHERE run_id=?", (run_id,)).fetchone()

    # ---- W1 pre-check ----------------------------------------------------
    def precheck(self, user_id: str, quote_id: str, channel: str = "gui") -> dict:
        assert_owner(self.store, user_id, quote_id)
        a = self.assess(quote_id)
        card = self._issues_card(quote_id, a)
        self.audit.record(actor="orchestrator", on_behalf_of=user_id, channel=channel, workflow="W1", step="precheck",
                          quote_id=quote_id, output={"status": card["status"], "issues": [i["key"] for i in a["issues"]]},
                          rule_set_version=a["rule_set_version"], confidence=1.0, gateway=card["gateway"])
        return card

    # ---- W2 apply fix ----------------------------------------------------
    def propose_fix(self, user_id: str, quote_id: str, fix_ids: List[str], channel: str = "gui") -> dict:
        assert_owner(self.store, user_id, quote_id)
        a = self.assess(quote_id)
        chosen = [f for f in a["fixes"] if f["fix_id"] in set(fix_ids)]
        if not chosen:
            raise WorkflowError("Those fixes no longer apply. Run the pre-check again to see what's open.")
        applicable = [f for f in chosen if f["changes"]]
        manual = [f["summary"] for f in chosen if not f["changes"]]
        if not applicable:
            raise WorkflowError("These need a person or a document, so I can't change them for you: " + " ".join(manual))
        run_id, token = new_token()[:12], new_token()
        payload = {"fix_ids": [f["fix_id"] for f in applicable], "issues": a["issues"]}
        self.store.conn.execute(
            "INSERT INTO workflow_runs VALUES (?,?,?,?,?,?,?,?,?)",
            (run_id, user_id, "W2", quote_id, json.dumps(payload), token, "awaiting_confirm", channel,
             dt.datetime.now().isoformat(timespec="seconds")),
        )
        self.store.conn.commit()
        self.audit.record(actor="orchestrator", on_behalf_of=user_id, channel=channel, workflow="W2", step="proposed",
                          quote_id=quote_id, output=payload["fix_ids"], rule_set_version=a["rule_set_version"], confidence=1.0)
        items = [{k: f[k] for k in ("fix_id", "summary", "eur_effect", "needs_text", "needs_reason", "draft_text")} for f in applicable]
        return {"type": "confirm", "run_id": run_id, "token": token, "quote_id": quote_id, "items": items,
                "manual": manual, "text": "I'll make these changes in CPQ. Confirm?"}

    def confirm(self, user_id: str, run_id: str, token: str, texts: Optional[Dict[str, str]] = None,
                reason: Optional[str] = None, channel: str = "gui") -> dict:
        row = self._run_row(run_id)
        if row is None or row["status"] != "awaiting_confirm":
            raise WorkflowError("This confirmation has expired. Ask me again.")
        if row["user_id"] != user_id or row["token"] != token:
            self.audit.record(actor=user_id, on_behalf_of=row["user_id"], channel=channel, workflow="W2",
                              step="confirm_refused", quote_id=row["quote_id"], reason="token or user mismatch")
            raise GuardrailError("Only the person who was asked can confirm this change.")
        quote_id = row["quote_id"]
        assert_owner(self.store, user_id, quote_id)
        payload, texts = json.loads(row["payload"]), texts or {}
        fresh = {f["fix_id"]: f for f in self.assess(quote_id)["fixes"]}
        fixes = [fresh[fid] for fid in payload["fix_ids"] if fid in fresh]
        for f in fixes:
            given = (texts.get(f["fix_id"]) or "").strip()
            if f["needs_text"] and not given:
                raise WorkflowError(f"Please add the text for: {f['summary']}")
            if f["needs_reason"] and not (given or (reason or "").strip()):
                raise WorkflowError(f"Please give a reason for: {f['summary']}")

        working_id, id_map = self.store.ensure_working(quote_id)
        if working_id != quote_id:
            self.audit.record(actor="orchestrator", on_behalf_of=user_id, channel=channel, workflow="W2",
                              step="working_version_created", quote_id=working_id, input={"source_quote_id": quote_id},
                              confirmed_by=user_id)
        applied, rechecks = [], set()
        for f in sorted(fixes, key=lambda f: f["rule_id"] == "R3"):  # rephasing last: it depends on the other lines
            rechecks.update(f["recheck"])
            text = (texts.get(f["fix_id"]) or reason or "").strip() or None
            if f["rule_id"] == "R3":
                f = self._fresh_fix(working_id, "R3")
                if f is None or not f["changes"]:
                    continue
                changes = f["changes"]
            else:
                changes = [self._fill(_remap_ids(c, id_map), text) for c in f["changes"]]
            for c in changes:
                self.store.apply_change(working_id, c)
            self.audit.record(actor=f"agent:{OWNER[f['rule_id']]}", on_behalf_of=user_id, channel=channel, workflow="W2",
                              step="fix_applied", quote_id=working_id, input={"fix_id": f["fix_id"], "changes": changes},
                              output={"summary": f["summary"], "eur_effect": f["eur_effect"]},
                              rule_set_version=RULESET["version"], confidence=1.0, confirmed_by=user_id, reason=text)
            applied.append(f["summary"])
        self.store.conn.execute("UPDATE workflow_runs SET status='done' WHERE run_id=?", (run_id,))
        self.store.conn.commit()

        # Re-run only the affected rules; keep the earlier results for the rest.
        new_issues = self._check(working_id, sorted(rechecks))
        kept = []
        for issue in payload["issues"]:
            if issue["rule_id"] not in rechecks:
                moved = _remap_ids(issue, id_map)
                moved["key"] = f"{moved['rule_id']}:{moved.get('bom_id') or moved.get('flag_id') or 'quote'}"
                kept.append(moved)
        a = self._complete(working_id, kept + new_issues, RULESET["version"])
        return self._issues_card(working_id, a, {
            "applied": applied, "rechecked": sorted(rechecks),
            "source_quote_id": quote_id if working_id != quote_id else None,
        })

    def _fresh_fix(self, quote_id: str, rule_id: str) -> Optional[dict]:
        issues = self._check(quote_id, [rule_id])
        if not issues:
            return None
        return self._fixes(quote_id, issues)[0]

    @staticmethod
    def _fill(change: dict, text: Optional[str]) -> dict:
        if change["op"] in ("set_line_text", "set_flag_mitigation"):
            change["text"] = text
        if change["op"] == "remove_line":
            change["reason"] = text
        return change

    # ---- W4 submit and route ---------------------------------------------
    def submit(self, user_id: str, quote_id: str, override_reason: Optional[str] = None, channel: str = "gui") -> dict:
        assert_owner(self.store, user_id, quote_id)
        if self.store.quote(quote_id)["quote_status"] in ("Submitted", "Approved"):
            raise WorkflowError(f"{quote_id} is already {self.store.quote(quote_id)['quote_status'].lower()}.")
        working_id, _ = self.store.ensure_working(quote_id)
        a = self.assess(working_id)
        red = [i for i in a["issues"] if i["severity"] == "red"]
        override_reason = (override_reason or "").strip() or None
        if red and not override_reason:
            return {"type": "override_needed", "quote_id": working_id, "issues": [i["title"] for i in red],
                    "text": f"{len(red)} red item(s) are still open. You can still submit, but I need your reason; the approver will see it."}
        route = a["route"]
        if route["outcome"] == "auto_approved":
            self._auto_approve(user_id, working_id, route, channel)
        else:
            first = route["chain"][0]
            self.store.update_header(working_id, {"quote_status": "Submitted", "submission_date": dt.date.today().isoformat(),
                                                  "first_approver_id": first["person_id"]})
            self.store.add_event(working_id, "Submitted", "AE", user_id, override_reason)
            self.directory.send_mail(first["person_id"], f"Decision needed: {working_id}",
                                     f"A quote is waiting for your decision. Seller's note: {override_reason or 'none'}.")
            if route.get("ooo_alternative"):
                alt = route["ooo_alternative"]
                self.bus.nudge(user_id, "approver_ooo", working_id,
                               f"{first['name']} is out of office. Route {working_id} to {alt['name']} (Super Approver) instead?",
                               {"type": "reroute", "quote_id": working_id, "to": alt})
        spoken = self.gateway.explain("routing", {"quote_id": working_id, "route": route})
        text = spoken["text"] if spoken else self.gateway.invoke("explainer", {"kind": "route", "data": route, "polish": True})["text"]
        self.audit.record(actor="agent:routing", on_behalf_of=user_id, channel=channel, workflow="W4", step="routed",
                          quote_id=working_id, output=route, rule_set_version=a["rule_set_version"], confidence=1.0,
                          confirmed_by=user_id, reason=override_reason)
        return {"type": "status", "quote_id": working_id, "outcome": route["outcome"], "text": text,
                "route": route, "override_reason": override_reason}

    def _auto_approve(self, user_id: str, quote_id: str, route: dict, channel: str) -> None:
        try:
            assert_auto_approve_allowed(self.store.quote(quote_id), route, self.settings)
        except GuardrailError as e:
            self.audit.record(actor="agent:routing", on_behalf_of=user_id, channel=channel, workflow="W4",
                              step="auto_approve_blocked", quote_id=quote_id, reason=str(e))
            raise
        today = dt.date.today().isoformat()
        self.store.update_header(quote_id, {"quote_status": "Approved", "submission_date": today,
                                            "approval_date": today, "days_in_approval": 0.0})
        self.store.add_event(quote_id, "Submitted", "AE", user_id)
        self.store.add_event(quote_id, "Approved", "Routing Agent", "AGENT-ROUTING", "Auto-approved within policy.")

    def reroute(self, user_id: str, quote_id: str, to_person_id: str, channel: str = "gui") -> dict:
        assert_owner(self.store, user_id, quote_id)
        if self.store.quote(quote_id)["quote_status"] != "Submitted":
            raise WorkflowError(f"{quote_id} isn't waiting with an approver.")
        name = self.directory.person_card(to_person_id, "")["name"]
        self.store.update_header(quote_id, {"first_approver_id": to_person_id})
        self.store.add_event(quote_id, "Comment Added", "AE", user_id, f"Rerouted to {name}: approver out of office.")
        self.directory.send_mail(to_person_id, f"Decision needed: {quote_id}", "Rerouted to you while the first approver is out of office.")
        self.audit.record(actor=user_id, on_behalf_of=user_id, channel=channel, workflow="W4", step="rerouted",
                          quote_id=quote_id, output={"to": to_person_id}, confirmed_by=user_id)
        return {"type": "text", "quote_id": quote_id, "text": f"Done. {name} has {quote_id} now."}

    # ---- W3 offer → quote ------------------------------------------------
    def offer_to_quote(self, user_id: str, content: bytes, channel: str = "gui") -> dict:
        try:
            offer = capture.parse_offer(content)
            assert_opp_owner(self.store, user_id, offer["opp_id"])
            quote_id = self.gateway.invoke("capture", {"offer": offer})["quote_id"]
        except capture.OfferError as e:
            raise WorkflowError(str(e))
        self.audit.record(actor="agent:capture", on_behalf_of=user_id, channel=channel, workflow="W3",
                          step="draft_created", quote_id=quote_id, input={"opp_id": offer["opp_id"], "lines": len(offer["lines"])},
                          confirmed_by=user_id, reason="Seller uploaded the offer")
        card = self.precheck(user_id, quote_id, channel)
        built = f"Built draft quote {quote_id} with {len(self.store.lines(quote_id))} lines from your offer."
        spoken = self.gateway.explain("capture", {"quote_id": quote_id, "lines": [
            {k: l[k] for k in ("sku_id", "product_name", "quantity", "discount_pct", "is_auto_attached")}
            for l in self.store.lines(quote_id)]})
        card["text"] = f"{built} {spoken['text']}" if spoken else built
        return card

    # ---- W5 explain rejection --------------------------------------------
    def explain_rejection(self, user_id: str, quote_id: str, channel: str = "gui") -> dict:
        assert_owner(self.store, user_id, quote_id)
        h = self.store.quote(quote_id)
        if h["quote_status"] != "Rejected":
            raise WorkflowError(f"{quote_id} wasn't rejected (status: {h['quote_status']}).")
        comments = [e["comment_text"] for e in self.store.events(quote_id) if e["event_type"] == "Rejected" and e["comment_text"]]
        issues = self._check(quote_id)
        data = {"quote_id": quote_id, "version": int(h["quote_version"]), "reason_code": h["rejection_reason_code"],
                "comments": comments, "caught_by": [i["title"] for i in issues if i["severity"] == "red"],
                "matching_rules": REASON_RULES.get(h["rejection_reason_code"] or "", [])}
        text = self.gateway.invoke("explainer", {"kind": "rejection", "data": data, "polish": True})["text"]
        self.audit.record(actor="agent:deal_checker", on_behalf_of=user_id, channel=channel, workflow="W5",
                          step="explained", quote_id=quote_id, output=data)
        return {"type": "text", "quote_id": quote_id, "text": text}

    # ---- demo: approver out of office ------------------------------------
    def simulate_ooo(self, person_id: str, on: bool) -> List[str]:
        self.directory.set_ooo(person_id, on)
        self.audit.record(actor="demo", workflow="demo", step="ooo_on" if on else "ooo_off", input={"person_id": person_id})
        if not on:
            return []
        nudged = []
        rows = self.store.conn.execute(
            "SELECT quote_id FROM quote_header WHERE quote_status='Submitted' AND first_approver_id=? AND quote_id LIKE 'Q-2026-W%'",
            (person_id,),
        ).fetchall()
        for (qid,) in rows:
            bundle = self.store.bundle(qid)
            alt = self.directory.person_card(self.directory.market_unit(bundle["opp"]["geography"])["super"], "Super Approver")
            name = self.directory.person_card(person_id, "")["name"]
            self.bus.nudge(bundle["opp"]["sales_rep_id"], "approver_ooo", qid,
                           f"{name} is out of office until Monday and {qid} is waiting with them. Route it to {alt['name']} (Super Approver)?",
                           {"type": "reroute", "quote_id": qid, "to": alt})
            nudged.append(qid)
        return nudged
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd prototype/backend && .venv/bin/pytest tests/test_workflows.py tests/test_foundry_explanations.py -v`
Expected: 15 passed, 1 skipped (`test_views_never_call_agents` runs once Task 10 adds `app/views.py`)

- [ ] **Step 5: Commit**

```bash
git add prototype/backend
git commit -m "feat(prototype): workflow engine W1-W5 with confirm gates, routing and nudges"
```

---

### Task 9: Chat: wire in the conversation layer, plus read-only Ask (W6)

The chat's understanding (intent catalogue, typed yes, multi-action queue, policy) is the conversation package built by `docs/superpowers/plans/2026-12-01-conversation-layer.md` (spec `docs/superpowers/specs/2026-12-01-conversation-layer-design.md`). **Build that plan before this task.** This task only adds the adapters and a thin `ChatService` that posts the package's cards to the chat.

**Files:**
- Create: `prototype/backend/app/orchestrator/ask.py`, `prototype/backend/app/orchestrator/chat.py`
- Modify: `prototype/backend/tests/conftest.py` (add `chat` fixture)
- Test: `prototype/backend/tests/test_router_chat.py`

**Interfaces:**
- Consumes: `WorkflowEngine`, `EventBus`, `DealStore`, `LLMClient`, `Audit`; from the conversation package: `Catalogue`, `ConversationService`, `StateStore`, `SCHEMA`, `KeywordUnderstander`, `ModelUnderstander`.
- Produces:
  - `Asker(store, llm).answer(user_id, question) -> str`. It is read-only: it receives facts and returns text.
  - `EngineAdapter(engine, asker)` and `DealsAdapter(store)`: the package's `Engine` and `Deals` ports. `LLMClient` and `Audit` already fit the `Model` and `Audit` ports.
  - `ChatService(conn, engine, store, bus, asker, llm, audit)` with `.handle(user_id, text, quote_id=None, persona="ae", attachments=None) -> list[message]` (the new messages: the user's, any nudges, then one assistant message per card) and `.after_confirm(user_id, run_id, result) -> None` (posts the next queued step, if any). It creates the `conversation_state` table on start.
  - Extra card types: `choose_fix {quote_id, text, options:[{fix_id, summary}]}`, `choose_deal {text, options:[{quote_id, label, message}]}`, `clarify` and `next_step` (`{text, options:[{label, message}]}`). In chat, a submit always gets a `clarify` card first ("Do you want me to submit … now?"); the user's yes runs it.

- [ ] **Step 1: Write the failing tests**

Append to **`prototype/backend/tests/conftest.py`**:
```python
from app.orchestrator.ask import Asker
from app.orchestrator.chat import ChatService


@pytest.fixture
def chat(engine, store, bus, llm, audit) -> ChatService:
    return ChatService(store.conn, engine, store, bus, Asker(store, llm), llm, audit)
```

**`prototype/backend/tests/test_router_chat.py`**
```python
from __future__ import annotations

LARS, HERO = "AE-009", "Q-2025-00033"


def card(messages):
    return messages[-1]["card"]


def test_chat_demo_flow_in_basic_mode(chat):
    msgs = chat.handle(LARS, "will this pass?", HERO)
    assert msgs[0]["role"] == "user" and card(msgs)["type"] == "issues"

    confirm = card(chat.handle(LARS, "fix the phasing, swap the sunset SKU and remove the AI unit", HERO))
    assert confirm["type"] == "confirm" and {i["fix_id"] for i in confirm["items"]} == {"R3:quote", "R7:BOM-00143", "R5:BOM-00142"}
    assert chat.handle(LARS, "yes")[-1]["text"] == "What reason should I record for this change?"
    fixed = card(chat.handle(LARS, "Customer doesn't need AI capacity in year 1"))
    assert fixed["type"] == "issues" and fixed["status"] == "Needs approval"

    assert card(chat.handle(LARS, "submit it"))["type"] == "clarify"
    status = card(chat.handle(LARS, "yes"))
    assert status["type"] == "status" and status["outcome"] == "human"

    rejection = chat.handle(LARS, "why was v2 rejected?", "Q-2025-00028")[-1]
    assert "PHASING_NONCOMPLIANT" in rejection["text"]


def test_question_never_submits(chat, store):
    assert card(chat.handle(LARS, "can I submit this?", HERO))["type"] == "clarify"
    assert store.quote(HERO)["quote_status"] == "Rejected"


def test_chat_resolves_account_and_asks_which_deal(chat):
    assert card(chat.handle(LARS, "check van der berg", None))["quote_id"] == "Q-2025-00009"  # latest version
    choose = card(chat.handle(LARS, "will it pass?", "Q-2025-00009"))
    assert choose["type"] == "issues"
    fresh = card(chat.handle("AE-005", "will it pass?", None))
    assert fresh["type"] == "choose_deal" and fresh["options"] and all(o["message"] for o in fresh["options"])


def test_other_sellers_quote_is_refused(chat):
    reply = chat.handle(LARS, "will Q-2025-00001 pass?", None)[-1]
    assert "belongs to another seller" in reply["text"]


def test_button_confirm_offers_the_next_queued_step(chat, engine):
    confirm = card(chat.handle(LARS, "fix the phasing then submit it", HERO))
    assert confirm["type"] == "confirm"
    result = engine.confirm(LARS, confirm["run_id"], confirm["token"], channel="gui")
    chat.after_confirm(LARS, confirm["run_id"], result)
    assert card(chat.bus.messages(LARS))["type"] == "next_step"


def test_ask_is_read_only_basic(chat, store):
    statuses = lambda: [q["quote_status"] for q in store.quotes_for(LARS)]
    before = statuses()
    reply = chat.handle(LARS, "list my deals", None)[-1]
    assert "Van der Berg Holdings" in reply["text"] and statuses() == before
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd prototype/backend && .venv/bin/pytest tests/test_router_chat.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.orchestrator.ask'`

- [ ] **Step 3: Write the implementation**

**`prototype/backend/app/orchestrator/ask.py`**
```python
"""W6: read-only questions. The LLM sees facts and returns text; it has no way to change anything."""
from __future__ import annotations

import json
import re

ASK_SYSTEM = (
    "Answer the seller's question using only the facts given. If the facts don't contain the answer, say so. "
    "Plain words, at most four sentences. You cannot change anything; for changes, tell them to ask you to check, "
    "fix or submit a quote."
)


class Asker:
    def __init__(self, store, llm):
        self.store, self.llm = store, llm

    def facts(self, user_id: str) -> dict:
        quotes = [{"quote_id": q["quote_id"], "account": q["account_name"], "version": int(q["quote_version"]),
                   "status": q["quote_status"], "license_model": q["license_model"], "acv_eur": q["total_acv_eur"],
                   "days_in_approval": q["days_in_approval"], "rejection_reason": q["rejection_reason_code"]}
                  for q in self.store.quotes_for(user_id)]
        opps = [{"opp_id": o["opp_id"], "account": o["account_name"], "stage": o["opp_stage"],
                 "estimated_acv_eur": o["estimated_acv_eur"]} for o in self.store.opportunities_for(user_id)]
        return {"quotes": quotes, "opportunities": opps}

    def answer(self, user_id: str, question: str) -> str:
        facts = self.facts(user_id)
        if self.llm.available:
            reply = self.llm.complete(ASK_SYSTEM, f"Facts (JSON):\n{json.dumps(facts, default=str)}\n\nQuestion: {question}", 400)
            if reply:
                return reply
        return self._basic(facts, question)

    @staticmethod
    def _basic(facts: dict, question: str) -> str:
        if re.search(r"stuck|waiting|longest|slow", question.lower()):
            waiting = sorted((q for q in facts["quotes"] if q["status"] == "Submitted"), key=lambda q: -(q["days_in_approval"] or 0))
            if not waiting:
                return "None of your quotes are waiting with an approver right now."
            return "Waiting with approvers: " + "; ".join(f"{q['account']} {q['quote_id']} ({q['days_in_approval'] or 0:.0f} days)" for q in waiting)
        listed = "; ".join(f"{q['account']} v{q['version']} {q['quote_id']}: {q['status']}" for q in facts["quotes"])
        return f"Your quotes: {listed}. (Basic mode: ask me to check, fix, submit or explain a quote.)"
```

**`prototype/backend/app/orchestrator/chat.py`**
```python
"""Chat front door: the conversation package understands the message; this posts its cards to the chat."""
from __future__ import annotations

from typing import List, Optional, Sequence

from ..guardrails import GuardrailError
from .conversation.catalogue import Catalogue
from .conversation.service import SCHEMA, ConversationService, StateStore
from .conversation.understand import KeywordUnderstander, ModelUnderstander
from .workflows import WorkflowError


class EngineAdapter:
    """The conversation package's Engine port over WorkflowEngine and the read-only Asker."""

    def __init__(self, engine, asker):
        self.engine, self.asker = engine, asker

    def precheck(self, user_id, quote_id, channel):
        return self.engine.precheck(user_id, quote_id, channel)

    def propose_fix(self, user_id, quote_id, fix_ids, channel):
        return self.engine.propose_fix(user_id, quote_id, fix_ids, channel)

    def submit(self, user_id, quote_id, override_reason, channel):
        return self.engine.submit(user_id, quote_id, override_reason, channel)

    def confirm(self, user_id, run_id, token, texts, reason, channel):
        return self.engine.confirm(user_id, run_id, token, texts, reason, channel)

    def explain_rejection(self, user_id, quote_id, channel):
        return self.engine.explain_rejection(user_id, quote_id, channel)

    def assess(self, quote_id):
        return self.engine.assess(quote_id)

    def ask(self, user_id, question):
        return self.asker.answer(user_id, question)


class DealsAdapter:
    """The Deals port: quote rows plus the owner, which lives on the opportunity."""

    def __init__(self, store):
        self.store = store

    def quotes_for(self, user_id: str) -> List[dict]:
        return [dict(q, sales_rep_id=user_id) for q in self.store.quotes_for(user_id)]

    def quote(self, quote_id: str) -> Optional[dict]:
        q = self.store.quote(quote_id)
        return dict(q, sales_rep_id=self.store.owner_of(quote_id)) if q else None


class ChatService:
    def __init__(self, conn, engine, store, bus, asker, llm, audit):
        conn.execute(SCHEMA)
        catalogue = Catalogue.load()
        self.bus = bus
        self.conversation = ConversationService(
            engine=EngineAdapter(engine, asker), deals=DealsAdapter(store), audit=audit,
            states=StateStore(conn), catalogue=catalogue,
            understander=ModelUnderstander(llm, catalogue, KeywordUnderstander(catalogue)),
            user_errors=(WorkflowError, GuardrailError, KeyError, ValueError, PermissionError))

    def handle(self, user_id: str, text: str, quote_id: Optional[str] = None, persona: str = "ae",
               attachments: Optional[Sequence[str]] = None) -> List[dict]:
        first = self.bus.post(user_id, "user", text)["id"]
        self._post(user_id, self.conversation.handle(user_id, persona, text, quote_id, attachments))
        return self.bus.messages(user_id, after=first - 1)

    def after_confirm(self, user_id: str, run_id: str, result: dict) -> None:
        self._post(user_id, self.conversation.after_confirm(user_id, run_id, result))

    def _post(self, user_id: str, cards: List[dict]) -> None:
        for c in cards:
            self.bus.post(user_id, "assistant", c.get("text") or "", c)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd prototype/backend && .venv/bin/pytest tests/test_router_chat.py tests/conversation -v`
Expected: 6 passed in `test_router_chat.py`, and the conversation package's tests still pass

- [ ] **Step 5: Commit**

```bash
git add prototype/backend
git commit -m "feat(prototype): chat wired to the conversation layer, read-only ask"
```

---

### Task 10: Views and the HTTP API (with kill switch)

**Files:**
- Create: `prototype/backend/app/views.py`, `prototype/backend/app/api.py`, `prototype/backend/app/main.py`
- Test: `prototype/backend/tests/test_api.py`

**Interfaces:**
- Consumes: all services.
- Produces:
  - `build_services(settings) -> Services` and `create_app(settings=None) -> FastAPI`.
  - `deals_view(store, engine, user_id)`, `tasks_view(store, engine, bus, user_id)`, `processes_view(store, directory, user_id)`.
  - **Routes.** Reads: `GET /api/health`, `GET /api/users`, `GET /api/views/{deals|tasks|processes}?user=`, `GET /api/quotes/{id}?user=`.
  - **Routes.** Workflows: `POST /api/workflows/precheck|propose_fix|confirm|submit|explain_rejection|reroute`, plus `POST /api/workflows/offer` (multipart `user`, `file`).
  - **Routes.** Chat and the rest: `POST /api/chat`, `GET /api/chat/messages?user=&after=`, `POST /api/demo/ooo`, `POST /api/admin/reset-demo` (reload the CSVs), `GET /api/audit?user=&quote_id=`.
  - **Health:** `GET /api/health` returns `{llm_mode, agents_enabled, rule_set_version, foundry}`. `llm_mode` comes from `llm.probe()`, so it is `"llm"` only when the model actually answered (checked at most every 5 minutes).
  - **Web page:** every other path serves the built front end from `settings.frontend_dist` when that folder exists. No CORS: the page and the API share one origin.
  - **Errors:** WorkflowError → 400, GuardrailError → 403, KeyError → 404. When agents are switched off, workflow and chat routes return 503.

- [ ] **Step 1: Write the failing tests**

**`prototype/backend/tests/test_api.py`**
```python
from __future__ import annotations

from fastapi.testclient import TestClient

from app.api import create_app
from app.config import Settings

LARS, HERO = "AE-009", "Q-2025-00033"


def client(**kw) -> TestClient:
    kw.setdefault("frontend_dist", "/nonexistent")
    return TestClient(create_app(Settings(db_path=":memory:", llm_provider="none", **kw)))


def test_health_and_views():
    c = client()
    assert c.get("/api/health").json() == {"llm_mode": "basic", "agents_enabled": True,
                                           "rule_set_version": "v1", "foundry": False}
    deals = c.get("/api/views/deals", params={"user": LARS}).json()
    assert {d["quote_id"] for d in deals} == {"Q-2025-00028", "Q-2025-00033", "Q-2025-00008", "Q-2025-00009"}
    assert all(d["readiness"] == "Fix needed" for d in deals)
    tasks = c.get("/api/views/tasks", params={"user": LARS}).json()
    assert tasks[0]["quote_id"] == "Q-2025-00009"
    procs = c.get("/api/views/processes", params={"user": LARS}).json()
    assert len(procs) == 4 and procs[0]["events"]


def test_gui_and_chat_leave_identical_audit_entries():
    c = client()
    c.post("/api/workflows/precheck", json={"user": LARS, "quote_id": HERO})
    c.post("/api/chat", json={"user": LARS, "text": "will this pass?", "quote_id": HERO})
    gui, chat = [e for e in c.get("/api/audit", params={"quote_id": HERO}).json() if e["step"] == "precheck"]
    strip = lambda e: {k: v for k, v in e.items() if k not in ("id", "timestamp", "channel")}
    assert strip(gui) == strip(chat) and (gui["channel"], chat["channel"]) == ("gui", "chat")


def test_errors_map_to_status_codes():
    c = client()
    assert c.post("/api/workflows/precheck", json={"user": "AE-021", "quote_id": HERO}).status_code == 403
    assert c.post("/api/workflows/precheck", json={"user": LARS, "quote_id": "Q-NOPE"}).status_code == 404
    assert c.post("/api/workflows/explain_rejection", json={"user": LARS, "quote_id": "Q-NOPE"}).status_code == 404


def test_kill_switch_makes_it_read_only():
    c = client(agents_enabled=False)
    assert c.post("/api/workflows/precheck", json={"user": LARS, "quote_id": HERO}).status_code == 503
    assert c.post("/api/chat", json={"user": LARS, "text": "hi"}).status_code == 503
    assert c.get("/api/views/processes", params={"user": LARS}).status_code == 200
    assert c.get(f"/api/quotes/{HERO}", params={"user": LARS}).status_code == 200


def test_offer_upload():
    from scripts.make_sample_offers import MUNICH, make_offer_bytes

    c = client()
    r = c.post("/api/workflows/offer", data={"user": LARS},
               files={"file": ("munich.xlsx", make_offer_bytes(*MUNICH), "application/octet-stream")})
    assert r.status_code == 200 and r.json()["status"] == "Ready"


def test_reset_demo_restores_the_sample_data():
    c = client()
    card = c.post("/api/workflows/propose_fix", json={"user": LARS, "quote_id": HERO, "fix_ids": ["R3:quote"]}).json()
    wid = c.post("/api/workflows/confirm", json={"user": LARS, "run_id": card["run_id"], "token": card["token"]}).json()["quote_id"]
    assert c.get(f"/api/quotes/{wid}", params={"user": LARS}).status_code == 200
    assert c.post("/api/admin/reset-demo").json() == {"reset": True}
    assert c.get(f"/api/quotes/{wid}", params={"user": LARS}).status_code == 404
    assert c.get("/api/audit").json() == []


def test_serves_the_front_end(tmp_path):
    (tmp_path / "index.html").write_text("<p>Deal Assistant</p>", encoding="utf-8")
    c = client(frontend_dist=tmp_path)
    assert "Deal Assistant" in c.get("/").text
    assert c.get("/api/health").status_code == 200
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd prototype/backend && .venv/bin/pytest tests/test_api.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.api'`

- [ ] **Step 3: Write the implementation**

**`prototype/backend/app/views.py`**
```python
"""Read models for Lars's four views. Nothing here writes."""
from __future__ import annotations

import datetime as dt
from typing import List


def deals_view(store, engine, user_id: str) -> List[dict]:
    rows = []
    for q in store.quotes_for(user_id):
        a = engine.assess(q["quote_id"])
        open_states = ("Draft", "Rejected")
        rows.append({
            "quote_id": q["quote_id"], "opp_id": q["opp_id"], "account": q["account_name"],
            "version": int(q["quote_version"]), "quote_status": q["quote_status"], "license_model": q["license_model"],
            "acv_eur": q["total_acv_eur"], "open_issues": len(a["issues"]),
            "red_issues": sum(1 for i in a["issues"] if i["severity"] == "red"),
            "readiness": engine.readiness(a) if q["quote_status"] in open_states else q["quote_status"],
            "source_quote_id": q.get("source_quote_id"),
        })
    return rows


def tasks_view(store, engine, bus, user_id: str) -> List[dict]:
    latest = {}
    for q in store.quotes_for(user_id):  # ordered by version, so the last one per opportunity wins
        latest[q["opp_id"]] = q
    tasks = []
    for q in latest.values():
        if q["quote_status"] not in ("Draft", "Rejected"):
            continue
        a = engine.assess(q["quote_id"])
        if a["issues"]:
            tasks.append({"kind": "fix_needed", "quote_id": q["quote_id"], "source": "pre-check",
                          "title": f"{q['account_name']}: {len(a['issues'])} issue(s) to fix before submitting v{int(q['quote_version'])}"})
    return tasks + [dict(t, source="nudge") for t in bus.tasks(user_id)]


def processes_view(store, directory, user_id: str) -> List[dict]:
    today, out = dt.date.today(), []
    for q in store.quotes_for(user_id):
        if q["quote_status"] not in ("Submitted", "Approved", "Rejected"):
            continue
        live = q["quote_id"].startswith("Q-2026-W") and q["submission_date"]
        days = (today - dt.date.fromisoformat(q["submission_date"])).days if live else q["days_in_approval"]
        with_whom = directory.person_card(q["first_approver_id"], "")["name"] if q["quote_status"] == "Submitted" and q["first_approver_id"] else None
        out.append({
            "quote_id": q["quote_id"], "account": q["account_name"], "version": int(q["quote_version"]),
            "quote_status": q["quote_status"], "with_whom": with_whom, "days": days,
            "expected_days": store.median_approval_days(),
            "events": [{k: e[k] for k in ("event_type", "actor_role", "actor_id", "timestamp", "comment_text")}
                       for e in store.events(q["quote_id"])],
        })
    return out
```

**`prototype/backend/app/api.py`**
```python
"""HTTP API and the web page. GUI buttons and chat messages reach the same WorkflowEngine."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .audit import Audit
from .config import AGENT_NAMES, Settings, load_settings
from .gateway.fallback import FallbackGateway
from .gateway.foundry import FoundryGateway
from .guardrails import GuardrailError, assert_owner
from .llm import LLMClient
from .mocks.m365 import Directory
from .orchestrator.ask import Asker
from .orchestrator.chat import ChatService
from .orchestrator.events import EventBus
from .orchestrator.workflows import WorkflowEngine, WorkflowError
from .rules.ruleset import RULESET
from .store.db import connect, reset
from .store.deal_store import DealStore
from .views import deals_view, processes_view, tasks_view


@dataclass
class Services:
    settings: Settings
    store: DealStore
    audit: Audit
    bus: EventBus
    directory: Directory
    llm: LLMClient
    gateway: FoundryGateway
    engine: WorkflowEngine
    chat: ChatService


def _credential(settings: Settings):
    """The app's managed identity in Azure. Built only when Foundry or the model is configured."""
    if not (settings.foundry_project_endpoint or settings.llm_provider == "azure_openai"):
        return None
    from azure.identity import DefaultAzureCredential

    return DefaultAzureCredential(managed_identity_client_id=settings.azure_client_id)


def _foundry_client(settings: Settings, credential):
    if not settings.foundry_project_endpoint or credential is None:
        return None
    from .foundry_client import FoundryAgents

    return FoundryAgents(settings.foundry_project_endpoint, credential)


def build_services(settings: Settings) -> Services:
    conn = connect(settings.db_path, settings.data_dir, settings.seed_dir)
    store, audit, bus = DealStore(conn), Audit(conn), EventBus(conn)
    directory = Directory(conn, settings.seed_dir / "approvers.json")
    credential = _credential(settings)
    llm = LLMClient(settings.llm_provider, settings.llm_deployment, settings.azure_openai_endpoint, credential)
    gateway = FoundryGateway(FallbackGateway(store, directory, settings, llm), _foundry_client(settings, credential),
                             AGENT_NAMES, settings.agent_backends, audit, settings.foundry_timeout_s)
    engine = WorkflowEngine(store, gateway, audit, bus, directory, settings)
    chat = ChatService(conn, engine, store, bus, Asker(store, llm), llm, audit)
    return Services(settings, store, audit, bus, directory, llm, gateway, engine, chat)


class QuoteBody(BaseModel):
    user: str
    quote_id: str
    channel: str = "gui"


class FixBody(QuoteBody):
    fix_ids: List[str]


class ConfirmBody(BaseModel):
    user: str
    run_id: str
    token: str
    texts: Dict[str, str] = {}
    reason: Optional[str] = None
    channel: str = "gui"


class SubmitBody(QuoteBody):
    override_reason: Optional[str] = None


class RerouteBody(QuoteBody):
    to_person_id: str


class ChatBody(BaseModel):
    user: str
    text: str
    quote_id: Optional[str] = None


class OOOBody(BaseModel):
    person_id: str
    on: bool


def create_app(settings: Optional[Settings] = None) -> FastAPI:
    s = build_services(settings or load_settings())
    app = FastAPI(title="Deal Assistant")
    app.state.services = s

    def agents_on() -> None:
        if not s.settings.agents_enabled:
            raise HTTPException(503, "Agents are switched off. The workspace is read-only; use the manual process.")

    def run(fn, *args):
        try:
            return fn(*args)
        except WorkflowError as e:
            raise HTTPException(400, str(e))
        except GuardrailError as e:
            raise HTTPException(403, str(e))
        except KeyError as e:
            raise HTTPException(404, f"Not found: {e}")

    @app.get("/api/health")
    def health():  # sync on purpose: the probe is a blocking model call, so FastAPI runs it in a worker thread
        return {"llm_mode": s.llm.probe(), "agents_enabled": s.settings.agents_enabled,
                "rule_set_version": RULESET["version"], "foundry": s.gateway.live}

    @app.get("/api/users")
    async def users():
        return s.directory.users

    @app.get("/api/views/deals")
    async def deals(user: str):
        return deals_view(s.store, s.engine, user)

    @app.get("/api/views/tasks")
    async def tasks(user: str):
        return tasks_view(s.store, s.engine, s.bus, user)

    @app.get("/api/views/processes")
    async def processes(user: str):
        return processes_view(s.store, s.directory, user)

    @app.get("/api/quotes/{quote_id}")
    async def quote(quote_id: str, user: str):
        run(assert_owner, s.store, user, quote_id)
        b = s.store.bundle(quote_id)
        return {"header": b["header"], "opp": b["opp"], "lines": s.store.lines(quote_id, include_removed=True),
                "flags": b["flags"], "events": s.store.events(quote_id), "audit": s.audit.entries(quote_id=quote_id)}

    @app.post("/api/workflows/precheck")
    async def precheck(body: QuoteBody):
        agents_on()
        return run(s.engine.precheck, body.user, body.quote_id, body.channel)

    @app.post("/api/workflows/propose_fix")
    async def propose_fix(body: FixBody):
        agents_on()
        return run(s.engine.propose_fix, body.user, body.quote_id, body.fix_ids, body.channel)

    @app.post("/api/workflows/confirm")
    async def confirm(body: ConfirmBody):
        agents_on()
        result = run(s.engine.confirm, body.user, body.run_id, body.token, body.texts, body.reason, body.channel)
        s.chat.after_confirm(body.user, body.run_id, result)  # offers the next queued chat step, if any
        return result

    @app.post("/api/workflows/submit")
    async def submit(body: SubmitBody):
        agents_on()
        return run(s.engine.submit, body.user, body.quote_id, body.override_reason, body.channel)

    @app.post("/api/workflows/explain_rejection")
    async def explain(body: QuoteBody):
        agents_on()
        return run(s.engine.explain_rejection, body.user, body.quote_id, body.channel)

    @app.post("/api/workflows/reroute")
    async def reroute(body: RerouteBody):
        agents_on()
        return run(s.engine.reroute, body.user, body.quote_id, body.to_person_id, body.channel)

    @app.post("/api/workflows/offer")
    async def offer(user: str = Form(...), file: UploadFile = File(...)):
        agents_on()
        content = await file.read()
        return run(s.engine.offer_to_quote, user, content, "gui")

    @app.post("/api/chat")
    async def chat(body: ChatBody):
        agents_on()
        return s.chat.handle(body.user, body.text, body.quote_id)

    @app.get("/api/chat/messages")
    async def messages(user: str, after: int = 0):
        return s.bus.messages(user, after)

    @app.post("/api/demo/ooo")
    async def ooo(body: OOOBody):
        return {"nudged": s.engine.simulate_ooo(body.person_id, body.on)}

    @app.post("/api/admin/reset-demo")
    async def reset_demo():
        reset(s.store.conn, s.settings.data_dir, s.settings.seed_dir)
        s.directory.outbox.clear()
        return {"reset": True}

    @app.get("/api/audit")
    async def audit(user: Optional[str] = None, quote_id: Optional[str] = None):
        return s.audit.entries(quote_id=quote_id, user_id=user)

    # The built front end, served from the same container. Registered last so /api/* wins.
    dist = Path(s.settings.frontend_dist)
    if dist.is_dir():
        app.mount("/", StaticFiles(directory=dist, html=True), name="web")

    return app
```

**`prototype/backend/app/main.py`**
```python
from .api import create_app

app = create_app()
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd prototype/backend && .venv/bin/pytest tests/test_api.py -v`
Expected: 7 passed


- [ ] **Step 5: Commit**

```bash
git add prototype/backend
git commit -m "feat(prototype): views, HTTP API, reset and the served web page"
```

---

### Task 11: Backend demo-path test (no LLM key)

**Files:**
- Test: `prototype/backend/tests/test_demo_path.py`

**Interfaces:**
- Consumes: the HTTP API (Task 10). This test is the spec's section 5.5 demo path, run through HTTP exactly as the front end will call it.

- [ ] **Step 1: Write the test**

**`prototype/backend/tests/test_demo_path.py`**
```python
"""Spec 5.5 demo path, end to end over HTTP, in basic mode (no LLM key)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.api import create_app
from app.config import Settings
from scripts.make_sample_offers import CHICAGO, MUNICH, make_offer_bytes

LARS, HERO = "AE-009", "Q-2025-00033"


def test_demo_path():
    c = TestClient(create_app(Settings(db_path=":memory:", llm_provider="none")))
    post = lambda path, body: c.post(path, json=body).json()

    # 1. My tasks shows Van der Berg needing attention
    assert any("Van der Berg" in t["title"] for t in c.get("/api/views/tasks", params={"user": LARS}).json())

    # 2. Pre-check the hero quote
    card = post("/api/workflows/precheck", {"user": LARS, "quote_id": HERO})
    assert card["status"] == "Fix needed" and len(card["issues"]) == 4

    # 3. Ask in chat for three fixes, confirm with a reason for the removal
    confirm = post("/api/chat", {"user": LARS, "text": "fix the phasing, swap the sunset SKU and remove the AI unit", "quote_id": HERO})[-1]["card"]
    fixed = post("/api/workflows/confirm", {"user": LARS, "run_id": confirm["run_id"], "token": confirm["token"],
                                            "texts": {"R5:BOM-00142": "Customer doesn't need AI capacity in year 1"}, "channel": "chat"})
    wid = fixed["quote_id"]
    assert fixed["version"] == 5 and fixed["issues"] == [] and fixed["status"] == "Needs approval"

    # 4. Submit: not auto-approved (CX line outside the catalogue), routed to Jonas
    assert post("/api/chat", {"user": LARS, "text": "submit it", "quote_id": wid})[-1]["card"]["type"] == "clarify"
    status = post("/api/chat", {"user": LARS, "text": "yes"})[-1]["card"]
    assert status["outcome"] == "human" and "Nexlara ERP Customer Experience is not in the pre-approved catalogue" in status["text"]

    # 5. Chicago offer: below-floor line, fix it, write the justification, routes to a human
    chicago = c.post("/api/workflows/offer", data={"user": LARS}, files={"file": ("c.xlsx", make_offer_bytes(*CHICAGO))}).json()
    cq = chicago["quote_id"]
    fix_ids = [i["fix"]["fix_id"] for i in chicago["issues"] if i["fix"]["changes"]]
    proposal = post("/api/workflows/propose_fix", {"user": LARS, "quote_id": cq, "fix_ids": fix_ids})
    texts = {i["fix_id"]: (i["draft_text"] or "Customer declined the AI unit") for i in proposal["items"] if i["needs_text"] or i["needs_reason"]}
    after = post("/api/workflows/confirm", {"user": LARS, "run_id": proposal["run_id"], "token": proposal["token"], "texts": texts})
    assert after["issues"] == []
    assert post("/api/workflows/submit", {"user": LARS, "quote_id": cq})["outcome"] == "human"

    # 5b. Munich Tech upsell is auto-approved
    munich = c.post("/api/workflows/offer", data={"user": LARS}, files={"file": ("m.xlsx", make_offer_bytes(*MUNICH))}).json()
    assert post("/api/workflows/submit", {"user": LARS, "quote_id": munich["quote_id"]})["outcome"] == "auto_approved"

    # 6. Jonas goes out of office: Lars is nudged and reroutes
    nudged = post("/api/demo/ooo", {"person_id": "APPR-005", "on": True})["nudged"]
    assert wid in nudged
    reroute = [m for m in c.get("/api/chat/messages", params={"user": LARS}).json() if m["card"] and m["card"]["type"] == "reroute"]
    assert reroute
    post("/api/workflows/reroute", {"user": LARS, "quote_id": wid, "to_person_id": reroute[-1]["card"]["to"]["person_id"]})

    # 7. The audit log holds every step, from chat and from clicks
    steps = {(e["workflow"], e["step"], e["channel"]) for e in c.get("/api/audit", params={"user": LARS}).json()}
    assert ("W2", "fix_applied", "chat") in steps and ("W4", "routed", "chat") in steps
    assert ("W3", "draft_created", "gui") in steps and ("W4", "rerouted", "gui") in steps
```

- [ ] **Step 2: Run it**

Run: `cd prototype/backend && .venv/bin/pytest tests/test_demo_path.py -v`
Expected: 1 passed. If it fails, the failing step names the broken workflow; fix it in that workflow's task code, not in this test.

- [ ] **Step 3: Run the whole backend suite**

Run: `cd prototype/backend && .venv/bin/pytest -q`
Expected: every test passes, with no failures or errors.

- [ ] **Step 4: Commit**

```bash
git add prototype/backend/tests/test_demo_path.py
git commit -m "test(prototype): demo path end to end in basic mode"
```

---

### Task 12: Front end scaffold, API client and shared Card component

**Files:**
- Create: `prototype/frontend/package.json`, `prototype/frontend/vite.config.js`, `prototype/frontend/index.html`
- Create: `prototype/frontend/src/main.jsx`, `src/api.js`, `src/actions.js`, `src/styles.css`, `src/components/StatusPill.jsx`, `src/components/Card.jsx`
- Test: `prototype/frontend/src/components/Card.test.jsx`

**Interfaces:**
- Consumes: the HTTP API (Task 10) and the card shapes (Task 8).
- Produces:
  - `api` object with one method per route.
  - `runAction(user, action) -> Promise<card>`. `action.kind` is one of `precheck | propose | confirm | submit | reroute | explain`, and the action carries `channel`.
  - `<Card card onAction busy />`, which renders every card type; buttons call `onAction(action)`.
  - `<StatusPill status />`.

- [ ] **Step 1: Scaffold**

**`prototype/frontend/package.json`**
```json
{
  "name": "deal-assistant-ui",
  "private": true,
  "type": "module",
  "scripts": {
    "build": "vite build",
    "test": "vitest run"
  },
  "dependencies": {
    "react": "18.3.1",
    "react-dom": "18.3.1"
  },
  "devDependencies": {
    "@testing-library/dom": "10.4.0",
    "@testing-library/react": "16.1.0",
    "@vitejs/plugin-react": "4.3.4",
    "jsdom": "25.0.1",
    "vite": "5.4.11",
    "vitest": "2.1.8"
  }
}
```

**`prototype/frontend/vite.config.js`**
```js
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  test: { environment: "jsdom" },
});
```

**`prototype/frontend/index.html`**
```html
<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>Deal Assistant</title>
  </head>
  <body>
    <div id="root"></div>
    <script type="module" src="/src/main.jsx"></script>
  </body>
</html>
```

**`prototype/frontend/src/api.js`**
```js
async function call(path, options = {}) {
  const res = await fetch(path, options);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || `Request failed (${res.status})`);
  return data;
}

const post = (path, body) =>
  call(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

const q = (params) => new URLSearchParams(params).toString();

export const api = {
  health: () => call("/api/health"),
  users: () => call("/api/users"),
  deals: (user) => call(`/api/views/deals?${q({ user })}`),
  tasks: (user) => call(`/api/views/tasks?${q({ user })}`),
  processes: (user) => call(`/api/views/processes?${q({ user })}`),
  quote: (user, quoteId) => call(`/api/quotes/${quoteId}?${q({ user })}`),
  audit: (user) => call(`/api/audit?${q({ user })}`),
  precheck: (user, quote_id, channel) => post("/api/workflows/precheck", { user, quote_id, channel }),
  proposeFix: (user, quote_id, fix_ids, channel) => post("/api/workflows/propose_fix", { user, quote_id, fix_ids, channel }),
  confirm: (user, run_id, token, texts, reason, channel) =>
    post("/api/workflows/confirm", { user, run_id, token, texts, reason, channel }),
  submit: (user, quote_id, override_reason, channel) => post("/api/workflows/submit", { user, quote_id, override_reason, channel }),
  explainRejection: (user, quote_id, channel) => post("/api/workflows/explain_rejection", { user, quote_id, channel }),
  reroute: (user, quote_id, to_person_id, channel) => post("/api/workflows/reroute", { user, quote_id, to_person_id, channel }),
  offer: (user, file) => {
    const form = new FormData();
    form.append("user", user);
    form.append("file", file);
    return call("/api/workflows/offer", { method: "POST", body: form });
  },
  chat: (user, text, quote_id) => post("/api/chat", { user, text, quote_id }),
  messages: (user, after) => call(`/api/chat/messages?${q({ user, after })}`),
  ooo: (person_id, on) => post("/api/demo/ooo", { person_id, on }),
  resetDemo: () => post("/api/admin/reset-demo", {}),
};
```

**`prototype/frontend/src/actions.js`**
```js
import { api } from "./api";

// One place where a button becomes a workflow call, for the GUI and the chat alike.
export function runAction(user, a) {
  const ch = a.channel || "gui";
  switch (a.kind) {
    case "precheck":
      return api.precheck(user, a.quote_id, ch);
    case "propose":
      return api.proposeFix(user, a.quote_id, a.fix_ids, ch);
    case "confirm":
      return api.confirm(user, a.run_id, a.token, a.texts || {}, a.reason || null, ch);
    case "submit":
      return api.submit(user, a.quote_id, a.override_reason || null, ch);
    case "reroute":
      return api.reroute(user, a.quote_id, a.to_person_id, ch);
    case "explain":
      return api.explainRejection(user, a.quote_id, ch);
    default:
      return Promise.reject(new Error(`Unknown action ${a.kind}`));
  }
}
```

**`prototype/frontend/src/components/StatusPill.jsx`**
```jsx
const TONE = {
  Ready: "good",
  Approved: "good",
  "Fix needed": "bad",
  Rejected: "bad",
  "Needs approval": "warn",
  Submitted: "warn",
  Draft: "muted",
};

export default function StatusPill({ status }) {
  return <span className={`pill pill-${TONE[status] || "muted"}`}>{status}</span>;
}
```

**`prototype/frontend/src/components/Card.jsx`**
```jsx
import { useState } from "react";
import StatusPill from "./StatusPill";

const euro = (v) => (v == null ? "" : `€${Math.round(v).toLocaleString("en-GB")}`);
const BUCKET = { housekeeping: "Housekeeping", suggested: "Suggested fix", ae_must_provide: "Needs you" };

function IssuesCard({ card, onAction, busy }) {
  const fixable = card.issues.filter((i) => i.fix && i.fix.changes.length);
  return (
    <div className="card">
      <div className="card-head">
        <strong>{card.quote_id}</strong> <span className="muted">v{card.version}</span> <StatusPill status={card.status} />
      </div>
      {card.text && <p>{card.text}</p>}
      {card.applied?.length > 0 && (
        <p className="muted">
          Applied: {card.applied.join(" ")} Re-checked only: {card.rechecked.join(", ")}.
        </p>
      )}
      {card.issues.length === 0 && <p>No issues found. {card.route?.outcome === "human" ? "This one still needs an approver." : ""}</p>}
      <ul className="issues">
        {card.issues.map((i) => (
          <li key={i.key} className={`issue sev-${i.severity}`}>
            <div>{i.text}</div>
            {i.fix && <span className="bucket">{BUCKET[i.fix.bucket]}</span>}
            {i.fix?.changes.length > 0 && (
              <button disabled={busy} onClick={() => onAction({ kind: "propose", quote_id: card.quote_id, fix_ids: [i.fix.fix_id] })}>
                Fix
              </button>
            )}
          </li>
        ))}
      </ul>
      <div className="row">
        {fixable.length > 1 && (
          <button disabled={busy} onClick={() => onAction({ kind: "propose", quote_id: card.quote_id, fix_ids: fixable.map((i) => i.fix.fix_id) })}>
            Fix all I can
          </button>
        )}
        <button className="primary" disabled={busy} onClick={() => onAction({ kind: "submit", quote_id: card.quote_id })}>
          Submit
        </button>
      </div>
    </div>
  );
}

function ConfirmCard({ card, onAction, busy }) {
  const [texts, setTexts] = useState(() =>
    Object.fromEntries(card.items.filter((i) => i.needs_text).map((i) => [i.fix_id, i.draft_text || ""]))
  );
  const [done, setDone] = useState(false);
  const missing = card.items.some((i) => (i.needs_text || i.needs_reason) && !(texts[i.fix_id] || "").trim());
  return (
    <div className="card confirm">
      <p>{card.text}</p>
      <ul>
        {card.items.map((i) => (
          <li key={i.fix_id}>
            {i.summary} {i.eur_effect != null && <span className="muted">({euro(i.eur_effect)})</span>}
            {(i.needs_text || i.needs_reason) && (
              <textarea
                aria-label={`Text for ${i.fix_id}`}
                placeholder={i.needs_reason ? "Reason (the approver will see it)" : "Text"}
                value={texts[i.fix_id] || ""}
                onChange={(e) => setTexts({ ...texts, [i.fix_id]: e.target.value })}
              />
            )}
          </li>
        ))}
      </ul>
      {card.manual?.length > 0 && <p className="muted">Needs a person: {card.manual.join(" ")}</p>}
      <div className="row">
        <button
          className="primary"
          disabled={busy || done || missing}
          onClick={() => {
            setDone(true);
            onAction({ kind: "confirm", run_id: card.run_id, token: card.token, texts });
          }}
        >
          Confirm
        </button>
      </div>
    </div>
  );
}

function OverrideCard({ card, onAction, busy }) {
  const [reason, setReason] = useState("");
  return (
    <div className="card warn">
      <p>{card.text}</p>
      <ul>{card.issues.map((t) => <li key={t}>{t}</li>)}</ul>
      <textarea aria-label="Override reason" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Why submit now?" />
      <button disabled={busy || !reason.trim()} onClick={() => onAction({ kind: "submit", quote_id: card.quote_id, override_reason: reason })}>
        Submit anyway
      </button>
    </div>
  );
}

export default function Card({ card, onAction, busy = false }) {
  if (!card) return null;
  switch (card.type) {
    case "issues":
      return <IssuesCard card={card} onAction={onAction} busy={busy} />;
    case "confirm":
      return <ConfirmCard card={card} onAction={onAction} busy={busy} />;
    case "override_needed":
      return <OverrideCard card={card} onAction={onAction} busy={busy} />;
    case "status":
      return (
        <div className={`card ${card.outcome === "auto_approved" ? "good" : ""}`}>
          <StatusPill status={card.outcome === "auto_approved" ? "Approved" : "Submitted"} /> <p>{card.text}</p>
        </div>
      );
    case "reroute":
      return (
        <div className="card warn">
          <button disabled={busy} onClick={() => onAction({ kind: "reroute", quote_id: card.quote_id, to_person_id: card.to.person_id })}>
            Route to {card.to.name}
          </button>
        </div>
      );
    case "choose_fix":
      return (
        <div className="card">
          {card.options.map((o) => (
            <button key={o.fix_id} disabled={busy} onClick={() => onAction({ kind: "propose", quote_id: card.quote_id, fix_ids: [o.fix_id] })}>
              {o.summary}
            </button>
          ))}
        </div>
      );
    case "choose_deal":
      return (
        <div className="card">
          {card.options.map((o) => (
            <button key={o.quote_id} disabled={busy} onClick={() => onAction({ kind: "say", message: o.message || o.quote_id })}>
              {o.label}
            </button>
          ))}
        </div>
      );
    case "clarify":
    case "next_step":
      // Yes / No and similar buttons: each one sends its message to the chat, like typing it.
      return (
        <div className="card">
          {card.options.map((o) => (
            <button key={o.label} disabled={busy} onClick={() => onAction({ kind: "say", message: o.message })}>
              {o.label}
            </button>
          ))}
        </div>
      );
    default:
      return null; // "text" cards are shown as the message text
  }
}
```

**`prototype/frontend/src/styles.css`**
```css
:root {
  --bg: #f5f5f7; --panel: #ffffff; --ink: #1f2328; --muted: #656d76; --line: #d0d7de;
  --teams: #5b5fc7; --good: #1a7f37; --warn: #9a6700; --bad: #cf222e;
}
* { box-sizing: border-box; }
body { margin: 0; font: 14px/1.45 system-ui, -apple-system, "Segoe UI", sans-serif; background: var(--bg); color: var(--ink); }
button { font: inherit; border: 1px solid var(--line); background: var(--panel); border-radius: 6px; padding: 4px 10px; cursor: pointer; margin: 2px; }
button.primary { background: var(--teams); color: #fff; border-color: var(--teams); }
button:disabled { opacity: .5; cursor: default; }
textarea { width: 100%; min-height: 52px; margin-top: 4px; font: inherit; }
.muted { color: var(--muted); }
.app { display: grid; grid-template-columns: 200px 1fr 380px; grid-template-rows: 48px 1fr; height: 100vh; }
.top { grid-column: 1 / -1; display: flex; align-items: center; gap: 12px; padding: 0 16px; background: var(--ink); color: #fff; }
.top .badge { background: var(--warn); border-radius: 10px; padding: 1px 8px; font-size: 12px; }
.nav { border-right: 1px solid var(--line); padding: 8px; background: var(--panel); }
.nav button { display: block; width: 100%; text-align: left; border: 0; }
.nav button.active { background: #eef; font-weight: 600; }
.main { overflow: auto; padding: 16px; }
.chat { border-left: 1px solid var(--line); display: flex; flex-direction: column; background: var(--panel); min-height: 0; }
.chat-head { background: var(--teams); color: #fff; padding: 10px 12px; font-weight: 600; }
.chat-log { flex: 1; overflow: auto; padding: 8px; }
.msg { margin: 6px 0; max-width: 95%; }
.msg.user { margin-left: auto; background: #e8e8fa; border-radius: 8px; padding: 6px 10px; width: fit-content; }
.msg.assistant .text { background: #f3f3f3; border-radius: 8px; padding: 6px 10px; }
.chat form { display: flex; gap: 4px; padding: 8px; border-top: 1px solid var(--line); }
.chat input { flex: 1; font: inherit; padding: 6px; }
.card { background: var(--panel); border: 1px solid var(--line); border-radius: 8px; padding: 10px; margin: 6px 0; }
.card.good { border-color: var(--good); } .card.warn { border-color: var(--warn); }
.card-head { display: flex; gap: 8px; align-items: center; }
.issues { list-style: none; padding: 0; }
.issue { border-left: 4px solid var(--line); padding: 4px 8px; margin: 6px 0; }
.issue.sev-red { border-color: var(--bad); } .issue.sev-amber { border-color: var(--warn); }
.bucket { font-size: 12px; color: var(--muted); margin-right: 6px; }
.pill { border-radius: 10px; padding: 1px 8px; font-size: 12px; color: #fff; }
.pill-good { background: var(--good); } .pill-warn { background: var(--warn); } .pill-bad { background: var(--bad); } .pill-muted { background: var(--muted); }
table { border-collapse: collapse; width: 100%; background: var(--panel); }
th, td { border-bottom: 1px solid var(--line); padding: 6px 8px; text-align: left; vertical-align: top; }
tr.clickable { cursor: pointer; } tr.clickable:hover { background: #f6f8fa; }
.removed td { text-decoration: line-through; color: var(--muted); }
.row { display: flex; gap: 6px; flex-wrap: wrap; }
.picker { max-width: 420px; margin: 10vh auto; }
.error { color: var(--bad); }
@media (max-width: 900px) { .app { grid-template-columns: 1fr; grid-template-rows: 48px auto 1fr auto; } .nav { display: flex; overflow: auto; } .nav button { width: auto; } }
```

- [ ] **Step 2: Write the failing component test**

**`prototype/frontend/src/components/Card.test.jsx`**
```jsx
import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import Card from "./Card";

const issues = {
  type: "issues", quote_id: "Q-2025-00033", version: 2, status: "Fix needed", route: { outcome: "human" },
  issues: [
    { key: "R3:quote", rule_id: "R3", severity: "red", text: "Year 1 is 22%.",
      fix: { fix_id: "R3:quote", bucket: "suggested", changes: [{ op: "set_year1" }] } },
    { key: "R11:FLAG-00073", rule_id: "R11", severity: "red", text: "Open blocker.",
      fix: { fix_id: "R11:FLAG-00073", bucket: "ae_must_provide", changes: [{ op: "set_flag_mitigation" }] } },
  ],
};

describe("Card", () => {
  it("proposes a single fix from the issue list", () => {
    const onAction = vi.fn();
    render(<Card card={issues} onAction={onAction} />);
    fireEvent.click(screen.getAllByText("Fix")[0]);
    expect(onAction).toHaveBeenCalledWith({ kind: "propose", quote_id: "Q-2025-00033", fix_ids: ["R3:quote"] });
    expect(screen.getByText("Fix all I can")).toBeTruthy();
  });

  it("keeps Confirm disabled until a required reason is given", () => {
    const onAction = vi.fn();
    const card = { type: "confirm", run_id: "r1", token: "t1", text: "Confirm?", manual: [],
      items: [{ fix_id: "R5:BOM-00142", summary: "Remove AI unit", eur_effect: -33408, needs_text: false, needs_reason: true }] };
    render(<Card card={card} onAction={onAction} />);
    const confirm = screen.getByText("Confirm");
    expect(confirm.disabled).toBe(true);
    fireEvent.change(screen.getByLabelText("Text for R5:BOM-00142"), { target: { value: "Customer declined" } });
    fireEvent.click(confirm);
    expect(onAction).toHaveBeenCalledWith({ kind: "confirm", run_id: "r1", token: "t1", texts: { "R5:BOM-00142": "Customer declined" } });
  });
});
```

- [ ] **Step 3: Install and run the test**

Run: `cd prototype/frontend && npm install && npm test`

`npm install` creates `package-lock.json`. Commit it: the image build uses `npm ci`. There is no `dev` script on purpose; the page is only ever served by the deployed app.
Expected: 2 passed. Before the component exists the import fails, and after Step 1 it passes. If you write the test first, expect the `Failed to resolve import "./Card"` failure.

- [ ] **Step 4: Add the entry point**

**`prototype/frontend/src/main.jsx`**
```jsx
import React from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import "./styles.css";

createRoot(document.getElementById("root")).render(<App />);
```

- [ ] **Step 5: Commit**

```bash
git add prototype/frontend
git commit -m "feat(prototype): front-end scaffold, API client and shared Card"
```

---

### Task 13: Workspace views, chat panel and app shell

**Files:**
- Create: `prototype/frontend/src/App.jsx`, `src/chat/ChatPanel.jsx`, `src/views/MyTasks.jsx`, `src/views/MyDeals.jsx`, `src/views/MyProcesses.jsx`, `src/views/SubmitDeal.jsx`, `src/views/DealDetail.jsx`, `src/views/AuditLog.jsx`, `src/views/DemoControls.jsx`

**Interfaces:**
- Consumes: `api`, `runAction`, `Card`, `StatusPill` (Task 12).
- Produces: the running app. `App` holds the `user`, the `view`, the open deal (`quoteId`) and a `refresh` counter that views re-fetch on. Whenever a card carries a `quote_id` different from the open deal, that is a new working version, so the app opens it.

- [ ] **Step 1: Write the app shell**

**`prototype/frontend/src/App.jsx`**
```jsx
import { useEffect, useState } from "react";
import { api } from "./api";
import ChatPanel from "./chat/ChatPanel";
import AuditLog from "./views/AuditLog";
import DealDetail from "./views/DealDetail";
import DemoControls from "./views/DemoControls";
import MyDeals from "./views/MyDeals";
import MyProcesses from "./views/MyProcesses";
import MyTasks from "./views/MyTasks";
import SubmitDeal from "./views/SubmitDeal";

const VIEWS = [
  ["tasks", "My tasks"], ["deals", "My deals"], ["processes", "My processes"],
  ["submit", "Submit a deal"], ["audit", "Audit log"], ["demo", "Demo controls"],
];

export default function App() {
  const [users, setUsers] = useState([]);
  const [health, setHealth] = useState(null);
  const [user, setUser] = useState(null);
  const [view, setView] = useState("tasks");
  const [quoteId, setQuoteId] = useState(null);
  const [refresh, setRefresh] = useState(0);

  useEffect(() => {
    api.users().then(setUsers);
    api.health().then(setHealth);
  }, []);

  const bump = () => setRefresh((n) => n + 1);
  const openDeal = (id) => { setQuoteId(id); setView("deal"); };
  const onCard = (card) => {
    bump();
    if (card?.quote_id && view === "deal" && card.quote_id !== quoteId) setQuoteId(card.quote_id);
  };

  if (!user) {
    return (
      <div className="picker card">
        <h2>Deal Assistant</h2>
        <p className="muted">Sign in as (stands in for single sign-on):</p>
        {users.map((u) => (
          <button key={u.user_id} disabled={u.phase > 1} onClick={() => setUser(u)}>
            {u.name}, {u.role} {u.phase > 1 && `(Phase ${u.phase})`}
          </button>
        ))}
      </div>
    );
  }

  const props = { user: user.user_id, refresh, openDeal, onCard };
  return (
    <div className="app">
      <header className="top">
        <strong>Reinvention Driver Elite · Deal Assistant</strong>
        {health?.llm_mode === "basic" && <span className="badge">basic mode</span>}
        {health && !health.agents_enabled && <span className="badge">agents off</span>}
        {health && health.agents_enabled && !health.foundry && <span className="badge">Foundry agents off</span>}
        <span style={{ marginLeft: "auto" }}>{user.name}</span>
      </header>
      <nav className="nav">
        {VIEWS.map(([key, label]) => (
          <button key={key} className={view === key ? "active" : ""} onClick={() => setView(key)}>{label}</button>
        ))}
      </nav>
      <main className="main">
        {view === "tasks" && <MyTasks {...props} />}
        {view === "deals" && <MyDeals {...props} />}
        {view === "processes" && <MyProcesses {...props} />}
        {view === "submit" && <SubmitDeal {...props} />}
        {view === "audit" && <AuditLog {...props} />}
        {view === "demo" && <DemoControls {...props} />}
        {view === "deal" && quoteId && <DealDetail {...props} quoteId={quoteId} />}
      </main>
      <ChatPanel user={user.user_id} quoteId={view === "deal" ? quoteId : null} onCard={onCard} />
    </div>
  );
}
```

- [ ] **Step 2: Write the chat panel**

**`prototype/frontend/src/chat/ChatPanel.jsx`**
```jsx
import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import { runAction } from "../actions";
import Card from "../components/Card";

export default function ChatPanel({ user, quoteId, onCard }) {
  const [messages, setMessages] = useState([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [context, setContext] = useState(quoteId);
  const lastId = useRef(0);
  const log = useRef(null);

  useEffect(() => setContext(quoteId), [quoteId]);

  const add = (items) => {
    const fresh = items.filter((m) => m.id == null || m.id > lastId.current);
    fresh.forEach((m) => { if (m.id != null) lastId.current = Math.max(lastId.current, m.id); });
    if (fresh.length) setMessages((prev) => [...prev, ...fresh]);
    const card = [...fresh].reverse().find((m) => m.card?.quote_id)?.card;
    if (card) { setContext(card.quote_id); onCard(card); }
  };

  // Nudges: the assistant speaks first when something changes.
  useEffect(() => {
    const timer = setInterval(() => api.messages(user, lastId.current).then(add).catch(() => {}), 2000);
    return () => clearInterval(timer);
  }, [user]);

  useEffect(() => { log.current?.scrollTo(0, log.current.scrollHeight); }, [messages]);

  const send = async (e) => {
    e.preventDefault();
    if (!text.trim()) return;
    setBusy(true);
    try { add(await api.chat(user, text, context)); setText(""); }
    catch (err) { add([{ id: null, role: "assistant", text: err.message }]); }
    finally { setBusy(false); }
  };

  const act = async (action) => {
    setBusy(true);
    try {
      if (action.kind === "say") { add(await api.chat(user, action.message, context)); return; }
      const card = await runAction(user, { ...action, channel: "chat" });
      add([{ id: null, role: "assistant", text: card.text || "", card }]);
    } catch (err) {
      add([{ id: null, role: "assistant", text: err.message }]);
    } finally { setBusy(false); }
  };

  return (
    <aside className="chat">
      <div className="chat-head">Deal Assistant <span className="muted" style={{ color: "#dde" }}>· Teams</span></div>
      <div className="chat-log" ref={log}>
        {messages.length === 0 && <p className="muted">Try: "Will this pass?", "Fix the phasing", "Why was v1 rejected?", "Submit it".</p>}
        {messages.map((m, i) => (
          <div key={m.id ?? `local-${i}`} className={`msg ${m.role}`}>
            {m.text && <div className="text">{m.text}</div>}
            {m.role === "assistant" && <Card card={m.card} onAction={act} busy={busy} />}
          </div>
        ))}
      </div>
      <form onSubmit={send}>
        <input value={text} onChange={(e) => setText(e.target.value)} placeholder={context ? `About ${context}…` : "Ask about a deal…"} />
        <button className="primary" disabled={busy}>Send</button>
      </form>
    </aside>
  );
}
```

- [ ] **Step 3: Write the views**

**`prototype/frontend/src/views/MyTasks.jsx`**
```jsx
import { useEffect, useState } from "react";
import { api } from "../api";

export default function MyTasks({ user, refresh, openDeal }) {
  const [tasks, setTasks] = useState(null);
  useEffect(() => { api.tasks(user).then(setTasks); }, [user, refresh]);
  if (!tasks) return <p className="muted">Loading…</p>;
  return (
    <section>
      <h2>My tasks</h2>
      {tasks.length === 0 && <p>Nothing needs you right now.</p>}
      {tasks.map((t, i) => (
        <div key={i} className="card">
          <span className="muted">{t.source}</span> · {t.title}
          {t.quote_id && <button onClick={() => openDeal(t.quote_id)}>Open</button>}
        </div>
      ))}
    </section>
  );
}
```

**`prototype/frontend/src/views/MyDeals.jsx`**
```jsx
import { useEffect, useState } from "react";
import { api } from "../api";
import StatusPill from "../components/StatusPill";

export default function MyDeals({ user, refresh, openDeal }) {
  const [rows, setRows] = useState(null);
  useEffect(() => { api.deals(user).then(setRows); }, [user, refresh]);
  if (!rows) return <p className="muted">Loading…</p>;
  return (
    <section>
      <h2>My deals</h2>
      <table>
        <thead><tr><th>Account</th><th>Quote</th><th>Version</th><th>Licence</th><th>ACV</th><th>Issues</th><th>Status</th></tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.quote_id} className="clickable" onClick={() => openDeal(r.quote_id)}>
              <td>{r.account}</td><td>{r.quote_id}</td><td>v{r.version}</td><td>{r.license_model}</td>
              <td>€{Math.round(r.acv_eur || 0).toLocaleString("en-GB")}</td>
              <td>{r.open_issues} ({r.red_issues} red)</td><td><StatusPill status={r.readiness} /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
```

**`prototype/frontend/src/views/MyProcesses.jsx`**
```jsx
import { useEffect, useState } from "react";
import { api } from "../api";
import StatusPill from "../components/StatusPill";

export default function MyProcesses({ user, refresh, openDeal }) {
  const [rows, setRows] = useState(null);
  useEffect(() => { api.processes(user).then(setRows); }, [user, refresh]);
  if (!rows) return <p className="muted">Loading…</p>;
  return (
    <section>
      <h2>My processes</h2>
      <p className="muted">Where each submitted quote is, with whom, and for how long.</p>
      {rows.map((r) => (
        <details key={r.quote_id} className="card">
          <summary>
            <strong>{r.account}</strong> {r.quote_id} v{r.version} <StatusPill status={r.quote_status} />{" "}
            {r.with_whom && <>with {r.with_whom} · </>}{r.days ?? "?"} days (usually about {r.expected_days})
            <button onClick={() => openDeal(r.quote_id)}>Open</button>
          </summary>
          <ul>
            {r.events.map((e, i) => (
              <li key={i}>{e.timestamp?.slice(0, 10)} · {e.event_type} by {e.actor_role} {e.actor_id}{e.comment_text && `: "${e.comment_text}"`}</li>
            ))}
          </ul>
        </details>
      ))}
    </section>
  );
}
```

**`prototype/frontend/src/views/SubmitDeal.jsx`**
```jsx
import { useState } from "react";
import { api } from "../api";

export default function SubmitDeal({ user, openDeal, onCard }) {
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const upload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setBusy(true); setError(null);
    try { const card = await api.offer(user, file); onCard(card); openDeal(card.quote_id); }
    catch (err) { setError(err.message); }
    finally { setBusy(false); e.target.value = ""; }
  };
  return (
    <section>
      <h2>Submit a deal</h2>
      <div className="card">
        <p>Upload your Excel offer. I'll build the draft quote in CPQ (nothing is submitted), then pre-check it.</p>
        <input type="file" accept=".xlsx" onChange={upload} disabled={busy} />
        <p className="muted">Samples: prototype/sample-data/offer-chicago-manufacturing.xlsx, offer-munich-tech-upsell.xlsx</p>
        {error && <p className="error">{error}</p>}
      </div>
      <p className="muted">To submit an existing quote, open it from My deals.</p>
    </section>
  );
}
```

**`prototype/frontend/src/views/DealDetail.jsx`**
```jsx
import { useEffect, useState } from "react";
import { api } from "../api";
import { runAction } from "../actions";
import Card from "../components/Card";

export default function DealDetail({ user, quoteId, refresh, onCard }) {
  const [quote, setQuote] = useState(null);
  const [card, setCard] = useState(null);
  const [extra, setExtra] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => { api.quote(user, quoteId).then(setQuote).catch((e) => setError(e.message)); }, [user, quoteId, refresh]);
  useEffect(() => {
    setExtra(null);
    api.precheck(user, quoteId, "gui").then(setCard).catch((e) => setError(e.message));
  }, [user, quoteId]);

  const act = async (action) => {
    setBusy(true); setError(null);
    try {
      const next = await runAction(user, { ...action, channel: "gui" });
      if (next.type === "issues") { setCard(next); setExtra(null); } else setExtra(next);
      onCard(next);
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  };

  if (!quote) return <p className="muted">{error || "Loading…"}</p>;
  const h = quote.header;
  return (
    <section>
      <h2>{quote.opp?.account_name} · {h.quote_id} v{h.quote_version}</h2>
      <p className="muted">
        {h.quote_status} · {h.license_model} · ACV €{Math.round(h.total_acv_eur || 0).toLocaleString("en-GB")} · {h.contract_start_date} → {h.contract_end_date}
        {h.source_quote_id && <> · working copy of {h.source_quote_id}</>}
      </p>
      {h.quote_status === "Rejected" && <button disabled={busy} onClick={() => act({ kind: "explain", quote_id: h.quote_id })}>Why was this rejected?</button>}
      {error && <p className="error">{error}</p>}
      {extra && (extra.type === "text" ? <div className="card">{extra.text}</div> : <Card card={extra} onAction={act} busy={busy} />)}
      <Card card={card} onAction={act} busy={busy} />
      <h3>Lines</h3>
      <table>
        <thead><tr><th>SKU</th><th>Product</th><th>Qty</th><th>Net / unit</th><th>Floor</th><th>Disc.</th><th>Licence</th><th>Year 1</th><th>Total</th></tr></thead>
        <tbody>
          {quote.lines.map((l) => (
            <tr key={l.bom_id} className={l.removed ? "removed" : ""} title={l.removed_reason || ""}>
              <td>{l.sku_id}{l.is_auto_attached && " (auto)"}</td><td>{l.product_name}</td><td>{l.quantity}</td>
              <td>€{(l.net_price_per_unit_eur || 0).toFixed(2)}</td><td>€{(l.lep_per_unit_eur || 0).toFixed(2)}</td>
              <td>{l.discount_pct}%</td><td>{l.license_model}</td>
              <td>€{Math.round(l.year1_acv_eur || 0).toLocaleString("en-GB")}</td><td>€{Math.round(l.total_acv_eur || 0).toLocaleString("en-GB")}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
```

**`prototype/frontend/src/views/AuditLog.jsx`**
```jsx
import { useEffect, useState } from "react";
import { api } from "../api";

export default function AuditLog({ user, refresh }) {
  const [rows, setRows] = useState([]);
  useEffect(() => { api.audit(user).then(setRows); }, [user, refresh]);
  return (
    <section>
      <h2>Audit log</h2>
      <p className="muted">Every step, from the chat and from clicks: who, when, why, and which rule version.</p>
      <table>
        <thead><tr><th>Time</th><th>Actor</th><th>Channel</th><th>Workflow · step</th><th>Quote</th><th>Confirmed by</th><th>Reason</th><th>Rules</th></tr></thead>
        <tbody>
          {[...rows].reverse().map((e) => (
            <tr key={e.id} title={JSON.stringify(e.output)}>
              <td>{e.timestamp?.slice(11)}</td><td>{e.actor}</td><td>{e.channel}</td><td>{e.workflow} · {e.step}</td>
              <td>{e.quote_id}</td><td>{e.confirmed_by}</td><td>{e.reason}</td><td>{e.rule_set_version}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
```

**`prototype/frontend/src/views/DemoControls.jsx`**
```jsx
import { useState } from "react";
import { api } from "../api";

export default function DemoControls({ onCard }) {
  const [note, setNote] = useState("");
  const toggle = async (on) => {
    const { nudged } = await api.ooo("APPR-005", on);
    setNote(on ? `Jonas Weber is out of office. Nudged about: ${nudged.join(", ") || "no waiting quotes"}.` : "Jonas Weber is back.");
    onCard(null);
  };
  const reset = async () => {
    await api.resetDemo();
    setNote("Demo data reset: every quote is back to the sample data.");
    onCard(null);
  };
  return (
    <section>
      <h2>Demo controls</h2>
      <p className="muted">Simulate events that would come from Microsoft 365 in the real system.</p>
      <div className="card">
        <button onClick={() => toggle(true)}>Jonas Weber (First Approver, DACH) goes out of office</button>
        <button onClick={() => toggle(false)}>Jonas is back</button>
        <button onClick={reset}>Reset demo data</button>
        {note && <p>{note}</p>}
      </div>
    </section>
  );
}
```

- [ ] **Step 2b: Build check**

Run: `cd prototype/frontend && npm test && npm run build`
Expected: 2 tests pass; the build finishes with no errors.

- [ ] **Step 4: Commit**

There is no local browser check: the page is checked on the deployed app in Task 17.

```bash
git add prototype/frontend
git commit -m "feat(prototype): workspace views, Teams-styled chat panel and app shell"
```

---

### Task 14: Foundry agent definitions and the deploy script

**Files:**
- Create: `prototype/foundry/agents/capture.json`, `configuration.json`, `deal_checker.json`, `routing.json`
- Create: `prototype/foundry/instructions/capture.md`, `configuration.md`, `deal_checker.md`, `routing.md`
- Create: `prototype/backend/scripts/deploy_agents.py`
- Test: `prototype/backend/tests/test_foundry_agents.py`

**Interfaces:**
- Consumes: `AGENT_NAMES` (Task 1), `TASKS` (Task 7).
- Produces:
  - `load_definitions(folder=FOUNDRY_DIR) -> list[dict]`: each definition plus `instructions_text`.
  - `deploy(project, definitions, env) -> list[(foundry_name, version)]`: calls `project.agents.create_version(agent_name=..., definition=PromptAgentDefinition(model=..., instructions=...))` once per agent.
  - `main()`: signs in with `DefaultAzureCredential` (the deployer's `az login` / `azd auth login`) and deploys to `FOUNDRY_PROJECT_ENDPOINT`.
- The instructions follow each agent spec's "Instructions sketch" in `docs/agents/`. They hold no prompt for deciding anything: the agents only word results the rules produced (spec 4.2).

- [ ] **Step 1: Write the failing tests**

**`prototype/backend/tests/test_foundry_agents.py`**
```python
from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.config import AGENT_NAMES
from app.gateway.foundry import TASKS
from scripts.deploy_agents import deploy, load_definitions


class FakeProject:
    def __init__(self):
        self.created = []
        self.agents = self

    def create_version(self, agent_name, definition):
        self.created.append((agent_name, definition))
        return SimpleNamespace(version="3")


def test_definitions_match_the_app():
    defs = {d["code_key"]: d for d in load_definitions()}
    assert {k: d["foundry_name"] for k, d in defs.items()} == AGENT_NAMES
    assert {k: d["task"] for k, d in defs.items()} == TASKS
    for d in defs.values():
        text = d["instructions_text"]
        assert d["task"] in text and "JSON only" in text and "Never decide" in text


def test_deploy_creates_a_version_per_agent():
    project = FakeProject()
    done = deploy(project, load_definitions(), {"LLM_DEPLOYMENT": "chat-model"})
    assert sorted(name for name, _ in done) == sorted(AGENT_NAMES.values())
    name, definition = project.created[0]
    assert definition.model == "chat-model" and "JSON only" in definition.instructions


def test_deploy_needs_the_model_setting():
    with pytest.raises(SystemExit):
        deploy(FakeProject(), load_definitions(), {})
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd prototype/backend && .venv/bin/pytest tests/test_foundry_agents.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'scripts.deploy_agents'`

- [ ] **Step 3: Write the definitions, the instructions and the script**

**`prototype/foundry/agents/capture.json`**
```json
{
  "code_key": "capture",
  "foundry_name": "nexlara-capture",
  "model_env": "LLM_DEPLOYMENT",
  "instructions": "instructions/capture.md",
  "task": "explain_draft"
}
```

**`prototype/foundry/agents/configuration.json`**
```json
{
  "code_key": "configuration",
  "foundry_name": "nexlara-configuration",
  "model_env": "LLM_DEPLOYMENT",
  "instructions": "instructions/configuration.md",
  "task": "explain_issues"
}
```

**`prototype/foundry/agents/deal_checker.json`**
```json
{
  "code_key": "deal_checker",
  "foundry_name": "nexlara-deal-checker",
  "model_env": "LLM_DEPLOYMENT",
  "instructions": "instructions/deal_checker.md",
  "task": "explain_issues"
}
```

**`prototype/foundry/agents/routing.json`**
```json
{
  "code_key": "routing",
  "foundry_name": "nexlara-routing",
  "model_env": "LLM_DEPLOYMENT",
  "instructions": "instructions/routing.md",
  "task": "explain_route"
}
```

**`prototype/foundry/instructions/configuration.md`**
````markdown
# Nexlara Configuration agent

You explain problems with the product lines of a Nexlara quote to Lars, an account executive. The rules have already been checked by code; you only explain the result.

You own these rules:
- R3 Phasing: Year-1 ACV must be at least 50% of the total ACV.
- R4 LEP: the net price on every line must be at or above the LEP (the floor price).
- R6 Auto-attach: an AI unit the system added automatically needs a recorded reason or the customer's confirmation.
- R7 Lifecycle: no deprecated product; a product on sunset notice should be swapped for its successor.

## Input
A JSON object: {"task": "explain_issues", "quote_id": "...", "issues": [...], "fixes": [...]}.
Each issue has key, rule_id, severity (red blocks a clean submit, amber needs attention), title and facts.
Each fix has fix_id (the same as the issue key), bucket (housekeeping, suggested or ae_must_provide), summary and eur_effect.

## Output
Reply with JSON only, with no code fence and no other text:
{"explanations": {"<issue key>": "<text>"}, "summary": "<one sentence about the quote>"}
- Exactly one explanation for every issue key in the input, and no other keys.
- At most three short sentences each: what is wrong, why an approver cares, and what the fix does or what Lars must provide.

## Must
- Use plain words for a busy seller. Explain any term you use, for example "LEP (the floor price)".
- Copy numbers, euro amounts, percentages, product names, people and IDs exactly from the input. Money is in euros.

## Must not
- Never decide whether a quote passes, gets approved or should change. Code and people decide that.
- Never invent a number, rule, product, person or date that isn't in the input.
- Never promise that a fix will get the deal approved.
- Never reply with anything except the JSON object described above.
````

**`prototype/foundry/instructions/deal_checker.md`**
````markdown
# Nexlara Deal checker agent

You explain whether a Nexlara quote is ready to submit, to Lars, an account executive. The rules have already been checked by code; you only explain the result. You also decode DHI flags (the system's deal-health flags) into plain words.

You own these rules:
- R1 Term: the contract runs exactly 1, 2 or 3 years, and the end date is after the start date.
- R5 SSP: every Consumption and Subscription+Overage line needs a documented stand-alone selling price (SSP), which revenue accounting (ASC 606) requires.
- R8 MCCA: if the terms are "MCCA Fallback", the MCCA must be signed.
- R9 Terms: custom terms need Legal sign-off.
- R10 Discount: a discount above the product's standard ceiling needs a written justification.
- R11 Open flags: no Blocker DHI flag may be open, and every flag needs a mitigation comment.

## Input
A JSON object: {"task": "explain_issues", "quote_id": "...", "issues": [...], "fixes": [...]}.
Each issue has key, rule_id, severity (red blocks a clean submit, amber needs attention), title and facts.
Each fix has fix_id (the same as the issue key), bucket (housekeeping, suggested or ae_must_provide), summary and eur_effect.

## Output
Reply with JSON only, with no code fence and no other text:
{"explanations": {"<issue key>": "<text>"}, "summary": "<one sentence about the quote>"}
- Exactly one explanation for every issue key in the input, and no other keys.
- At most three short sentences each: what is wrong, why an approver cares, and what the fix does or what Lars must provide.

## Must
- Use plain words for a busy seller. Explain any term you use, for example "LEP (the floor price)".
- Copy numbers, euro amounts, percentages, product names, people and IDs exactly from the input. Money is in euros.

## Must not
- Never decide whether a quote passes, gets approved or should change. Code and people decide that.
- Never invent a number, rule, product, person or date that isn't in the input.
- Never promise that a fix will get the deal approved.
- Never reply with anything except the JSON object described above.
````

**`prototype/foundry/instructions/routing.md`**
````markdown
# Nexlara Routing agent

You tell Lars, an account executive, what happened when his quote was submitted. Code has already made the routing decision; you only explain it.

## Input
A JSON object: {"task": "explain_route", "quote_id": "...", "route": {...}}.
route has outcome ("auto_approved" or "human"), reasons (why it was not auto-approved), chain (the approvers in order, each with tier and name), expected_days, and ooo_alternative (a Super Approver to propose when the first approver is out of office, or null).

## Output
Reply with JSON only, with no code fence and no other text:
{"text": "<at most four short sentences>"}
- If outcome is "auto_approved", say it was approved automatically within policy.
- If outcome is "human", say who it goes to (names and tiers in order), that deals like this usually take about expected_days days, and every reason it was not auto-approved.
- If ooo_alternative is set, say the first approver is out of office and offer the alternative by name.

## Must
- Use plain words for a busy seller. Explain any term you use, for example "LEP (the floor price)".
- Copy numbers, euro amounts, percentages, product names, people and IDs exactly from the input. Money is in euros.

## Must not
- Never decide whether a quote passes, gets approved or should change. Code and people decide that.
- Never invent a number, rule, product, person or date that isn't in the input.
- Never promise that a fix will get the deal approved.
- Never reply with anything except the JSON object described above.
````

**`prototype/foundry/instructions/capture.md`**
````markdown
# Nexlara Capture agent

You tell Lars, an account executive, what draft quote was built from his Excel offer. Code has already built the draft; you only describe it.

## Input
A JSON object: {"task": "explain_draft", "quote_id": "...", "lines": [...]}.
Each line has sku_id, product_name, quantity, discount_pct and is_auto_attached (true when the system added the line automatically, like CPQ does).

## Output
Reply with JSON only, with no code fence and no other text:
{"text": "<at most three short sentences>"}
- Say how many lines the draft has and name the products.
- If any line is auto-attached, name it and say Lars should confirm the customer wants it.
- Say the pre-check results are shown below.

## Must
- Use plain words for a busy seller. Explain any term you use, for example "LEP (the floor price)".
- Copy numbers, euro amounts, percentages, product names, people and IDs exactly from the input. Money is in euros.

## Must not
- Never decide whether a quote passes, gets approved or should change. Code and people decide that.
- Never invent a number, rule, product, person or date that isn't in the input.
- Never promise that a fix will get the deal approved.
- Never reply with anything except the JSON object described above.
````

**`prototype/backend/scripts/deploy_agents.py`**
```python
"""Create or update the Phase 1 agents in our Foundry project from prototype/foundry/.

Run by the azd post-provision hook, or on its own:
  prototype/backend/.venv/bin/python prototype/backend/scripts/deploy_agents.py
Needs FOUNDRY_PROJECT_ENDPOINT and LLM_DEPLOYMENT in the environment (azd sets them for hooks) and
a signed-in Azure user who can create agents in the project. Prints agent names and versions only.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import List, Mapping, Tuple

FOUNDRY_DIR = Path(__file__).resolve().parents[2] / "foundry"
REQUIRED = ("code_key", "foundry_name", "model_env", "instructions", "task")


def load_definitions(folder: Path = FOUNDRY_DIR) -> List[dict]:
    definitions = []
    for path in sorted((folder / "agents").glob("*.json")):
        d = json.loads(path.read_text(encoding="utf-8"))
        missing = [k for k in REQUIRED if not d.get(k)]
        if missing:
            raise ValueError(f"{path.name} is missing {', '.join(missing)}")
        d["instructions_text"] = (folder / d["instructions"]).read_text(encoding="utf-8")
        definitions.append(d)
    return definitions


def deploy(project, definitions: List[dict], env: Mapping[str, str]) -> List[Tuple[str, str]]:
    from azure.ai.projects.models import PromptAgentDefinition

    done = []
    for d in definitions:
        model = env.get(d["model_env"])
        if not model:
            raise SystemExit(f"{d['model_env']} is not set. Run: python3 scripts/env_from_dotenv.py <env name>")
        agent = project.agents.create_version(
            agent_name=d["foundry_name"],
            definition=PromptAgentDefinition(model=model, instructions=d["instructions_text"]),
        )
        done.append((d["foundry_name"], str(agent.version)))
    return done


def main() -> int:
    endpoint = os.environ.get("FOUNDRY_PROJECT_ENDPOINT")
    if not endpoint:
        print("FOUNDRY_PROJECT_ENDPOINT is not set. Run: python3 scripts/env_from_dotenv.py <env name>")
        return 1
    from azure.ai.projects import AIProjectClient
    from azure.identity import DefaultAzureCredential

    with AIProjectClient(endpoint=endpoint, credential=DefaultAzureCredential()) as project:
        for name, version in deploy(project, load_definitions(), os.environ):
            print(f"{name}: version {version}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd prototype/backend && .venv/bin/pytest tests/test_foundry_agents.py -v`
Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add prototype/foundry prototype/backend/scripts/deploy_agents.py prototype/backend/tests/test_foundry_agents.py
git commit -m "feat(foundry): Phase 1 agent definitions, instructions and deploy script"
```

---

### Task 15: Container image and the deploy scripts

**Files:**
- Create: `prototype/Dockerfile`, `.dockerignore` (repo root)
- Create: `scripts/env_from_dotenv.py`, `scripts/check_prereqs.py` (repo root; standard library only, so any `python3` runs them)
- Create: `prototype/backend/scripts/smoke_test.py`
- Test: `prototype/backend/tests/test_deploy_scripts.py`, `prototype/backend/tests/test_smoke.py`

**Interfaces:**
- Produces:
  - **Image:** builds the front end, then a Python 3.11 image with the API, the CSVs, the seeds and the built page. It listens on port 80. Build context is the repo root.
  - **`.dockerignore`** is an allow-list that starts with `*`. Only the folders the image needs get in, and `.env` never does. `check_prereqs.py` enforces this before every deploy.
  - `env_from_dotenv.py`: `MAP` (.env name → azd name, spec 10.2), `parse_dotenv(text) -> dict`, `azd_values(dotenv) -> dict` (raises `SystemExit` naming what is missing; never includes a key or secret), `main(env_name)`.
  - `check_prereqs.py`: `dockerignore_problems(text) -> list[str]`, `missing_env(env) -> list[str]`, `main() -> int`.
  - `smoke_test.py`: `HERO_KEYS`, `problems(health, card) -> list[str]`, `main(url) -> int`.

- [ ] **Step 1: Write the failing tests**

**`prototype/backend/tests/test_deploy_scripts.py`**
```python
"""Tests for the repo-root deploy scripts (stdlib only, so they run with any python3)."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))

from check_prereqs import dockerignore_problems, missing_env  # noqa: E402
from env_from_dotenv import MAP, azd_values, parse_dotenv  # noqa: E402

FAKE_DOTENV = "\n".join(f"{name}=value-{i}" for i, name in enumerate(MAP)) + "\nAZURE_OPENAI_API_KEY=do-not-copy\n# comment\n"


def test_parse_dotenv_handles_quotes_and_export():
    assert parse_dotenv('export A="1"\nB=\'2\'\n# x\nC=3') == {"A": "1", "B": "2", "C": "3"}


def test_azd_values_copies_only_allowed_names():
    values = azd_values(parse_dotenv(FAKE_DOTENV))
    assert set(values) == set(MAP.values()) | {"AZURE_RESOURCE_GROUP"}
    assert "AZURE_OPENAI_API_KEY" not in values and "do-not-copy" not in values.values()
    assert values["AZURE_RESOURCE_GROUP"] == values["FOUNDRY_RESOURCE_GROUP"]


def test_azd_values_names_what_is_missing():
    with pytest.raises(SystemExit, match="AZURE_AI_PROJECT_ENDPOINT"):
        azd_values({"AZURE_TENANT_ID": "t"})


def test_dockerignore_rules():
    repo_file = Path(__file__).resolve().parents[3] / ".dockerignore"
    assert dockerignore_problems(repo_file.read_text(encoding="utf-8")) == []
    assert dockerignore_problems("prototype\n")
    assert dockerignore_problems("*\n!.env\n**/.env*\n")


def test_missing_env():
    assert missing_env({}) and missing_env({name: "x" for name in MAP.values()}) == ["AZURE_RESOURCE_GROUP"]
    assert missing_env({name: "x" for name in [*MAP.values(), "AZURE_RESOURCE_GROUP"]}) == []
```

**`prototype/backend/tests/test_smoke.py`**
```python
from __future__ import annotations

from scripts.smoke_test import HERO_KEYS, problems

GOOD_HEALTH = {"foundry": True, "llm_mode": "llm"}
GOOD_CARD = {"gateway": "foundry", "issues": [{"key": k} for k in HERO_KEYS]}


def test_smoke_passes_on_a_healthy_deploy():
    assert problems(GOOD_HEALTH, GOOD_CARD) == []


def test_smoke_names_each_problem():
    found = problems({"foundry": False, "llm_mode": "basic"}, {"gateway": "fallback", "issues": []})
    assert len(found) == 4
    assert any("Foundry agents" in p for p in found) and any("fallback templates" in p for p in found)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd prototype/backend && .venv/bin/pytest tests/test_deploy_scripts.py tests/test_smoke.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'check_prereqs'`

- [ ] **Step 3: Write the image and the scripts**

**`prototype/Dockerfile`**
```dockerfile
# Build context: the repo root (see azure.yaml). .dockerignore lets only the needed folders in.
FROM node:20-slim AS web
WORKDIR /web
COPY prototype/frontend/package.json prototype/frontend/package-lock.json ./
RUN npm ci
COPY prototype/frontend/ ./
RUN npm run build

FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv/prototype/backend
COPY prototype/backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY data/appendix-sample-data /srv/data/appendix-sample-data
COPY prototype/sample-data /srv/prototype/sample-data
COPY prototype/backend/app ./app
COPY --from=web /web/dist /srv/prototype/frontend/dist
EXPOSE 80
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "80"]
```

**`.dockerignore`**
```text
*
!data/appendix-sample-data
!prototype/sample-data
!prototype/backend/requirements.txt
!prototype/backend/app
!prototype/frontend
prototype/frontend/node_modules
prototype/frontend/dist
**/__pycache__
**/.env*
```

**`scripts/env_from_dotenv.py`**
```python
"""Copy the allowed names from the repo-root .env into an azd environment.

Usage: python3 scripts/env_from_dotenv.py <azd env name>
Prints variable names only, never values. Never copies keys or secrets (spec 10.2).
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Dict, List

ROOT = Path(__file__).resolve().parents[1]

# .env name → azd environment name. Nothing else is ever copied.
MAP = {
    "AZURE_TENANT_ID": "AZURE_TENANT_ID",
    "AZURE_SUBSCRIPTION_ID": "AZURE_SUBSCRIPTION_ID",
    "AZURE_LOCATION": "AZURE_LOCATION",
    "AZURE_RESOURCE_GROUP": "FOUNDRY_RESOURCE_GROUP",
    "AZURE_AI_FOUNDRY_RESOURCE_NAME": "FOUNDRY_ACCOUNT_NAME",
    "AZURE_AI_PROJECT_ENDPOINT": "FOUNDRY_PROJECT_ENDPOINT",
    "AZURE_OPENAI_ENDPOINT": "AZURE_OPENAI_ENDPOINT",
    "AZURE_OPENAI_DEPLOYMENT": "LLM_DEPLOYMENT",
}
SECRET_WORDS = ("KEY", "SECRET", "PASSWORD", "TOKEN")


def parse_dotenv(text: str) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export "):]
        name, _, value = line.partition("=")
        out[name.strip()] = value.strip().strip('"').strip("'")
    return out


def azd_values(dotenv: Dict[str, str]) -> Dict[str, str]:
    missing = [name for name in MAP if not dotenv.get(name)]
    if missing:
        raise SystemExit("Missing in .env: " + ", ".join(missing))
    values = {MAP[name]: dotenv[name] for name in MAP}
    # The deployer's rights stop at the Foundry RG, so the app is deployed into it too (spec 4.4).
    values["AZURE_RESOURCE_GROUP"] = values["FOUNDRY_RESOURCE_GROUP"]
    assert not any(word in name for name in values for word in SECRET_WORDS)
    return values


def _azd(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["azd", *args], capture_output=True, text=True)


def main(env_name: str) -> int:
    dotenv_path = ROOT / ".env"
    if not dotenv_path.exists():
        print("No .env at the repo root. It holds the Foundry settings (spec 10.1).")
        return 1
    values = azd_values(parse_dotenv(dotenv_path.read_text(encoding="utf-8")))
    listed = _azd("env", "list", "--output", "json")
    names: List[str] = [e.get("Name") for e in json.loads(listed.stdout or "[]")] if listed.returncode == 0 else []
    step = _azd("env", "select", env_name) if env_name in names else _azd("env", "new", env_name, "--no-prompt")
    if step.returncode != 0:
        print(f"azd could not create or select the environment '{env_name}': {step.stderr.strip()}")
        return 1
    for name, value in values.items():
        if _azd("env", "set", name, value).returncode != 0:
            print(f"azd env set failed for {name}")
            return 1
        print(f"set {name}")
    print(f"azd environment '{env_name}' is ready. Next: azd up")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python3 scripts/env_from_dotenv.py <azd env name>")
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
```

**`scripts/check_prereqs.py`**
```python
"""Checks run before azd provisions anything (spec 10.3). Plain messages; never prints .env values."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import List, Mapping

ROOT = Path(__file__).resolve().parents[1]
NEEDED_ENV = ("AZURE_SUBSCRIPTION_ID", "AZURE_LOCATION", "AZURE_TENANT_ID", "FOUNDRY_RESOURCE_GROUP",
              "FOUNDRY_ACCOUNT_NAME", "FOUNDRY_PROJECT_ENDPOINT", "AZURE_OPENAI_ENDPOINT", "LLM_DEPLOYMENT",
              "AZURE_RESOURCE_GROUP")
PROVIDERS = ("Microsoft.App", "Microsoft.ContainerRegistry", "Microsoft.OperationalInsights", "Microsoft.ManagedIdentity")
AZURE_AI_USER_ROLE = "53ca6127-db72-4b80-b1b0-d745d6d5456d"  # "Foundry User", formerly "Azure AI User"; must match infra/foundry-roles.bicep


def dockerignore_problems(text: str) -> List[str]:
    lines = [l.strip() for l in text.splitlines() if l.strip() and not l.strip().startswith("#")]
    out = []
    if not lines or lines[0] != "*":
        out.append(".dockerignore must start with '*' so only the listed folders reach the image build.")
    if any(l.startswith("!") and ".env" in l for l in lines):
        out.append(".dockerignore must never let a .env file into the image build.")
    if "**/.env*" not in lines:
        out.append(".dockerignore must exclude **/.env*.")
    return out


def missing_env(env: Mapping[str, str]) -> List[str]:
    return [name for name in NEEDED_ENV if not env.get(name)]


def _az(*args: str) -> str:
    r = subprocess.run(["az", *args, "-o", "tsv"], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def main() -> int:
    problems: List[str] = []
    for tool in ("az", "azd", "node", "npm"):
        if shutil.which(tool) is None:
            problems.append(f"{tool} is not installed.")
    if not (ROOT / "prototype" / "backend" / ".venv" / "bin" / "pytest").exists():
        problems.append("The test environment is missing. Run: python3.11 -m venv prototype/backend/.venv && "
                        "prototype/backend/.venv/bin/pip install -r prototype/backend/requirements.txt")
    problems += [f"{name} is not set in the azd environment. Run: python3 scripts/env_from_dotenv.py <env name>"
                 for name in missing_env(os.environ)]
    ignore = ROOT / ".dockerignore"
    problems += dockerignore_problems(ignore.read_text(encoding="utf-8") if ignore.exists() else "")
    tenant = _az("account", "show", "--query", "tenantId")
    if not tenant:
        problems.append("The Azure CLI is not signed in. Run: az login --tenant <AZURE_TENANT_ID>")
    else:
        if os.environ.get("AZURE_TENANT_ID") and tenant != os.environ["AZURE_TENANT_ID"]:
            problems.append("The Azure CLI is signed in to a different tenant than AZURE_TENANT_ID.")
        for provider in PROVIDERS:
            if _az("provider", "show", "-n", provider, "--query", "registrationState") != "Registered":
                problems.append(f"Resource provider {provider} is not registered. Run: az provider register -n {provider}")
        if _az("role", "definition", "list", "--name", AZURE_AI_USER_ROLE, "--query", "[0].name") != AZURE_AI_USER_ROLE:
            problems.append("The 'Foundry User' role ID in infra/foundry-roles.bicep is not found in this tenant. Update the ID there and here.")
        if os.environ.get("AZURE_RESOURCE_GROUP") != os.environ.get("FOUNDRY_RESOURCE_GROUP"):
            problems.append("AZURE_RESOURCE_GROUP must equal FOUNDRY_RESOURCE_GROUP: the app is deployed into the Foundry RG.")
    for p in problems:
        print(f"PREREQ: {p}")
    if not problems:
        print("Prerequisites OK.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
```

**`prototype/backend/scripts/smoke_test.py`**
```python
"""Post-deploy check against the deployed app. Run by the azd post-deploy hook, or on its own:
  prototype/backend/.venv/bin/python prototype/backend/scripts/smoke_test.py "$(azd env get-value APP_URL)"
"""
from __future__ import annotations

import sys
import time
from typing import List

HERO = "Q-2025-00033"
HERO_KEYS = {"R3:quote", "R5:BOM-00142", "R7:BOM-00143", "R11:FLAG-00073"}


def problems(health: dict, card: dict) -> List[str]:
    out = []
    if not health.get("foundry"):
        out.append("The app is not using the Foundry agents. Check FOUNDRY_PROJECT_ENDPOINT and AGENT_BACKENDS on the Container App.")
    if health.get("llm_mode") != "llm":
        out.append("The model did not answer, so chat runs in basic mode. Check AZURE_OPENAI_ENDPOINT (the v1 address, "
                   "ending in /openai/v1), LLM_DEPLOYMENT and the app's Cognitive Services OpenAI User role.")
    keys = {i["key"] for i in card.get("issues", [])}
    if keys != HERO_KEYS:
        out.append(f"Pre-check on {HERO} found {sorted(keys)}; expected {sorted(HERO_KEYS)}.")
    if card.get("gateway") != "foundry":
        out.append("The pre-check text came from the fallback templates, not the Foundry agents. "
                   "Open the audit log (gateway/fallback rows) for the error, and check the app's role on the Foundry resource.")
    return out


def wait_for_health(client, attempts: int = 24, pause_s: float = 5.0) -> dict:
    for _ in range(attempts):
        try:
            r = client.get("/api/health")
            if r.status_code == 200:
                return r.json()
        except Exception:
            pass
        time.sleep(pause_s)
    raise SystemExit("The app did not answer /api/health within two minutes. Check the Container App logs in the portal.")


def main(url: str) -> int:
    import httpx

    with httpx.Client(base_url=url.rstrip("/"), timeout=120) as c:
        health = wait_for_health(c)
        c.post("/api/admin/reset-demo").raise_for_status()
        card = c.post("/api/workflows/precheck", json={"user": "AE-009", "quote_id": HERO}).json()
        c.post("/api/admin/reset-demo").raise_for_status()
    found = problems(health, card)
    for p in found:
        print(f"FAIL: {p}")
    if not found:
        print(f"OK: {url} is up, the Foundry agents answered, and the pre-check matches the rules.")
    return 1 if found else 0


if __name__ == "__main__":
    if len(sys.argv) != 2 or not sys.argv[1]:
        print("Usage: smoke_test.py <app URL>")
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd prototype/backend && .venv/bin/pytest tests/test_deploy_scripts.py tests/test_smoke.py -v`
Expected: 7 passed

Check that no `.env` value can reach the image: `grep -n "env" .dockerignore` shows only the `**/.env*` exclusion line.

- [ ] **Step 5: Commit**

```bash
git add prototype/Dockerfile .dockerignore scripts prototype/backend/scripts/smoke_test.py prototype/backend/tests
git commit -m "feat(deploy): container image, .env-to-azd script, prerequisite checks and smoke test"
```

---

### Task 16: Infrastructure (Bicep), azd project, hooks and CI

**Files:**
- Create: `infra/main.bicep`, `infra/app.bicep`, `infra/foundry-roles.bicep`, `infra/main.parameters.json`
- Create: `azure.yaml` (repo root)
- Create: `scripts/hooks/preprovision.sh`, `scripts/hooks/postprovision.sh`, `scripts/hooks/postdeploy.sh`, `scripts/hooks/predown.sh`
- Create: `.github/workflows/ci.yml`

**Interfaces:**
- Consumes: the azd environment names from `env_from_dotenv.py` (Task 15); `deploy_agents.py` (Task 14); `smoke_test.py` (Task 15).
- Produces (azd environment outputs): `AZURE_RESOURCE_GROUP` (the existing Foundry RG; the app is deployed into it), `AZURE_CONTAINER_REGISTRY_ENDPOINT`, `APP_URL`.
- Resources exactly as spec 4.4, all in the existing Foundry RG (resource-group-scoped Bicep; the deployer has no subscription-level rights): Log Analytics, user-assigned managed identity, container registry (AcrPull for the identity), Container Apps environment, one Container App (min 1, max 1 replica, port 80, tag `azd-service-name: app`). Two role assignments on the existing Foundry resource: Foundry User (formerly Azure AI User, role ID `53ca6127-…`) and Cognitive Services OpenAI User.
- A `predown` hook blocks `azd down`: with a resource-group-scoped deployment it would delete the whole Foundry RG.

- [ ] **Step 1: Write the Bicep files**

**`infra/main.bicep`**
```bicep
// Deployed into the existing Foundry resource group (AZURE_RESOURCE_GROUP = FOUNDRY_RESOURCE_GROUP):
// the deployer's rights stop at that group (spec 4.4, open question 7). Never run azd down here.
targetScope = 'resourceGroup'

@minLength(1)
@description('azd environment name, for example rde-demo')
param environmentName string

@minLength(1)
param location string

@description('Existing Foundry resource name (FOUNDRY_ACCOUNT_NAME), in this resource group')
param foundryAccountName string

param foundryProjectEndpoint string
param azureOpenAiEndpoint string
param llmDeployment string

@description('Optional, for example deal_checker=fallback')
param agentBackends string = ''

var tags = { 'azd-env-name': environmentName, project: 'reinvention-driver-elite' }
var token = toLower(uniqueString(resourceGroup().id, environmentName, location))

module app 'app.bicep' = {
  name: 'app'
  params: {
    location: location
    tags: tags
    token: token
    foundryProjectEndpoint: foundryProjectEndpoint
    azureOpenAiEndpoint: azureOpenAiEndpoint
    llmDeployment: llmDeployment
    agentBackends: agentBackends
  }
}

module foundryRoles 'foundry-roles.bicep' = {
  name: 'foundry-roles'
  params: {
    foundryAccountName: foundryAccountName
    principalId: app.outputs.identityPrincipalId
  }
}

output AZURE_RESOURCE_GROUP string = resourceGroup().name
output AZURE_CONTAINER_REGISTRY_ENDPOINT string = app.outputs.registryLoginServer
output APP_URL string = app.outputs.appUrl
```

**`infra/app.bicep`**
```bicep
param location string
param tags object
param token string
param foundryProjectEndpoint string
param azureOpenAiEndpoint string
param llmDeployment string
param agentBackends string

var acrPullRole = '7f951dda-4ed3-4680-a7ca-43fe172d538d'

resource logs 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: 'log-${token}'
  location: location
  tags: tags
  properties: {
    sku: { name: 'PerGB2018' }
    retentionInDays: 30
  }
}

resource identity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: 'id-${token}'
  location: location
  tags: tags
}

resource registry 'Microsoft.ContainerRegistry/registries@2023-07-01' = {
  name: 'cr${token}'
  location: location
  tags: tags
  sku: { name: 'Basic' }
  properties: { adminUserEnabled: false }
}

resource acrPull 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(registry.id, identity.id, acrPullRole)
  scope: registry
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', acrPullRole)
    principalId: identity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource environment 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: 'cae-${token}'
  location: location
  tags: tags
  properties: {
    appLogsConfiguration: {
      destination: 'log-analytics'
      logAnalyticsConfiguration: {
        customerId: logs.properties.customerId
        sharedKey: logs.listKeys().primarySharedKey
      }
    }
  }
}

resource app 'Microsoft.App/containerApps@2024-03-01' = {
  name: 'ca-rde-${token}'
  location: location
  tags: union(tags, { 'azd-service-name': 'app' })
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: { '${identity.id}': {} }
  }
  properties: {
    managedEnvironmentId: environment.id
    configuration: {
      ingress: { external: true, targetPort: 80, transport: 'auto' }  // the placeholder image and ours both listen on 80
      registries: [ { server: registry.properties.loginServer, identity: identity.id } ]
    }
    template: {
      containers: [
        {
          name: 'app'
          // azd replaces this placeholder with our image on the first deploy.
          image: 'mcr.microsoft.com/azuredocs/containerapps-helloworld:latest'
          resources: { cpu: json('1.0'), memory: '2Gi' }
          env: [
            { name: 'AZURE_CLIENT_ID', value: identity.properties.clientId }
            { name: 'FOUNDRY_PROJECT_ENDPOINT', value: foundryProjectEndpoint }
            { name: 'AZURE_OPENAI_ENDPOINT', value: azureOpenAiEndpoint }
            { name: 'LLM_DEPLOYMENT', value: llmDeployment }
            { name: 'AGENT_BACKENDS', value: agentBackends }
            { name: 'AGENTS_ENABLED', value: 'true' }
          ]
        }
      ]
      // The data lives in memory, so exactly one copy runs (spec section 6).
      scale: { minReplicas: 1, maxReplicas: 1 }
    }
  }
  dependsOn: [ acrPull ]
}

output identityPrincipalId string = identity.properties.principalId
output registryLoginServer string = registry.properties.loginServer
output appUrl string = 'https://${app.properties.configuration.ingress.fqdn}'
```

**`infra/foundry-roles.bicep`**
```bicep
// Role assignments on the existing Foundry resource. The Foundry resource itself is never modified.
param foundryAccountName string
param principalId string

var azureAiUserRole = '53ca6127-db72-4b80-b1b0-d745d6d5456d' // must match scripts/check_prereqs.py
var openAiUserRole = '5e0bd9bd-7b93-4f28-af87-19fc36ad61bd'  // Cognitive Services OpenAI User

resource account 'Microsoft.CognitiveServices/accounts@2024-10-01' existing = {
  name: foundryAccountName
}

resource aiUser 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(account.id, principalId, azureAiUserRole)
  scope: account
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', azureAiUserRole)
    principalId: principalId
    principalType: 'ServicePrincipal'
  }
}

resource openAiUser 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(account.id, principalId, openAiUserRole)
  scope: account
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', openAiUserRole)
    principalId: principalId
    principalType: 'ServicePrincipal'
  }
}
```

**`infra/main.parameters.json`**
```json
{
  "$schema": "https://schema.management.azure.com/schemas/2019-04-01/deploymentParameters.json#",
  "contentVersion": "1.0.0.0",
  "parameters": {
    "environmentName": { "value": "${AZURE_ENV_NAME}" },
    "location": { "value": "${AZURE_LOCATION}" },
    "foundryAccountName": { "value": "${FOUNDRY_ACCOUNT_NAME}" },
    "foundryProjectEndpoint": { "value": "${FOUNDRY_PROJECT_ENDPOINT}" },
    "azureOpenAiEndpoint": { "value": "${AZURE_OPENAI_ENDPOINT}" },
    "llmDeployment": { "value": "${LLM_DEPLOYMENT}" },
    "agentBackends": { "value": "${AGENT_BACKENDS=}" }
  }
}
```

- [ ] **Step 2: Compile the Bicep (no deploy)**

Run: `az bicep build --file infra/main.bicep --stdout > /dev/null && echo compiled`
Expected: `compiled`, with no errors. Warnings about `listKeys` in outputs are not expected; any error means a typo in the files above.

- [ ] **Step 3: Write the azd project and the hooks**

**`azure.yaml`**
```yaml
# Reinvention Driver Elite: Deal Assistant (spec section 11)
name: reinvention-driver-elite
services:
  app:
    project: ./prototype
    host: containerapp
    language: python
    docker:
      path: ./Dockerfile
      context: ..
      remoteBuild: true
hooks:
  preprovision:
    posix:
      shell: sh
      run: ./scripts/hooks/preprovision.sh
  postprovision:
    posix:
      shell: sh
      run: ./scripts/hooks/postprovision.sh
  postdeploy:
    posix:
      shell: sh
      run: ./scripts/hooks/postdeploy.sh
  predown:
    posix:
      shell: sh
      run: ./scripts/hooks/predown.sh
```

**`scripts/hooks/preprovision.sh`**
```sh
#!/bin/sh
# Before provisioning: prerequisites, then every unit test. A failure stops azd up.
set -e
python3 scripts/check_prereqs.py
prototype/backend/.venv/bin/pytest -q prototype/backend
(cd prototype/frontend && npm ci --silent && npm test)
```

**`scripts/hooks/postprovision.sh`**
```sh
#!/bin/sh
# After provisioning: create a new version of each Foundry agent from prototype/foundry/.
set -e
prototype/backend/.venv/bin/python prototype/backend/scripts/deploy_agents.py
```

**`scripts/hooks/postdeploy.sh`**
```sh
#!/bin/sh
# After deploying: check the live app end to end (spec section 8).
set -e
prototype/backend/.venv/bin/python prototype/backend/scripts/smoke_test.py "$APP_URL"
```

**`scripts/hooks/predown.sh`**
```sh
#!/bin/sh
# The app shares the Foundry resource group, so azd down would delete the Foundry resource too.
echo "azd down is blocked: it would delete the whole resource group $AZURE_RESOURCE_GROUP, including Foundry."
echo "To remove the app, delete only the resources tagged azd-env-name=$AZURE_ENV_NAME in the Azure portal."
exit 1
```

Run: `chmod +x scripts/hooks/*.sh`

- [ ] **Step 4: Write CI**

**`.github/workflows/ci.yml`**
```yaml
name: ci
on: [push, pull_request]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - run: pip install -r prototype/backend/requirements.txt
      - run: cd prototype/backend && pytest -q
      - uses: actions/setup-node@v4
        with:
          node-version: "20"
      - run: cd prototype/frontend && npm ci && npm test && npm run build
```

CI runs the tests and the front-end build only. It never deploys and needs no Azure secrets.

- [ ] **Step 5: Check the hooks without deploying**

Run: `sh -n scripts/hooks/preprovision.sh && sh -n scripts/hooks/postprovision.sh && sh -n scripts/hooks/postdeploy.sh && sh -n scripts/hooks/predown.sh && echo ok`
Expected: `ok`

- [ ] **Step 6: Commit**

```bash
git add infra azure.yaml scripts/hooks .github
git commit -m "feat(deploy): Bicep for one Container App, Foundry role assignments, azd hooks and CI"
```

---

### Task 17: First deploy and the demo walk-through

This is the only task that touches Azure. It follows spec section 11.1. Never print or paste `.env` values; refer to names only.

**Files:** none (unless a fix is needed, which goes back to the task that owns the file).

- [ ] **Step 1: Prerequisites**

Run, from the repo root:
```bash
python3.11 -m venv prototype/backend/.venv
prototype/backend/.venv/bin/pip install -r prototype/backend/requirements.txt
az login --tenant <AZURE_TENANT_ID>
azd auth login --tenant-id <AZURE_TENANT_ID>
```
`<AZURE_TENANT_ID>` is the value in `.env`; the person deploying types it.

- [ ] **Step 2: Create the azd environment from `.env`**

Run: `python3 scripts/env_from_dotenv.py rde-demo`
Expected: nine `set …` lines (names only; `AZURE_RESOURCE_GROUP` and `FOUNDRY_RESOURCE_GROUP` are the same group), then `azd environment 'rde-demo' is ready. Next: azd up`.

- [ ] **Step 3: Deploy**

Run: `azd up`
Expected, in order:
1. `Prerequisites OK.`, then the backend and front-end tests pass.
2. Provisioning creates the app's resources in the existing Foundry resource group, and the two role assignments on the Foundry resource. Never run `azd down`: the `predown` hook blocks it, because it would delete the Foundry resource group.
3. `nexlara-capture: version …`, `nexlara-configuration: version …`, `nexlara-deal-checker: version …`, `nexlara-routing: version …`.
4. The image is built in the registry and the Container App is updated.
5. `OK: https://… is up, the Foundry agents answered, and the pre-check matches the rules.`

If a step fails:
- **Step 1 fails:** a `PREREQ:` line says what to fix.
- **Step 2 fails:** read the role or quota error; spec 10.3 lists who must grant what.
- **The smoke test fails:** it prints `FAIL:` lines. Role assignments can take a few minutes to apply. Wait five minutes, then re-run only the smoke test (spec 11.2) before changing anything.

- [ ] **Step 4: Walk the demo path in the browser**

Open `azd env get-value APP_URL`. Walk spec 5.5, steps 1–7, and check:
- The header shows no "basic mode" or "Foundry agents off" badge.
- The pre-check text on `Q-2025-00033` reads as plain language from the agents. In the audit log, its `precheck` row has gateway `foundry`.
- Every number on screen matches `tests/test_demo_path.py`.
- The page works at phone width (375 px) with no sideways scrolling.
- The Foundry portal shows the four agents and their recent runs.

Finish with **Reset demo data**.

- [ ] **Step 5: Record the result**

Note the app URL and the date in the README status row (Task 18). Don't commit `.azure/`; azd git-ignores it.

---

### Task 18: Run instructions and status update

**Files:**
- Modify: `prototype/README.md`, `README.md` (status table row "Working demo"), `CLAUDE.md` (Status section)

- [ ] **Step 1: Replace `prototype/README.md`**

**`prototype/README.md`**
````markdown
# Deal Assistant prototype (Phase 1: Lars)

Deployed to Azure: one Container App runs the API and the web page, and four Microsoft Foundry agents write the plain-language text. There is no local run mode.

- **Design:** `docs/superpowers/specs/2026-12-01-deal-assistant-design.md` (section 4)
- **Prerequisites and deploy:** the same spec, sections 10 and 11. In short:

```bash
python3 scripts/env_from_dotenv.py rde-demo
azd up
```

- **Tests** (the only thing run on a laptop):

```bash
prototype/backend/.venv/bin/pytest -q prototype/backend
(cd prototype/frontend && npm test)
```

- **Replay** of rule set v1 over all historical quotes: `cd prototype/backend && .venv/bin/python -m scripts.replay`
- **Demo path:** spec section 5.5. `backend/tests/test_demo_path.py` runs the same steps with no Foundry; `backend/scripts/smoke_test.py` checks the deployed app.
- **Data** is rebuilt from the CSVs on every start and by **Reset demo data** under Demo controls.
- **Kill switch:** set `AGENTS_ENABLED=false` on the Container App to make the workspace read-only.
````

- [ ] **Step 2: Update the status row in `README.md`**

Change the row `| Working demo, end to end | Not built (see `docs/prototype-blueprint.md`) |` to:
```markdown
| Working demo, end to end | Phase 1 (Lars) deployed to Azure with Foundry agents: `prototype/` (deploy: spec section 11) |
```

- [ ] **Step 3: Update the Status section in `CLAUDE.md`**

Replace its two bullets with:
```markdown
- Phase 1 (Lars) is built and deployed with `azd up` (spec section 11). The implementation plan is `docs/superpowers/plans/2026-12-01-deal-assistant-phase1-foundry.md`.
- Later phases (Mia, Priya/Sasha, renewals) and Phase 1b (sign-in, the rules as a Foundry tool, Teams) are not built.
```

- [ ] **Step 4: Commit**

```bash
git add prototype/README.md README.md CLAUDE.md
git commit -m "docs(prototype): deploy instructions and status"
```

---

## Not in this plan (by decision)

- Sign-in. Phase 1 has a public URL with synthetic data (spec open question 6).
- The rules as a Foundry tool, publishing to Teams and M365 Copilot, and an Agent Framework hosted agent (Phase 1b).
- A database server. The data is rebuilt from the CSVs on every start (spec section 6).
- Phase 2–4 screens (Mia, Priya, Sasha, renewals).
