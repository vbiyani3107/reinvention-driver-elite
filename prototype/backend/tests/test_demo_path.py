"""Spec 5.5 demo path, end to end over HTTP, in basic mode (no LLM key)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.api import create_app
from app.config import Settings
from scripts.make_sample_offers import CHICAGO, MUNICH, make_offer_bytes

LARS, HERO = "AE-009", "Q-2025-00033"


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
