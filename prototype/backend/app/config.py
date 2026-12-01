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
