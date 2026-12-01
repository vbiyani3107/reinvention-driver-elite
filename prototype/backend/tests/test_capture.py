from __future__ import annotations

import pytest

from app.agents_fallback.capture import OfferError, build_quote, parse_offer
from app.rules.engine import check
from scripts.make_sample_offers import CHICAGO, MUNICH, make_offer_bytes


def test_parse_round_trip():
    offer = parse_offer(make_offer_bytes(*CHICAGO))
    assert offer["opp_id"] == "OPP-2025-00036" and offer["term_years"] == 2
    assert offer["lines"][1] == {"sku_id": "NX-ERP-SC-TNT", "quantity": 6.0, "discount_pct": 52.0}


def test_chicago_offer_builds_enterprise_quote_with_auto_attach(store):
    qid = build_quote(store, parse_offer(make_offer_bytes(*CHICAGO)))
    lines = store.lines(qid)
    assert [l["sku_id"] for l in lines][-1] == "NX-AI-CAP-ENT" and lines[-1]["is_auto_attached"]
    header = store.quote(qid)
    assert header["quote_status"] == "Draft" and header["total_acv_eur"] > 250000
    assert header["contract_end_date"] == "2027-12-31"
    rules = {(i.rule_id, i.sku_id) for i in check(store.bundle(qid), store.catalogue())}
    assert ("R4", "NX-ERP-SC-TNT") in rules and ("R5", "NX-AI-CAP-ENT") in rules


def test_munich_offer_is_clean(store):
    qid = build_quote(store, parse_offer(make_offer_bytes(*MUNICH)))
    assert check(store.bundle(qid), store.catalogue()) == []
    assert all(not l["is_auto_attached"] for l in store.lines(qid))


def test_bad_offers():
    with pytest.raises(OfferError):
        parse_offer(b"not excel")
    with pytest.raises(OfferError):
        parse_offer(make_offer_bytes({"opp_id": "OPP-2025-00036", "contract_start": "2026-01-01", "term_years": 2}, []))


def test_unknown_sku(store):
    offer = parse_offer(make_offer_bytes({"opp_id": "OPP-2025-00036", "contract_start": "2026-01-01", "term_years": 1},
                                         [("NX-NOPE", 1, 0)]))
    with pytest.raises(OfferError, match="NX-NOPE"):
        build_quote(store, offer)
