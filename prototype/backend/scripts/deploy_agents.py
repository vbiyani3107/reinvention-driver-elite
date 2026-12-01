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
