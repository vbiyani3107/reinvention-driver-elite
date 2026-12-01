"""Replay every historical quote through rule set v1 and print what the pre-check finds."""
from __future__ import annotations

from collections import Counter

from app.config import Settings
from app.rules.engine import check
from app.rules.ruleset import RULESET
from app.store.db import connect
from app.store.deal_store import DealStore


def replay(store: DealStore) -> dict:
    cat = store.catalogue()
    rows = store._all("SELECT quote_id, quote_status FROM quote_header WHERE quote_id NOT LIKE 'Q-2026-W%'")
    by_status: Counter = Counter()
    caught: Counter = Counter()
    rule_hits: Counter = Counter()
    for r in rows:
        issues = check(store.bundle(r["quote_id"]), cat)
        by_status[r["quote_status"]] += 1
        if any(i.severity == "red" for i in issues):
            caught[r["quote_status"]] += 1
        rule_hits.update({i.rule_id for i in issues})
    return {
        "rule_set_version": RULESET["version"],
        "rejected": by_status["Rejected"],
        "rejected_with_red_issue": caught["Rejected"],
        "approved": by_status["Approved"],
        "approved_with_red_issue": caught["Approved"],
        "quotes_hit_per_rule": dict(sorted(rule_hits.items())),
    }


if __name__ == "__main__":
    s = Settings()
    for k, v in replay(DealStore(connect(":memory:", s.data_dir, s.seed_dir))).items():
        print(f"{k}: {v}")
