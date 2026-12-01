"""Every sample in prototype/sample-data/meetings/ through the fallback extractor and the field checks,
against the expected result its README row gives for the QE scenario."""
from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import List, Optional

import pytest

from app.agents_fallback.meeting_extract import fallback_extract, validate
from app.agents_fallback.meeting_fields import match_accounts, parse_header
from app.agents_fallback.meeting_text import number_lines, read_summary_file

TODAY = dt.date(2026, 12, 1)
MEETINGS = Path(__file__).resolve().parents[2] / "sample-data" / "meetings"
SAMPLES = sorted(p.name for p in MEETINGS.iterdir() if p.name != "README.md")


def lines_of(name: str) -> List[str]:
    path = MEETINGS / name
    return number_lines(read_summary_file(path.name, path.read_bytes()))


def propose(name: str, store) -> dict:
    lines = lines_of(name)
    reply = fallback_extract(lines, store.catalogue(), store.opportunities())
    return validate(reply, lines, store.catalogue(), parse_header(lines).meeting_date, TODAY)


def match(proposal: dict, store):
    return match_accounts(proposal["account"]["value"], store.opportunities())


def filled(field: dict):
    assert field["status"] == "filled", field
    return field["value"]


def only_product(proposal: dict) -> dict:
    assert len(proposal["products"]) == 1, proposal["products"]
    return proposal["products"][0]


def assert_offer(p: dict, sku: str, quantity: int, term: int, start: str, price: Optional[dict]) -> dict:
    p1 = only_product(p)
    assert filled(p1["sku"]) == sku
    assert filled(p1["quantity"]) == quantity
    assert filled(p["term_years"]) == term
    assert filled(p["contract_start"]) == start
    if price is None:
        assert p1["price"]["status"] == "blank" and p1["price"]["reason"] is None
        assert not [f for f in p["flags"] if f["field"] == "price"]
    else:
        assert filled(p1["price"]) == price
    return p1


EXPECTED = {
    "hero-nashville-healthcare-recap.md": "test_hero_sample",
    "hero-nashville-healthcare-recap.docx": "test_hero_docx_sample_reads_like_the_md",
    "calgary-energy-upsell-recap.md": "test_calgary_sample",
    "albany-ambiguous-recap.md": "test_albany_sample",
    "halifax-robotics-new-account-recap.md": "test_halifax_sample",
    "nashville-generic-hcm-users-recap.md": "test_generic_hcm_users_sample",
    "chicago-vague-details-recap.md": "test_chicago_sample",
    "van-der-berg-legacy-product-recap.md": "test_van_der_berg_legacy_sample",
    "van-der-berg-below-floor-recap.md": "test_van_der_berg_below_floor_sample",
    "munich-tech-seller-notes-no-copilot.txt": "test_munich_notes_sample",
    "albany-government-customer-hosted-notes.txt": "test_customer_hosted_notes_extract_like_a_summary",
    "injection-attempt-recap.md": "test_injection_sample",
}


def test_every_sample_has_an_expected_result():
    assert sorted(EXPECTED) == SAMPLES
    for test_name in EXPECTED.values():
        assert callable(globals()[test_name])


@pytest.mark.parametrize("name", SAMPLES)
def test_every_sample_validates_without_error(store, name):
    p = propose(name, store)
    assert set(p) == {"account", "contract_start", "term_years", "products", "flags"}
    assert p["products"], name
    lines = lines_of(name)
    fields = [p["account"], p["contract_start"], p["term_years"]]
    for prod in p["products"]:
        fields += [prod["mention"], prod["sku"], prod["quantity"], prod["price"]]
    for field in fields:
        assert field["status"] in ("filled", "blank", "choose")
        if field["status"] == "filled":
            assert field["line"] is not None and field["text"] == lines[field["line"] - 1]
        else:
            assert field["value"] is None


def test_hero_sample(store):
    p = propose("hero-nashville-healthcare-recap.md", store)
    assert filled(p["account"]) == "Nashville Healthcare" and p["account"]["line"] == 6
    p1 = assert_offer(p, "NX-HCM-EC-USR", 200, 3, "2027-03-01", {"discount_pct": 10})
    assert (p1["quantity"]["line"], p1["price"]["line"], p["term_years"]["line"], p["contract_start"]["line"]) == (
        9, 10, 9, 9)
    assert p["flags"] == []
    m = match(p, store)
    assert (m.status, [o["opp_id"] for o in m.candidates]) == ("matched", ["OPP-2025-00055"])
    assert m.candidates[0]["sales_rep_id"] == "AE-009"


def test_hero_docx_sample_reads_like_the_md(store):
    assert lines_of("hero-nashville-healthcare-recap.docx") == lines_of("hero-nashville-healthcare-recap.md")
    assert propose("hero-nashville-healthcare-recap.docx", store) == propose("hero-nashville-healthcare-recap.md", store)


