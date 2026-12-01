from __future__ import annotations

import pytest

from app.rules.engine import Issue, check

# Measured on rule set v1 (see Task 3 Step 4). Update only if the rules change.
REPLAY_MIN_CAUGHT = 44

HERO = "Q-2025-00033"


def keys(issues):
    return {(i.rule_id, i.severity, i.bom_id or i.flag_id) for i in issues}


def test_hero_quote_issues(store):
    issues = check(store.bundle(HERO), store.catalogue())
    assert keys(issues) == {
        ("R3", "red", None),
        ("R5", "red", "BOM-00142"),
        ("R7", "amber", "BOM-00143"),
        ("R11", "red", "FLAG-00073"),
    }
    phasing = next(i for i in issues if i.rule_id == "R3")
    assert phasing.facts["share"] == pytest.approx(0.2172, abs=1e-3)
    assert phasing.key == "R3:quote"


def test_only_runs_selected_rules(store):
    issues = check(store.bundle(HERO), store.catalogue(), only=["R5"])
    assert {i.rule_id for i in issues} == {"R5"}


def test_issue_round_trip():
    i = Issue("R4", "red", "x", {"net": 1.0}, bom_id="B1", sku_id="S1")
    assert Issue.from_dict(i.to_dict()) == i
    assert i.to_dict()["key"] == "R4:B1"


def test_mcca_and_custom_terms_rules(store):
    b = store.bundle(HERO)
    b["header"] = dict(b["header"], t_and_c_type="MCCA Fallback", mcca_status="Not Signed")
    assert {i.rule_id for i in check(b, store.catalogue(), only=["R8"])} == {"R8"}
    b["header"] = dict(b["header"], t_and_c_type="Custom")
    assert {i.rule_id for i in check(b, store.catalogue(), only=["R9"])} == {"R9"}


def test_removed_or_justified_lines_are_ignored(store):
    b = store.bundle(HERO)
    b["lines"] = [l for l in b["lines"] if l["bom_id"] != "BOM-00143"]  # sunset line gone
    rules = {i.rule_id for i in check(b, store.catalogue())}
    assert "R7" not in rules and "R11" not in rules  # flag points at a SKU no longer on the quote


def test_replay_over_rejected_quotes(store):
    from scripts.replay import replay

    report = replay(store)
    assert report["rejected"] == 49
    assert report["rejected_with_red_issue"] >= REPLAY_MIN_CAUGHT
    assert report["rule_set_version"] == "v1"
