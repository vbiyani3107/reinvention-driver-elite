"""W3 from a meeting summary: propose a confirm card, then build the draft only after the seller confirms."""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from app.agents_fallback.capture import AUTO_ATTACH_SKU
from app.config import AGENT_NAMES
from app.gateway.fallback import FallbackGateway
from app.gateway.foundry import FoundryGateway
from app.guardrails import GuardrailError
from app.orchestrator.meeting_capture import SaveFailed
from app.orchestrator.workflows import WorkflowError

LARS, QE, CALGARY_OWNER = "AE-009", "QE-01", "AE-042"
MEETINGS = Path(__file__).resolve().parents[2] / "sample-data" / "meetings"
D365_TABLES = ("opportunity_pipeline", "quote_header", "bom_line_items", "dhi_flags")


def sample(name: str) -> str:
    return (MEETINGS / name).read_text(encoding="utf-8")


HERO = "hero-nashville-healthcare-recap.md"
CALGARY = "calgary-energy-upsell-recap.md"
ALBANY = "albany-ambiguous-recap.md"
HALIFAX = "halifax-robotics-new-account-recap.md"
CHICAGO = "chicago-vague-details-recap.md"
LEGACY = "van-der-berg-legacy-product-recap.md"
BELOW_FLOOR = "van-der-berg-below-floor-recap.md"
MUNICH = "munich-tech-seller-notes-no-copilot.txt"
ALBANY_GOV = "albany-government-customer-hosted-notes.txt"


@pytest.fixture(autouse=True)
def fixed_today(engine):
    engine.capture.today = lambda: date(2026, 12, 1)


def d365_counts(store) -> dict:
    return {t: store.conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in D365_TABLES}


def run_status(store, run_id: str) -> str:
    return store.conn.execute("SELECT status FROM workflow_runs WHERE run_id=?", (run_id,)).fetchone()[0]


def steps(audit, step: str) -> list:
    return [e for e in audit.entries() if e["workflow"] == "W3" and e["step"] == step]


def choices_for(card: dict, **over) -> dict:
    """What the card sends when the seller accepts every proposed value (the front end's defaults)."""
    yours = [c for c in card["account"]["candidates"] if c["yours"]]
    lines = []
    for p in card["products"]:
        price = p["price"]["value"] if p["price"]["status"] == "filled" else {}
        lines.append({"key": p["key"], "sku_id": p["sku"]["value"], "quantity": p["quantity"]["value"],
                      "discount_pct": price.get("discount_pct"), "unit_price_eur": price.get("unit_price_eur"),
                      "lifecycle_choice": None})
    out = {"source": card["meeting"]["source"],
           "opp_id": yours[0]["opp_id"] if card["account"]["match"] == "matched" and yours else None,
           "new_opportunity": None,
           "contract_start": card["contract_start"]["value"], "term_years": card["term_years"]["value"],
           "lines": lines}
    out.update(over)
    return out


def propose(engine, name: str, user: str = LARS, **kw) -> dict:
    return engine.capture_meeting(user, text=sample(name), **kw)


def confirm(engine, card: dict, user: str = LARS, **over) -> dict:
    return engine.confirm_capture(user, card["run_id"], card["token"], choices_for(card, **over))


NEW_HALIFAX = {"account_name": "Halifax Robotics Ltd", "account_segment": "Corporate", "geography": "North America",
               "deal_motion": "Net New", "close_date_target": None}


# ---- QE 1: summary received and linked -----------------------------------------------------------

