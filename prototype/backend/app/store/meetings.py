"""Meeting summaries pasted or uploaded by sellers. An app table standing in for Copilot/Graph, not for D365."""
from __future__ import annotations

import datetime as dt
import json
import sqlite3
from typing import List, Optional


class MeetingStore:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def _next_id(self) -> str:
        rows = self.conn.execute("SELECT meeting_id FROM meeting_summaries").fetchall()
        numbers = [int(r[0][len("MTG-"):]) for r in rows if r[0][len("MTG-"):].isdigit()]
        return f"MTG-{max(numbers, default=0) + 1:04d}"

    def add(self, *, source: str, seller_id: str, text: str, title: Optional[str], meeting_date: Optional[str],
            organizer_text: Optional[str], attendees: List[str], filename: Optional[str],
            matched_opp_id: Optional[str]) -> str:
        meeting_id = self._next_id()
        self.conn.execute(
            """INSERT INTO meeting_summaries (meeting_id, source, title, meeting_date, organizer_text, attendees,
               seller_id, filename, text, matched_opp_id, opp_id, quote_id, status, created_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,NULL,NULL,'proposed',?)""",
            (meeting_id, source, title, meeting_date or "", organizer_text, json.dumps(list(attendees)),
             seller_id, filename, text, matched_opp_id, dt.datetime.now().isoformat(timespec="seconds")),
        )
        self.conn.commit()
        return meeting_id

    def _one(self, sql: str, args: tuple) -> Optional[dict]:
        cur = self.conn.execute(sql, args)
        row = cur.fetchone()
        if row is None:
            return None
        rec = {d[0]: (None if row[i] == "" else row[i]) for i, d in enumerate(cur.description)}
        rec["attendees"] = json.loads(rec["attendees"]) if rec["attendees"] else []
        return rec

    def get(self, meeting_id: str) -> Optional[dict]:
        return self._one("SELECT * FROM meeting_summaries WHERE meeting_id=?", (meeting_id,))

    def for_quote(self, quote_id: str) -> Optional[dict]:
        return self._one("SELECT * FROM meeting_summaries WHERE quote_id=? ORDER BY meeting_id DESC", (quote_id,))

    def _set(self, meeting_id: str, fields: dict) -> None:
        sets = ", ".join(f"{k}=?" for k in fields)
        cur = self.conn.execute(f"UPDATE meeting_summaries SET {sets} WHERE meeting_id=?",
                                [*fields.values(), meeting_id])
        if cur.rowcount == 0:
            raise KeyError(meeting_id)
        self.conn.commit()

    def mark_draft(self, meeting_id: str, opp_id: str, quote_id: str) -> None:
        self._set(meeting_id, {"opp_id": opp_id, "quote_id": quote_id, "status": "draft_created"})

    def mark_discarded(self, meeting_id: str) -> None:
        self._set(meeting_id, {"status": "discarded"})
