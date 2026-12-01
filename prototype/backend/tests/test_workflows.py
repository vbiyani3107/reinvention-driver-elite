from __future__ import annotations

import pytest

from app.guardrails import GuardrailError
from app.orchestrator.workflows import WorkflowError
from scripts.make_sample_offers import CHICAGO, MUNICH, make_offer_bytes

LARS, HERO = "AE-009", "Q-2025-00033"


def fix_hero(engine):
    card = engine.propose_fix(LARS, HERO, ["R3:quote", "R7:BOM-00143", "R5:BOM-00142"])
    assert card["type"] == "confirm" and len(card["items"]) == 3
    return engine.confirm(LARS, card["run_id"], card["token"], texts={"R5:BOM-00142": "Customer doesn't need AI capacity in year 1"})


def test_precheck_card(engine, audit):
    card = engine.precheck(LARS, HERO)
    assert card["status"] == "Fix needed" and card["version"] == 2
    assert {i["key"] for i in card["issues"]} == {"R3:quote", "R5:BOM-00142", "R7:BOM-00143", "R11:FLAG-00073"}
    assert all(i["text"] for i in card["issues"])
    assert audit.entries(quote_id=HERO)[-1]["step"] == "precheck"


def test_confirm_applies_only_after_token_and_rechecks_only_affected(engine, store, audit):
    card = fix_hero(engine)
    wid = card["quote_id"]
    assert wid == "Q-2026-W0001" and card["source_quote_id"] == HERO
    assert card["issues"] == [] and card["status"] == "Needs approval"  # CX line is outside the catalogue
    assert card["rechecked"] == ["R10", "R11", "R3", "R4", "R5", "R6", "R7"]
    assert store.quote(HERO)["quote_status"] == "Rejected"
    applied = [e for e in audit.entries(quote_id=wid) if e["step"] == "fix_applied"]
    assert len(applied) == 3 and all(e["confirmed_by"] == LARS for e in applied)


def test_line_fix_after_rephase_rechecks_phasing(engine):
    # Rephase first, then swap and remove in a second confirm: Year 1 drops to about 43%, so phasing must come back.
    card = engine.propose_fix(LARS, HERO, ["R3:quote"])
    wid = engine.confirm(LARS, card["run_id"], card["token"])["quote_id"]
    keys = {i["rule_id"]: i["key"] for i in engine.precheck(LARS, wid)["issues"]}
    assert "R3" not in keys
    card = engine.propose_fix(LARS, wid, [keys["R7"], keys["R5"]])
    after = engine.confirm(LARS, card["run_id"], card["token"], reason="Customer doesn't need AI capacity in year 1")
    assert "R3" in after["rechecked"]
    phasing = [i for i in after["issues"] if i["rule_id"] == "R3"]
    assert phasing and phasing[0]["fix"]["bucket"] == "suggested"


def test_confirm_refuses_wrong_token_or_user(engine, audit):
    card = engine.propose_fix(LARS, HERO, ["R3:quote"])
    with pytest.raises(GuardrailError):
        engine.confirm(LARS, card["run_id"], "forged-token")
    with pytest.raises(GuardrailError):
        engine.confirm("AE-021", card["run_id"], card["token"])
    assert [e["step"] for e in audit.entries(quote_id=HERO)].count("confirm_refused") == 2
    engine.confirm(LARS, card["run_id"], card["token"])
    with pytest.raises(WorkflowError):  # a token works once
        engine.confirm(LARS, card["run_id"], card["token"])


def test_remove_needs_a_reason(engine):
    card = engine.propose_fix(LARS, HERO, ["R5:BOM-00142"])
    assert card["items"][0]["needs_reason"]
    with pytest.raises(WorkflowError):
        engine.confirm(LARS, card["run_id"], card["token"])


def test_other_ae_cannot_act(engine):
    with pytest.raises(GuardrailError):
        engine.precheck("AE-021", HERO)


def test_submit_hero_after_fixes_routes_to_jonas(engine, directory):
    wid = fix_hero(engine)["quote_id"]
    status = engine.submit(LARS, wid)
    assert status["type"] == "status" and status["outcome"] == "human"
    assert "Jonas Weber" in status["text"]
    assert directory.outbox[-1]["to"] == "APPR-005"
    with pytest.raises(WorkflowError):
        engine.submit(LARS, wid)  # already submitted


def test_submit_with_red_issue_needs_override(engine, store):
    out = engine.submit(LARS, HERO)
    assert out["type"] == "override_needed" and len(out["issues"]) == 3
    status = engine.submit(LARS, out["quote_id"], override_reason="Customer signs Friday; SSP follows from Finance")
    assert status["outcome"] == "human"
    assert store.events(out["quote_id"])[-1]["comment_text"].startswith("Customer signs Friday")


def test_offer_to_quote_and_auto_approval(engine, store):
    munich = engine.offer_to_quote(LARS, make_offer_bytes(*MUNICH))
    assert munich["status"] == "Ready" and munich["issues"] == []
    status = engine.submit(LARS, munich["quote_id"])
    assert status["outcome"] == "auto_approved"
    assert store.quote(munich["quote_id"])["quote_status"] == "Approved"

    chicago = engine.offer_to_quote(LARS, make_offer_bytes(*CHICAGO))
    assert chicago["status"] == "Fix needed"
    assert {i["rule_id"] for i in chicago["issues"]} >= {"R4", "R5", "R10"}


def test_auto_approve_above_limit_is_blocked_and_logged(engine, store, audit):
    chicago = engine.offer_to_quote(LARS, make_offer_bytes(*CHICAGO))
    fake = {"outcome": "auto_approved", "reasons": [], "chain": [], "expected_days": 0, "ooo_alternative": None}
    with pytest.raises(GuardrailError):
        engine._auto_approve(LARS, chicago["quote_id"], fake, "gui")
    assert audit.entries(quote_id=chicago["quote_id"])[-1]["step"] == "auto_approve_blocked"
    assert store.quote(chicago["quote_id"])["quote_status"] == "Draft"


def test_explain_rejection(engine):
    card = engine.explain_rejection(LARS, HERO)
    assert "PHASING_NONCOMPLIANT" in card["text"] and "31%" in card["text"]  # approver's own comment
    with pytest.raises(WorkflowError):
        engine.explain_rejection(LARS, engine.offer_to_quote(LARS, make_offer_bytes(*MUNICH))["quote_id"])


def test_ooo_nudges_and_reroute(engine, bus, store):
    wid = fix_hero(engine)["quote_id"]
    engine.submit(LARS, wid)
    assert engine.simulate_ooo("APPR-005", True) == [wid]
    nudge = bus.messages(LARS)[-1]
    assert nudge["card"]["type"] == "reroute" and nudge["card"]["to"]["name"] == "Katrin Vogel"
    assert bus.tasks(LARS)[-1]["kind"] == "approver_ooo"
    engine.reroute(LARS, wid, "APPR-002")
    assert store.quote(wid)["first_approver_id"] == "APPR-002"


def test_an_older_confirmation_expires_once_another_is_applied(engine):
    older = engine.propose_fix(LARS, HERO, ["R3:quote"])
    newer = engine.propose_fix(LARS, HERO, ["R3:quote", "R7:BOM-00143", "R5:BOM-00142"])
    engine.confirm(LARS, newer["run_id"], newer["token"], texts={"R5:BOM-00142": "Customer doesn't need AI capacity in year 1"})
    with pytest.raises(WorkflowError, match="expired"):
        engine.confirm(LARS, older["run_id"], older["token"])
