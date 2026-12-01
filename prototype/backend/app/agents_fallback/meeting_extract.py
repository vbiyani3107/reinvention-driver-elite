"""Meeting summary → proposed offer fields, each tied to the line it came from (addendum §4 and §5).

agent_payload() builds the Capture agent's extract_offer input. fallback_extract() gives the same reply shape
in plain code. validate() checks every value of either reply against its cited line and returns the Proposal:
a value that isn't on its line, or is vague, is left blank with a plain reason. Nothing is guessed, and a
blank is never filled in from another source.
"""
from __future__ import annotations

import datetime as dt
import re
from typing import Dict, List, Optional, Tuple

from .meeting_fields import (
    UNIT_WORDS,
    find_account_mention,
    find_product_mentions,
    match_products,
    numbers_in,
    parse_term,
    resolve_date,
    vague_reason,
)

NOT_IN_SUMMARY = "Not in the summary."
DEPRECATED = "Deprecated product: keep it (the pre-check will flag it) or use the successor."
NOT_EUR = "The price isn't in euros. Enter the EUR price."
PER_MONTH = "The price is per month. Enter the yearly price per unit."
UNTIED_PRICE = "Line {n} gives a price, but I can't tell which product it belongs to. Enter the price."

_NUM = r"\d{1,3}(?:[.,]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?"
_EUR = r"€|\b(?:eur|euros?)\b"
_OTHER_MONEY = r"[$£¥]|\b(?:usd|gbp|chf|cad|aud|sek|nok|dkk|jpy|dollars?|pounds?|francs?)\b"
_UNIT = "|".join(sorted(UNIT_WORDS, key=len, reverse=True))
_QUANTITY = re.compile(rf"(?<![\w.,€$£¥])({_NUM})\s+((?:[^\s\d,;:.][^\s,;:]*\s+){{0,4}}?)({_UNIT})\b", re.I)
_DISCOUNT = re.compile(rf"(?<![\w.,])({_NUM})\s*%")
_EUR_PRICE = re.compile(rf"(?:{_EUR})\s*({_NUM})(?![\d%])|(?<![\w.,])({_NUM})\s*(?:{_EUR})", re.I)
_OTHER_PRICE = re.compile(rf"(?:{_OTHER_MONEY})\s*({_NUM})(?![\d%])|(?<![\w.,])({_NUM})\s*(?:{_OTHER_MONEY})", re.I)
_MONTHLY = re.compile(r"\bmonth(?:ly)?\b|/\s*mo\b", re.I)
_TERM_LINE = re.compile(r"\b(?:term|contract|years?)\b", re.I)
_START_WORDS = re.compile(r"\b(start(?:ing)?|go-live|from)\b", re.I)
_CLAUSE_END = re.compile(r"[,;]|\.(?:\s|$)")
_PART_SEP = re.compile(r";|,\s|\.\s|\s(?:and|plus)\s", re.I)


def _doesnt_say(n: int) -> str:
    return f"Line {n} doesn't say this, so I left it blank."


def _number(text: str) -> Optional[float]:
    found = numbers_in(text)
    return found[0] if found else None


def _plain(value: float):
    return int(value) if float(value).is_integer() else value


def _same(a: float, b: float) -> bool:
    return abs(a - b) < 1e-9


def _squash(text: str) -> str:
    return re.sub(r"\s+", "", text or "").casefold()


def _clause(line: str, start: int, end: int) -> str:
    """The comma- or semicolon-separated part of the line around [start, end)."""
    left = max(line.rfind(",", 0, start), line.rfind(";", 0, start)) + 1
    m = re.search(r"[,;]", line[end:])
    return line[left:end + m.start() if m else len(line)]


# ---- agent payload (addendum §5.1) ---------------------------------------------------------------

def agent_payload(lines: List[str], catalogue: Dict[str, dict], meeting_date: Optional[str]) -> dict:
    """The extract_offer input. The model sees the numbered lines and the product list, never opportunities,
    owners or prices."""
    return {"task": "extract_offer", "meeting_date": meeting_date,
            "lines": [{"n": i + 1, "text": text} for i, text in enumerate(lines)],
            "products": [{"sku_id": sku, "product_name": p["product_name"], "unit_metric": p.get("unit_metric"),
                          "lifecycle": p.get("product_lifecycle_status")} for sku, p in catalogue.items()]}


# ---- fallback extractor (addendum §5.2) ----------------------------------------------------------

def _quantity_on(line: str) -> Optional[float]:
    """The number before a unit word, with up to four words between ("200 HCM Employee Central users").
    Money ("€40 per user") is not a quantity."""
    for m in _QUANTITY.finditer(line):
        between = m.group(2).lower().split()
        if "per" in between or re.search(rf"^(?:{_EUR}|{_OTHER_MONEY})", m.group(2), re.I):
            continue
        return _number(m.group(1))
    return None


