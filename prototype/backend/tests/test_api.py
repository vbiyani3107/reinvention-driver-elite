from __future__ import annotations

from fastapi.testclient import TestClient

from app.api import create_app
from app.config import Settings

LARS, HERO = "AE-009", "Q-2025-00033"


def client(**kw) -> TestClient:
    kw.setdefault("frontend_dist", "/nonexistent")
    return TestClient(create_app(Settings(db_path=":memory:", llm_provider="none", **kw)))


def test_health_and_views():
    c = client()
    assert c.get("/api/health").json() == {"llm_mode": "basic", "agents_enabled": True,
                                           "rule_set_version": "v1", "foundry": False}
    deals = c.get("/api/views/deals", params={"user": LARS}).json()
    assert {d["quote_id"] for d in deals} == {"Q-2025-00028", "Q-2025-00033", "Q-2025-00008", "Q-2025-00009"}
    assert all(d["readiness"] == "Fix needed" for d in deals)
    tasks = c.get("/api/views/tasks", params={"user": LARS}).json()
    assert tasks[0]["quote_id"] == "Q-2025-00009"
    procs = c.get("/api/views/processes", params={"user": LARS}).json()
    assert len(procs) == 4 and procs[0]["events"]


def test_gui_and_chat_leave_identical_audit_entries():
    c = client()
    c.post("/api/workflows/precheck", json={"user": LARS, "quote_id": HERO})
    c.post("/api/chat", json={"user": LARS, "text": "will this pass?", "quote_id": HERO})
    gui, chat = [e for e in c.get("/api/audit", params={"quote_id": HERO}).json() if e["step"] == "precheck"]
    strip = lambda e: {k: v for k, v in e.items() if k not in ("id", "timestamp", "channel")}
    assert strip(gui) == strip(chat) and (gui["channel"], chat["channel"]) == ("gui", "chat")


def test_errors_map_to_status_codes():
    c = client()
    assert c.post("/api/workflows/precheck", json={"user": "AE-021", "quote_id": HERO}).status_code == 403
    assert c.post("/api/workflows/precheck", json={"user": LARS, "quote_id": "Q-NOPE"}).status_code == 404
    assert c.post("/api/workflows/explain_rejection", json={"user": LARS, "quote_id": "Q-NOPE"}).status_code == 404


def test_kill_switch_makes_it_read_only():
    c = client(agents_enabled=False)
    assert c.post("/api/workflows/precheck", json={"user": LARS, "quote_id": HERO}).status_code == 503
    assert c.post("/api/chat", json={"user": LARS, "text": "hi"}).status_code == 503
    assert c.get("/api/views/processes", params={"user": LARS}).status_code == 200
    assert c.get(f"/api/quotes/{HERO}", params={"user": LARS}).status_code == 200


def test_offer_upload():
    from scripts.make_sample_offers import MUNICH, make_offer_bytes

    c = client()
    r = c.post("/api/workflows/offer", data={"user": LARS},
               files={"file": ("munich.xlsx", make_offer_bytes(*MUNICH), "application/octet-stream")})
    assert r.status_code == 200 and r.json()["status"] == "Ready"


def test_reset_demo_restores_the_sample_data():
    c = client()
    card = c.post("/api/workflows/propose_fix", json={"user": LARS, "quote_id": HERO, "fix_ids": ["R3:quote"]}).json()
    wid = c.post("/api/workflows/confirm", json={"user": LARS, "run_id": card["run_id"], "token": card["token"]}).json()["quote_id"]
    assert c.get(f"/api/quotes/{wid}", params={"user": LARS}).status_code == 200
    assert c.post("/api/admin/reset-demo").json() == {"reset": True}
    assert c.get(f"/api/quotes/{wid}", params={"user": LARS}).status_code == 404
    assert c.get("/api/audit").json() == []


def test_serves_the_front_end(tmp_path):
    (tmp_path / "index.html").write_text("<p>Deal Assistant</p>", encoding="utf-8")
    c = client(frontend_dist=tmp_path)
    assert "Deal Assistant" in c.get("/").text
    assert c.get("/api/health").status_code == 200
