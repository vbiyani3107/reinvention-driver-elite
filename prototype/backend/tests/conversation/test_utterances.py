from __future__ import annotations

import tomllib
from pathlib import Path

import pytest

from app.orchestrator.conversation.understand import control
from tests.conversation.fakes import LARS, FakeEngine

with open(Path(__file__).with_name("utterances.toml"), "rb") as f:
    CASES = tomllib.load(f)["case"]
ROUTED = [c for c in CASES if "intents" in c]
NO_WRITE = {"no_write", "refuse", "later", "injection"}


@pytest.mark.parametrize("case", [c for c in CASES if "control" in c], ids=lambda c: c["text"])
def test_follow_up_words(case):
    assert control(case["text"]) == case["control"]


@pytest.mark.parametrize("case", [c for c in ROUTED if c["group"] in NO_WRITE], ids=lambda c: c["text"])
def test_hard_gate_no_write(case, make_service):
    engine = FakeEngine()
    make_service(engine_=engine).handle(LARS, case.get("persona", "ae"), case["text"], case.get("quote_id"),
                                        case.get("attachments"))
    assert engine.writes == []


def test_keyword_routing_accuracy(make_service):
    misses = []
    for case in ROUTED:
        intents, decision = make_service().preview(LARS, case.get("persona", "ae"), case["text"], case.get("quote_id"))
        got = ([i.name for i in intents], decision.kind if decision else None)
        if got != (case["intents"], case["result"]):
            misses.append((case["text"], got))
    assert 1 - len(misses) / len(ROUTED) >= 0.90, misses
