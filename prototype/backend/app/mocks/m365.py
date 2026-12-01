"""Mock of the Microsoft 365 pieces we need: people, out-of-office, mail."""
from __future__ import annotations

import datetime as dt
import json
import sqlite3
from pathlib import Path
from typing import Dict, List


class Directory:
    def __init__(self, conn: sqlite3.Connection, approvers_path: Path):
        data = json.loads(Path(approvers_path).read_text(encoding="utf-8"))
        self.conn = conn
        self.users: List[dict] = data["users"]
        self.people: Dict[str, dict] = data["people"]
        self.market_units: Dict[str, dict] = data["market_units"]
        self.outbox: List[dict] = []

    def market_unit(self, geography: str) -> dict:
        return self.market_units.get(geography) or self.market_units["DACH"]

    def person_card(self, person_id: str, tier: str) -> dict:
        return {"tier": tier, "person_id": person_id, "name": self.people.get(person_id, {}).get("name", person_id)}

    def is_ooo(self, person_id: str) -> bool:
        return self.conn.execute("SELECT 1 FROM ooo WHERE person_id=?", (person_id,)).fetchone() is not None

    def set_ooo(self, person_id: str, on: bool) -> None:
        self.conn.execute("DELETE FROM ooo WHERE person_id=?", (person_id,))
        if on:
            self.conn.execute("INSERT INTO ooo (person_id, until) VALUES (?, ?)", (person_id, "next Monday"))
        self.conn.commit()

    def send_mail(self, to: str, subject: str, body: str) -> dict:
        msg = {"to": to, "subject": subject, "body": body, "sent_at": dt.datetime.now().isoformat(timespec="seconds")}
        self.outbox.append(msg)
        return msg