def test_summary_is_stored_and_linked_to_meeting_seller_and_account(engine, audit):
    card = propose(engine, HERO)
    assert card["type"] == "capture_confirm" and card["gateway"] == "fallback"
    meeting = engine.meetings.get(card["meeting"]["meeting_id"])
    assert meeting["seller_id"] == LARS and meeting["matched_opp_id"] == "OPP-2025-00055"
    assert meeting["title"] == "Meeting recap: Nashville Healthcare HCM expansion"
    assert meeting["meeting_date"] == "2026-11-24" and meeting["status"] == "proposed"
    assert card["meeting"]["seller"] == {"user_id": LARS, "name": "Lars Brandt"}
    assert card["meeting"]["source"] == "copilot" and len(card["meeting"]["attendees"]) == 3
    assert card["lines"][8].startswith("- Agreed scope: 200")
    received = steps(audit, "summary_received")
    assert len(received) == 1 and received[0]["on_behalf_of"] == LARS
    assert received[0]["input"]["meeting_id"] == meeting["meeting_id"]
    assert received[0]["input"]["line_count"] == len(card["lines"]) == len(sample(HERO).splitlines())
    assert "Agreed scope" not in json.dumps(received[0]["input"])
    proposed = steps(audit, "extraction_proposed")
    assert proposed[0]["gateway"] == "fallback" and proposed[0]["output"]["match"] == "matched"
    assert card["text"].startswith("Here's what I found in your meeting summary.")


def test_hero_card_matches_the_contract(engine):
    card = propose(engine, HERO)
    acct = card["account"]
    assert acct["match"] == "matched" and acct["mention"]["value"] == "Nashville Healthcare"
    assert acct["candidates"] == [{"opp_id": "OPP-2025-00055", "account_name": "Nashville Healthcare",
                                   "stage": "Negotiation", "deal_motion": "Upsell", "geography": "DACH",
                                   "owner_id": LARS, "owner_name": "Lars Brandt", "yours": True}]
    assert {"opp_id", "account_name", "stage"} == set(acct["my_opportunities"][0])
    assert all(o["opp_id"] for o in acct["my_opportunities"])
    assert acct["new_opportunity"]["allowed"] is False
    assert acct["new_opportunity"]["choices"]["geography"] == ["DACH", "North America", "Benelux", "Nordics", "ANZ"]
    p1 = card["products"][0]
    assert (p1["sku"]["value"], p1["quantity"]["value"], p1["price"]["value"]) == ("NX-HCM-EC-USR", 200, {"discount_pct": 10})
    assert (card["contract_start"]["value"], card["term_years"]["value"]) == ("2027-03-01", 3)
    assert card["flags"] == [] and card["run_id"] and card["token"]


# ---- QE 2: another seller's opportunity ----------------------------------------------------------

def test_calgary_summary_finds_opp_104_and_shows_owner(engine):
    card = propose(engine, CALGARY)
    acct = card["account"]
    assert acct["match"] == "matched" and [c["opp_id"] for c in acct["candidates"]] == ["OPP-2025-00104"]
    assert acct["candidates"][0]["owner_id"] == CALGARY_OWNER and acct["candidates"][0]["yours"] is False
    assert acct["candidates"][0]["owner_name"] == CALGARY_OWNER
    assert engine.meetings.get(card["meeting"]["meeting_id"])["matched_opp_id"] == "OPP-2025-00104"


def test_confirm_on_another_sellers_opportunity_is_refused_and_audited(engine, store, audit):
    card = propose(engine, CALGARY)
    before = d365_counts(store)
    with pytest.raises(GuardrailError, match=CALGARY_OWNER) as e:
        confirm(engine, card, opp_id="OPP-2025-00104")
    assert "OPP-2025-00104 (Calgary Energy) belongs to AE-042" in str(e.value)
    assert steps(audit, "capture_refused")[0]["reason"] == str(e.value)
    assert d365_counts(store) == before and run_status(store, card["run_id"]) == "awaiting_confirm"


# ---- QE 3: ambiguous account ---------------------------------------------------------------------

def test_albany_summary_asks_the_seller_to_choose(engine, store):
    card = propose(engine, ALBANY)
    acct = card["account"]
    assert acct["match"] == "ambiguous"
    assert [c["opp_id"] for c in acct["candidates"]] == ["OPP-2025-00039", "OPP-2025-00049"]
    assert engine.meetings.get(card["meeting"]["meeting_id"])["matched_opp_id"] is None
    assert choices_for(card)["opp_id"] is None
    with pytest.raises(GuardrailError, match="AE-038"):
        confirm(engine, card, opp_id="OPP-2025-00039")
    result = confirm(engine, card, opp_id="OPP-2025-00049")
    assert result["type"] == "issues" and store.quote(result["quote_id"])["opp_id"] == "OPP-2025-00049"
    assert "Closed Won" in result["text"]


