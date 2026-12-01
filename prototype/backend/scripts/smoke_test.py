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
