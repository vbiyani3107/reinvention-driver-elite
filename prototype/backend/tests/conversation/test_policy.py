from __future__ import annotations

import pytest

from app.orchestrator.conversation.policy import READ_ONLY_CHAT, Policy
from app.orchestrator.conversation.ports import Intent
from tests.conversation.fakes import HERO, LARS, OTHER


@pytest.fixture
def policy(catalogue, deals):
    return Policy(catalogue, deals)


def kind(policy, name, persona="ae", **intent):
    return policy.decide(Intent(name, intent.pop("slots", {}), **intent), LARS, persona).kind


def test_approve_is_always_refused(policy):
    d = policy.decide(Intent("approve", {"quote": HERO}), LARS, "ae")
    assert d.kind == "refuse" and "approval decision stays with a person" in d.text


def test_persona_phase_and_ownership(policy):
    assert kind(policy, "precheck", persona="approver", slots={"quote": HERO}) == "refuse"
    d = policy.decide(Intent("renewal_prep", {}), LARS, "ae")
    assert d.kind == "later" and d.text == "That arrives in the next 90 days; for now, ask the CRE."
    assert kind(policy, "precheck", slots={"quote": OTHER}) == "refuse"
    assert kind(policy, "precheck", slots={"other_user": "AE-021"}) == "refuse"
    assert kind(policy, "submit", slots={"quote": "Q-2025-09999"}) == "not_found"


def test_writes_asked_as_questions_or_unsure_are_clarified(policy):
    d = policy.decide(Intent("submit", {"quote": HERO}, 0.9, True), LARS, "ae")
    assert d.kind == "clarify" and d.text == f"Do you want me to submit {HERO} now?"
    assert kind(policy, "apply_fix", slots={"quote": HERO}, confidence=0.5) == "clarify"
    assert kind(policy, "precheck", slots={"quote": HERO}, is_question=True) == "plan"  # reads never clarify


def test_missing_quote_and_plain_plan(policy):
    assert kind(policy, "precheck") == "choose_deal"
    assert kind(policy, "submit", slots={"quote": HERO}) == "clarify"  # chat always asks before submitting
    assert kind(policy, "submit", slots={"quote": HERO}, source="confirmed") == "plan"
    assert kind(policy, "apply_fix", slots={"quote": HERO}) == "plan"
    assert kind(policy, "ask") == "plan"
    assert kind(policy, "help", persona="approver") == "plan"


def test_qe_reads_any_quote_but_never_writes(policy):
    assert kind(policy, "precheck", persona="qe", slots={"quote": OTHER}) == "plan"
    assert kind(policy, "precheck", persona="qe", slots={"quote": HERO}) == "plan"
    assert kind(policy, "explain_rejection", persona="qe", slots={"quote": OTHER}) == "plan"
    assert kind(policy, "precheck", persona="qe", slots={"quote": OTHER, "other_user": "AE-021"}) == "plan"
    assert kind(policy, "precheck", persona="qe", slots={"quote": "Q-2025-09999"}) == "not_found"
    assert kind(policy, "precheck", persona="qe") == "choose_deal"
    assert kind(policy, "help", persona="qe") == "plan" and kind(policy, "ask", persona="qe") == "plan"
    for name in ("submit", "apply_fix", "offer", "renewal_prep"):
        d = policy.decide(Intent(name, {"quote": HERO}, source="confirmed"), "QE-01", "qe")
        assert (d.kind, d.text) == ("refuse", READ_ONLY_CHAT)
    assert "approval decision stays with a person" in policy.decide(Intent("approve", {}), "QE-01", "qe").text
    assert kind(policy, "renewal_watch", persona="qe") == "refuse"  # a read the QE persona isn't given
    assert kind(policy, "precheck", slots={"quote": OTHER}) == "refuse"  # sellers keep the ownership rule
