"""Shared Fix schema for the checking agents. Rule ownership: docs/agents/README.md."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Callable, List, Optional

from ..rules.engine import Issue, check
from ..rules.ruleset import RULESET

OWNER = {
    "R3": "configuration", "R4": "configuration", "R6": "configuration", "R7": "configuration",
    "R1": "deal_checker", "R5": "deal_checker", "R10": "deal_checker", "R11": "deal_checker",
    "R8": "deal_checker", "R9": "deal_checker",  # move to the T&C agent after day 180
}


@dataclass
class Fix:
    fix_id: str
    rule_id: str
    bucket: str  # housekeeping | suggested | ae_must_provide
    summary: str
    changes: List[dict] = field(default_factory=list)
    eur_effect: Optional[float] = None
    recheck: List[str] = field(default_factory=list)
    needs_text: bool = False
    needs_reason: bool = False
    draft_text: Optional[str] = None

    def to_dict(self) -> dict:
        return asdict(self)


def line(bundle: dict, bom_id: str) -> dict:
    return next(l for l in bundle["lines"] if l["bom_id"] == bom_id)


def run(rules, propose: Callable[[Issue, dict, dict], Fix], bundle: dict, catalogue: dict,
        only: Optional[List[str]] = None, issues: Optional[List[dict]] = None) -> dict:
    """Check this agent's own rules (or take the issues given) and build one fix per issue."""
    if issues is None:
        mine = [r for r in rules if only is None or r in only]
        found = check(bundle, catalogue, mine) if mine else []
    else:
        found = [Issue.from_dict(d) for d in issues if d["rule_id"] in rules]
    return {"issues": [i.to_dict() for i in found],
            "fixes": [propose(i, bundle, catalogue).to_dict() for i in found],
            "rule_set_version": RULESET["version"]}
