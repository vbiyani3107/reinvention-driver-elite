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