def test_confirm_needs_an_opportunity_or_a_new_one(engine):
    card = propose(engine, ALBANY)
    with pytest.raises(WorkflowError, match="opportunity"):
        confirm(engine, card)
    with pytest.raises(WorkflowError, match="opportunity"):
        confirm(engine, card, opp_id="OPP-2025-00049", new_opportunity=NEW_HALIFAX)
    with pytest.raises(WorkflowError, match="OPP-NOPE"):
        confirm(engine, card, opp_id="OPP-NOPE")


# ---- QE 4: unknown account → new opportunity on confirm ------------------------------------------

def test_unknown_account_creates_nothing_and_offers_a_new_opportunity(engine, store):
    before = d365_counts(store)
    card = propose(engine, HALIFAX)
    acct = card["account"]
    assert acct["match"] == "not_found" and acct["candidates"] == []
    assert acct["new_opportunity"]["allowed"] is True
    assert acct["new_opportunity"]["account_name"]["value"] == "Halifax Robotics Ltd"
    assert d365_counts(store) == before


def test_new_opportunity_is_created_on_confirm_and_owned_by_the_seller(engine, store, audit):
    card = propose(engine, HALIFAX)
    result = confirm(engine, card, new_opportunity=NEW_HALIFAX)
    quote = store.quote(result["quote_id"])
    opp = store.opportunity("OPP-SYN-0002")
    assert quote["opp_id"] == "OPP-SYN-0002"
    assert opp["sales_rep_id"] == LARS and opp["geography"] == "North America" and opp["opp_stage"] == "Qualification"
    assert opp["account_segment"] == "Corporate" and opp["deal_motion"] == "Net New" and opp["is_synthetic"] is True
    assert opp["product_line"] == "ERP" and opp["contract_years"] == 1
    assert opp["estimated_acv_eur"] == quote["total_acv_eur"] > 0
    meeting = engine.meetings.get(card["meeting"]["meeting_id"])
    assert (meeting["opp_id"], meeting["quote_id"], meeting["status"]) == ("OPP-SYN-0002", result["quote_id"], "draft_created")
    prov = steps(audit, "draft_created")[0]["input"]
    assert prov["opp_id"]["value"] == "OPP-SYN-0002" and prov["opp_id"]["new"] is True
    assert prov["new_opportunity"]["account_name"]["by"] == "summary"
    assert prov["new_opportunity"]["geography"] == {"value": "North America", "by": "seller"}


def test_new_opportunity_needs_segment_geography_and_motion(engine, store):
    card = propose(engine, HALIFAX)
    before = d365_counts(store)
    for key, bad in (("account_segment", ""), ("geography", "Mars"), ("deal_motion", None), ("account_name", "  ")):
        with pytest.raises(WorkflowError):
            confirm(engine, card, new_opportunity=dict(NEW_HALIFAX, **{key: bad}))
    assert d365_counts(store) == before and run_status(store, card["run_id"]) == "awaiting_confirm"


def test_new_opportunity_with_an_existing_account_name_is_refused(engine, store, audit):
    card = propose(engine, HALIFAX)
    before = d365_counts(store)
    with pytest.raises(WorkflowError, match="already in D365 as OPP-2025-00055"):
        confirm(engine, card, new_opportunity=dict(NEW_HALIFAX, account_name="nashville healthcare"))
    assert steps(audit, "capture_refused") and d365_counts(store) == before


# ---- QE 5: failed save ---------------------------------------------------------------------------

