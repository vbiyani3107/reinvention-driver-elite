"""Append-only audit log: every action from the GUI, the chat and the agents."""
from __future__ import annotations

import datetime as dt
import json
import sqlite3
from typing import List, Optional


class Audit:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def record(self, actor: str, workflow: str, step: str, quote_id: Optional[str] = None,
               on_behalf_of: Optional[str] = None, channel: str = "system", input=None, output=None,
               rule_set_version: Optional[str] = None, confidence: Optional[float] = None,
               confirmed_by: Optional[str] = None, reason: Optional[str] = None,
               gateway: Optional[str] = None) -> int:
        dump = lambda v: None if v is None else json.dumps(v, default=str)
        cur = self.conn.execute(
            """INSERT INTO audit_log (timestamp, actor, on_behalf_of, channel, gateway, workflow, step, quote_id,
               input, output, rule_set_version, confidence, confirmed_by, reason)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (dt.datetime.now().isoformat(timespec="seconds"), actor, on_behalf_of, channel, gateway, workflow, step,
             quote_id, dump(input), dump(output), rule_set_version, confidence, confirmed_by, reason),
        )
        self.conn.commit()
        return cur.lastrowid

    def entries(self, quote_id: Optional[str] = None, user_id: Optional[str] = None) -> List[dict]:
        sql, args = "SELECT * FROM audit_log WHERE 1=1", []
        if quote_id:
            sql += " AND quote_id=?"
            args.append(quote_id)
        if user_id:
            sql += " AND on_behalf_of=?"
            args.append(user_id)
        out = []
        for row in self.conn.execute(sql + " ORDER BY id", args).fetchall():
            entry = dict(row)
            for key in ("input", "output"):
                entry[key] = json.loads(entry[key]) if entry[key] else None
            out.append(entry)
        return out
