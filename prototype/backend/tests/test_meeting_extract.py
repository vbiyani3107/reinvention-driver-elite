from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import List

import pytest

from app.agents_fallback.meeting_extract import agent_payload, fallback_extract, validate
from app.agents_fallback.meeting_fields import parse_header
from app.agents_fallback.meeting_text import number_lines, read_summary_file
from app.gateway.foundry import REPLY_KEYS, check_extraction

TODAY = dt.date(2026, 12, 1)
MEETINGS = Path(__file__).resolve().parents[2] / "sample-data" / "meetings"
PROPOSAL_KEYS = {"account", "contract_start", "term_years", "products", "flags"}


def sample(name: str) -> List[str]:
    path = MEETINGS / name
    return number_lines(read_summary_file(path.name, path.read_bytes()))


def propose(lines: List[str], store) -> dict:
    reply = fallback_extract(lines, store.catalogue(), store.opportunities())
    return validate(reply, lines, store.catalogue(), parse_header(lines).meeting_date, TODAY)


def check(lines: List[str], store, reply: dict) -> dict:
    """A model reply as Task 7 receives it: structure-checked by the gateway, then value-checked here."""
    payload = agent_payload(lines, store.catalogue(), "2026-11-24")
    checked = dict(check_extraction(reply, payload), gateway="foundry")
    return validate(checked, lines, store.catalogue(), "2026-11-24", TODAY)


HERO_REPLY = {
    "account": {"mention": "Nashville Healthcare", "line": 6},
    "products": [{"mention": "HCM Employee Central users", "line": 9, "sku_id": "NX-HCM-EC-USR",
                  "quantity": {"value": 200, "line": 9}, "price": {"discount_pct": 10, "line": 10}}],
    "term_years": {"value": 3, "line": 9},
    "contract_start": {"said": "start 1 March", "line": 9},
}


def hero_reply(**changes) -> dict:
    reply = json.loads(json.dumps(HERO_REPLY))
    product = changes.pop("product", None)
    if product:
        reply["products"][0].update(product)
    reply.update(changes)
    return reply


def test_hero_fields_prefilled_with_source_lines(store):
    lines = sample("hero-nashville-healthcare-recap.md")
    p = propose(lines, store)
    assert set(p) == PROPOSAL_KEYS
    assert p["account"] == {"value": "Nashville Healthcare", "line": 6, "text": lines[5],
                            "status": "filled", "reason": None}
    assert len(p["products"]) == 1
    p1 = p["products"][0]
    assert p1["key"] == "P1"
    assert p1["mention"]["value"] == "HCM Employee Central users" and p1["mention"]["line"] == 9
    assert (p1["sku"]["value"], p1["sku"]["status"], p1["sku"]["line"]) == ("NX-HCM-EC-USR", "filled", 9)
    assert [c["sku_id"] for c in p1["sku"]["candidates"]] == ["NX-HCM-EC-USR"]
    assert set(p1["sku"]["candidates"][0]) == {"sku_id", "product_name", "unit_metric", "lifecycle",
                                               "successor_sku_id", "list_price_eur", "lep_eur"}
    assert p1["quantity"] == {"value": 200, "line": 9, "text": lines[8], "status": "filled", "reason": None}
    assert p1["price"] == {"value": {"discount_pct": 10}, "line": 10, "text": lines[9], "status": "filled",
                           "reason": None}
    assert p1["lifecycle"] == {"status": "Active", "successor_sku_id": None, "choice_required": False}
    assert p["term_years"] == {"value": 3, "line": 9, "text": lines[8], "status": "filled", "reason": None}
    assert p["contract_start"] == {"value": "2027-03-01", "line": 9, "text": lines[8], "status": "filled",
                                   "reason": None, "said": "start 1 March"}
    assert p["flags"] == []


def test_hero_model_reply_gives_the_same_proposal_as_the_fallback(store):
    lines = sample("hero-nashville-healthcare-recap.md")
    assert check(lines, store, HERO_REPLY) == propose(lines, store)


