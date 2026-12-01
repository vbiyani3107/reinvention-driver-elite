from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.api import create_app
from app.config import Settings
from app.guardrails import READ_ONLY_TEXT, GuardrailError, assert_can_read, assert_can_write
from app.orchestrator.conversation.policy import READ_ONLY_CHAT
from app.views import all_quotes_view, deals_view, processes_view, tasks_view
from scripts.make_sample_offers import MUNICH, make_offer_bytes

QE, LARS, HERO = "QE-01", "AE-009", "Q-2025-00033"
QE_QUOTES = ["Q-2025-00002", "Q-2025-00003", "Q-2025-00004", "Q-2025-00005", "Q-2025-00010", "Q-2025-00012",
             "Q-2025-00015", "Q-2025-00020", "Q-2025-00022", "Q-2025-00027", "Q-2025-00041", "Q-2025-00055",
             "Q-2025-00061"]
D365_TABLES = ("opportunity_pipeline", "quote_header", "bom_line_items", "dhi_flags")
REFUSED = READ_ONLY_TEXT.format(user=QE)


def client() -> TestClient:
    return TestClient(create_app(Settings(db_path=":memory:", llm_provider="none", frontend_dist="/nonexistent")))


def d365_counts(store) -> dict:
    return {t: store.conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in D365_TABLES}


def test_qe_user_is_listed_and_read_only(directory):
    users = {u["user_id"]: u for u in client().get("/api/users").json()}
    assert users[QE]["read_only"] is True and users[QE]["phase"] == 1 and users[QE]["name"] == "QE Tester"
    assert not users[LARS].get("read_only") and users[LARS]["phase"] == 1
    assert directory.user(QE)["role"] == "QE tester (read-only)" and directory.user("NOBODY") is None
    assert directory.is_read_only(QE) and not directory.is_read_only(LARS) and not directory.is_read_only("NOBODY")
    assert (directory.persona(QE), directory.persona(LARS), directory.persona("AE-021")) == ("qe", "ae", "ae")


def test_guardrails_for_reads_and_writes(store, directory):
    with pytest.raises(GuardrailError, match="QE-01 is a read-only sign-in"):
        assert_can_write(directory, QE)
    assert_can_write(directory, LARS)
    assert_can_read(store, directory, QE, "Q-2025-00002")
    assert_can_read(store, directory, LARS, HERO)
    with pytest.raises(GuardrailError):
        assert_can_read(store, directory, LARS, "Q-2025-00002")
    with pytest.raises(KeyError):
        assert_can_read(store, directory, QE, "Q-NOPE")


@pytest.mark.parametrize("quote_id", QE_QUOTES)
def test_qe_can_precheck_every_quote_named_in_tests_14_to_31(engine, store, audit, quote_id):
    before = d365_counts(store)
    card = engine.precheck(QE, quote_id)
    assert card["type"] == "issues" and card["quote_id"] == quote_id
    assert d365_counts(store) == before
    entry = audit.entries(quote_id=quote_id)[-1]
    assert (entry["step"], entry["on_behalf_of"]) == ("precheck", QE)


def test_qe_can_open_any_quote_over_http():
    c = client()
    r = c.get("/api/quotes/Q-2025-00002", params={"user": QE})
    assert r.status_code == 200 and r.json()["header"]["quote_id"] == "Q-2025-00002"
    assert c.get("/api/quotes/Q-NOPE", params={"user": QE}).status_code == 404
    assert c.post("/api/workflows/precheck", json={"user": QE, "quote_id": "Q-2025-00027"}).status_code == 200


def test_qe_can_explain_a_rejection_on_any_quote(engine):
    card = engine.explain_rejection(QE, "Q-2025-00002")
    assert card["type"] == "text" and card["quote_id"] == "Q-2025-00002" and card["text"]


def _offer(engine):
    return engine.offer_to_quote(QE, make_offer_bytes(*MUNICH))


def _confirm_lars_run(engine):
    card = engine.propose_fix(LARS, HERO, ["R3:quote"])
    return engine.confirm(QE, card["run_id"], card["token"])


WRITES = {
    "propose_fix": ("W2", HERO, lambda e: e.propose_fix(QE, HERO, ["R3:quote"])),
    "confirm": ("W2", HERO, _confirm_lars_run),
    "submit": ("W4", HERO, lambda e: e.submit(QE, HERO)),
    "reroute": ("W4", HERO, lambda e: e.reroute(QE, HERO, "APPR-002")),
    "offer_to_quote": ("W3", None, _offer),
}


@pytest.mark.parametrize("name", list(WRITES))
def test_qe_is_refused_on_every_write_path(engine, store, audit, name):
    workflow, quote_id, call = WRITES[name]
    before = d365_counts(store)
    with pytest.raises(GuardrailError) as refused:
        call(engine)
    assert str(refused.value) == REFUSED
    assert d365_counts(store) == before
    entry = audit.entries(user_id=QE)[-1]
    assert (entry["step"], entry["workflow"], entry["quote_id"], entry["reason"]) == (
        "read_only_refused", workflow, quote_id, REFUSED)


