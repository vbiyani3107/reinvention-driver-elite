"""W3 from a meeting summary (addendum §7): propose a confirm card, then build the draft only on confirm.

Nothing reaches the D365 tables before the seller confirms. On confirm, the new opportunity (if any), the quote
and its lines are saved in one DealStore.atomic() block; audit, meeting and workflow_runs writes commit on the
same connection, so they all happen outside it.
"""
from __future__ import annotations

import datetime as dt
import json
import re
from typing import Callable, Dict, List, Optional, Tuple

from ..agents_fallback.meeting_extract import agent_payload, fallback_extract, fill_gaps, validate
from ..agents_fallback.meeting_fields import LEGAL_SUFFIXES, STAGE_ORDER, match_accounts, normalise, parse_header
from ..agents_fallback.meeting_text import MeetingTextError, number_lines, read_summary_file
from ..guardrails import GuardrailError, new_token
from ..mocks.d365 import D365Faults
from ..store.meetings import MeetingStore
from .errors import SaveFailed, WorkflowError

__all__ = ["MeetingCapture", "SaveFailed"]

SOURCES = ("copilot", "seller_notes")
NEW_OPPORTUNITY_CHOICES = {
    "account_segment": ["Enterprise", "Corporate"],
    "geography": ["DACH", "North America", "Benelux", "Nordics", "ANZ"],
    "deal_motion": ["Net New", "Upsell", "Cross-sell", "Renewal", "Restructure"],
}
NEW_OPPORTUNITY_LABELS = {"account_segment": "segment", "geography": "geography", "deal_motion": "deal motion"}
CARD_TEXT = "Here's what I found in your meeting summary. Check each field; nothing is saved until you confirm."
EXPIRED = "This confirmation has expired. Ask me again."
NOT_YOURS = "Only the seller who sent this summary can confirm or drop it."
SAVE_FAILED = "D365 didn't accept the save, so nothing was saved. Your details are kept; press Confirm to try again."
CONFIRMED = "Seller confirmed the details from the meeting summary"
_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _iso_date(value) -> Optional[str]:
    if not isinstance(value, str) or not _ISO_DATE.match(value.strip()):
        return None
    try:
        return dt.date.fromisoformat(value.strip()).isoformat()
    except ValueError:
        return None


def _account_key(name: str) -> Tuple[str, ...]:
    words = normalise(name).split()
    while len(words) > 1 and words[-1] in LEGAL_SUFFIXES:
        words.pop()
    return tuple(words)


def _said_date(iso: Optional[str]) -> Optional[str]:
    if not iso:
        return None
    d = dt.date.fromisoformat(iso)
    return f"{d.day} {d.strftime('%b')} {d.year}"


def _from_summary(field: Optional[dict], **extra) -> dict:
    out = {"value": field["value"], "by": "summary", "line": field["line"], "text": field["text"]}
    out.update(extra)
    return out


def _picked(value, field: Optional[dict], by: str = "seller", **extra) -> dict:
    """The seller (or the successor rule) chose among what the summary offered on this line."""
    out = {"value": value, "by": by}
    if field and field.get("line"):
        out.update(line=field["line"], text=field["text"])
    out.update(extra)
    return out


def _same_value(field: Optional[dict], value) -> bool:
    return bool(field) and field["status"] == "filled" and field["value"] == value


