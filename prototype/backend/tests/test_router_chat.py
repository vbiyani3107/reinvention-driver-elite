from __future__ import annotations

LARS, HERO = "AE-009", "Q-2025-00033"


def card(messages):
    return messages[-1]["card"]


def test_chat_demo_flow_in_basic_mode(chat):
    msgs = chat.handle(LARS, "will this pass?", HERO)
    assert msgs[0]["role"] == "user" and card(msgs)["type"] == "issues"

    confirm = card(chat.handle(LARS, "fix the phasing, swap the sunset SKU and remove the AI unit", HERO))
    assert confirm["type"] == "confirm" and {i["fix_id"] for i in confirm["items"]} == {"R3:quote", "R7:BOM-00143", "R5:BOM-00142"}
    assert chat.handle(LARS, "yes")[-1]["text"] == "What reason should I record for this change?"
    fixed = card(chat.handle(LARS, "Customer doesn't need AI capacity in year 1"))
    assert fixed["type"] == "issues" and fixed["status"] == "Needs approval"

    assert card(chat.handle(LARS, "submit it"))["type"] == "clarify"
    status = card(chat.handle(LARS, "yes"))
    assert status["type"] == "status" and status["outcome"] == "human"

    rejection = chat.handle(LARS, "why was v2 rejected?", "Q-2025-00028")[-1]
    assert "PHASING_NONCOMPLIANT" in rejection["text"]


def test_question_never_submits(chat, store):
    assert card(chat.handle(LARS, "can I submit this?", HERO))["type"] == "clarify"
    assert store.quote(HERO)["quote_status"] == "Rejected"


def test_chat_resolves_account_and_asks_which_deal(chat):
    assert card(chat.handle(LARS, "check van der berg", None))["quote_id"] == "Q-2025-00009"  # latest version
    choose = card(chat.handle(LARS, "will it pass?", "Q-2025-00009"))
    assert choose["type"] == "issues"
    fresh = card(chat.handle("AE-005", "will it pass?", None))
    assert fresh["type"] == "choose_deal" and fresh["options"] and all(o["message"] for o in fresh["options"])


def test_other_sellers_quote_is_refused(chat):
    reply = chat.handle(LARS, "will Q-2025-00001 pass?", None)[-1]
    assert "belongs to another seller" in reply["text"]


def test_button_confirm_offers_the_next_queued_step(chat, engine):
    confirm = card(chat.handle(LARS, "fix the phasing then submit it", HERO))
    assert confirm["type"] == "confirm"
    result = engine.confirm(LARS, confirm["run_id"], confirm["token"], channel="gui")
    chat.after_confirm(LARS, confirm["run_id"], result)
    assert card(chat.bus.messages(LARS))["type"] == "next_step"


def test_ask_is_read_only_basic(chat, store):
    statuses = lambda: [q["quote_status"] for q in store.quotes_for(LARS)]
    before = statuses()
    reply = chat.handle(LARS, "list my deals", None)[-1]
    assert "Van der Berg Holdings" in reply["text"] and statuses() == before
