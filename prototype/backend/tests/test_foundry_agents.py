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