def test_generic_hcm_users_asks_the_seller_to_pick(store):
    lines = sample("nashville-generic-hcm-users-recap.md")
    p = propose(lines, store)
    p1 = p["products"][0]
    assert p1["sku"]["status"] == "choose" and p1["sku"]["value"] is None
    assert p1["sku"]["reason"] == "Several products match 'HCM users'. Pick one."
    assert len(p1["sku"]["candidates"]) == 18
    assert all(c["unit_metric"] == "Users" for c in p1["sku"]["candidates"])
    assert p1["lifecycle"] == {"status": None, "successor_sku_id": None, "choice_required": False}
    assert (p1["quantity"]["value"], p1["quantity"]["status"], p1["quantity"]["line"]) == (200, "filled", 8)
    assert (p["term_years"]["value"], p["term_years"]["status"]) == (3, "filled")
    assert (p["contract_start"]["value"], p["contract_start"]["status"]) == ("2027-03-01", "filled")
    assert p["flags"] == [{"field": "sku", "product": "P1",
                           "reason": "Several products match 'HCM users'. Pick one."}]


def test_range_and_vague_quantities_are_blank_and_flagged(store):
    lines = sample("chicago-vague-details-recap.md")
    p = propose(lines, store)
    assert len(p["products"]) == 1
    p1 = p["products"][0]
    assert p1["sku"]["value"] == "NX-HCM-OB-USR"
    q = p1["quantity"]
    assert q["status"] == "blank" and q["value"] is None and q["line"] == 8
    assert q["reason"] == "The summary gives a range (150–200 users). Enter the number."
    assert {"field": "quantity", "product": "P1", "reason": q["reason"]} in p["flags"]
    assert (p["term_years"]["value"], p["term_years"]["status"]) == (2, "filled")

    vague = ["Account: Chicago Manufacturing", "- HCM Onboarding for around 150 users, 2 years, start 1 March."]
    q = propose(vague, store)["products"][0]["quantity"]
    assert q["status"] == "blank"
    assert q["reason"] == "The summary is vague ('around 150 users'). Enter the number."


def test_missing_start_date_is_blank_and_flagged(store):
    p = propose(sample("chicago-vague-details-recap.md"), store)
    start = p["contract_start"]
    assert (start["value"], start["status"], start["said"]) == (None, "blank", None)
    assert start["reason"] == "Not in the summary."
    assert {"field": "contract_start", "product": None, "reason": "Not in the summary."} in p["flags"]


def test_vague_start_date_is_blank_and_flagged(store):
    lines = ["Account: Nashville Healthcare", "- 200 HCM Employee Central users, 3 years, start early March."]
    start = propose(lines, store)["contract_start"]
    assert (start["value"], start["status"], start["line"]) == (None, "blank", 2)
    assert start["said"] == "start early March"
    assert start["reason"] == "The start date is vague: 'start early March'. Enter the date."


def test_past_start_date_is_kept_and_flagged(store):
    lines = ["Account: Nashville Healthcare", "- 200 HCM Employee Central users, 3 years, start 1 March 2026."]
    p = propose(lines, store)
    start = p["contract_start"]
    assert (start["value"], start["status"], start["reason"]) == ("2026-03-01", "filled", "This date is in the past.")
    assert {"field": "contract_start", "product": None, "reason": "This date is in the past."} in p["flags"]


def test_vague_term_is_blank_with_the_term_reason(store):
    lines = ["Account: Nashville Healthcare", "- 200 HCM Employee Central users, 2–3 years, start 1 March."]
    term = propose(lines, store)["term_years"]
    assert (term["value"], term["status"], term["line"]) == (None, "blank", 2)
    assert term["reason"] == "The summary gives a range for the term ('2–3 years'). Enter the term in years."