def test_failed_save_leaves_nothing_and_keeps_the_proposal_for_retry(engine, store, audit):
    card = propose(engine, HERO)
    before = d365_counts(store)
    engine.d365.arm(True)
    with pytest.raises(SaveFailed, match="press Confirm to try again"):
        confirm(engine, card)
    assert d365_counts(store) == before and run_status(store, card["run_id"]) == "awaiting_confirm"
    failed = steps(audit, "save_failed")
    assert failed[0]["output"] == {"kept_for_retry": True, "run_id": card["run_id"]} and "D365" in failed[0]["reason"]
    assert engine.meetings.get(card["meeting"]["meeting_id"])["status"] == "proposed"
    assert not engine.d365.armed
    result = confirm(engine, card)
    assert result["type"] == "issues" and run_status(store, card["run_id"]) == "done"


def test_failed_save_with_new_opportunity_rolls_back_both(engine, store):
    card = propose(engine, HALIFAX)
    before = d365_counts(store)
    engine.d365.arm(True)
    with pytest.raises(SaveFailed):
        confirm(engine, card, new_opportunity=NEW_HALIFAX)
    assert d365_counts(store) == before and store.opportunity("OPP-SYN-0002") is None
    assert confirm(engine, card, new_opportunity=NEW_HALIFAX)["type"] == "issues"
    assert store.opportunity("OPP-SYN-0002")["sales_rep_id"] == LARS


def test_excel_upload_also_rolls_back_on_a_failed_save(engine, store, audit, settings):
    content = (settings.seed_dir / "offer-munich-tech-upsell.xlsx").read_bytes()
    before = d365_counts(store)
    engine.d365.arm(True)
    with pytest.raises(SaveFailed, match="Upload the offer again"):
        engine.offer_to_quote(LARS, content)
    assert d365_counts(store) == before and steps(audit, "save_failed")
    assert not steps(audit, "draft_created")
    assert engine.offer_to_quote(LARS, content)["type"] == "issues"


# ---- QE 6: provenance ----------------------------------------------------------------------------

def test_draft_created_audit_has_confirmer_time_and_source_line_per_field(engine, audit):
    card = propose(engine, HERO)
    result = confirm(engine, card)
    row = steps(audit, "draft_created")[0]
    assert row["confirmed_by"] == LARS and row["timestamp"] and row["quote_id"] == result["quote_id"]
    assert row["reason"] == "Seller confirmed the details from the meeting summary"
    prov = row["input"]
    assert prov["meeting_id"] == card["meeting"]["meeting_id"] and prov["source"] == "copilot"
    assert prov["gateway"] == "fallback"
    assert prov["opp_id"] == {"value": "OPP-2025-00055", "by": "summary", "line": 6,
                              "text": "Account: Nashville Healthcare", "new": False}
    assert prov["contract_start"]["line"] == 9 and prov["contract_start"]["said"] == "start 1 March"
    assert prov["term_years"]["line"] == 9
    line = prov["lines"][0]
    assert line["sku_id"]["line"] == 9 and line["quantity"]["line"] == 9 and line["discount_pct"]["line"] == 10
    assert line["discount_pct"]["value"] == 10.0
    for field in (prov["opp_id"], prov["contract_start"], prov["term_years"], *line.values()):
        assert field["by"] == "summary"
    assert result["capture"] == {"meeting_id": card["meeting"]["meeting_id"], "filled_by_you": [], "defaults": []}


def test_seller_edits_are_marked_by_seller_in_provenance(engine, audit):
    card = propose(engine, HERO)
    lines = choices_for(card)["lines"]
    lines[0].update(quantity=250, discount_pct=None, unit_price_eur=70.0)
    result = confirm(engine, card, contract_start="2027-04-01", lines=lines)
    prov = steps(audit, "draft_created")[0]["input"]
    assert prov["contract_start"] == {"value": "2027-04-01", "by": "seller"}
    assert prov["term_years"]["by"] == "summary"
    line = prov["lines"][0]
    assert line["quantity"] == {"value": 250, "by": "seller"}
    assert line["discount_pct"]["by"] == "seller" and line["discount_pct"]["unit_price_eur"] == 70.0
    assert line["sku_id"]["by"] == "summary"
    assert "start date" in result["capture"]["filled_by_you"]
    assert "Not in the summary, so filled in by you:" in result["text"]


