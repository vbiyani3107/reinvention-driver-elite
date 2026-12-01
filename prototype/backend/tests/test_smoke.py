from __future__ import annotations

from scripts.smoke_test import HERO_KEYS, problems

GOOD_HEALTH = {"foundry": True, "llm_mode": "llm"}
GOOD_CARD = {"gateway": "foundry", "issues": [{"key": k} for k in HERO_KEYS]}


def test_smoke_passes_on_a_healthy_deploy():
    assert problems(GOOD_HEALTH, GOOD_CARD) == []


def test_smoke_names_each_problem():
    found = problems({"foundry": False, "llm_mode": "basic"}, {"gateway": "fallback", "issues": []})
    assert len(found) == 4
    assert any("Foundry agents" in p for p in found) and any("fallback templates" in p for p in found)