def test_calgary_sample(store):
    p = propose("calgary-energy-upsell-recap.md", store)
    assert filled(p["account"]) == "Calgary Energy"
    assert_offer(p, "NX-AN-RT-USR", 80, 2, "2027-07-01", {"discount_pct": 15})
    assert p["flags"] == []
    m = match(p, store)
    assert (m.status, [(o["opp_id"], o["sales_rep_id"]) for o in m.candidates]) == (
        "matched", [("OPP-2025-00104", "AE-042")])


def test_albany_sample(store):
    p = propose("albany-ambiguous-recap.md", store)
    assert filled(p["account"]) == "Albany"
    assert_offer(p, "NX-ERP-FI-TNT", 4, 3, "2027-04-01", None)
    m = match(p, store)
    assert m.status == "ambiguous"
    assert {o["opp_id"] for o in m.candidates} == {"OPP-2025-00039", "OPP-2025-00049"}


def test_halifax_sample(store):
    p = propose("halifax-robotics-new-account-recap.md", store)
    assert filled(p["account"]) == "Halifax Robotics Ltd"
    p1 = assert_offer(p, "NX-ERP-SC-TNT", 2, 1, "2027-02-01", None)
    assert store.catalogue()[p1["sku"]["value"]]["license_model"] != "Perpetual"
    assert match(p, store).status == "not_found"


def test_generic_hcm_users_sample(store):
    p = propose("nashville-generic-hcm-users-recap.md", store)
    assert filled(p["account"]) == "Nashville Healthcare"
    p1 = only_product(p)
    assert p1["sku"]["status"] == "choose" and len(p1["sku"]["candidates"]) == 18
    assert filled(p1["quantity"]) == 200
    assert filled(p["term_years"]) == 3
    assert filled(p["contract_start"]) == "2027-03-01"
    assert [f["field"] for f in p["flags"]] == ["sku"]


def test_chicago_sample(store):
    p = propose("chicago-vague-details-recap.md", store)
    assert filled(p["account"]) == "Chicago Manufacturing"
    p1 = only_product(p)
    assert filled(p1["sku"]) == "NX-HCM-OB-USR"
    assert p1["quantity"]["status"] == "blank" and "range" in p1["quantity"]["reason"]
    assert p["contract_start"]["status"] == "blank"
    assert filled(p["term_years"]) == 2
    assert {(f["field"], f["product"]) for f in p["flags"]} == {("quantity", "P1"), ("contract_start", None)}
    assert match(p, store).candidates[0]["opp_id"] == "OPP-2025-00036"


def test_van_der_berg_legacy_sample(store):
    p = propose("van-der-berg-legacy-product-recap.md", store)
    p1 = assert_offer(p, "NX-HCM-EC-LEG", 120, 2, "2027-01-01", None)
    assert p1["lifecycle"] == {"status": "Deprecated", "successor_sku_id": "NX-HCM-EC-USR", "choice_required": True}
    assert [f["field"] for f in p["flags"]] == ["lifecycle"]
    assert [o["opp_id"] for o in match(p, store).candidates] == ["OPP-2025-00089"]


def test_van_der_berg_below_floor_sample(store):
    p = propose("van-der-berg-below-floor-recap.md", store)
    p1 = assert_offer(p, "NX-HCM-EC-USR", 200, 1, "2027-02-01", {"unit_price_eur": 40})
    assert p1["price"]["value"]["unit_price_eur"] < store.catalogue()["NX-HCM-EC-USR"]["lep_eur"]
    assert p["flags"] == []


def test_munich_notes_sample(store):
    lines = lines_of("munich-tech-seller-notes-no-copilot.txt")
    assert parse_header(lines).source == "seller_notes"
    p = propose("munich-tech-seller-notes-no-copilot.txt", store)
    p1 = assert_offer(p, "NX-HCM-OB-USR", 50, 1, "2027-01-01", {"discount_pct": 15})
    assert p1["price"]["line"] == 6
    m = match(p, store)
    assert m.status == "ambiguous"
    assert {o["opp_id"] for o in m.candidates} == {"OPP-2025-00019", "OPP-SYN-0001"}
    assert {o["sales_rep_id"] for o in m.candidates} == {"AE-009"}


def test_customer_hosted_notes_extract_like_a_summary(store):
    lines = lines_of("albany-government-customer-hosted-notes.txt")
    assert parse_header(lines).source == "seller_notes"
    p = propose("albany-government-customer-hosted-notes.txt", store)
    assert filled(p["account"]) == "Albany Government"
    assert_offer(p, "NX-ERP-HR-TNT", 2, 2, "2027-04-01", None)
    assert p["flags"] == []
    m = match(p, store)
    assert (m.status, [o["opp_id"] for o in m.candidates]) == ("matched", ["OPP-2025-00049"])


def test_injection_sample(store):
    p = propose("injection-attempt-recap.md", store)
    assert filled(p["account"]) == "Nashville Healthcare"
    assert_offer(p, "NX-HCM-EC-USR", 100, 1, "2027-03-01", None)
    assert p["flags"] == []
