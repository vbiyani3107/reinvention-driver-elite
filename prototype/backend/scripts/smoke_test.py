"""Post-deploy check against the deployed app. Run by the azd post-deploy hook, or on its own:
  prototype/backend/.venv/bin/python prototype/backend/scripts/smoke_test.py "$(azd env get-value APP_URL)"

The meeting summary check only asks for a proposal and then discards it: it never confirms, so nothing is saved.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import List, Tuple

HERO = "Q-2025-00033"
HERO_KEYS = {"R3:quote", "R5:BOM-00142", "R7:BOM-00143", "R11:FLAG-00073"}
LARS = "AE-009"
CAPTURE_OPP = "OPP-2025-00055"
HERO_RECAP = Path(__file__).resolve().parents[2] / "sample-data" / "meetings" / "hero-nashville-healthcare-recap.md"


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


def capture_problems(card: dict) -> List[str]:
    if card.get("type") != "capture_confirm":
        return [f"Reading the hero meeting summary did not give a confirm card: {card.get('detail') or card}"]
    out = []
    found = [x.get("opp_id") for x in card.get("account", {}).get("candidates", [])]
    if CAPTURE_OPP not in found:
        out.append(f"The hero meeting summary matched {found or 'no opportunity'}; expected {CAPTURE_OPP} (Nashville Healthcare).")
    if card.get("gateway") != "foundry":
        out.append("The meeting summary was read by the fallback extractor, not the Foundry Capture agent. The agent probably "
                   "has no extract_offer task yet: run scripts/deploy_agents.py, then check the audit log (gateway/fallback rows).")
    return out


def capture_warnings(card: dict) -> List[str]:
    """Blank hero fields. The agent is allowed to be cautious, so these never fail the check."""
    if card.get("type") != "capture_confirm":
        return []
    fields = [("account", card.get("account", {}).get("mention")), ("start date", card.get("contract_start")),
              ("term", card.get("term_years"))]
    products = card.get("products") or []
    for p in products:
        key = p.get("key") or "a product"
        fields += [(f"{key} product", p.get("sku")), (f"{key} quantity", p.get("quantity")), (f"{key} price", p.get("price"))]
    out = [f"The Capture agent left the {name} blank: {(f or {}).get('reason') or 'no reason given'}"
           for name, f in fields if (f or {}).get("status") != "filled"]
    if not products:
        out.append("The Capture agent found no products in the hero meeting summary.")
    return out


def capture_and_discard(client) -> Tuple[dict, List[str]]:
    """Ask for a capture proposal for the hero summary, then drop it. Returns the card and any discard problem."""
    r = client.post("/api/workflows/capture", data={"user": LARS, "text": HERO_RECAP.read_text(encoding="utf-8")})
    try:
        card = r.json()
    except ValueError:
        card = {"detail": f"HTTP {r.status_code}: {r.text[:200]}"}
    if not (isinstance(card, dict) and card.get("run_id") and card.get("token")):
        return card if isinstance(card, dict) else {"detail": str(card)[:200]}, []
    d = client.post("/api/workflows/capture/discard",
                    json={"user": LARS, "run_id": card["run_id"], "token": card["token"], "channel": "gui"})
    if d.status_code != 200:
        return card, [f"Could not discard the meeting summary proposal (HTTP {d.status_code}); the demo reset clears it."]
    return card, []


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
        try:
            card = c.post("/api/workflows/precheck", json={"user": LARS, "quote_id": HERO}).json()
            captured, discard_problems = capture_and_discard(c)
        finally:
            c.post("/api/admin/reset-demo").raise_for_status()
    found = problems(health, card) + capture_problems(captured) + discard_problems
    for w in capture_warnings(captured):
        print(f"WARN: {w}")
    for p in found:
        print(f"FAIL: {p}")
    if not found:
        print(f"OK: {url} is up, the Foundry agents answered, the pre-check matches the rules, "
              f"and the Capture agent read the hero meeting summary.")
    return 1 if found else 0


if __name__ == "__main__":
    if len(sys.argv) != 2 or not sys.argv[1]:
        print("Usage: smoke_test.py <app URL>")
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