# ---- QE 7 / 11: hero confirm builds and pre-checks -----------------------------------------------

def test_hero_confirm_builds_draft_and_prechecks(engine, store, audit):
    card = propose(engine, HERO)
    result = confirm(engine, card)
    qid = result["quote_id"]
    lines = store.lines(qid)
    assert [(l["sku_id"], l["quantity"]) for l in lines][0] == ("NX-HCM-EC-USR", 200)
    assert lines[0]["net_price_per_unit_eur"] == pytest.approx(76.5)
    assert lines[1]["sku_id"] == AUTO_ATTACH_SKU and lines[1]["is_auto_attached"]
    sev = {(i["rule_id"], i["bom_id"]): i["severity"] for i in result["issues"]}
    assert sev[("R5", f"{qid}-L02")] == "red" and sev[("R6", f"{qid}-L02")] == "amber"
    assert result["text"].startswith(f"Built draft quote {qid} for Nashville Healthcare from your meeting summary of 24 Nov 2026.")
    assert [e["step"] for e in audit.entries(quote_id=qid)][:2] == ["draft_created", "precheck"]


def test_generic_product_needs_the_seller_to_pick(engine, audit):
    card = propose(engine, "nashville-generic-hcm-users-recap.md")
    assert card["products"][0]["sku"]["status"] == "choose"
    with pytest.raises(WorkflowError, match="product"):
        confirm(engine, card)
    lines = choices_for(card)["lines"]
    lines[0]["sku_id"] = "NX-HCM-EC-USR"
    result = confirm(engine, card, lines=lines)
    assert result["type"] == "issues"
    sku = steps(audit, "draft_created")[0]["input"]["lines"][0]["sku_id"]
    assert sku["by"] == "seller" and sku["line"] == 8
    assert sku["value"] == "NX-HCM-EC-USR"


# ---- QE 8: required blanks -----------------------------------------------------------------------

def test_required_blanks_must_be_filled(engine, store):
    card = propose(engine, CHICAGO)
    before = d365_counts(store)
    with pytest.raises(WorkflowError, match="start date"):
        confirm(engine, card)
    with pytest.raises(WorkflowError, match="quantity"):
        confirm(engine, card, contract_start="2027-02-01")
    for bad in ({"contract_start": "01/02/2027"}, {"term_years": 0}, {"term_years": 2.5}, {"term_years": 11},
                {"lines": []}):
        with pytest.raises(WorkflowError):
            confirm(engine, card, **{"contract_start": "2027-02-01", **bad})
    assert d365_counts(store) == before
    lines = choices_for(card)["lines"]
    lines[0]["quantity"] = 180
    assert confirm(engine, card, contract_start="2027-02-01", lines=lines)["type"] == "issues"


def test_lines_are_checked(engine):
    card = propose(engine, HERO)
    base = choices_for(card)["lines"][0]
    for bad in ({"sku_id": "NX-NOPE"}, {"quantity": 0}, {"quantity": -5}, {"discount_pct": 10, "unit_price_eur": 70},
                {"discount_pct": 120}, {"discount_pct": None, "unit_price_eur": 0}):
        with pytest.raises(WorkflowError):
            confirm(engine, card, lines=[dict(base, **bad)])


# ---- QE 9: deprecated product --------------------------------------------------------------------

def test_deprecated_line_needs_keep_or_successor_choice(engine, store, audit):
    card = propose(engine, LEGACY)
    with pytest.raises(WorkflowError, match="successor"):
        confirm(engine, card)
    lines = choices_for(card)["lines"]
    with pytest.raises(WorkflowError):
        confirm(engine, card, lines=[dict(lines[0], lifecycle_choice="successor")])
    kept = confirm(engine, card, lines=[dict(lines[0], lifecycle_choice="keep")])
    assert any(i["rule_id"] == "R7" and i["severity"] == "red" for i in kept["issues"])

    card = propose(engine, LEGACY)
    swapped = confirm(engine, card, lines=[dict(lines[0], key=card["products"][0]["key"], sku_id="NX-HCM-EC-USR",
                                                lifecycle_choice="successor")])
    assert store.lines(swapped["quote_id"])[0]["sku_id"] == "NX-HCM-EC-USR"
    assert not any(i["rule_id"] == "R7" for i in swapped["issues"])
    sku = steps(audit, "draft_created")[-1]["input"]["lines"][0]["sku_id"]
    assert sku["by"] == "successor" and sku["line"] == 8


