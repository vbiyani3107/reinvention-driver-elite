from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from app.agents_fallback.explainer import render
from app.config import AGENT_NAMES
from app.foundry_client import parse_json
from app.gateway.fallback import FallbackGateway
from app.gateway.foundry import FoundryGateway
from app.llm import LLMClient

HERO = "Q-2025-00033"
ISSUE = {"key": "R3:quote", "rule_id": "R3", "severity": "red",
         "title": "Year 1 is below 50% of the total contract value", "facts": {"share": 0.2172}}


class FakeAgents:
    """Stands in for the Foundry project: returns a fixed reply, or raises."""

    def __init__(self, reply=None, error=None):
        self.reply, self.error, self.calls = reply, error, []

    def run(self, agent_name, text, timeout_s):
        self.calls.append((agent_name, json.loads(text)))
        if self.error:
            raise self.error
        return self.reply


def foundry(store, directory, settings, llm, audit, client, backends=None):
    backends = {k: "foundry" for k in AGENT_NAMES} if backends is None else backends
    return FoundryGateway(FallbackGateway(store, directory, settings, llm), client, AGENT_NAMES, backends, audit)


def test_checking_agents_through_gateway(gateway):
    outs = [gateway.invoke(a, {"quote_id": HERO}) for a in ("configuration", "deal_checker")]
    assert all(o["rule_set_version"] == "v1" for o in outs)
    issues = [i for o in outs for i in o["issues"]]
    assert {i["key"] for i in issues} == {"R3:quote", "R5:BOM-00142", "R7:BOM-00143", "R11:FLAG-00073"}
    assert {f["fix_id"] for o in outs for f in o["fixes"]} == {i["key"] for i in issues}
    assert gateway.invoke("routing", {"quote_id": HERO, "issues": issues})["outcome"] == "human"
    assert gateway.live is False


def test_invoke_never_calls_foundry(store, directory, settings, llm, audit):
    client = FakeAgents(error=AssertionError("invoke must not call Foundry"))
    gw = foundry(store, directory, settings, llm, audit, client)
    assert gw.invoke("configuration", {"quote_id": HERO})["issues"]
    assert client.calls == [] and gw.live is True


def test_explain_returns_checked_agent_text(store, directory, settings, llm, audit):
    reply = '```json\n{"explanations": {"R3:quote": "Year 1 is 22% of the total; it needs 50%."}, "summary": "One fix."}\n```'
    client = FakeAgents(reply)
    gw = foundry(store, directory, settings, llm, audit, client)
    out = gw.explain("configuration", {"quote_id": HERO, "issues": [ISSUE], "fixes": []})
    assert out == {"explanations": {"R3:quote": "Year 1 is 22% of the total; it needs 50%."},
                   "summary": "One fix.", "gateway": "foundry"}
    name, sent = client.calls[0]
    assert name == "nexlara-configuration" and sent["task"] == "explain_issues" and sent["issues"][0]["key"] == "R3:quote"


def test_reply_about_other_issues_is_refused_and_audited(store, directory, settings, llm, audit):
    gw = foundry(store, directory, settings, llm, audit, FakeAgents('{"explanations": {"R9:quote": "made up"}}'))
    assert gw.explain("configuration", {"quote_id": HERO, "issues": [ISSUE], "fixes": []}) is None
    last = audit.entries()[-1]
    assert (last["workflow"], last["step"], last["gateway"]) == ("gateway", "fallback", "fallback")
    assert "R9:quote" in last["output"]["error"]


def test_timeout_and_pinned_fallback(store, directory, settings, llm, audit):
    slow = foundry(store, directory, settings, llm, audit, FakeAgents(error=TimeoutError("slow")))
    assert slow.explain("routing", {"quote_id": HERO, "route": {}}) is None
    healthy = FakeAgents('{"text": "Sent to Jonas Weber."}')
    pinned = foundry(store, directory, settings, llm, audit, healthy, {"routing": "fallback"})
    assert pinned.explain("routing", {"quote_id": HERO, "route": {}}) is None and healthy.calls == []


