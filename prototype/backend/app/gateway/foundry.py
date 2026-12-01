"""Microsoft Foundry agents write the plain-language text; the rules keep every number.

invoke() always answers from the fallback stand-ins (the rules). explain() asks the Foundry agent that owns
those rules to word the result, checks the reply, and returns None if Foundry can't give a usable answer.
extract() asks for a structured reply on a non-wording task (the Capture agent's extract_offer). The reply
is checked for structure here and its values are checked against the text by the caller.
"""
from __future__ import annotations

import json
import math
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Dict, List, Optional, Tuple

from ..foundry_client import parse_json
from .base import AgentGateway

TASKS = {"configuration": "explain_issues", "deal_checker": "explain_issues",
         "routing": "explain_route", "capture": "explain_draft"}
EXTRA_TASKS: Dict[str, Tuple[str, ...]] = {"capture": ("extract_offer",)}
MAX_TEXT = 600  # characters per explanation
MAX_PRODUCTS, MAX_MENTION = 20, 200
REPLY_KEYS = {"account", "products", "term_years", "contract_start"}
PRICE_KINDS = ("discount_pct", "unit_price_eur")


def task_for(agent: str, payload: dict) -> str:
    task = payload.get("task") or TASKS[agent]
    if task != TASKS[agent] and task not in EXTRA_TASKS.get(agent, ()):
        raise ValueError(f"the {agent} agent has no task {task!r}")
    return task


def _line(value, n_lines: int, where: str) -> int:
    if type(value) is not int or not 1 <= value <= n_lines:
        raise ValueError(f"{where}: {value!r} is not a line number from 1 to {n_lines}")
    return value


def _words(value, where: str) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > MAX_MENTION:
        raise ValueError(f"{where}: not a text of 1 to {MAX_MENTION} characters")
    return value


def _number(value, where: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{where}: {value!r} is not a number")
    return value


def _cited(part, where: str, n_lines: int, **fields: Callable) -> Optional[dict]:
    """A value with the line it came from, or None. Keys other than `fields` and `line` are dropped."""
    if part is None:
        return None
    if not isinstance(part, dict):
        raise ValueError(f"{where} is not an object or null")
    out = {k: check(part.get(k), f"{where}.{k}") for k, check in fields.items()}
    out["line"] = _line(part.get("line"), n_lines, f"{where}.line")
    return out


def _price(value, where: str, n_lines: int) -> Optional[dict]:
    if value is None:
        return None
    if not isinstance(value, dict):
        raise ValueError(f"{where} is not an object or null")
    kinds = [k for k in PRICE_KINDS if value.get(k) is not None]
    if len(kinds) != 1:
        raise ValueError(f"{where} must give either discount_pct or unit_price_eur, not {len(kinds)}")
    return _cited(value, where, n_lines, **{kinds[0]: _number})


def _product(value, where: str, n_lines: int) -> dict:
    if not isinstance(value, dict):
        raise ValueError(f"{where} is not an object")
    sku_id = value.get("sku_id")
    if sku_id is not None and (not isinstance(sku_id, str) or len(sku_id) > MAX_MENTION):
        raise ValueError(f"{where}.sku_id is neither a text nor null")
    return {"mention": _words(value.get("mention"), f"{where}.mention"),
            "line": _line(value.get("line"), n_lines, f"{where}.line"),
            "sku_id": sku_id,
            "quantity": _cited(value.get("quantity"), f"{where}.quantity", n_lines, value=_number),
            "price": _price(value.get("price"), f"{where}.price", n_lines)}


def check_extraction(reply: dict, payload: dict) -> dict:
    """Structure only (addendum 5.1): the caller still checks every value against its cited line."""
    if not isinstance(reply, dict):
        raise ValueError("reply is not a JSON object")
    unknown = sorted(set(reply) - REPLY_KEYS)
    if unknown:
        raise ValueError(f"reply has keys that weren't asked for: {unknown}")
    n_lines = len(payload.get("lines") or [])
    products = reply.get("products")
    if products is not None:
        if not isinstance(products, list):
            raise ValueError("products is not a list or null")
        if len(products) > MAX_PRODUCTS:
            raise ValueError(f"reply has {len(products)} products; at most {MAX_PRODUCTS} are allowed")
        products = [_product(p, f"products[{n}]", n_lines) for n, p in enumerate(products)]
    return {"account": _cited(reply.get("account"), "account", n_lines, mention=_words),
            "products": products,
            "term_years": _cited(reply.get("term_years"), "term_years", n_lines, value=_number),
            "contract_start": _cited(reply.get("contract_start"), "contract_start", n_lines, said=_words)}


def check_reply(agent: str, reply: dict, payload: dict) -> dict:
    task = task_for(agent, payload)
    if task == "extract_offer":
        return check_extraction(reply, payload)
    if task == "explain_issues":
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
            message = json.dumps(dict(payload, task=task_for(agent, payload)), default=str)
            raw = self.client.run(self.names[agent], message, self.timeout_s)
            return dict(check_reply(agent, parse_json(raw), payload), gateway="foundry"), None
        except Exception as e:  # any Foundry, network or reply problem means the templates answer
            return None, f"{type(e).__name__}: {e}"[:300]