# ---- QE 10: price below the floor ----------------------------------------------------------------

def test_price_below_floor_is_kept_and_flagged_by_the_precheck(engine, store, audit):
    card = propose(engine, BELOW_FLOOR)
    result = confirm(engine, card)
    line = store.lines(result["quote_id"])[0]
    assert line["net_price_per_unit_eur"] == pytest.approx(40.0, abs=0.01)
    rules = {i["rule_id"] for i in result["issues"]}
    assert "R4" in rules and "R10" in rules
    discount = steps(audit, "draft_created")[0]["input"]["lines"][0]["discount_pct"]
    assert discount["by"] == "summary" and discount["unit_price_eur"] == 40


# ---- QE 11: nothing before confirm ---------------------------------------------------------------

def test_nothing_is_written_to_d365_before_confirm(engine, store, audit):
    before = d365_counts(store)
    card = propose(engine, HERO)
    assert d365_counts(store) == before
    result = engine.discard_capture(LARS, card["run_id"], card["token"])
    assert result == {"type": "text", "quote_id": None, "text": "Dropped. Nothing was saved."}
    assert d365_counts(store) == before
    assert run_status(store, card["run_id"]) == "cancelled"
    assert engine.meetings.get(card["meeting"]["meeting_id"])["status"] == "discarded"
    assert steps(audit, "discarded")


# ---- QE 12 / 13: seller's notes ------------------------------------------------------------------

def test_seller_notes_without_copilot_follow_the_same_flow(engine, store, audit):
    card = propose(engine, MUNICH)
    assert card["meeting"]["source"] == "seller_notes"
    acct = card["account"]
    assert acct["match"] == "ambiguous" and all(c["yours"] for c in acct["candidates"])
    assert {c["opp_id"] for c in acct["candidates"]} == {"OPP-SYN-0001", "OPP-2025-00019"}
    result = confirm(engine, card, opp_id="OPP-SYN-0001")
    assert store.quote(result["quote_id"])["opp_id"] == "OPP-SYN-0001"
    assert steps(audit, "draft_created")[0]["input"]["opp_id"]["by"] == "seller"
    assert steps(audit, "draft_created")[0]["input"]["source"] == "seller_notes"


def test_customer_hosted_notes_build_a_draft(engine, store, audit):
    card = propose(engine, ALBANY_GOV)
    assert card["meeting"]["source"] == "seller_notes" and card["account"]["match"] == "matched"
    assert card["products"][0]["price"]["status"] == "blank" and card["flags"] == []
    result = confirm(engine, card)
    line = store.lines(result["quote_id"])[0]
    assert (line["sku_id"], line["quantity"], line["discount_pct"]) == ("NX-ERP-HR-TNT", 2, 0)
    discount = steps(audit, "draft_created")[0]["input"]["lines"][0]["discount_pct"]
    assert discount == {"value": 0.0, "by": "default"}
    assert result["capture"]["defaults"] and "list price" in result["text"]


def test_source_argument_and_confirm_choice_win(engine, audit):
    card = propose(engine, HERO, source="seller_notes")
    assert card["meeting"]["source"] == "seller_notes"
    confirm(engine, card, source="copilot")
    assert steps(audit, "draft_created")[0]["input"]["source"] == "copilot"
    assert engine.meetings.get(card["meeting"]["meeting_id"])["source"] == "copilot"
    with pytest.raises(WorkflowError):
        propose(engine, HERO, source="email")


# ---- input -----------------------------------------------------------------------------------------

