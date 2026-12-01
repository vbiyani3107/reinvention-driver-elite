from __future__ import annotations

from app.store.db import reset
from app.store.meetings import MeetingStore

HERO = dict(
    source="copilot", seller_id="AE-009", text="Meeting recap: Nashville Healthcare HCM expansion\n...",
    title="Meeting recap: Nashville Healthcare HCM expansion", meeting_date="2026-11-24",
    organizer_text="Lars Brandt (Nexlara)",
    attendees=["Karen Ellis (CIO, Nashville Healthcare)", "Marcus Webb (HR Director, Nashville Healthcare)",
               "Lars Brandt (Nexlara)"],
    filename="hero-nashville-healthcare-recap.docx", matched_opp_id="OPP-2025-00055",
)


def test_meeting_round_trip_and_links(store):
    meetings = MeetingStore(store.conn)
    mid = meetings.add(**HERO)
    assert mid == "MTG-0001"
    rec = meetings.get(mid)
    assert rec["meeting_id"] == mid
    assert rec["status"] == "proposed"
    assert rec["seller_id"] == "AE-009"
    assert rec["attendees"] == HERO["attendees"]
    assert rec["matched_opp_id"] == "OPP-2025-00055"
    assert rec["meeting_date"] == "2026-11-24"
    assert rec["opp_id"] is None and rec["quote_id"] is None
    assert rec["created_at"]
    assert meetings.for_quote("Q-2026-W0001") is None

    meetings.mark_draft(mid, "OPP-2025-00055", "Q-2026-W0001")
    linked = meetings.for_quote("Q-2026-W0001")
    assert linked["meeting_id"] == mid
    assert linked["status"] == "draft_created"
    assert linked["opp_id"] == "OPP-2025-00055"

    second = meetings.add(**dict(HERO, source="seller_notes", meeting_date=None, attendees=[],
                                 filename=None, matched_opp_id=None))
    assert second == "MTG-0002"
    rec2 = meetings.get(second)
    assert rec2["meeting_date"] is None and rec2["attendees"] == [] and rec2["matched_opp_id"] is None
    meetings.mark_discarded(second)
    assert meetings.get(second)["status"] == "discarded"
    assert meetings.get("MTG-9999") is None


def test_meeting_add_commits(store):
    meetings = MeetingStore(store.conn)
    meetings.add(**HERO)
    assert not store.conn.in_transaction


def test_reset_drops_meeting_summaries(store, settings):
    meetings = MeetingStore(store.conn)
    meetings.add(**HERO)
    reset(store.conn, settings.data_dir, settings.seed_dir)
    assert store.conn.execute("SELECT COUNT(*) FROM meeting_summaries").fetchone()[0] == 0
    assert meetings.add(**HERO) == "MTG-0001"