def _prices_on(line: str) -> List[Tuple[int, str, float]]:
    """Every (position, kind, amount) on the line. Other currencies are read as unit prices so the checks
    can flag them instead of silently falling back to list price."""
    found = [(m.start(), "discount_pct", _number(m.group(1))) for m in _DISCOUNT.finditer(line)]
    for pattern in (_EUR_PRICE, _OTHER_PRICE):
        found += [(m.start(), "unit_price_eur", _number(m.group(1) or m.group(2))) for m in pattern.finditer(line)]
    return sorted(found)


def _price_from(text: str, n: int, shared: bool, unclear: bool) -> Optional[dict]:
    """The price for one product, or {"line": n} alone when the line gives a price that can't be tied to
    one product (validate turns that into a flagged blank, never list price)."""
    prices = _prices_on(text)
    if prices and not (shared and len(prices) > 1):
        _, kind, amount = prices[0]
        return {kind: _plain(amount), "line": n}
    return {"line": n} if unclear else None


def _scopes(line: str, mentions: List[str]) -> List[Tuple[str, str, bool, bool]]:
    """(mention, text to read its quantity and price from, shared, unclear) per mention. A line naming one
    product is read whole; on a line naming several, each product only gets the numbers in its own part of
    the line ("1,200 Employee Central users and 50 Onboarding users"), so one product's number never lands on
    another. `unclear` is set when the line gives a price that this product's part doesn't settle: its part
    has several prices, or it has none while some price on the line sits outside a single-price part."""
    if len(mentions) == 1:
        return [(mentions[0], line, False, False)]
    parts, pos = [], 0
    for mention in mentions:
        start = line.find(mention, pos)
        pos = start + len(mention)
        cuts = [0] + [m.end() for m in _PART_SEP.finditer(line, 0, start)]
        stop = _PART_SEP.search(line, pos)
        parts.append((mention, cuts[-1], stop.start() if stop else len(line)))
    prices = [at for at, _, _ in _prices_on(line)]
    inside = [[at for at in prices if s <= at < e] for _, s, e in parts]
    claimed = {found[0] for found in inside if len(found) == 1}
    loose = any(at not in claimed for at in prices)
    return [(mention, line[s:e], True, len(found) > 1 or (not found and loose))
            for (mention, s, e), found in zip(parts, inside)]


def _start_on(line: str) -> Optional[Tuple[int, str]]:
    """(priority, words) for the first start-date phrase on the line that names a date at all, even a vague
    one. 'from meeting notes' names none, so it is skipped."""
    for m in _START_WORDS.finditer(line):
        end = _CLAUSE_END.search(line, m.end())
        said = line[m.start():end.start() if end else len(line)].strip()
        _, reason = resolve_date(said, None, dt.date.min)
        if reason and reason.startswith("I couldn't read a date"):
            continue
        return (1 if m.group(1).lower() == "from" else 0), said
    return None


def fallback_extract(lines: List[str], catalogue: Dict[str, dict], opportunities: List[dict]) -> dict:
    """Plain-code extraction in the agent reply shape (shared contracts). Every value points to its line."""
    found = find_account_mention(lines, opportunities)
    account = {"mention": found[0], "line": found[1]} if found else None

    rows: Dict[object, dict] = {}
    for i, line in enumerate(lines):
        for mention, scope, shared, unclear in _scopes(line, find_product_mentions(line, catalogue)):
            skus = match_products(mention, catalogue)
            key = skus[0] if len(skus) == 1 else ("mention", " ".join(mention.lower().split()))
            row = rows.setdefault(key, {"sku_id": skus[0] if len(skus) == 1 else None, "seen": []})
            if all(seen[0] != i + 1 for seen in row["seen"]):
                row["seen"].append((i + 1, mention, scope, shared, unclear))

    products = []
    for row in rows.values():
        seen = row["seen"]
        first, quantity = seen[0], None
        for entry in seen:
            q = _quantity_on(entry[2])
            if q is not None:
                first, quantity = entry, q
                break
        line_no = first[0]
        places = [first] + [entry for entry in seen if entry is not first]
        if len(rows) == 1:
            places += [(n, None, lines[n - 1], False, False) for n in range(1, len(lines) + 1)
                       if all(n != entry[0] for entry in places)]
        price = next((p for p in (_price_from(text, n, shared, unclear) for n, _, text, shared, unclear in places)
                      if p), None)
        products.append({"mention": first[1], "line": line_no, "sku_id": row["sku_id"],
                         "quantity": {"value": _plain(quantity), "line": line_no} if quantity is not None else None,
                         "price": price})

    product_lines = sorted({entry[0] for r in rows.values() for entry in r["seen"]})
    term_lines = product_lines + [i + 1 for i, line in enumerate(lines)
                                  if _TERM_LINE.search(line) and i + 1 not in product_lines]
    term_years = None
    for n in term_lines:
        years, reason = parse_term(lines[n - 1])
        if years is not None or reason:
            term_years = {"value": years, "line": n}
            break

    starts = [(s[0], n, s[1]) for n, s in ((i + 1, _start_on(line)) for i, line in enumerate(lines)) if s]
    contract_start = None
    if starts:
        _, n, said = min(starts)
        contract_start = {"said": said, "line": n}

    return {"account": account, "products": products, "term_years": term_years, "contract_start": contract_start}