def test_uploaded_docx_and_bad_files(engine):
    content = (MEETINGS / "hero-nashville-healthcare-recap.docx").read_bytes()
    card = engine.capture_meeting(LARS, filename="hero-nashville-healthcare-recap.docx", content=content)
    assert card["products"][0]["sku"]["value"] == "NX-HCM-EC-USR"
    assert engine.meetings.get(card["meeting"]["meeting_id"])["filename"] == "hero-nashville-healthcare-recap.docx"
    with pytest.raises(WorkflowError, match="Upload a .txt, .md or .docx file."):
        engine.capture_meeting(LARS, filename="recap.pdf", content=b"%PDF")
    with pytest.raises(WorkflowError, match="empty"):
        engine.capture_meeting(LARS, text="  \n ")
    with pytest.raises(WorkflowError):
        engine.capture_meeting(LARS)
    with pytest.raises(WorkflowError):
        engine.capture_meeting(LARS, text="x", filename="a.txt", content=b"x")


def test_summary_without_an_account_offers_my_opportunities_or_a_new_one(engine):
    card = engine.capture_meeting(LARS, text="My notes\n- 50 HCM Onboarding users, 1 year, start 1 January.")
    acct = card["account"]
    assert acct["match"] == "none" and acct["new_opportunity"]["allowed"] is True
    assert {"OPP-2025-00055", "OPP-SYN-0001"} <= {o["opp_id"] for o in acct["my_opportunities"]}


# ---- Foundry ---------------------------------------------------------------------------------------

class ScriptedCapture:
    """A Capture agent that answers extract_offer with a fixed reply and words the draft."""

    def __init__(self, reply):
        self.reply, self.calls = reply, []

    def run(self, agent_name, text, timeout_s):
        payload = json.loads(text)
        self.calls.append(payload["task"])
        if payload["task"] == "extract_offer":
            return json.dumps(self.reply)
        if payload["task"] == "explain_issues":
            return json.dumps({"explanations": {i["key"]: "Agent says." for i in payload["issues"]}, "summary": ""})
        return json.dumps({"text": "Agent says: draft built."})


HERO_REPLY = {"account": {"mention": "Nashville Healthcare", "line": 6},
              "products": [{"mention": "HCM Employee Central users", "line": 9, "sku_id": "NX-HCM-EC-USR",
                            "quantity": {"value": 200, "line": 8},
                            "price": {"discount_pct": 10, "line": 10}}],
              "term_years": {"value": 3, "line": 9},
              "contract_start": {"said": "start 1 March", "line": 9}}


def foundry(engine, store, directory, settings, llm, audit, client):
    engine.gateway = FoundryGateway(FallbackGateway(store, directory, settings, llm), client, AGENT_NAMES,
                                    {k: "foundry" for k in AGENT_NAMES}, audit)
    return engine


def test_foundry_reply_is_used_and_checked(engine, store, directory, settings, llm, audit):
    client = ScriptedCapture(HERO_REPLY)
    card = foundry(engine, store, directory, settings, llm, audit, client).capture_meeting(LARS, text=sample(HERO))
    assert card["gateway"] == "foundry" and client.calls == ["extract_offer"]
    p1 = card["products"][0]
    assert p1["sku"]["value"] == "NX-HCM-EC-USR" and p1["price"]["status"] == "filled"
    assert p1["quantity"]["status"] == "blank" and p1["quantity"]["reason"].startswith("Line 8 doesn't say this")
    assert steps(audit, "extraction_proposed")[0]["gateway"] == "foundry"
    result = confirm(engine, card, lines=[dict(choices_for(card)["lines"][0], quantity=200)])
    assert "Agent says: draft built." in result["text"]
    assert steps(audit, "draft_created")[0]["input"]["gateway"] == "foundry"


def test_bad_foundry_reply_uses_the_fallback(engine, store, directory, settings, llm, audit):
    bad = dict(HERO_REPLY, account={"mention": "Nashville Healthcare", "line": 999})
    card = foundry(engine, store, directory, settings, llm, audit, ScriptedCapture(bad)).capture_meeting(
        LARS, text=sample(HERO))
    assert card["gateway"] == "fallback" and card["products"][0]["quantity"]["value"] == 200
    assert any(e["workflow"] == "gateway" and e["step"] == "fallback" for e in audit.entries())


