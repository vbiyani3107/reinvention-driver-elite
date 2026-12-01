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
