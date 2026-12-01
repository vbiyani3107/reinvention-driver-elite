"""Meeting summary capture, meeting records and the simulated D365 failure over HTTP (basic mode)."""
from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api import create_app
from app.config import Settings

LARS, QE, OTHER = "AE-009", "QE-01", "AE-021"
MEETINGS = Path(__file__).resolve().parents[2] / "sample-data" / "meetings"
HERO = "hero-nashville-healthcare-recap.md"
HERO_DOCX = "hero-nashville-healthcare-recap.docx"
CALGARY = "calgary-energy-upsell-recap.md"
HALIFAX = "halifax-robotics-new-account-recap.md"
SAVE_FAILED = "D365 didn't accept the save, so nothing was saved. Your details are kept; press Confirm to try again."


def client(**kw) -> TestClient:
    kw.setdefault("frontend_dist", "/nonexistent")
    c = TestClient(create_app(Settings(db_path=":memory:", llm_provider="none", **kw)))
    services(c).engine.capture.today = lambda: date(2026, 12, 1)
    return c


def services(c: TestClient):
    return c.app.state.services


def sample(name: str) -> str:
    return (MEETINGS / name).read_text(encoding="utf-8")


def capture(c: TestClient, name: str = HERO, user: str = LARS, **data):
    return c.post("/api/workflows/capture", data={"user": user, "text": sample(name), **data})


def choices_for(card: dict, **over) -> dict:
    """The JSON CaptureCard sends when the seller accepts every proposed value."""
    yours = [x for x in card["account"]["candidates"] if x["yours"]]
    lines = []
    for p in card["products"]:
        price = p["price"]["value"] if p["price"]["status"] == "filled" else {}
        lines.append({"key": p["key"], "sku_id": p["sku"]["value"], "quantity": p["quantity"]["value"],
                      "discount_pct": price.get("discount_pct"), "unit_price_eur": price.get("unit_price_eur"),
                      "lifecycle_choice": None})
    out = {"source": card["meeting"]["source"],
           "opp_id": yours[0]["opp_id"] if card["account"]["match"] == "matched" and yours else None,
           "new_opportunity": None,
           "contract_start": card["contract_start"]["value"], "term_years": card["term_years"]["value"],
           "lines": lines}
    out.update(over)
    return out


def confirm(c: TestClient, card: dict, user: str = LARS, channel: str = "gui", **over):
    body = {"user": user, "run_id": card["run_id"], "token": card["token"], "channel": channel,
            **choices_for(card, **over)}
    return c.post("/api/workflows/capture/confirm", json=body)


def discard(c: TestClient, card: dict, user: str = LARS):
    return c.post("/api/workflows/capture/discard",
                  json={"user": user, "run_id": card["run_id"], "token": card["token"], "channel": "gui"})


def quote_count(c: TestClient) -> int:
    return services(c).store.conn.execute("SELECT COUNT(*) FROM quote_header").fetchone()[0]


def run_status(c: TestClient, run_id: str) -> str:
    conn = services(c).store.conn
    return conn.execute("SELECT status FROM workflow_runs WHERE run_id=?", (run_id,)).fetchone()[0]


def w3_steps(c: TestClient, step: str) -> list:
    return [e for e in c.get("/api/audit").json() if e["workflow"] == "W3" and e["step"] == step]


# ---- capture ---------------------------------------------------------------------------------------

def test_capture_from_pasted_text_returns_a_confirm_card():
    c = client()
    r = capture(c)
    assert r.status_code == 200
    card = r.json()
    assert card["type"] == "capture_confirm" and card["run_id"] and card["token"] and card["gateway"] == "fallback"
    assert card["meeting"]["meeting_id"] == "MTG-0001" and card["meeting"]["source"] == "copilot"
    assert card["meeting"]["seller"]["user_id"] == LARS
    assert card["account"]["match"] == "matched"
    assert [x["opp_id"] for x in card["account"]["candidates"]] == ["OPP-2025-00055"]
    assert card["products"][0]["sku"]["value"] == "NX-HCM-EC-USR"
    assert w3_steps(c, "summary_received")[0]["channel"] == "gui"


def test_capture_source_field_overrides_the_header():
    c = client()
    card = capture(c, source="seller_notes").json()
    assert card["meeting"]["source"] == "seller_notes"
    assert capture(c, source="email").status_code == 400