# ---- guardrails and tokens -------------------------------------------------------------------------

def test_qe_cannot_capture_or_confirm(engine, store, audit):
    before = d365_counts(store)
    with pytest.raises(GuardrailError, match="read-only"):
        propose(engine, HERO, user=QE)
    card = propose(engine, HERO)
    with pytest.raises(GuardrailError, match="read-only"):
        confirm(engine, card, user=QE)
    with pytest.raises(GuardrailError, match="read-only"):
        engine.discard_capture(QE, card["run_id"], card["token"])
    refused = [e for e in audit.entries() if e["step"] == "read_only_refused"]
    assert len(refused) == 3 and all(e["workflow"] == "W3" for e in refused)
    assert d365_counts(store) == before and run_status(store, card["run_id"]) == "awaiting_confirm"
    assert len(engine.store.conn.execute("SELECT * FROM meeting_summaries").fetchall()) == 1


def test_wrong_user_or_token_is_refused_and_audited(engine, store, audit):
    card = propose(engine, HERO)
    with pytest.raises(GuardrailError):
        engine.confirm_capture(LARS, card["run_id"], "wrong", choices_for(card))
    with pytest.raises(GuardrailError):
        engine.confirm_capture("AE-021", card["run_id"], card["token"], choices_for(card))
    with pytest.raises(GuardrailError):
        engine.discard_capture(LARS, card["run_id"], "wrong")
    assert len(steps(audit, "confirm_refused")) == 3
    assert run_status(store, card["run_id"]) == "awaiting_confirm"


def test_w2_confirm_refuses_a_capture_run_and_vice_versa(engine, store):
    card = propose(engine, HERO)
    with pytest.raises(WorkflowError, match="expired"):
        engine.confirm(LARS, card["run_id"], card["token"])
    assert run_status(store, card["run_id"]) == "awaiting_confirm"
    fix = engine.propose_fix(LARS, "Q-2025-00033", ["R7:BOM-00143"])
    with pytest.raises(WorkflowError, match="expired"):
        engine.confirm_capture(LARS, fix["run_id"], fix["token"], choices_for(card))
    with pytest.raises(WorkflowError, match="expired"):
        engine.discard_capture(LARS, fix["run_id"], fix["token"])
    assert run_status(store, fix["run_id"]) == "awaiting_confirm"


def test_token_works_once_and_discard_expires_it(engine):
    card = propose(engine, HERO)
    confirm(engine, card)
    with pytest.raises(WorkflowError, match="expired"):
        confirm(engine, card)
    with pytest.raises(WorkflowError, match="expired"):
        engine.discard_capture(LARS, card["run_id"], card["token"])
    card = propose(engine, HERO)
    engine.discard_capture(LARS, card["run_id"], card["token"])
    with pytest.raises(WorkflowError, match="expired"):
        confirm(engine, card)
    with pytest.raises(WorkflowError, match="expired"):
        engine.confirm_capture(LARS, "no-such-run", "x", {})


def test_account_the_agent_leaves_out_is_read_by_code(engine, store, directory, settings, llm, audit):
    reply = {"account": None,
             "products": [{"mention": "ERP Finance Core", "line": 7, "sku_id": "NX-ERP-FI-TNT",
                           "quantity": {"value": 4, "line": 7}, "price": None}],
             "term_years": None, "contract_start": None}
    card = foundry(engine, store, directory, settings, llm, audit, ScriptedCapture(reply)).capture_meeting(
        LARS, text=sample(ALBANY))
    assert card["gateway"] == "foundry"
    assert card["account"]["match"] == "ambiguous"
    assert [c["opp_id"] for c in card["account"]["candidates"]] == ["OPP-2025-00039", "OPP-2025-00049"]
    assert card["term_years"]["value"] == 3 and card["contract_start"]["value"] == "2027-04-01"