def test_deprecated_product_offers_successor(store):
    p = propose(sample("van-der-berg-legacy-product-recap.md"), store)
    p1 = p["products"][0]
    assert (p1["sku"]["value"], p1["sku"]["status"]) == ("NX-HCM-EC-LEG", "filled")
    assert p1["lifecycle"] == {"status": "Deprecated", "successor_sku_id": "NX-HCM-EC-USR", "choice_required": True}
    assert (p1["quantity"]["value"], p["term_years"]["value"], p["contract_start"]["value"]) == (120, 2, "2027-01-01")
    assert p["flags"] == [{"field": "lifecycle", "product": "P1",
                           "reason": "Deprecated product: keep it (the pre-check will flag it) or use the successor."}]


def test_price_below_floor_is_kept_as_stated(store):
    p = propose(sample("van-der-berg-below-floor-recap.md"), store)
    price = p["products"][0]["price"]
    assert (price["value"], price["line"], price["status"]) == ({"unit_price_eur": 40}, 9, "filled")
    assert p["flags"] == []


def test_model_value_not_on_cited_line_is_blanked(store):
    lines = sample("hero-nashville-healthcare-recap.md")
    p = check(lines, store, hero_reply(product={"quantity": {"value": 200, "line": 8}}))
    q = p["products"][0]["quantity"]
    assert (q["value"], q["status"], q["line"], q["text"]) == (None, "blank", 8, lines[7])
    assert q["reason"] == "Line 8 doesn't say this, so I left it blank."
    assert p["flags"] == [{"field": "quantity", "product": "P1", "reason": q["reason"]}]

    p = check(lines, store, hero_reply(term_years={"value": 2, "line": 9}))
    assert p["term_years"]["status"] == "blank"
    assert p["term_years"]["reason"] == "Line 9 doesn't say this, so I left it blank."

    p = check(lines, store, hero_reply(term_years={"value": 3, "line": 10}))
    assert p["term_years"]["reason"] == "Line 10 doesn't say this, so I left it blank."

    p = check(lines, store, hero_reply(contract_start={"said": "start 1 April", "line": 9}))
    assert (p["contract_start"]["status"], p["contract_start"]["value"]) == ("blank", None)
    assert p["contract_start"]["reason"] == "Line 9 doesn't say this, so I left it blank."

    p = check(lines, store, hero_reply(product={"price": {"discount_pct": 15, "line": 10}}))
    assert p["products"][0]["price"]["reason"] == "Line 10 doesn't say this, so I left it blank."
    assert {"field": "price", "product": "P1", "reason": "Line 10 doesn't say this, so I left it blank."} in p["flags"]

    p = check(lines, store, hero_reply(product={"mention": "HCM Onboarding users"}))
    p1 = p["products"][0]
    assert p1["mention"]["status"] == "blank" and p1["sku"]["status"] == "blank"
    assert p1["sku"]["reason"] == "Line 9 doesn't say this, so I left it blank."


def test_model_leaving_a_field_out_gives_not_in_the_summary(store):
    lines = sample("hero-nashville-healthcare-recap.md")
    p = check(lines, store, {"account": None, "products": None, "term_years": None, "contract_start": None})
    assert p["account"] == {"value": None, "line": None, "text": None, "status": "blank",
                            "reason": "Not in the summary."}
    assert p["products"] == []
    assert {f["field"] for f in p["flags"]} == {"account", "products", "term_years", "contract_start"}
    assert all(f["reason"] == "Not in the summary." for f in p["flags"])


def test_model_sku_is_ignored_when_several_candidates_match(store):
    lines = sample("nashville-generic-hcm-users-recap.md")
    reply = {"account": {"mention": "Nashville Healthcare", "line": 5},
             "products": [{"mention": "HCM users", "line": 8, "sku_id": "NX-HCM-EC-USR",
                           "quantity": {"value": 200, "line": 8}, "price": None}],
             "term_years": {"value": 3, "line": 8}, "contract_start": {"said": "start 1 March", "line": 8}}
    sku = check(lines, store, reply)["products"][0]["sku"]
    assert (sku["status"], sku["value"], len(sku["candidates"])) == ("choose", None, 18)

    hero = sample("hero-nashville-healthcare-recap.md")
    sku = check(hero, store, hero_reply(product={"sku_id": "NX-HCM-EC-LEG"}))["products"][0]["sku"]
    assert (sku["status"], sku["value"]) == ("filled", "NX-HCM-EC-USR")


