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
