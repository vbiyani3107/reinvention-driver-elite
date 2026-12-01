"""The smoke test's meeting summary check: what counts as a failure, what is only a warning, and that it never saves."""
from __future__ import annotations

import copy
from typing import List, Tuple

import httpx

from scripts import smoke_test
from scripts.smoke_test import CAPTURE_OPP, HERO_KEYS, LARS, capture_and_discard, capture_problems, capture_warnings

LINE_9 = "- Agreed scope: 200 HCM Employee Central users, 3 years, start 1 March."


def filled(value, line: int = 9, text: str = LINE_9) -> dict:
    return {"value": value, "line": line, "text": text, "status": "filled", "reason": None}


def blank(reason: str = "Not in the summary.") -> dict:
    return {"value": None, "line": None, "text": None, "status": "blank", "reason": reason}


GOOD = {
    "type": "capture_confirm", "run_id": "run-1", "token": "tok-1", "gateway": "foundry",
    "account": {"mention": filled("Nashville Healthcare", 6, "Account: Nashville Healthcare"), "match": "matched",
                "candidates": [{"opp_id": CAPTURE_OPP, "account_name": "Nashville Healthcare", "owner_id": LARS, "yours": True}]},
    "contract_start": dict(filled("2027-03-01"), said="start 1 March"),
    "term_years": filled(3),
    "products": [{"key": "P1", "mention": filled("HCM Employee Central users"), "sku": filled("NX-HCM-EC-USR"),
                  "quantity": filled(200),
                  "price": filled({"discount_pct": 10}, 10, "- Lars offered a 10% discount on Employee Central; Karen accepted.")}],
    "flags": [],
}


def card(**over) -> dict:
    out = copy.deepcopy(GOOD)
    out.update(over)
    return out


# ---- capture_problems -------------------------------------------------------------------------------

def test_good_capture_card_has_no_problems_or_warnings():
    assert capture_problems(GOOD) == []
    assert capture_warnings(GOOD) == []


def test_wrong_account_is_a_problem():
    wrong = card(account={"mention": filled("Nashville", 6), "match": "matched",
                          "candidates": [{"opp_id": "OPP-2025-00104", "owner_id": "AE-042", "yours": False}]})
    found = capture_problems(wrong)
    assert len(found) == 1 and CAPTURE_OPP in found[0] and "OPP-2025-00104" in found[0]


def test_fallback_gateway_is_a_problem_that_points_to_the_redeploy():
    found = capture_problems(card(gateway="fallback"))
    assert len(found) == 1
    assert "fallback" in found[0] and "extract_offer" in found[0] and "deploy_agents.py" in found[0]


def test_wrong_account_and_fallback_are_both_named():
    assert len(capture_problems(card(gateway="fallback", account={"match": "not_found", "candidates": []}))) == 2


def test_an_error_reply_is_one_problem_with_the_detail():
    found = capture_problems({"detail": "Agents are switched off. The workspace is read-only; use the manual process."})
    assert len(found) == 1 and "Agents are switched off" in found[0]


# ---- capture_warnings -------------------------------------------------------------------------------

def test_blank_hero_fields_are_warnings_not_problems():
    cautious = card(contract_start=blank("The month has no year."), term_years=blank())
    cautious["products"][0]["quantity"] = blank("Not a single number.")
    assert capture_problems(cautious) == []
    warned = capture_warnings(cautious)
    assert len(warned) == 3
    assert any("start date" in w and "The month has no year." in w for w in warned)
    assert any("term" in w for w in warned) and any("quantity" in w and "Not a single number." in w for w in warned)


def test_a_product_to_choose_and_no_products_are_warnings():
    choose = card()
    choose["products"][0]["sku"] = dict(blank("Several products match."), status="choose")
    assert any("product" in w and "Several products match." in w for w in capture_warnings(choose))
    assert any("no products" in w for w in capture_warnings(card(products=[])))


def test_no_warnings_for_an_error_reply():
    assert capture_warnings({"detail": "boom"}) == []


# ---- capture_and_discard: a proposal only, always dropped ----------------------------------------------

