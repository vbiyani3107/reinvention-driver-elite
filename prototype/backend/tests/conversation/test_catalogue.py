from __future__ import annotations

import pytest

from app.orchestrator.conversation.catalogue import Catalogue, CatalogueError
from app.orchestrator.conversation.ports import Intent, Pending

PHASE1 = {"precheck", "apply_fix", "submit", "explain_rejection", "capture_meeting", "offer", "ask"}
LATER = {"renewal_watch", "renewal_prep", "decision_pack", "draft_rejection", "log_offline_approval",
         "compare_terms", "contract_send", "assess_change", "book_deal"}
CONTROL = {"approve", "help", "contact", "out_of_scope"}


def test_catalogue_lists_every_intent_once(catalogue):
    assert set(catalogue.names()) == PHASE1 | LATER | CONTROL
    assert len(catalogue.names()) == len(set(catalogue.names()))


def test_phases_and_personas(catalogue):
    assert {r.name for r in catalogue.available("ae") if r.workflow} == PHASE1
    assert all(catalogue.get(n).phase != "1" for n in LATER)
    assert catalogue.get("decision_pack").allows("approver") and not catalogue.get("decision_pack").allows("ae")
    assert catalogue.get("help").allows("approver")


def test_writes_and_required_slots(catalogue):
    assert catalogue.get("submit").writes and catalogue.get("apply_fix").writes
    assert not catalogue.get("precheck").writes
    assert catalogue.get("precheck").required() == ["quote"]


def test_keywords_in_priority_order(catalogue):
    assert catalogue.match_keywords("why was v1 rejected?").name == "explain_rejection"
    assert catalogue.match_keywords("submit it").name == "submit"
    assert catalogue.match_keywords("fix the phasing").name == "apply_fix"
    assert catalogue.match_keywords("prep the renewal for Bern").name == "renewal_prep"
    assert catalogue.match_keywords("which of my deals are stuck") is None
    assert catalogue.match_keywords("submit it", skip={"submit"}) is None


def test_prompt_names_every_intent(catalogue):
    prompt = catalogue.prompt()
    assert all(f"- {name}:" in prompt for name in catalogue.names())


def test_bad_catalogue_is_refused(tmp_path):
    bad = tmp_path / "bad.toml"
    bad.write_text('default_contact = "FBS"\ncurrent_phase = "1"\n'
                   '[[intent]]\nname = "x"\nlabel = "x"\ndescription = "x"\npersonas = ["ae"]\nwrites = false\nphase = "1"\n'
                   '[[intent]]\nname = "x"\nlabel = "x"\ndescription = "x"\npersonas = ["ae"]\nwrites = false\nphase = "1"\n')
    with pytest.raises(CatalogueError):
        Catalogue.load(bad)


def test_intent_and_pending_round_trip():
    intent = Intent("submit", {"quote": "Q-2025-00033"}, 0.9, True, "llm")
    assert Intent.from_dict(intent.to_dict()) == intent
    pending = Pending("clarify", "2026-12-01T09:00:00+00:00", quote_id="Q-2025-00033", intent=intent)
    assert Pending.from_dict(pending.to_dict()) == pending
