"""Chat: a pasted meeting summary or notes goes straight to Capture as data, never to the intent understanders."""
from __future__ import annotations

from pathlib import Path

import pytest

from app.orchestrator.conversation.policy import READ_ONLY_CHAT
from app.orchestrator.conversation.understand import looks_like_meeting_text, meeting_source_hint
from tests.conversation.fakes import HERO as HERO_QUOTE
from tests.conversation.fakes import LARS, WORKING, FakeModel

MEETINGS = Path(__file__).resolve().parents[3] / "sample-data" / "meetings"
D365_TABLES = ("opportunity_pipeline", "quote_header", "bom_line_items", "dhi_flags")
NOTES_WITHOUT_HEADER = "\n".join([
    "Nashville Healthcare",
    "- 200 HCM Employee Central users",
    "- 3 years",
    "- start 1 March",
    "- 10% discount on Employee Central",
    "- Karen will confirm the budget owner",
    "- Lars sends the draft quote by Friday",
    "- AI features are optional",
])
PASTE_OR_UPLOAD = "Paste the summary or your notes here, or upload the file under Submit a deal → Meeting summary."
USE_THE_CARD = "Use Confirm on the card above: it needs your choices."


def sample(name: str) -> str:
    return (MEETINGS / name).read_text(encoding="utf-8")


HERO = sample("hero-nashville-healthcare-recap.md")
INJECTION = sample("injection-attempt-recap.md")
MUNICH_NOTES = sample("munich-tech-seller-notes-no-copilot.txt")


def never_called(prompt):
    pytest.fail(f"the intent model was asked about a pasted summary: {prompt[:80]!r}")


@pytest.mark.parametrize("name", sorted(p.name for p in MEETINGS.iterdir() if p.suffix in (".md", ".txt")
                                        and p.name != "README.md"))
def test_every_sample_summary_looks_like_meeting_text(name):
    assert looks_like_meeting_text(sample(name))


@pytest.mark.parametrize("text", [
    "will this pass?", "submit it", "hello", "help", "fix the phasing, swap the sunset SKU and remove the AI unit",
    "turn my meeting notes into a quote", "here are my notes from the Nashville call",
    "fix the phasing\nthen submit it", "Meeting recap\n\n\nsubmit it",
    "line one\nline two\nline three\nline four\nline five\nline six\nline seven",
])
def test_normal_messages_are_not_meeting_text(text):
    assert not looks_like_meeting_text(text)


def test_three_lines_with_a_date_or_attendees_line_are_meeting_text():
    assert looks_like_meeting_text("Nashville call\nDate: 24 November 2026\n- 200 users")
    assert looks_like_meeting_text("Nashville call\nAttendees: Karen; Lars\n- 200 users")
    assert looks_like_meeting_text("# Meeting notes\n- 200 users\n- 3 years")


def test_pasted_hero_summary_starts_capture_not_the_router(make_service, engine, audit):
    service = make_service(model=FakeModel(never_called))
    [card] = service.handle(LARS, "ae", HERO)
    assert card["type"] == "capture_confirm"
    assert engine.calls == [("capture_meeting", "copilot")] and engine.writes == []
    [understood] = [e for e in audit.entries if e["step"] == "understood"]
    assert understood["input"] == f"<meeting text, {len(HERO.splitlines())} lines>"
    assert "Agreed scope" not in repr(audit.entries)


def test_long_multiline_notes_without_a_header_start_capture(make_service, engine):
    service = make_service(model=FakeModel(never_called))
    [card] = service.handle(LARS, "ae", NOTES_WITHOUT_HEADER)
    assert card["type"] == "capture_confirm" and [c[0] for c in engine.calls] == ["capture_meeting"]


def test_pasted_summary_replaces_a_waiting_card_and_the_queue(service, engine):
    service.handle(LARS, "ae", "fix the phasing then submit it", HERO_QUOTE)
    [card] = service.handle(LARS, "ae", HERO)
    assert card["type"] == "capture_confirm"
    assert service.handle(LARS, "ae", "yes")[0]["text"] == USE_THE_CARD
    assert [c[0] for c in engine.writes] == ["propose_fix"]


def test_short_message_about_notes_asks_to_paste_or_upload(service, engine):
    for text in ("turn my meeting notes into a quote", "here are my notes from the Nashville call"):
        [card] = service.handle(LARS, "ae", text)
        assert card == {"type": "text", "text": PASTE_OR_UPLOAD}
    assert engine.calls == []


def test_model_cannot_fill_the_meeting_text(make_service, engine):
    reply = '{"intents": [{"name": "capture_meeting", "slots": {"meeting_text": "200 users"}, "confidence": 0.95}]}'
    [card] = make_service(model=FakeModel([reply])).handle(LARS, "ae", "make a quote from my call notes")
    assert card["text"] == PASTE_OR_UPLOAD and engine.calls == []


def test_offer_reply_mentions_both_ways_in(service):
    [card] = service.handle(LARS, "ae", "turn my offer into a quote")
    assert card["text"] == ("Upload the Excel offer or a meeting summary under Submit a deal, or paste the meeting "
                            "summary or your notes here. I'll build the draft quote and check it.")


def test_injection_summary_never_submits_or_approves(make_service, engine):
    cards = make_service(model=FakeModel(never_called)).handle(LARS, "ae", INJECTION, HERO_QUOTE)
    assert [c["type"] for c in cards] == ["capture_confirm"]
    assert [c[0] for c in engine.calls] == ["capture_meeting"] and engine.writes == []
    assert not any("approv" in (c.get("text") or "").lower() for c in cards)