class FakeClient:
    """Stands in for httpx.Client; records every call and answers like the app."""

    def __init__(self, capture_reply: dict, capture_status: int = 200, discard_status: int = 200):
        self.calls: List[Tuple[str, str, dict]] = []
        self.capture_reply, self.capture_status, self.discard_status = capture_reply, capture_status, discard_status

    def get(self, path: str, **kw):
        self.calls.append(("GET", path, kw))
        return httpx.Response(200, json={"foundry": True, "llm_mode": "llm"})

    def post(self, path: str, **kw):
        self.calls.append(("POST", path, kw))
        req = httpx.Request("POST", f"http://app{path}")
        if path == "/api/workflows/capture":
            return httpx.Response(self.capture_status, json=self.capture_reply, request=req)
        if path == "/api/workflows/capture/discard":
            return httpx.Response(self.discard_status, json={"type": "text", "text": "Dropped. Nothing was saved."}, request=req)
        if path == "/api/workflows/precheck":
            return httpx.Response(200, json={"gateway": "foundry", "issues": [{"key": k} for k in HERO_KEYS]}, request=req)
        return httpx.Response(200, json={"reset": True}, request=req)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def paths(client: FakeClient) -> List[str]:
    return [p for _, p, _ in client.calls]


def test_capture_sends_the_hero_text_as_lars_then_discards_it():
    client = FakeClient(GOOD)
    got, extra = capture_and_discard(client)
    assert got == GOOD and extra == []
    assert paths(client) == ["/api/workflows/capture", "/api/workflows/capture/discard"]
    form = client.calls[0][2]["data"]
    assert form["user"] == LARS and form["text"].startswith("Meeting recap: Nashville Healthcare")
    assert client.calls[1][2]["json"] == {"user": LARS, "run_id": "run-1", "token": "tok-1", "channel": "gui"}


def test_nothing_to_discard_when_the_capture_failed():
    client = FakeClient({"detail": "Agents are switched off."}, capture_status=503)
    got, extra = capture_and_discard(client)
    assert got == {"detail": "Agents are switched off."} and extra == []
    assert paths(client) == ["/api/workflows/capture"]


def test_a_failed_discard_is_reported():
    client = FakeClient(GOOD, discard_status=400)
    _, extra = capture_and_discard(client)
    assert len(extra) == 1 and "discard" in extra[0].lower() and "400" in extra[0]


def test_on_the_real_app_the_proposal_is_dropped_and_basic_mode_is_flagged():
    from fastapi.testclient import TestClient

    from app.api import create_app
    from app.config import Settings

    c = TestClient(create_app(Settings(db_path=":memory:", llm_provider="none", frontend_dist="/nonexistent")))
    conn = c.app.state.services.store.conn
    count = lambda: conn.execute("SELECT COUNT(*) FROM quote_header").fetchone()[0]
    before = count()
    got, extra = capture_and_discard(c)
    assert extra == [] and count() == before
    assert conn.execute("SELECT status FROM workflow_runs WHERE run_id=?", (got["run_id"],)).fetchone()[0] == "cancelled"
    found = capture_problems(got)
    assert len(found) == 1 and "fallback extractor" in found[0]
    assert capture_warnings(got) == []


def test_main_never_confirms_and_resets_after_the_capture(monkeypatch, capsys):
    client = FakeClient(card(contract_start=blank()))
    monkeypatch.setattr(httpx, "Client", lambda **kw: client)
    assert smoke_test.main("http://app") == 0
    assert paths(client) == ["/api/health", "/api/admin/reset-demo", "/api/workflows/precheck",
                             "/api/workflows/capture", "/api/workflows/capture/discard", "/api/admin/reset-demo"]
    assert not any("confirm" in p for p in paths(client))
    out = capsys.readouterr().out
    assert "WARN:" in out and "start date" in out and out.strip().splitlines()[-1].startswith("OK:")


def test_main_fails_when_the_capture_used_the_fallback(monkeypatch, capsys):
    client = FakeClient(card(gateway="fallback"))
    monkeypatch.setattr(httpx, "Client", lambda **kw: client)
    assert smoke_test.main("http://app") == 1
    assert "FAIL:" in capsys.readouterr().out
    assert paths(client)[-2:] == ["/api/workflows/capture/discard", "/api/admin/reset-demo"]