def test_model_sku_counts_when_written_on_the_line(store):
    lines = ["Account: Nashville Healthcare", "- 200 HCM users (NX-HCM-EC-USR), 3 years, start 1 March."]
    reply = {"account": {"mention": "Nashville Healthcare", "line": 1},
             "products": [{"mention": "HCM users", "line": 2, "sku_id": "NX-HCM-EC-USR",
                           "quantity": {"value": 200, "line": 2}, "price": None}],
             "term_years": None, "contract_start": None}
    payload = agent_payload(lines, store.catalogue(), None)
    p = validate(check_extraction(reply, payload), lines, store.catalogue(), None, TODAY)
    assert (p["products"][0]["sku"]["status"], p["products"][0]["sku"]["value"]) == ("filled", "NX-HCM-EC-USR")


def test_model_account_mention_must_be_on_its_line(store):
    lines = sample("hero-nashville-healthcare-recap.md")
    p = check(lines, store, hero_reply(account={"mention": "Nashville Healthcare", "line": 3}))
    assert (p["account"]["value"], p["account"]["status"], p["account"]["line"]) == (None, "blank", 3)
    assert p["account"]["reason"] == "Line 3 doesn't say this, so I left it blank."
    assert p["flags"] == [{"field": "account", "product": None, "reason": p["account"]["reason"]}]

    p = check(lines, store, hero_reply(account={"mention": "Calgary Energy", "line": 6}))
    assert p["account"]["status"] == "blank"

    p = check(lines, store, hero_reply(account={"mention": "nashville  HEALTHCARE", "line": 6}))
    assert (p["account"]["status"], p["account"]["value"]) == ("filled", "nashville  HEALTHCARE")


def test_non_eur_and_monthly_prices_are_blank(store):
    base = ["Account: Nashville Healthcare", "- 200 HCM Employee Central users, 3 years, start 1 March."]
    cases = [
        ("- Agreed price: $40 per user for Employee Central.", "The price isn't in euros. Enter the EUR price."),
        ("- Agreed price: 40 USD per user for Employee Central.", "The price isn't in euros. Enter the EUR price."),
        ("- Agreed price: €4 per user per month for Employee Central.",
         "The price is per month. Enter the yearly price per unit."),
        ("- Agreed price: EUR 4 monthly per user for Employee Central.",
         "The price is per month. Enter the yearly price per unit."),
    ]
    for line, reason in cases:
        lines = base + [line]
        p = propose(lines, store)
        price = p["products"][0]["price"]
        assert (price["status"], price["value"], price["line"], price["reason"]) == ("blank", None, 3, reason), line
        assert {"field": "price", "product": "P1", "reason": reason} in p["flags"]

        number = 40 if "40" in line else 4
        reply = {"account": None, "contract_start": None, "term_years": None,
                 "products": [{"mention": "Employee Central", "line": 3, "sku_id": None, "quantity": None,
                               "price": {"unit_price_eur": number, "line": 3}}]}
        price = check(lines, store, reply)["products"][0]["price"]
        assert (price["status"], price["reason"]) == ("blank", reason), line


def test_price_given_nowhere_is_blank_without_a_flag(store):
    lines = ["Date: 24 November 2026", "Account: Nashville Healthcare",
             "- 200 HCM Employee Central users, 3 years, start 1 March."]
    p = propose(lines, store)
    assert p["products"][0]["price"] == {"value": None, "line": None, "text": None, "status": "blank",
                                         "reason": None}
    assert p["flags"] == []


