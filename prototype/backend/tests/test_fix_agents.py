from __future__ import annotations

import pytest

from app.agents_fallback import configuration, deal_checker
from app.agents_fallback.fixes import OWNER
from app.rules.engine import check

HERO = "Q-2025-00033"


def fixes_for(store, quote_id):
    b, cat = store.bundle(quote_id), store.catalogue()
    out = {}
    for agent in (configuration, deal_checker):
        out.update({f["fix_id"]: f for f in agent.run(b, cat)["fixes"]})
    return out


def test_each_agent_checks_only_its_own_rules(store):
    b, cat = store.bundle(HERO), store.catalogue()
    assert {i["key"] for i in configuration.run(b, cat)["issues"]} == {"R3:quote", "R7:BOM-00143"}
    assert {i["key"] for i in deal_checker.run(b, cat)["issues"]} == {"R5:BOM-00142", "R11:FLAG-00073"}
    assert set(configuration.RULES) | set(deal_checker.RULES) == set(OWNER)
    assert not set(configuration.RULES) & set(deal_checker.RULES)
    assert configuration.run(b, cat, only=["R5"])["issues"] == []


def test_hero_fix_buckets(store):
    f = fixes_for(store, HERO)
    assert f["R3:quote"]["bucket"] == "suggested"
    assert f["R5:BOM-00142"]["bucket"] == "suggested" and f["R5:BOM-00142"]["needs_reason"]  # remove auto-attached AI unit
    assert f["R5:BOM-00142"]["changes"] == [{"op": "remove_line", "bom_id": "BOM-00142", "reason": None}]
    assert f["R7:BOM-00143"]["changes"] == [{"op": "swap_sku", "bom_id": "BOM-00143", "sku_id": "NX-ERP-FI-TNT"}]
    assert f["R11:FLAG-00073"]["bucket"] == "ae_must_provide" and f["R11:FLAG-00073"]["needs_text"]


def test_line_value_fixes_recheck_phasing(store):
    f = fixes_for(store, HERO)
    assert "R3" in f["R7:BOM-00143"]["recheck"] and "R3" in f["R5:BOM-00142"]["recheck"]


def test_given_issues_are_split_by_owner(store):
    b, cat = store.bundle(HERO), store.catalogue()
    issues = [i.to_dict() for i in check(b, cat)]
    assert [f["fix_id"] for f in configuration.run(b, cat, issues=issues)["fixes"]] == ["R3:quote", "R7:BOM-00143"]


def test_rephase_reaches_fifty_percent(store):
    b = store.bundle(HERO)
    fix = fixes_for(store, HERO)["R3:quote"]
    qid, m = store.ensure_working(HERO)
    for c in fix["changes"]:
        store.apply_change(qid, dict(c, bom_id=m[c["bom_id"]]))
    assert not [i for i in check(store.bundle(qid), store.catalogue(), only=["R3"])]
    assert fix["eur_effect"] == pytest.approx(0.5 * 216345.63 - 46998.27 + 1, abs=1.0)
    assert b["header"]["quote_status"] == "Rejected"  # history untouched


def test_price_below_lep_fix(store):
    b = store.bundle(HERO)
    line = dict(b["lines"][0], net_price_per_unit_eur=4000.0, is_lep_compliant=False)  # LEP is 4060
    b["lines"] = [line] + b["lines"][1:]
    issue = next(i for i in check(b, store.catalogue(), only=["R4"]))
    fix = configuration.propose(issue, b, store.catalogue())
    assert fix.bucket == "suggested"
    assert fix.changes[0]["fields"]["net_price_per_unit_eur"] == 4060.0
    assert fix.eur_effect == pytest.approx(60.0)
    assert "R3" in fix.recheck