def fill_gaps(reply: Optional[dict], fallback: dict) -> dict:
    """The agent may leave out a top-level field it finds unclear (an ambiguous account, for example).
    The plain-code reading fills only those gaps; validate() still checks every value against its line."""
    if not reply:
        return fallback
    merged = dict(reply)
    for key in ("account", "term_years", "contract_start"):
        if merged.get(key) is None:
            merged[key] = fallback.get(key)
    return merged


# ---- field checks (addendum §4) ------------------------------------------------------------------

def _field(value=None, line: Optional[int] = None, text: Optional[str] = None, status: str = "blank",
           reason: Optional[str] = None) -> dict:
    return {"value": value, "line": line, "text": text, "status": status, "reason": reason}


def _cited(part, lines: List[str]) -> Tuple[Optional[dict], Optional[int], Optional[str], Optional[dict]]:
    """(part, line, line text, blank field) for a cited reply part. The blank field is set when the part is
    missing or its line isn't one of the summary's lines; the caller then uses it as is."""
    if not isinstance(part, dict):
        return None, None, None, _field(reason=NOT_IN_SUMMARY)
    n = part.get("line")
    if type(n) is not int or not 1 <= n <= len(lines):
        return None, None, None, _field(reason=_doesnt_say(n) if type(n) is int else NOT_IN_SUMMARY)
    return part, n, lines[n - 1], None


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _check_words(part, lines: List[str], key: str) -> dict:
    part, n, text, blank = _cited(part, lines)
    if blank:
        return blank
    words = part.get(key)
    if not isinstance(words, str) or not words.strip() or _squash(words) not in _squash(text):
        return _field(line=n, text=text, reason=_doesnt_say(n))
    return _field(words, n, text, "filled")


def _check_start(part, lines: List[str], meeting_date: Optional[str], today: dt.date) -> dict:
    field = _check_words(part, lines, "said")
    said = field["value"]
    field["said"] = said
    if field["status"] != "filled":
        return field
    value, reason = resolve_date(said, meeting_date, today)
    field.update(value=value, reason=reason, status="filled" if value else "blank")
    return field


def _check_term(part, lines: List[str]) -> dict:
    part, n, text, blank = _cited(part, lines)
    if blank:
        return blank
    years, reason = parse_term(text)
    if reason:
        return _field(line=n, text=text, reason=reason)
    value = part.get("value")
    if years is None or not _is_number(value) or not _same(value, years):
        return _field(line=n, text=text, reason=_doesnt_say(n))
    return _field(years, n, text, "filled")


def _check_quantity(part, lines: List[str]) -> dict:
    part, n, text, blank = _cited(part, lines)
    if blank:
        return blank
    value = part.get("value")
    if not _is_number(value) or not any(_same(value, v) for v in numbers_in(text)):
        return _field(line=n, text=text, reason=_doesnt_say(n))
    reason = vague_reason(text, value)
    if reason:
        return _field(line=n, text=text, reason=reason)
    return _field(_plain(value), n, text, "filled")


def _check_price(part, lines: List[str]) -> dict:
    if part is None:
        return _field()
    part, n, text, blank = _cited(part, lines)
    if blank:
        return blank
    kinds = [k for k in ("discount_pct", "unit_price_eur") if part.get(k) is not None]
    if not kinds and _prices_on(text):
        return _field(line=n, text=text, reason=UNTIED_PRICE.format(n=n))
    value = part.get(kinds[0]) if len(kinds) == 1 else None
    if not _is_number(value):
        return _field(line=n, text=text, reason=_doesnt_say(n))
    if kinds[0] == "discount_pct":
        stated = [m for m in _DISCOUNT.finditer(text) if _same(_number(m.group(1)), value)]
        if not stated:
            return _field(line=n, text=text, reason=_doesnt_say(n))
    else:
        stated = [m for m in _EUR_PRICE.finditer(text) if _same(_number(m.group(1) or m.group(2)), value)]
        if not stated:
            other = [m for m in _OTHER_PRICE.finditer(text) if _same(_number(m.group(1) or m.group(2)), value)]
            return _field(line=n, text=text, reason=NOT_EUR if other else _doesnt_say(n))
        if any(_MONTHLY.search(_clause(text, m.start(), m.end())) for m in stated):
            return _field(line=n, text=text, reason=PER_MONTH)
    reason = vague_reason(text, value)
    if reason:
        return _field(line=n, text=text, reason=reason)
    return _field({kinds[0]: _plain(value)}, n, text, "filled")