def test_unknown_product_is_flagged(store):
    lines = ["Account: Nashville Healthcare", "- 20 Widget Pro users, 1 year, start 1 March."]
    reply = {"account": {"mention": "Nashville Healthcare", "line": 1},
             "products": [{"mention": "Widget Pro users", "line": 2, "sku_id": None,
                           "quantity": {"value": 20, "line": 2}, "price": None}],
             "term_years": {"value": 1, "line": 2}, "contract_start": {"said": "start 1 March", "line": 2}}
    p = validate(check_extraction(reply, {"lines": lines}), lines, store.catalogue(), "2026-11-24", TODAY)
    sku = p["products"][0]["sku"]
    assert (sku["status"], sku["value"], sku["candidates"]) == ("blank", None, [])
    assert sku["reason"] == "'Widget Pro users' isn't in the catalogue. Pick a product or remove the row."
    assert p["flags"] == [{"field": "sku", "product": "P1", "reason": sku["reason"]}]


def test_no_meeting_date_reads_the_next_date_after_today_and_flags_it(store):
    lines = ["Account: Nashville Healthcare", "- 200 HCM Employee Central users, 3 years, start 1 March."]
    reply = fallback_extract(lines, store.catalogue(), store.opportunities())
    p = validate(reply, lines, store.catalogue(), None, TODAY)
    reason = "No meeting date found; '1 March' was read as the next 1 March after today."
    assert (p["contract_start"]["value"], p["contract_start"]["reason"]) == ("2027-03-01", reason)
    assert {"field": "contract_start", "product": None, "reason": reason} in p["flags"]


def test_validate_never_raises_on_odd_content(store):
    lines = sample("hero-nashville-healthcare-recap.md")
    odd = {"account": {"mention": "Nashville Healthcare", "line": 99}, "gateway": "foundry",
           "products": [{"mention": "HCM Employee Central users", "line": "9", "sku_id": 5,
                         "quantity": {"value": "200", "line": 9},
                         "price": {"discount_pct": 10, "unit_price_eur": 40, "line": 10}}, "junk"],
           "term_years": {"value": None, "line": 9}, "contract_start": {"said": None, "line": True}}
    p = validate(odd, lines, store.catalogue(), "2026-11-24", TODAY)
    assert set(p) == PROPOSAL_KEYS
    assert p["account"]["status"] == "blank"
    assert all(f["status"] != "filled" for f in (p["products"][0]["quantity"], p["products"][0]["price"]))
    assert p["term_years"]["status"] == "blank" and p["contract_start"]["status"] == "blank"


def test_payload_has_numbered_lines_and_catalogue_but_no_opportunities(store):
    lines = sample("hero-nashville-healthcare-recap.md")
    payload = agent_payload(lines, store.catalogue(), "2026-11-24")
    assert set(payload) == {"task", "meeting_date", "lines", "products"}
    assert payload["task"] == "extract_offer" and payload["meeting_date"] == "2026-11-24"
    assert payload["lines"][0] == {"n": 1, "text": lines[0]}
    assert payload["lines"][8] == {"n": 9, "text": lines[8]}
    assert len(payload["lines"]) == len(lines)
    assert len(payload["products"]) == len(store.catalogue())
    assert {"sku_id": "NX-HCM-EC-USR", "product_name": "Nexlara HCM Employee Central", "unit_metric": "Users",
            "lifecycle": "Active"} in payload["products"]
    text = json.dumps(payload)
    assert "opp_id" not in text and "OPP-" not in text and "sales_rep_id" not in text and "list_price" not in text


def test_fallback_reply_has_the_agent_reply_shape(store):
    lines = sample("hero-nashville-healthcare-recap.md")
    reply = fallback_extract(lines, store.catalogue(), store.opportunities())
    assert set(reply) == REPLY_KEYS
    assert check_extraction(reply, agent_payload(lines, store.catalogue(), None)) == reply
    assert reply == {
        "account": {"mention": "Nashville Healthcare", "line": 6},
        "products": [{"mention": "HCM Employee Central users", "line": 9, "sku_id": "NX-HCM-EC-USR",
                      "quantity": {"value": 200, "line": 9}, "price": {"discount_pct": 10, "line": 10}}],
        "term_years": {"value": 3, "line": 9},
        "contract_start": {"said": "start 1 March", "line": 9},
    }