class MeetingCapture:
    def __init__(self, engine, meetings: MeetingStore, d365: D365Faults,
                 today: Callable[[], dt.date] = dt.date.today):
        self.engine, self.meetings, self.d365, self.today = engine, meetings, d365, today

    # ---- propose ---------------------------------------------------------
    def propose(self, user_id: str, text: Optional[str] = None, source: Optional[str] = None,
                filename: Optional[str] = None, content: Optional[bytes] = None, channel: str = "gui") -> dict:
        e = self.engine
        e._writer(user_id, "W3", None, channel)
        if source is not None and source not in SOURCES:
            raise WorkflowError("Say where the text comes from: a Copilot summary or your own notes.")
        if (text is None) == (content is None):
            raise WorkflowError("Paste the summary or upload a file, one of the two.")
        try:
            if content is not None:
                text = read_summary_file(filename or "", content)
            lines = number_lines(text)
        except MeetingTextError as err:
            raise WorkflowError(str(err)) from err

        header = parse_header(lines)
        source = source or header.source
        cat, opps = e.store.catalogue(), e.store.opportunities()
        reply = e.gateway.extract("capture", "extract_offer", agent_payload(lines, cat, header.meeting_date))
        gateway = "foundry" if reply else "fallback"
        proposal = validate(fill_gaps(reply, fallback_extract(lines, cat, opps)), lines, cat, header.meeting_date,
                            self.today())
        account = proposal["account"]
        match = match_accounts(account["value"] if account["status"] == "filled" else None, opps)

        meeting_id = self.meetings.add(
            source=source, seller_id=user_id, text=text, title=header.title, meeting_date=header.meeting_date,
            organizer_text=header.organizer, attendees=header.attendees, filename=filename if content else None,
            matched_opp_id=match.candidates[0]["opp_id"] if match.status == "matched" else None)
        e.audit.record(actor="orchestrator", on_behalf_of=user_id, channel=channel, workflow="W3",
                       step="summary_received",
                       input={"meeting_id": meeting_id, "source": source, "title": header.title,
                              "meeting_date": header.meeting_date, "line_count": len(lines),
                              "filename": filename if content else None})

        run_id, token = new_token()[:12], new_token()
        payload = {"meeting_id": meeting_id, "source": source, "proposal": proposal, "gateway": gateway,
                   "match": {"status": match.status, "candidates": [o["opp_id"] for o in match.candidates]}}
        e.store.conn.execute(
            "INSERT INTO workflow_runs VALUES (?,?,?,?,?,?,?,?,?)",
            (run_id, user_id, "W3", None, json.dumps(payload), token, "awaiting_confirm", channel,
             dt.datetime.now().isoformat(timespec="seconds")),
        )
        e.store.conn.commit()
        e.audit.record(actor="agent:capture", on_behalf_of=user_id, channel=channel, workflow="W3",
                       step="extraction_proposed", output=self._proposal_summary(proposal, payload["match"]),
                       gateway=gateway)

        user = e.directory.user(user_id) or {}
        new_allowed = match.status in ("not_found", "none")
        return {
            "type": "capture_confirm", "run_id": run_id, "token": token, "gateway": gateway, "quote_id": None,
            "meeting": {"meeting_id": meeting_id, "source": source, "title": header.title,
                        "meeting_date": header.meeting_date,
                        "seller": {"user_id": user_id, "name": user.get("name", user_id)},
                        "attendees": header.attendees},
            "lines": lines,
            "account": {"mention": account, "match": match.status,
                        "candidates": [self._candidate(o, user_id) for o in match.candidates],
                        "my_opportunities": [{"opp_id": o["opp_id"], "account_name": o["account_name"],
                                              "stage": o["opp_stage"]} for o in self._mine(user_id)],
                        "new_opportunity": {"allowed": new_allowed, "account_name": account,
                                            "choices": NEW_OPPORTUNITY_CHOICES}},
            "contract_start": proposal["contract_start"], "term_years": proposal["term_years"],
            "products": proposal["products"], "flags": proposal["flags"],
            "catalogue": self._catalogue(),
            "text": CARD_TEXT,
        }

    @staticmethod
    def _proposal_summary(proposal: dict, match: dict) -> dict:
        brief = lambda f: {"value": f["value"], "line": f["line"], "status": f["status"]}
        return {"match": match["status"], "candidates": match["candidates"],
                "account": brief(proposal["account"]), "contract_start": brief(proposal["contract_start"]),
                "term_years": brief(proposal["term_years"]),
                "products": [{"key": p["key"], **{k: brief(p[k]) for k in ("sku", "quantity", "price")}}
                             for p in proposal["products"]],
                "flags": proposal["flags"]}

    def _owner_name(self, owner_id: str) -> str:
        return (self.engine.directory.user(owner_id) or {}).get("name", owner_id)

    def _candidate(self, opp: dict, user_id: str) -> dict:
        return {"opp_id": opp["opp_id"], "account_name": opp["account_name"], "stage": opp["opp_stage"],
                "deal_motion": opp["deal_motion"], "geography": opp["geography"], "owner_id": opp["sales_rep_id"],
                "owner_name": self._owner_name(opp["sales_rep_id"]), "yours": opp["sales_rep_id"] == user_id}

    def _mine(self, user_id: str) -> List[dict]:
        return sorted(self.engine.store.opportunities_for(user_id),
                      key=lambda o: (STAGE_ORDER.get(o.get("opp_stage"), 0), o["opp_id"]))

    def _catalogue(self) -> List[dict]:
        """Every product, so the seller can add a row the summary didn't mention."""
        return [{"sku_id": sku, "product_name": p["product_name"], "unit_metric": p.get("unit_metric"),
                 "lifecycle": p.get("product_lifecycle_status"), "successor_sku_id": p.get("successor_sku_id"),
                 "list_price_eur": p.get("list_price_eur"), "lep_eur": p.get("lep_eur")}
                for sku, p in self.engine.store.catalogue().items()]

    # ---- the run ---------------------------------------------------------
    def _open_run(self, user_id: str, run_id: str, token: str, channel: str):
        e = self.engine
        e._writer(user_id, "W3", None, channel)
        row = e._run_row(run_id)
        if row is None or row["workflow"] != "W3" or row["status"] != "awaiting_confirm":
            raise WorkflowError(EXPIRED)
        if row["user_id"] != user_id or row["token"] != token:
            e.audit.record(actor=user_id, on_behalf_of=row["user_id"], channel=channel, workflow="W3",
                           step="confirm_refused", reason="token or user mismatch")
            raise GuardrailError(NOT_YOURS)
        return row

    def _set_run(self, run_id: str, status: str) -> None:
        self.engine.store.conn.execute("UPDATE workflow_runs SET status=? WHERE run_id=?", (status, run_id))
        self.engine.store.conn.commit()

    def _refuse(self, user_id: str, channel: str, error: Exception) -> Exception:
        self.engine.audit.record(actor="orchestrator", on_behalf_of=user_id, channel=channel, workflow="W3",
                                 step="capture_refused", reason=str(error))
        return error

    # ---- confirm checks (addendum §7.2) ------------------------------------
    def _opportunity(self, user_id: str, choices: dict, channel: str) -> Tuple[Optional[dict], Optional[dict]]:
        """(existing opportunity, new-opportunity fields); exactly one is set."""
        store = self.engine.store
        opp_id, new = choices.get("opp_id"), choices.get("new_opportunity")
        if bool(opp_id) == bool(new):
            raise WorkflowError("Choose an opportunity: one of yours, or a new one (not both).")
        if opp_id:
            opp = store.opportunity(opp_id)
            if opp is None:
                raise WorkflowError(f"I can't find opportunity {opp_id}.")
            if opp["sales_rep_id"] != user_id:
                raise self._refuse(user_id, channel, GuardrailError(
                    f"{opp_id} ({opp['account_name']}) belongs to {opp['sales_rep_id']}. "
                    "You can only build quotes on your own opportunities."))
            return opp, None
        if not isinstance(new, dict):
            raise WorkflowError("The new opportunity needs an account name, segment, geography and deal motion.")
        name = new.get("account_name")
        if not isinstance(name, str) or not name.strip():
            raise WorkflowError("Enter the account name for the new opportunity.")
        fields = {"account_name": " ".join(name.split())}
        for key, allowed in NEW_OPPORTUNITY_CHOICES.items():
            if new.get(key) not in allowed:
                raise WorkflowError(f"Choose the {NEW_OPPORTUNITY_LABELS[key]} for the new opportunity.")
            fields[key] = new[key]
        close = new.get("close_date_target")
        if close not in (None, ""):
            fields["close_date_target"] = _iso_date(close)
            if fields["close_date_target"] is None:
                raise WorkflowError("The close date must be a date like 2027-03-31.")
        key = _account_key(fields["account_name"])
        same = [o for o in store.opportunities() if _account_key(o.get("account_name") or "") == key]
        if same:
            same.sort(key=lambda o: (o["sales_rep_id"] != user_id, o["opp_id"]))
            raise self._refuse(user_id, channel, WorkflowError(
                f"{fields['account_name']} is already in D365 as {same[0]['opp_id']}; pick it instead."))
        return None, fields

    @staticmethod
    def _terms(choices: dict) -> Tuple[str, int]:
        raw = choices.get("contract_start")
        if raw in (None, ""):
            raise WorkflowError("Enter the start date.")
        start = _iso_date(raw)
        if start is None:
            raise WorkflowError("The start date must be a date like 2027-03-01.")
        term = choices.get("term_years")
        if not _is_number(term) or not float(term).is_integer() or not 1 <= term <= 10:
            raise WorkflowError("Enter the term as whole years, from 1 to 10.")
        return start, int(term)

    def _lines(self, choices: dict, proposal: dict) -> List[dict]:
        cat = self.engine.store.catalogue()
        products = {p["key"]: p for p in proposal["products"]}
        raw = choices.get("lines")
        if not isinstance(raw, list) or not raw:
            raise WorkflowError("Add at least one product.")
        out = []
        for n, line in enumerate(raw, 1):
            if not isinstance(line, dict):
                raise WorkflowError(f"Product row {n} is incomplete.")
            p = products.get(line.get("key")) if line.get("key") else None
            sku = line["sku_id"].strip().upper() if isinstance(line.get("sku_id"), str) else ""
            if not sku:
                said = f" ('{p['mention']['value']}')" if p and p["mention"]["value"] else ""
                raise WorkflowError(f"Pick a product for row {n}{said}.")
            if sku not in cat:
                raise WorkflowError(f"{sku} isn't in the catalogue. Pick a product or remove the row.")
            quantity = line.get("quantity")
            if not _is_number(quantity) or quantity <= 0:
                raise WorkflowError(f"Enter a quantity above 0 for {sku}.")
            discount, unit = line.get("discount_pct"), line.get("unit_price_eur")
            if discount is not None and unit is not None:
                raise WorkflowError(f"Give either a discount or a price per unit for {sku}, not both.")
            if discount is not None and (not _is_number(discount) or not 0 <= discount <= 100):
                raise WorkflowError(f"The discount for {sku} must be a percentage from 0 to 100.")
            if unit is not None and (not _is_number(unit) or unit <= 0):
                raise WorkflowError(f"The price per unit for {sku} must be an amount in EUR above 0.")
            choice = line.get("lifecycle_choice")
            successor_of = self._lifecycle(sku, choice, p, cat)
            out.append({"key": p["key"] if p else None, "proposal": p, "sku_id": sku, "quantity": quantity,
                        "discount_pct": discount, "unit_price_eur": unit, "lifecycle_choice": choice,
                        "successor_of": successor_of})
        return out

    @staticmethod
    def _lifecycle(sku: str, choice, p: Optional[dict], cat: Dict[str, dict]) -> Optional[str]:
        """Check the keep / successor choice against the SKU sent. Returns the Deprecated SKU replaced, if any."""
        if choice not in (None, "keep", "successor"):
            raise WorkflowError(f"For {sku}, choose to keep the product or use the successor.")
        if cat[sku].get("product_lifecycle_status") == "Deprecated":
            if choice != "keep":
                successor = cat[sku].get("successor_sku_id")
                raise WorkflowError(f"{sku} is deprecated: keep it (the pre-check will flag it) or use the successor"
                                    + (f" {successor}." if successor else "."))
            return None
        if choice == "keep":
            raise WorkflowError(f"{sku} isn't deprecated, so there's nothing to keep. Clear that choice.")
        if choice != "successor":
            return None
        proposed = p["sku"]["value"] if p and p["sku"]["status"] == "filled" else None
        if proposed and cat[proposed].get("product_lifecycle_status") == "Deprecated":
            if cat[proposed].get("successor_sku_id") != sku:
                raise WorkflowError(f"The successor of {proposed} is {cat[proposed].get('successor_sku_id')}, not {sku}.")
            return proposed
        replaced = sorted(s for s, row in cat.items()
                          if row.get("product_lifecycle_status") == "Deprecated" and row.get("successor_sku_id") == sku)
        if not replaced:
            raise WorkflowError(f"{sku} isn't the successor of a deprecated product.")
        return replaced[0]

    # ---- provenance (addendum §6.4) ---------------------------------------
    def _provenance(self, payload: dict, source: str, opp: Optional[dict], new: Optional[dict],
                    start: str, term: int, lines: List[dict]) -> dict:
        proposal, match = payload["proposal"], payload["match"]
        account = proposal["account"]
        if opp is not None:
            if match["status"] == "matched" and match["candidates"] == [opp["opp_id"]]:
                opp_entry = _from_summary(dict(account, value=opp["opp_id"]), new=False)
            elif opp["opp_id"] in match["candidates"]:
                opp_entry = _picked(opp["opp_id"], account, new=False)
            else:
                opp_entry = {"value": opp["opp_id"], "by": "seller", "new": False}
        else:
            opp_entry = {"value": None, "by": "seller", "new": True}
        prov = {"meeting_id": payload["meeting_id"], "source": source, "gateway": payload["gateway"],
                "opp_id": opp_entry}
        if new is not None:
            named = account["status"] == "filled" and " ".join(account["value"].split()) == new["account_name"]
            prov["new_opportunity"] = {
                "account_name": (_from_summary(dict(account, value=new["account_name"])) if named
                                 else {"value": new["account_name"], "by": "seller"}),
                **{k: {"value": new[k], "by": "seller"} for k in NEW_OPPORTUNITY_CHOICES},
            }
            if new.get("close_date_target"):
                prov["new_opportunity"]["close_date_target"] = {"value": new["close_date_target"], "by": "seller"}
        cs = proposal["contract_start"]
        prov["contract_start"] = (_from_summary(cs, said=cs.get("said")) if _same_value(cs, start)
                                  else {"value": start, "by": "seller"})
        ty = proposal["term_years"]
        prov["term_years"] = _from_summary(ty) if _same_value(ty, term) else {"value": term, "by": "seller"}
        prov["lines"] = [self._line_provenance(line) for line in lines]
        return prov

    @staticmethod
    def _line_provenance(line: dict) -> dict:
        p, sku = line["proposal"], line["sku_id"]
        if p is None:
            sku_entry = {"value": sku, "by": "seller"}
        elif line["successor_of"]:
            sku_entry = _picked(sku, p["sku"], by="successor", successor_of=line["successor_of"])
        elif _same_value(p["sku"], sku):
            sku_entry = _from_summary(p["sku"])
        elif any(c["sku_id"] == sku for c in p["sku"].get("candidates") or []):
            sku_entry = _picked(sku, p["sku"])
        else:
            sku_entry = {"value": sku, "by": "seller"}

        q = line["quantity"]
        quantity = _from_summary(p["quantity"]) if p and _same_value(p["quantity"], q) else {"value": q, "by": "seller"}

        price = p["price"] if p else None
        discount = line["discount"]
        if line["unit_price_eur"] is not None:
            stated = {"unit_price_eur": line["unit_price_eur"]}
        elif line["discount_pct"] is not None:
            stated = {"discount_pct": line["discount_pct"]}
        else:
            stated = None
        same_price = bool(price) and price["status"] == "filled" and stated is not None and \
            all(price["value"].get(k) == v for k, v in stated.items()) and len(price["value"]) == len(stated)
        if same_price:
            entry = _from_summary(price)
            entry["value"] = discount
        elif stated is None and (price is None or (price["status"] == "blank" and not price["reason"])):
            entry = {"value": discount, "by": "default"}
        else:
            entry = {"value": discount, "by": "seller"}
        if line["unit_price_eur"] is not None:
            entry["unit_price_eur"] = line["unit_price_eur"]
        return {"sku_id": sku_entry, "quantity": quantity, "discount_pct": entry}

    @staticmethod
    def _by_you(prov: dict) -> Tuple[List[str], List[str]]:
        """Fields not in the summary: typed by the seller, and prices left at list price."""
        mine: List[str] = []
        typed = lambda entry: entry["by"] == "seller" and "line" not in entry
        new = prov.get("new_opportunity") or {}
        if typed(prov["opp_id"]) and not prov["opp_id"]["new"]:
            mine.append("opportunity")
        if new and typed(new["account_name"]):
            mine.append("account name")
        mine += [NEW_OPPORTUNITY_LABELS[k] for k in NEW_OPPORTUNITY_CHOICES if new]
        if typed(prov["contract_start"]):
            mine.append("start date")
        if typed(prov["term_years"]):
            mine.append("term")
        defaults = []
        for line in prov["lines"]:
            sku = line["sku_id"]["value"]
            if typed(line["sku_id"]):
                mine.append(f"product {sku}")
            if typed(line["quantity"]):
                mine.append(f"quantity for {sku}")
            if typed(line["discount_pct"]):
                mine.append(f"price for {sku}")
            if line["discount_pct"]["by"] == "default":
                defaults.append(f"list price for {sku}")
        return mine, defaults

    # ---- confirm -----------------------------------------------------------
    def confirm(self, user_id: str, run_id: str, token: str, choices: dict, channel: str = "gui") -> dict:
        e = self.engine
        store = e.store
        row = self._open_run(user_id, run_id, token, channel)
        payload = json.loads(row["payload"])
        choices = choices if isinstance(choices, dict) else {}
        source = choices.get("source") or payload["source"]
        if source not in SOURCES:
            raise WorkflowError("Say where the text comes from: a Copilot summary or your own notes.")
        opp, new = self._opportunity(user_id, choices, channel)
        start, term = self._terms(choices)
        lines = self._lines(choices, payload["proposal"])
        cat = store.catalogue()
        for line in lines:
            unit, list_price = line["unit_price_eur"], cat[line["sku_id"]]["list_price_eur"]
            line["discount"] = (round((1 - unit / list_price) * 100, 4) if unit is not None
                                else float(line["discount_pct"] or 0))
        prov = self._provenance(payload, source, opp, new, start, term, lines)
        offer = {"contract_start": start, "term_years": term,
                 "lines": [{"sku_id": l["sku_id"], "quantity": float(l["quantity"]), "discount_pct": l["discount"]}
                           for l in lines]}
        if new is not None:
            families = {cat[l["sku_id"]]["product_family"] for l in lines}
            new = dict(new, sales_rep_id=user_id, contract_years=term,
                       product_line=families.pop() if len(families) == 1 else "Bundle")

        try:
            with store.atomic():
                opp_id = opp["opp_id"] if opp else store.create_opportunity(new)
                quote_id = e.gateway.invoke("capture", {"offer": dict(offer, opp_id=opp_id)})["quote_id"]
                if new is not None:
                    store._update("opportunity_pipeline", "opp_id", opp_id,
                                  {"estimated_acv_eur": store.quote(quote_id)["total_acv_eur"]}, None)
                self.d365.check()
        except Exception as err:
            e.audit.record(actor="agent:capture", on_behalf_of=user_id, channel=channel, workflow="W3",
                           step="save_failed", reason=f"{type(err).__name__}: {err}"[:300],
                           output={"kept_for_retry": True, "run_id": run_id})
            raise SaveFailed(SAVE_FAILED) from err

        self._set_run(run_id, "done")
        meeting_id = payload["meeting_id"]
        if source != payload["source"]:
            self.meetings._set(meeting_id, {"source": source})
        self.meetings.mark_draft(meeting_id, opp_id, quote_id)
        prov["opp_id"]["value"] = opp_id
        e.audit.record(actor="agent:capture", on_behalf_of=user_id, channel=channel, workflow="W3",
                       step="draft_created", quote_id=quote_id, input=prov, confirmed_by=user_id, reason=CONFIRMED,
                       gateway=payload["gateway"])

        card = e.precheck(user_id, quote_id, channel)
        mine, defaults = self._by_you(prov)
        meeting = self.meetings.get(meeting_id) or {}
        when = _said_date(meeting.get("meeting_date"))
        account = store.opportunity(opp_id)
        parts = [f"Built draft quote {quote_id} for {account['account_name']} from your meeting summary"
                 + (f" of {when}." if when else ".")]
        spoken = e._draft_words(quote_id)
        if spoken:
            parts.append(spoken)
        if mine or defaults:
            parts.append("Not in the summary, so filled in by you: " + ", ".join(mine + defaults) + ".")
        warnings = []
        if (account.get("opp_stage") or "").startswith("Closed"):
            warnings.append(f"{opp_id} is {account['opp_stage']}; check it's the right opportunity.")
        card["text"] = " ".join(parts + warnings)
        card["capture"] = {"meeting_id": meeting_id, "filled_by_you": mine, "defaults": defaults}
        if warnings:
            card["capture"]["warnings"] = warnings
        return card

    # ---- discard -----------------------------------------------------------
    def discard(self, user_id: str, run_id: str, token: str, channel: str = "gui") -> dict:
        row = self._open_run(user_id, run_id, token, channel)
        payload = json.loads(row["payload"])
        self._set_run(run_id, "cancelled")
        self.meetings.mark_discarded(payload["meeting_id"])
        self.engine.audit.record(actor=user_id, on_behalf_of=user_id, channel=channel, workflow="W3",
                                 step="discarded", input={"meeting_id": payload["meeting_id"], "run_id": run_id})
        return {"type": "text", "quote_id": None, "text": "Dropped. Nothing was saved."}
