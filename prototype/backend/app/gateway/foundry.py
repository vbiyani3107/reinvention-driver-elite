"""Microsoft Foundry agents write the plain-language text; the rules keep every number.

invoke() always answers from the fallback stand-ins (the rules). explain() asks the Foundry agent that owns
those rules to word the result, checks the reply, and returns None if Foundry can't give a usable answer.
"""
from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, List, Optional, Tuple

from ..foundry_client import parse_json
from .base import AgentGateway

TASKS = {"configuration": "explain_issues", "deal_checker": "explain_issues",
         "routing": "explain_route", "capture": "explain_draft"}
MAX_TEXT = 600  # characters per explanation


def check_reply(agent: str, reply: dict, payload: dict) -> dict:
    if TASKS[agent] == "explain_issues":
        expected = {i["key"] for i in payload.get("issues") or []}
        explanations = reply.get("explanations")
        if not isinstance(explanations, dict) or not explanations:
            raise ValueError("reply has no explanations")
        unknown = sorted(set(explanations) - expected)
        if unknown:
            raise ValueError(f"explanations for issues that weren't sent: {unknown}")
        clean = {k: v.strip() for k, v in explanations.items() if isinstance(v, str) and v.strip()}
        if any(len(v) > MAX_TEXT for v in clean.values()):
            raise ValueError("an explanation is too long")
        return {"explanations": clean, "summary": str(reply.get("summary") or "").strip()}
    text = reply.get("text")
    if not isinstance(text, str) or not text.strip() or len(text) > 2 * MAX_TEXT:
        raise ValueError("reply has no usable text")
    return {"text": text.strip()}


class FoundryGateway(AgentGateway):
    def __init__(self, fallback: AgentGateway, client, names: Dict[str, str], backends: Dict[str, str],
                 audit, timeout_s: float = 20.0):
        self.fallback, self.client, self.names = fallback, client, names
        self.backends, self.audit, self.timeout_s = backends, audit, timeout_s

    @property
    def live(self) -> bool:
        return self.client is not None and "foundry" in self.backends.values()

    def invoke(self, agent: str, payload: dict) -> dict:
        return self.fallback.invoke(agent, payload)

    def explain_many(self, requests: List[Tuple[str, dict]]) -> List[Optional[dict]]:
        results: List[Optional[dict]] = [None for _ in requests]
        todo = [(n, a, p) for n, (a, p) in enumerate(requests)
                if self.client is not None and self.backends.get(a) == "foundry"]
        if not todo:
            return results
        # Calls run in parallel; the audit log is written afterwards, on this thread only.
        with ThreadPoolExecutor(max_workers=len(todo)) as pool:
            futures = {n: pool.submit(self._ask, a, p) for n, a, p in todo}
        for n, agent, payload in todo:
            out, error = futures[n].result()
            if error:
                self.audit.record(actor="orchestrator", workflow="gateway", step="fallback",
                                  quote_id=payload.get("quote_id"), output={"agent": agent, "error": error},
                                  gateway="fallback")
            else:
                results[n] = out
        return results

    def _ask(self, agent: str, payload: dict) -> Tuple[Optional[dict], Optional[str]]:
        try:
            message = json.dumps(dict(payload, task=TASKS[agent]), default=str)
            raw = self.client.run(self.names[agent], message, self.timeout_s)
            return dict(check_reply(agent, parse_json(raw), payload), gateway="foundry"), None
        except Exception as e:  # any Foundry, network or reply problem means the templates answer
            return None, f"{type(e).__name__}: {e}"[:300]
