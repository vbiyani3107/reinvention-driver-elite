from __future__ import annotations

import pytest

from app.agents_fallback.routing import route
from app.guardrails import GuardrailError, assert_auto_approve_allowed, assert_owner


def test_hero_with_issues_goes_to_first_approver(store, settings, directory):
    b = store.bundle("Q-2025-00033")
    issues = [{"severity": "red"}]
    d = route(b, issues, store.catalogue(), settings, directory, 5)
    assert d.outcome == "human"
    assert d.chain == [{"tier": "First Approver", "person_id": "APPR-005", "name": "Jonas Weber"}]
    assert any("not in the pre-approved catalogue" in r for r in d.reasons)
    assert d.expected_days == 5


def test_clean_catalogue_deal_under_limit_is_auto_approved(store, settings, directory):
    b = store.bundle("Q-2025-00033")
    hr = next(l for l in b["lines"] if l["sku_id"] == "NX-ERP-HR-TNT")  # eligible, 18.71% inside 22.8% band
    b["lines"] = [hr]
    d = route(b, [], store.catalogue(), settings, directory, 5)
    assert d.outcome == "auto_approved" and d.chain == []


def test_open_warning_flag_blocks_auto_approval(store, settings, directory):
    b = store.bundle("Q-2025-00033")
    hr = next(l for l in b["lines"] if l["sku_id"] == "NX-ERP-HR-TNT")
    flag = {"flag_code": "DHI-OP-002", "severity": "Warning", "status": "Open", "triggered_by_sku": None,
            "mitigation_comment": "Customer aware"}
    b["lines"], b["flags"] = [hr], [flag]
    d = route(b, [], store.catalogue(), settings, directory, 5)
    assert d.outcome == "human" and any("DHI-OP-002" in r for r in d.reasons)


def test_large_deal_adds_cfo_and_board(store, settings, directory):
    b = store.bundle("Q-2025-00033")
    b["header"] = dict(b["header"], total_acv_eur=2_500_000.0)
    tiers = [c["tier"] for c in route(b, [], store.catalogue(), settings, directory, 5).chain]
    assert tiers == ["First Approver", "MU CFO", "Board"]


def test_out_of_office_proposes_super_approver(store, settings, directory):
    directory.set_ooo("APPR-005", True)
    d = route(store.bundle("Q-2025-00033"), [{"severity": "red"}], store.catalogue(), settings, directory, 5)
    assert d.ooo_alternative["name"] == "Katrin Vogel"
    directory.set_ooo("APPR-005", False)
    assert not directory.is_ooo("APPR-005")


def test_guardrails(store, settings):
    assert_owner(store, "AE-009", "Q-2025-00033")
    with pytest.raises(GuardrailError):
        assert_owner(store, "AE-021", "Q-2025-00033")
    with pytest.raises(GuardrailError):
        assert_auto_approve_allowed({"total_acv_eur": 300000.0}, {"outcome": "auto_approved"}, settings)
    assert_auto_approve_allowed({"total_acv_eur": 20000.0}, {"outcome": "auto_approved"}, settings)
