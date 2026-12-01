"""Spec 5.5 demo path, end to end over HTTP, in basic mode (no LLM key)."""
from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.api import create_app
from app.config import Settings
from scripts.make_sample_offers import CHICAGO, MUNICH, make_offer_bytes

LARS, HERO = "AE-009", "Q-2025-00033"
RECAP = Path(__file__).resolve().parents[2] / "sample-data" / "meetings" / "hero-nashville-healthcare-recap.docx"


def test_demo_path():
    c = TestClient(create_app(Settings(db_path=":memory:", llm_provider="none")))
    post = lambda path, body: c.post(path, json=body).json()

    # 1. My tasks shows Van der Berg needing attention
    assert any("Van der Berg" in t["title"] for t in c.get("/api/views/tasks", params={"user": LARS}).json())

    # 2. Pre-check the hero quote
    card = post("/api/workflows/precheck", {"user": LARS, "quote_id": HERO})
    assert card["status"] == "Fix needed" and len(card["issues"]) == 4

    # 3. Ask in chat for three fixes, confirm with a reason for the removal
    confirm = post("/api/chat", {"user": LARS, "text": "fix the phasing, swap the sunset SKU and remove the AI unit", "quote_id": HERO})[-1]["card"]
    fixed = post("/api/workflows/confirm", {"user": LARS, "run_id": confirm["run_id"], "token": confirm["token"],
                                            "texts": {"R5:BOM-00142": "Customer doesn't need AI capacity in year 1"}, "channel": "chat"})
    wid = fixed["quote_id"]
    assert fixed["version"] == 5 and fixed["issues"] == [] and fixed["status"] == "Needs approval"

    # 4. Submit: not auto-approved (CX line outside the catalogue), routed to Jonas
    assert post("/api/chat", {"user": LARS, "text": "submit it", "quote_id": wid})[-1]["card"]["type"] == "clarify"
    status = post("/api/chat", {"user": LARS, "text": "yes"})[-1]["card"]
    assert status["outcome"] == "human" and "Nexlara ERP Customer Experience is not in the pre-approved catalogue" in status["text"]

    # 5. Chicago offer: below-floor line, fix it, write the justification, routes to a human
    chicago = c.post("/api/workflows/offer", data={"user": LARS}, files={"file": ("c.xlsx", make_offer_bytes(*CHICAGO))}).json()
    cq = chicago["quote_id"]
    fix_ids = [i["fix"]["fix_id"] for i in chicago["issues"] if i["fix"]["changes"]]
    proposal = post("/api/workflows/propose_fix", {"user": LARS, "quote_id": cq, "fix_ids": fix_ids})
    texts = {i["fix_id"]: (i["draft_text"] or "Customer declined the AI unit") for i in proposal["items"] if i["needs_text"] or i["needs_reason"]}
    after = post("/api/workflows/confirm", {"user": LARS, "run_id": proposal["run_id"], "token": proposal["token"], "texts": texts})
    assert after["issues"] == []
    assert post("/api/workflows/submit", {"user": LARS, "quote_id": cq})["outcome"] == "human"

    # 5b. Munich Tech upsell is auto-approved
    munich = c.post("/api/workflows/offer", data={"user": LARS}, files={"file": ("m.xlsx", make_offer_bytes(*MUNICH))}).json()
    assert post("/api/workflows/submit", {"user": LARS, "quote_id": munich["quote_id"]})["outcome"] == "auto_approved"

    # 5c. Copilot recap upload: confirm card with source lines, confirm, remove the AI unit, auto-approved
    recap = c.post("/api/workflows/capture", data={"user": LARS},
                   files={"file": (RECAP.name, RECAP.read_bytes(), "application/octet-stream")}).json()
    assert recap["type"] == "capture_confirm" and recap["gateway"] == "fallback"
    assert [(x["opp_id"], x["yours"]) for x in recap["account"]["candidates"]] == [("OPP-2025-00055", True)]
    p1 = recap["products"][0]
    assert (p1["key"], p1["sku"]["value"], p1["quantity"]["value"], p1["price"]["value"]) == \
           ("P1", "NX-HCM-EC-USR", 200, {"discount_pct": 10})
    assert (recap["term_years"]["value"], recap["contract_start"]["value"]) == (3, "2027-03-01")
    assert recap["contract_start"]["line"] == 9 and recap["flags"] == []

    draft = post("/api/workflows/capture/confirm", {
        "user": LARS, "run_id": recap["run_id"], "token": recap["token"], "source": recap["meeting"]["source"],
        "opp_id": "OPP-2025-00055", "new_opportunity": None, "contract_start": "2027-03-01", "term_years": 3,
        "lines": [{"key": "P1", "sku_id": "NX-HCM-EC-USR", "quantity": 200, "discount_pct": 10}]})
    mq = draft["quote_id"]
    assert draft["type"] == "issues" and draft["text"].startswith(f"Built draft quote {mq}")
    assert {(i["rule_id"], i["bom_id"]) for i in draft["issues"]} == {("R5", f"{mq}-L02"), ("R6", f"{mq}-L02")}

    r5 = next(i["fix"]["fix_id"] for i in draft["issues"] if i["rule_id"] == "R5")
    removal = post("/api/workflows/propose_fix", {"user": LARS, "quote_id": mq, "fix_ids": [r5]})
    ready = post("/api/workflows/confirm", {"user": LARS, "run_id": removal["run_id"], "token": removal["token"],
                                            "texts": {r5: "Customer declined AI capacity"}})
    assert ready["status"] == "Ready" and ready["issues"] == []
    assert post("/api/workflows/submit", {"user": LARS, "quote_id": ready["quote_id"]})["outcome"] == "auto_approved"

    w3 = {e["step"]: e for e in c.get("/api/audit", params={"user": LARS}).json()
          if e["workflow"] == "W3" and e["quote_id"] in (None, mq)}
    assert {"summary_received", "extraction_proposed", "draft_created"} <= set(w3)
    prov = w3["draft_created"]["input"]
    assert prov["meeting_id"] == recap["meeting"]["meeting_id"]
    assert prov["contract_start"]["line"] == 9 and prov["lines"][0]["quantity"]["line"] == 9

    # 6. Jonas goes out of office: Lars is nudged and reroutes
    nudged = post("/api/demo/ooo", {"person_id": "APPR-005", "on": True})["nudged"]
    assert wid in nudged
    reroute = [m for m in c.get("/api/chat/messages", params={"user": LARS}).json() if m["card"] and m["card"]["type"] == "reroute"]
    assert reroute
    post("/api/workflows/reroute", {"user": LARS, "quote_id": wid, "to_person_id": reroute[-1]["card"]["to"]["person_id"]})

    # 7. The audit log holds every step, from chat and from clicks
    steps = {(e["workflow"], e["step"], e["channel"]) for e in c.get("/api/audit", params={"user": LARS}).json()}
    assert ("W2", "fix_applied", "chat") in steps and ("W4", "routed", "chat") in steps
    assert ("W3", "draft_created", "gui") in steps and ("W4", "rerouted", "gui") in steps
