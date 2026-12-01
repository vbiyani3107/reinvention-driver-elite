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
