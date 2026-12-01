from __future__ import annotations

import json

from tests.conversation.fakes import HERO, LARS, OTHER, WORKING, FakeModel


def test_fix_then_submit_runs_in_order_with_a_gate_each(service, engine):
    plan, gate = service.handle(LARS, "ae", "fix the phasing then submit it", HERO)
    assert plan["text"] == "I'll do 2 things: fix, then submit. I'll check with you before each change."
    assert gate["type"] == "confirm" and not any(c[0] == "submit" for c in engine.calls)
    done, nxt = service.handle(LARS, "ae", "yes")
    assert done["quote_id"] == WORKING and nxt == {
        "type": "next_step", "text": f"Next: submit {WORKING}?",
        "options": [{"label": "Yes", "message": "yes"}, {"label": "No", "message": "no"}]}
    [status] = service.handle(LARS, "ae", "yes")  # the next-step "yes" is the confirmation for submit
    assert status["type"] == "status" and engine.calls[-1] == ("submit", WORKING, None)
    assert [c[0] for c in engine.calls] == ["assess", "propose_fix", "confirm", "submit"]


def test_button_confirm_advances_the_queue(service, engine):
    service.handle(LARS, "ae", "fix the phasing then submit it", HERO)
    result = engine.confirm(LARS, "run-1", "tok-1", None, None, "gui")
    [nxt] = service.after_confirm(LARS, "run-1", result)
    assert nxt["type"] == "next_step"
    assert service.after_confirm(LARS, "run-9", result) == []  # someone else's run changes nothing


def test_no_stops_the_next_step(service, engine):
    service.handle(LARS, "ae", "check it then submit", HERO)
    assert service.handle(LARS, "ae", "no")[0]["text"] == "Cancelled. Nothing more will run."
    assert engine.writes == []


def test_failure_clears_the_queue_and_says_what_did_not_run(service, engine):
    service.handle(LARS, "ae", "fix the phasing then submit it", HERO)
    engine.fail_confirm = ValueError("The write failed; nothing was changed.")
    error, skipped = service.handle(LARS, "ae", "yes")
    assert error["text"] == "The write failed; nothing was changed."
    assert skipped["text"] == "I stopped there. Not done: submit."
    assert service.handle(LARS, "ae", "yes")[0]["text"] == "Nothing is waiting for your confirmation."


def test_queued_steps_are_checked_again_when_they_start(service, engine):
    _, issues, nxt = service.handle(LARS, "ae", f"check {HERO} then fix {OTHER}")
    assert issues["type"] == "issues" and nxt["text"] == f"Next: fix {OTHER}?"
    [refused] = service.handle(LARS, "ae", "yes")
    assert "another seller" in refused["text"] and engine.writes == []


def test_two_unclear_replies_name_the_contact(make_service, audit):
    service = make_service(model=FakeModel([json.dumps({"intents": []})] * 2))
    assert service.handle(LARS, "ae", "hmm the thing")[0]["type"] == "clarify"
    card = service.handle(LARS, "ae", "you know, the other thing")[0]
    assert card["contact"] == "FBS" and "contact_named" in audit.steps()


def test_tokens_and_run_ids_never_reach_the_model(make_service):
    replies = [json.dumps({"intents": [{"name": "apply_fix", "slots": {"fix_kinds": ["R3"]}, "confidence": 0.95}]}),
               json.dumps({"intents": [{"name": "ask", "slots": {}, "confidence": 0.9}]})]
    model = FakeModel(replies)
    service = make_service(model=model)
    assert service.handle(LARS, "ae", "sort out the phasing", HERO)[0]["type"] == "confirm"
    service.handle(LARS, "ae", "what does R3 mean?")
    assert '"pending": "confirm"' in model.prompts[1]
    assert not any("tok-" in p or "run-" in p for p in model.prompts)
