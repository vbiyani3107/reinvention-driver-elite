"""Fallback stand-ins for the agents: the rules, fix builders and templates, running inside the app.

They produce every number the app shows. The Foundry agents only add the wording (gateway/foundry.py).
"""
from __future__ import annotations

from ..agents_fallback import capture, configuration, deal_checker, explainer, routing
from .base import AgentGateway


class FallbackGateway(AgentGateway):
    def __init__(self, store, directory, settings, llm):
        self.store, self.directory, self.settings, self.llm = store, directory, settings, llm

    def invoke(self, agent: str, payload: dict) -> dict:
        handler = getattr(self, f"_{agent}", None)
        if handler is None:
            raise KeyError(f"Unknown agent {agent}")
        return handler(payload)

    def _configuration(self, p: dict) -> dict:
        return configuration.run(self.store.bundle(p["quote_id"]), self.store.catalogue(), p.get("only"), p.get("issues"))

    def _deal_checker(self, p: dict) -> dict:
        return deal_checker.run(self.store.bundle(p["quote_id"]), self.store.catalogue(), p.get("only"), p.get("issues"))

    def _routing(self, p: dict) -> dict:
        decision = routing.route(self.store.bundle(p["quote_id"]), p["issues"], self.store.catalogue(),
                                 self.settings, self.directory, self.store.median_approval_days())
        return decision.to_dict()

    def _capture(self, p: dict) -> dict:
        return {"quote_id": capture.build_quote(self.store, p["offer"])}

    def _explainer(self, p: dict) -> dict:
        text = explainer.render(p["kind"], p["data"])
        if p.get("polish") and self.llm.available:
            text = self.llm.complete(explainer.POLISH_SYSTEM, text, max_tokens=300) or text
        return {"text": text}