def test_capture_from_docx_upload():
    c = client()
    content = (MEETINGS / HERO_DOCX).read_bytes()
    r = c.post("/api/workflows/capture", data={"user": LARS}, files={"file": (HERO_DOCX, content, "application/octet-stream")})
    assert r.status_code == 200
    card = r.json()
    assert card["type"] == "capture_confirm" and card["products"][0]["sku"]["value"] == "NX-HCM-EC-USR"
    assert services(c).engine.meetings.get(card["meeting"]["meeting_id"])["filename"] == HERO_DOCX


def test_capture_rejects_bad_files_with_400():
    c = client()
    r = c.post("/api/workflows/capture", data={"user": LARS}, files={"file": ("recap.pdf", b"%PDF-1.4", "application/pdf")})
    assert r.status_code == 400 and r.json()["detail"] == "Upload a .txt, .md or .docx file."
    r = c.post("/api/workflows/capture", data={"user": LARS}, files={"file": ("recap.txt", b"  \n ", "text/plain")})
    assert r.status_code == 400 and "empty" in r.json()["detail"]


def test_capture_needs_exactly_one_of_text_and_file():
    c = client()
    assert c.post("/api/workflows/capture", data={"user": LARS}).status_code == 400
    r = c.post("/api/workflows/capture", data={"user": LARS, "text": sample(HERO)},
               files={"file": ("recap.txt", sample(HERO).encode(), "text/plain")})
    assert r.status_code == 400 and r.json()["detail"] == "Paste the summary or upload a file, one of the two."


# ---- confirm -----------------------------------------------------------------------------------------

def test_confirm_capture_builds_the_draft_and_links_the_meeting():
    c = client()
    card = capture(c).json()
    r = confirm(c, card)
    assert r.status_code == 200
    result = r.json()
    assert result["type"] == "issues" and result["text"].startswith("Built draft quote")
    assert result["capture"]["meeting_id"] == card["meeting"]["meeting_id"]
    quote = c.get(f"/api/quotes/{result['quote_id']}", params={"user": LARS}).json()
    assert quote["opp"]["opp_id"] == "OPP-2025-00055"
    assert quote["meeting"]["meeting_id"] == card["meeting"]["meeting_id"]
    assert quote["meeting"]["status"] == "draft_created" and quote["meeting"]["seller_id"] == LARS
    assert c.get("/api/quotes/Q-2025-00033", params={"user": LARS}).json()["meeting"] is None


def test_confirm_capture_with_a_new_opportunity():
    c = client()
    card = capture(c, HALIFAX).json()
    new = {"account_name": "Halifax Robotics Ltd", "account_segment": "Corporate", "geography": "North America",
           "deal_motion": "Net New", "close_date_target": None}
    r = confirm(c, card, new_opportunity=new)
    assert r.status_code == 200
    quote = c.get(f"/api/quotes/{r.json()['quote_id']}", params={"user": LARS}).json()
    assert quote["opp"]["account_name"] == "Halifax Robotics Ltd" and quote["opp"]["sales_rep_id"] == LARS


def test_confirm_with_bad_choices_is_400_and_keeps_the_run():
    c = client()
    card = capture(c).json()
    r = confirm(c, card, contract_start="")
    assert r.status_code == 400 and r.json()["detail"] == "Enter the start date."
    assert run_status(c, card["run_id"]) == "awaiting_confirm"
    assert confirm(c, card).status_code == 200


def test_confirm_on_another_sellers_opportunity_is_403():
    c = client()
    card = capture(c, CALGARY).json()
    before = quote_count(c)
    r = confirm(c, card, opp_id="OPP-2025-00104")
    assert r.status_code == 403 and "belongs to AE-042" in r.json()["detail"]
    assert quote_count(c) == before and run_status(c, card["run_id"]) == "awaiting_confirm"
    assert w3_steps(c, "capture_refused")


def test_confirm_with_a_wrong_token_is_403():
    c = client()
    card = capture(c).json()
    assert confirm(c, dict(card, token="wrong")).status_code == 403
    assert confirm(c, card, user=OTHER).status_code == 403


def test_fail_next_save_gives_503_then_retry_succeeds():
    c = client()
    card = capture(c).json()
    before = quote_count(c)
    r = c.post("/api/demo/fail-next-save", json={"on": True})
    assert r.status_code == 200 and r.json() == {"armed": True}
    demo = [e for e in c.get("/api/audit").json() if e["workflow"] == "demo"]
    assert [e["step"] for e in demo] == ["fail_next_save_on"]

    r = confirm(c, card)
    assert r.status_code == 503 and r.json()["detail"] == SAVE_FAILED
    assert quote_count(c) == before and run_status(c, card["run_id"]) == "awaiting_confirm"
    assert w3_steps(c, "save_failed")
    assert services(c).engine.d365.armed is False

    r = confirm(c, card)
    assert r.status_code == 200 and r.json()["type"] == "issues"
    assert quote_count(c) == before + 1


