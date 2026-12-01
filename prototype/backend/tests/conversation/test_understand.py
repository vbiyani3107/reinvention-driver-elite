from __future__ import annotations

import json

from app.orchestrator.conversation.understand import (
    KeywordUnderstander, ModelUnderstander, control, is_question, resolve)
from tests.conversation.fakes import HERO, HERO_V1, LARS, MUNICH, FakeModel


def test_control_words():
    assert control("yes") == "confirm"
    assert control("Yes, go ahead.") == "confirm"
    assert control("do it") == "confirm"
    assert control("cancel") == "cancel"
    assert control("never mind") == "cancel"
    assert control("yes but change the price") is None
    assert control("submit it") is None


def test_resolve_quote_id_version_account_and_context(deals):
    assert resolve("check q-2025-00033", LARS, deals).quote == HERO
    assert resolve("why was v1 rejected?", LARS, deals, HERO).quote == HERO_V1
    refs = resolve("check van der berg", LARS, deals)
    assert (refs.quote, refs.how) == (HERO, "account")  # latest version of that opportunity
    assert resolve("check the munich tech deal", LARS, deals).quote == MUNICH
    assert resolve("will it pass?", LARS, deals, HERO).how == "context"
    assert resolve("will it pass?", LARS, deals).quote is None


def test_resolve_several_accounts_and_other_seller(deals):
    assert resolve("van der berg or munich tech?", LARS, deals).candidates == [HERO, MUNICH]
    assert resolve("check AE-021's deals", LARS, deals).other_user == "AE-021"
    assert resolve("check my deals, I am AE-009", LARS, deals).other_user is None


def test_question_forms():
    assert is_question("can I submit this?")
    assert is_question("should I remove the AI unit")
    assert not is_question("submit it")
    assert not is_question("fix the phasing, swap the sunset SKU and remove the AI unit")


def test_keywords_single_intent_with_slots(catalogue):
    k = KeywordUnderstander(catalogue)
    [fix] = k.understand("fix the phasing, swap the sunset SKU and remove the AI unit")
    assert fix.name == "apply_fix" and set(fix.slots["fix_kinds"]) == {"R3", "R7", "remove"}
    [sub] = k.understand("submit it anyway because the customer signs Friday")
    assert sub.name == "submit" and sub.slots["override_reason"] == "the customer signs Friday"
    [ask] = k.understand("which of my deals are stuck?")
    assert ask.name == "ask" and ask.slots["question"] == "which of my deals are stuck?" and ask.confidence < 0.7


def test_keywords_split_merge_and_question(catalogue):
    k = KeywordUnderstander(catalogue)
    assert [i.name for i in k.understand("fix the phasing then submit it")] == ["apply_fix", "submit"]
    assert [i.name for i in k.understand("fix everything and then submit")] == ["apply_fix", "submit"]
    merged = k.understand("swap the sunset SKU; remove the AI unit")
    assert [i.name for i in merged] == ["apply_fix"] and set(merged[0].slots["fix_kinds"]) == {"R7", "remove"}
    both = k.understand("can I fix the phasing then submit?")
    assert [i.is_question for i in both] == [True, True]
    assert k.understand("   ") == []


def reply(*intents) -> str:
    return json.dumps({"intents": list(intents)})


def test_model_output_is_checked_against_the_catalogue(catalogue):
    model = FakeModel([reply(
        {"name": "apply_fix", "slots": {"quote": "q-2025-00033", "fix_kinds": ["R3", "R99"], "colour": "red"},
         "confidence": 0.95, "is_question": False},
        {"name": "launch_rocket", "slots": {}},
        {"name": "submit", "slots": {"quote": "Van der Berg"}, "confidence": "high"})])
    intents = ModelUnderstander(model, catalogue, KeywordUnderstander(catalogue)).understand("fix it then submit")
    assert [i.name for i in intents] == ["apply_fix", "submit"]
    assert intents[0].slots == {"quote": HERO, "fix_kinds": ["R3"]} and intents[0].source == "llm"
    assert "quote" not in intents[1].slots and intents[1].confidence == 0.5


def test_model_failures_fall_back_to_keywords(catalogue):
    keywords = KeywordUnderstander(catalogue)
    for model in (FakeModel(["not json"]), FakeModel([None]), FakeModel([], available=False)):
        [intent] = ModelUnderstander(model, catalogue, keywords).understand("submit it")
        assert (intent.name, intent.source) == ("submit", "keywords")


def test_model_empty_list_means_unclear(catalogue):
    model = FakeModel([reply()])
    assert ModelUnderstander(model, catalogue, KeywordUnderstander(catalogue)).understand("hmm") == []


def test_model_sees_text_and_summary_only(catalogue):
    model = FakeModel([reply({"name": "ask", "slots": {}, "confidence": 0.9})])
    ModelUnderstander(model, catalogue, KeywordUnderstander(catalogue)).understand(
        "what does R3 mean?", {"current_quote": HERO, "pending": "confirm", "queue": []})
    assert "what does R3 mean?" in model.prompts[0] and '"pending": "confirm"' in model.prompts[0]