def test_explain_many_keeps_order(store, directory, settings, llm, audit):
    gw = foundry(store, directory, settings, llm, audit, FakeAgents('{"text": "ok"}'))
    out = gw.explain_many([("routing", {"quote_id": HERO, "route": {}}), ("capture", {"quote_id": HERO, "lines": []})])
    assert [o["text"] for o in out] == ["ok", "ok"]


def test_parse_json():
    assert parse_json('Here you go: {"text": "a"} thanks') == {"text": "a"}
    with pytest.raises(ValueError):
        parse_json("no json here")


def test_explainer_templates_keep_numbers():
    text = render("issue", {
        "issue": {"rule_id": "R3", "title": "Year 1 is below 50%", "facts": {"share": 0.2172, "year1": 46998.27, "total": 216345.63}},
        "fix": {"summary": "Move €61,175 into year 1 so it reaches 50% of the total.", "changes": [{"op": "set_year1"}]},
    })
    assert "22%" in text and "€46,998" in text and "Fix: Move €61,175" in text
    route = render("route", {"outcome": "human", "reasons": ["X is not in the pre-approved catalogue"],
                             "chain": [{"tier": "First Approver", "name": "Jonas Weber", "person_id": "APPR-005"}],
                             "expected_days": 5, "ooo_alternative": None})
    assert "Jonas Weber (First Approver)" in route and "about 5 days" in route


def test_llm_client_without_azure_is_basic(llm):
    assert llm.mode == "basic" and llm.probe() == "basic" and llm.complete("s", "p") is None
    assert LLMClient("azure_openai", "chat", None).mode == "basic"  # no endpoint, no credential


class FakeCredential:
    def get_token(self, *scopes, **kw):
        return SimpleNamespace(token="t", expires_on=9_999_999_999)


class FakeCompletions:
    """Stands in for the model deployment: answers "OK", or fails like a wrong address or deployment name."""

    def __init__(self, fail: bool):
        self.fail, self.calls = fail, 0

    def create(self, **kw):
        self.calls += 1
        if self.fail:
            raise RuntimeError("Error code: 404 - Resource not found")
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="OK"))])


def fake_llm(fail: bool):
    llm, completions = LLMClient("none", "chat"), FakeCompletions(fail)
    llm._client = SimpleNamespace(chat=SimpleNamespace(completions=completions))
    return llm, completions


def test_llm_client_uses_the_v1_endpoint_as_given():
    endpoint = "https://example.openai.azure.com/openai/v1"
    llm = LLMClient("azure_openai", "chat", endpoint, FakeCredential())
    assert llm.available and str(llm._client.base_url).rstrip("/") == endpoint


def test_probe_reports_basic_when_the_model_does_not_answer():
    llm, calls = fake_llm(fail=True)
    assert llm.available and llm.probe() == "basic" and calls.calls == 1


def test_probe_reports_llm_and_is_cached():
    llm, calls = fake_llm(fail=False)
    assert llm.probe() == "llm" and llm.probe() == "llm" and calls.calls == 1
    assert llm.probe(ttl_s=0) == "llm" and calls.calls == 2


def test_a_failed_call_switches_to_basic_and_a_good_one_switches_back():
    llm, calls = fake_llm(fail=True)
    assert llm.complete("s", "p") is None and llm.mode == "basic"
    calls.fail = False
    assert llm.complete("s", "p") == "OK" and llm.mode == "llm"


def test_audit_round_trip(audit):
    audit.record(actor="agent:deal_checker", workflow="W1", step="precheck", quote_id="Q1", on_behalf_of="AE-009",
                 channel="chat", output={"status": "Fix needed"}, rule_set_version="v1", confidence=1.0, gateway="foundry")
    e = audit.entries(quote_id="Q1")[0]
    assert e["output"] == {"status": "Fix needed"} and e["channel"] == "chat" and e["gateway"] == "foundry"
    assert audit.entries(user_id="AE-009")[0]["id"] == e["id"]
