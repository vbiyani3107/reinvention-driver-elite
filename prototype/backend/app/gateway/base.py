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
