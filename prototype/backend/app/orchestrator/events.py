"""Chat messages, tasks and nudges. The assistant speaks first when something changes."""
from __future__ import annotations

import datetime as dt
import json
import sqlite3
from typing import List, Optional


def _now() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


class EventBus:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def post(self, user_id: str, role: str, text: str, card: Optional[dict] = None) -> dict:
        cur = self.conn.execute(
            "INSERT INTO chat_messages (user_id, role, text, card, created_at) VALUES (?,?,?,?,?)",
            (user_id, role, text, json.dumps(card, default=str) if card else None, _now()),
        )
        self.conn.commit()
        return {"id": cur.lastrowid, "role": role, "text": text, "card": card}

    def messages(self, user_id: str, after: int = 0) -> List[dict]:
        rows = self.conn.execute(
            "SELECT id, role, text, card, created_at FROM chat_messages WHERE user_id=? AND id>? ORDER BY id",
            (user_id, after),
        ).fetchall()
        return [dict(r, card=json.loads(r["card"]) if r["card"] else None) for r in rows]

    def add_task(self, user_id: str, kind: str, quote_id: Optional[str], title: str) -> None:
        self.conn.execute(
            "INSERT INTO tasks (user_id, kind, quote_id, title, status, created_at) VALUES (?,?,?,?, 'open', ?)",
            (user_id, kind, quote_id, title, _now()),
        )
        self.conn.commit()

    def tasks(self, user_id: str) -> List[dict]:
        rows = self.conn.execute("SELECT * FROM tasks WHERE user_id=? AND status='open' ORDER BY id", (user_id,)).fetchall()
        return [dict(r) for r in rows]

    def nudge(self, user_id: str, kind: str, quote_id: Optional[str], text: str, card: Optional[dict] = None) -> dict:
        self.add_task(user_id, kind, quote_id, text)
        return self.post(user_id, "assistant", text, card)