def _candidate(sku: str, catalogue: Dict[str, dict]) -> dict:
    p = catalogue[sku]
    return {"sku_id": sku, "product_name": p["product_name"], "unit_metric": p.get("unit_metric"),
            "lifecycle": p.get("product_lifecycle_status"), "successor_sku_id": p.get("successor_sku_id"),
            "list_price_eur": p.get("list_price_eur"), "lep_eur": p.get("lep_eur")}


def _check_sku(product: dict, mention: dict, lines: List[str], catalogue: Dict[str, dict]) -> dict:
    """An SKU is filled only when code's matcher finds exactly one product for the mention, or when the
    model's sku_id is itself written on the cited line."""
    n = mention["line"]
    text = mention["text"]
    sku_id = product.get("sku_id")
    if isinstance(sku_id, str) and text and sku_id.upper() in catalogue \
            and re.search(rf"(?<![\w-]){re.escape(sku_id)}(?![\w-])", text, re.I):
        sku = sku_id.upper()
        return dict(_field(sku, n, text, "filled"), candidates=[_candidate(sku, catalogue)])
    if mention["status"] != "filled":
        return dict(_field(line=n, text=text, reason=mention["reason"]), candidates=[])
    said = mention["value"]
    skus = match_products(said, catalogue)
    if len(skus) == 1:
        return dict(_field(skus[0], n, text, "filled"), candidates=[_candidate(skus[0], catalogue)])
    candidates = [_candidate(s, catalogue) for s in skus]
    if skus:
        return dict(_field(line=n, text=text, status="choose", reason=f"Several products match '{said}'. Pick one."),
                    candidates=candidates)
    return dict(_field(line=n, text=text,
                       reason=f"'{said}' isn't in the catalogue. Pick a product or remove the row."),
                candidates=[])


def _lifecycle(sku: dict, catalogue: Dict[str, dict]) -> dict:
    if sku["status"] != "filled":
        return {"status": None, "successor_sku_id": None, "choice_required": False}
    p = catalogue[sku["value"]]
    status = p.get("product_lifecycle_status")
    return {"status": status, "successor_sku_id": p.get("successor_sku_id"), "choice_required": status == "Deprecated"}


def validate(reply: dict, lines: List[str], catalogue: Dict[str, dict],
             meeting_date: Optional[str], today: dt.date) -> dict:
    """The Proposal (shared contracts). Every check runs on every reply, Foundry or fallback. Never raises on
    content: anything that doesn't check out is a blank with a reason."""
    reply = reply if isinstance(reply, dict) else {}
    flags: List[dict] = []

    def flag(field: str, product: Optional[str], value: dict) -> None:
        if value["reason"]:
            flags.append({"field": field, "product": product, "reason": value["reason"]})

    account = _check_words(reply.get("account"), lines, "mention")
    flag("account", None, account)
    term_years = _check_term(reply.get("term_years"), lines)
    flag("term_years", None, term_years)
    contract_start = _check_start(reply.get("contract_start"), lines, meeting_date, today)
    flag("contract_start", None, contract_start)

    products = []
    raw = reply.get("products") if isinstance(reply.get("products"), list) else []
    for product in (p for p in raw if isinstance(p, dict)):
        key = f"P{len(products) + 1}"
        mention = _check_words(product, lines, "mention")
        sku = _check_sku(product, mention, lines, catalogue)
        quantity = _check_quantity(product.get("quantity"), lines)
        price = _check_price(product.get("price"), lines)
        lifecycle = _lifecycle(sku, catalogue)
        flag("sku", key, sku)
        if lifecycle["choice_required"]:
            flags.append({"field": "lifecycle", "product": key, "reason": DEPRECATED})
        flag("quantity", key, quantity)
        flag("price", key, price)
        products.append({"key": key, "mention": mention, "sku": sku, "quantity": quantity, "price": price,
                         "lifecycle": lifecycle})
    if not products:
        flags.append({"field": "products", "product": None, "reason": NOT_IN_SUMMARY})

    return {"account": account, "contract_start": contract_start, "term_years": term_years,
            "products": products, "flags": flags}