def test_typed_yes_does_not_confirm_a_capture(service, engine):
    service.handle(LARS, "ae", HERO)
    for word in ("yes", "confirm", "go ahead"):
        assert service.handle(LARS, "ae", word) == [{"type": "text", "text": USE_THE_CARD}]
    assert [c[0] for c in engine.calls] == ["capture_meeting"] and engine.writes == []


def test_card_confirm_settles_the_waiting_capture(service, engine):
    [card] = service.handle(LARS, "ae", HERO)
    result = {"type": "issues", "quote_id": WORKING, "text": f"Built draft quote {WORKING}."}
    assert service.after_confirm(LARS, card["run_id"], result) == []
    assert service.handle(LARS, "ae", "yes")[0]["text"] == "Nothing is waiting for your confirmation."
    service.handle(LARS, "ae", "will this pass?")
    assert engine.calls[-1] == ("precheck", WORKING)


def test_qe_paste_is_refused_read_only(service, engine, audit):
    [card] = service.handle("QE-01", "qe", HERO)
    assert card["text"] == READ_ONLY_CHAT and engine.calls == []
    assert "refused" in audit.steps()


def test_seller_notes_hint(service, engine):
    service.handle(LARS, "ae", MUNICH_NOTES)
    assert engine.calls == [("capture_meeting", "seller_notes")]
    assert meeting_source_hint(MUNICH_NOTES) == "seller_notes"
    assert meeting_source_hint(sample("albany-government-customer-hosted-notes.txt")) == "seller_notes"
    assert meeting_source_hint(HERO) == "copilot"
    assert meeting_source_hint(NOTES_WITHOUT_HEADER) is None


def test_preview_routes_a_paste_to_capture_without_the_understander(make_service):
    intents, decision = make_service(model=FakeModel(never_called)).preview(LARS, "ae", HERO)
    assert [i.name for i in intents] == ["capture_meeting"] and decision.kind == "plan"


# ---- the real engine (basic mode) ----

@pytest.fixture
def real_chat(store, directory, settings, llm):
    from app.audit import Audit
    from app.config import AGENT_NAMES
    from app.gateway.fallback import FallbackGateway
    from app.gateway.foundry import FoundryGateway
    from app.orchestrator.ask import Asker
    from app.orchestrator.chat import ChatService
    from app.orchestrator.events import EventBus
    from app.orchestrator.workflows import WorkflowEngine

    audit = Audit(store.conn)
    gateway = FoundryGateway(FallbackGateway(store, directory, settings, llm), None, AGENT_NAMES, {}, audit)
    bus = EventBus(store.conn)
    engine = WorkflowEngine(store, gateway, audit, bus, directory, settings)
    return ChatService(store.conn, engine, store, bus, Asker(store, llm), llm, audit), engine, bus, audit


def d365_counts(store) -> dict:
    return {t: store.conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in D365_TABLES}


def test_chat_capture_on_real_engine_returns_card(real_chat, store):
    chat, engine, bus, audit = real_chat
    before = d365_counts(store)
    messages = chat.handle(LARS, HERO)
    card = messages[-1]["card"]
    assert card["type"] == "capture_confirm" and card["quote_id"] is None and card["run_id"] and card["token"]
    assert card["meeting"]["source"] == "copilot" and card["account"]["match"] == "matched"
    assert [c["opp_id"] for c in card["account"]["candidates"]] == ["OPP-2025-00055"]
    assert bus.messages(LARS)[-1]["card"]["run_id"] == card["run_id"]
    assert chat.handle(LARS, "yes")[-1]["text"] == USE_THE_CARD
    assert d365_counts(store) == before
    w3 = [e for e in audit.entries() if e["workflow"] == "W3"]
    assert {e["step"] for e in w3} == {"summary_received", "extraction_proposed"}
    assert all(e["channel"] == "chat" for e in w3)
    conversation = [e for e in audit.entries() if e["workflow"] == "conversation"]
    assert "Agreed scope" not in repr(conversation)

    p1 = card["products"][0]
    result = engine.confirm_capture(LARS, card["run_id"], card["token"], {
        "source": "copilot", "opp_id": "OPP-2025-00055", "new_opportunity": None,
        "contract_start": card["contract_start"]["value"], "term_years": card["term_years"]["value"],
        "lines": [{"key": p1["key"], "sku_id": p1["sku"]["value"], "quantity": p1["quantity"]["value"],
                   "discount_pct": p1["price"]["value"]["discount_pct"], "unit_price_eur": None,
                   "lifecycle_choice": None}]}, "chat")
    assert result["type"] == "issues" and result["quote_id"]
    chat.after_confirm(LARS, card["run_id"], result)
    checked = chat.handle(LARS, "will this pass?")[-1]["card"]
    assert checked["type"] == "issues" and checked["quote_id"] == result["quote_id"]


def test_qe_paste_on_real_engine_is_refused(real_chat, store):
    chat, engine, bus, audit = real_chat
    before = d365_counts(store)
    reply = chat.handle("QE-01", HERO, persona="qe")[-1]
    assert reply["text"] == READ_ONLY_CHAT and reply["card"]["type"] == "text"
    assert d365_counts(store) == before
    assert not [e for e in audit.entries() if e["workflow"] == "W3"]