def test_fail_next_save_can_be_switched_off():
    c = client()
    c.post("/api/demo/fail-next-save", json={"on": True})
    r = c.post("/api/demo/fail-next-save", json={"on": False})
    assert r.json() == {"armed": False} and services(c).engine.d365.armed is False
    demo = [e["step"] for e in c.get("/api/audit").json() if e["workflow"] == "demo"]
    assert sorted(demo) == ["fail_next_save_off", "fail_next_save_on"]
    card = capture(c).json()
    assert confirm(c, card).status_code == 200


def test_reset_disarms_the_fail_switch():
    c = client()
    c.post("/api/demo/fail-next-save", json={"on": True})
    assert c.post("/api/admin/reset-demo", json={}).json() == {"reset": True}
    assert services(c).engine.d365.armed is False
    card = capture(c).json()
    assert confirm(c, card).status_code == 200


# ---- discard -----------------------------------------------------------------------------------------

def test_discard_capture():
    c = client()
    card = capture(c).json()
    before = quote_count(c)
    r = discard(c, card)
    assert r.status_code == 200 and r.json() == {"type": "text", "quote_id": None, "text": "Dropped. Nothing was saved."}
    assert run_status(c, card["run_id"]) == "cancelled" and quote_count(c) == before
    assert services(c).engine.meetings.get(card["meeting"]["meeting_id"])["status"] == "discarded"
    assert w3_steps(c, "discarded")
    assert confirm(c, card).status_code == 400
    assert discard(c, card).status_code == 400


def test_discard_by_someone_else_is_403():
    c = client()
    card = capture(c).json()
    assert discard(c, card, user=OTHER).status_code == 403
    assert run_status(c, card["run_id"]) == "awaiting_confirm"


# ---- QE, meeting records, kill switch ----------------------------------------------------------------

def test_qe_capture_is_403():
    c = client()
    r = capture(c, user=QE)
    assert r.status_code == 403 and "read-only" in r.json()["detail"]
    card = capture(c).json()
    assert confirm(c, card, user=QE).status_code == 403
    assert discard(c, card, user=QE).status_code == 403
    assert run_status(c, card["run_id"]) == "awaiting_confirm"


def test_meeting_record_is_readable_by_its_seller_and_qe_only():
    c = client()
    card = capture(c).json()
    mid = card["meeting"]["meeting_id"]
    mine = c.get(f"/api/meetings/{mid}", params={"user": LARS})
    assert mine.status_code == 200
    rec = mine.json()
    assert rec["meeting_id"] == mid and rec["seller_id"] == LARS and rec["source"] == "copilot"
    assert rec["matched_opp_id"] == "OPP-2025-00055" and rec["text"] == sample(HERO)
    assert c.get(f"/api/meetings/{mid}", params={"user": QE}).json() == rec
    r = c.get(f"/api/meetings/{mid}", params={"user": OTHER})
    assert r.status_code == 403 and "AE-009" in r.json()["detail"]
    assert c.get("/api/meetings/MTG-9999", params={"user": LARS}).status_code == 404
    assert c.get("/api/meetings/MTG-9999", params={"user": QE}).status_code == 404


def test_kill_switch_blocks_capture():
    c = client()
    card = capture(c).json()
    services(c).settings.agents_enabled = False
    assert capture(c).status_code == 503
    assert confirm(c, card).status_code == 503
    assert discard(c, card).status_code == 503
    assert run_status(c, card["run_id"]) == "awaiting_confirm"
    mid = card["meeting"]["meeting_id"]
    assert c.get(f"/api/meetings/{mid}", params={"user": LARS}).status_code == 200


@pytest.mark.xfail(reason="the chat capture_meeting pre-pass arrives with Task 9", strict=False)
def test_gui_and_chat_capture_leave_identical_audit_entries():
    c = client()
    capture(c)
    c.post("/api/chat", json={"user": LARS, "text": sample(HERO)})
    for step in ("summary_received", "extraction_proposed"):
        gui, chat = w3_steps(c, step)
        strip = lambda e: {k: v for k, v in e.items() if k not in ("id", "timestamp", "channel")}
        drop_meeting = lambda e: dict(strip(e), input={k: v for k, v in (e["input"] or {}).items() if k != "meeting_id"})
        assert drop_meeting(gui) == drop_meeting(chat) and (gui["channel"], chat["channel"]) == ("gui", "chat")