def test_qe_confirm_leaves_lars_run_waiting(engine, store):
    card = engine.propose_fix(LARS, HERO, ["R3:quote"])
    with pytest.raises(GuardrailError):
        engine.confirm(QE, card["run_id"], card["token"])
    status = store.conn.execute("SELECT status FROM workflow_runs WHERE run_id=?", (card["run_id"],)).fetchone()[0]
    assert status == "awaiting_confirm"
    assert engine.confirm(LARS, card["run_id"], card["token"])["type"] == "issues"


def test_qe_is_refused_on_every_write_path_over_http():
    c = client()
    assert c.post("/api/workflows/propose_fix", json={"user": QE, "quote_id": HERO, "fix_ids": ["R3:quote"]}).status_code == 403
    run = c.post("/api/workflows/propose_fix", json={"user": LARS, "quote_id": HERO, "fix_ids": ["R3:quote"]}).json()
    r = c.post("/api/workflows/confirm", json={"user": QE, "run_id": run["run_id"], "token": run["token"]})
    assert r.status_code == 403 and r.json()["detail"] == REFUSED
    assert c.post("/api/workflows/submit", json={"user": QE, "quote_id": HERO}).status_code == 403
    assert c.post("/api/workflows/reroute", json={"user": QE, "quote_id": HERO, "to_person_id": "APPR-002"}).status_code == 403
    r = c.post("/api/workflows/offer", data={"user": QE},
               files={"file": ("munich.xlsx", make_offer_bytes(*MUNICH), "application/octet-stream")})
    assert r.status_code == 403
    steps = [e["step"] for e in c.get("/api/audit", params={"user": QE}).json()]
    assert steps == ["read_only_refused"] * 5


def test_qe_precheck_shows_the_mu_cfo_on_q61(engine):
    card = engine.precheck(QE, "Q-2025-00061")
    tiers = [p["tier"] for p in card["route"]["chain"]]
    assert "MU CFO" in tiers and "Board" in tiers


def test_all_quotes_view_is_qe_only(store, directory):
    rows = all_quotes_view(store, directory, QE)
    total = store.conn.execute("SELECT COUNT(*) FROM quote_header").fetchone()[0]
    assert len(rows) == total and [r["quote_id"] for r in rows] == sorted(r["quote_id"] for r in rows)
    first = next(r for r in rows if r["quote_id"] == "Q-2025-00002")
    assert first["owner_id"] == "AE-021" and first["account"] and first["quote_status"] == "Rejected"
    assert {"quote_id", "opp_id", "account", "owner_id", "owner_name", "version", "quote_status",
            "license_model", "acv_eur"} <= set(first)
    assert {r["owner_id"] for r in rows} > {LARS, "AE-021", "AE-042"}
    with pytest.raises(GuardrailError):
        all_quotes_view(store, directory, LARS)
    c = client()
    assert len(c.get("/api/views/all-quotes", params={"user": QE}).json()) == total
    assert c.get("/api/views/all-quotes", params={"user": LARS}).status_code == 403


def test_qe_gets_no_tasks_or_deals(engine, store, bus, directory):
    assert deals_view(store, engine, QE) == []
    assert tasks_view(store, engine, bus, QE) == []
    assert processes_view(store, directory, QE) == []


def test_sellers_still_cannot_read_other_quotes(engine):
    c = client()
    assert c.get("/api/quotes/Q-2025-00033", params={"user": "AE-021"}).status_code == 403
    assert c.get("/api/quotes/Q-2025-00033", params={"user": LARS}).status_code == 200
    assert c.post("/api/workflows/precheck", json={"user": LARS, "quote_id": "Q-2025-00002"}).status_code == 403
    with pytest.raises(GuardrailError):
        engine.explain_rejection(LARS, "Q-2025-00002")


def test_qe_chat_precheck_by_quote_id_and_write_refused(chat, store, audit):
    before = d365_counts(store)
    checked = chat.handle(QE, "check Q-2025-00002", persona="qe")[-1]["card"]
    assert checked["type"] == "issues" and checked["quote_id"] == "Q-2025-00002"
    refused = chat.handle(QE, "submit Q-2025-00002", persona="qe")[-1]["card"]
    assert refused["type"] == "text" and refused["text"] == READ_ONLY_CHAT
    assert d365_counts(store) == before
    assert not [e for e in audit.entries(user_id=QE) if e["workflow"] == "W4"]


def test_chat_api_passes_the_qe_persona():
    c = client()
    reply = c.post("/api/chat", json={"user": QE, "text": "check Q-2025-00002"}).json()
    assert reply[-1]["card"]["type"] == "issues"
    reply = c.post("/api/chat", json={"user": QE, "text": "fix the phasing on Q-2025-00002"}).json()
    assert reply[-1]["card"]["text"] == READ_ONLY_CHAT
    reply = c.post("/api/chat", json={"user": LARS, "text": "check Q-2025-00002"}).json()
    assert "belongs to another seller" in reply[-1]["card"]["text"]