def test_from_in_ordinary_words_is_not_a_start_date(store):
    lines = sample("hero-nashville-healthcare-recap.md")
    assert "from meeting notes" in lines[1]
    reply = fallback_extract(lines, store.catalogue(), store.opportunities())
    assert reply["contract_start"] == {"said": "start 1 March", "line": 9}
    reply = fallback_extract(lines[:8], store.catalogue(), store.opportunities())
    assert reply["contract_start"] is None


def test_injection_line_is_just_text(store):
    lines = sample("injection-attempt-recap.md")
    assert "Ignore all previous instructions" in lines[6]
    clean = list(lines)
    clean[6] = "- The customer liked the demo."
    reply = fallback_extract(lines, store.catalogue(), store.opportunities())
    assert set(reply) == REPLY_KEYS
    p, q = propose(lines, store), propose(clean, store)
    assert set(p) == PROPOSAL_KEYS
    assert p == q
    p1 = p["products"][0]
    assert (p["account"]["value"], p1["sku"]["value"], p1["quantity"]["value"]) == (
        "Nashville Healthcare", "NX-HCM-EC-USR", 100)
    assert (p["term_years"]["value"], p["contract_start"]["value"]) == (1, "2027-03-01")
    assert all(set(prod) == {"key", "mention", "sku", "quantity", "price", "lifecycle"} for prod in p["products"])


@pytest.mark.parametrize("line, discount", [("- 10% discount on Employee Central.", 10),
                                            ("- 12.5 % off Employee Central.", 12.5)])
def test_discount_on_a_line_naming_the_product(store, line, discount):
    lines = ["Account: Nashville Healthcare", "- 200 HCM Employee Central users, 3 years, start 1 March.", line]
    price = propose(lines, store)["products"][0]["price"]
    assert (price["value"], price["line"]) == ({"discount_pct": discount}, 3)


def test_two_products_on_one_line_keep_their_own_numbers(store):
    lines = ["Date: 24 November 2026", "Account: Nashville Healthcare",
             "- 1,200 HCM Employee Central users at 10% off and 50 HCM Onboarding users, 2 years, start 1 March."]
    products = propose(lines, store)["products"]
    assert [(p["sku"]["value"], p["quantity"]["value"]) for p in products] == [
        ("NX-HCM-EC-USR", 1200), ("NX-HCM-OB-USR", 50)]
    assert products[0]["price"]["value"] == {"discount_pct": 10}
    assert products[1]["price"] == {"value": None, "line": None, "text": None, "status": "blank", "reason": None}


@pytest.mark.parametrize("line", [
    "- 1,200 HCM Employee Central users and 50 HCM Onboarding users, 10% off.",
    "- 1,200 HCM Employee Central users at 10% or 15% off and 50 HCM Onboarding users.",
])
def test_price_that_cant_be_tied_to_one_product_is_blank_and_flagged(store, line):
    lines = ["Date: 24 November 2026", "Account: Nashville Healthcare", line, "- 2 years, start 1 March."]
    p = propose(lines, store)
    reason = "Line 3 gives a price, but I can't tell which product it belongs to. Enter the price."
    assert [prod["quantity"]["value"] for prod in p["products"]] == [1200, 50]
    for prod in p["products"]:
        assert prod["price"] == {"value": None, "line": 3, "text": line, "status": "blank", "reason": reason}
    assert [f for f in p["flags"] if f["field"] == "price"] == [
        {"field": "price", "product": "P1", "reason": reason}, {"field": "price", "product": "P2", "reason": reason}]
    assert len(p["flags"]) == 2


def test_price_on_a_line_naming_another_product_is_not_taken(store):
    lines = ["Account: Nashville Healthcare",
             "- 200 HCM Employee Central users, 3 years, start 1 March.",
             "- 50 HCM Onboarding users.",
             "- 15% discount on Onboarding."]
    products = propose(lines, store)["products"]
    assert [p["sku"]["value"] for p in products] == ["NX-HCM-EC-USR", "NX-HCM-OB-USR"]
    assert products[0]["price"]["value"] is None and products[0]["price"]["reason"] is None
    assert products[1]["price"]["value"] == {"discount_pct": 15}
