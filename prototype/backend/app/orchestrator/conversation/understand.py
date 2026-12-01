"""From message text to intents. The pre-pass is plain code; the model reads; keywords cover basic mode."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import List, Optional

from .catalogue import Catalogue
from .ports import Deals, Intent, Model

QUOTE_RE = re.compile(r"\bQ-\d{4}-[A-Z0-9]+\b", re.I)
VERSION_RE = re.compile(r"\bv(\d+)\b", re.I)
SELLER_RE = re.compile(r"\bAE-\d{3}\b", re.I)
SPLIT_RE = re.compile(r"\b(?:and then|then|after that)\b|;", re.I)
QUESTION_RE = re.compile(r"^\s*(can|could|should|shall|may|might|would|will|is|are|do|does|did|am)\b", re.I)
BECAUSE_RE = re.compile(r"\bbecause\b\s+(.+)", re.I)

FIX_KINDS = ("R3", "R4", "R5", "R7", "R10", "R11", "remove", "all")
FIX_PATTERNS = [
    (r"rephas|phasing|year ?1", "R3"), (r"sunset|swap|successor|deprecat", "R7"), (r"\blep\b|floor|price", "R4"),
    (r"\bssp\b", "R5"), (r"\bremove\b|ai unit", "remove"), (r"justif", "R10"), (r"mitigat", "R11"),
    (r"\b(everything|all)\b", "all"),
]

CONFIRM = {"yes", "y", "yep", "yeah", "ok", "okay", "sure", "go ahead", "do it", "confirm", "confirmed",
           "please do", "yes please", "go for it", "yes go ahead", "ok go ahead", "okay go ahead", "yes do it",
           "ok do it", "sure go ahead", "yes confirm"}
CANCEL = {"no", "nope", "cancel", "stop", "no thanks", "don't", "dont", "never mind", "nevermind", "not now",
          "cancel it", "no cancel"}

MEETING_HEADER_RE = re.compile(r"^\s*(#\s*)?(meeting (summary|recap|notes)|recap|call (notes|summary)|notes from"
                               r"|my notes|here are my notes|copilot)\b", re.I)
MEETING_LABEL_RE = re.compile(r"^\s*[-*]?\s*\**\s*(date|attendees|participants)\s*\**\s*:", re.I)
NOTES_START_RE = re.compile(r"^\s*#*\s*(here are my notes|my notes|notes)\b", re.I)
NO_COPILOT_RE = re.compile(r"\b(no|declined|without)\s+copilot\b", re.I)
COPILOT_RE = re.compile(r"\b(copilot|recap)\b", re.I)


# ---- pre-pass: runs before any model call ----

def _normalise(text: str) -> str:
    return " ".join(re.sub(r"[^\w\s']", " ", text.lower()).split())


def control(text: str) -> Optional[str]:
    t = _normalise(text)
    return "confirm" if t in CONFIRM else "cancel" if t in CANCEL else None


def _nonblank(text: str) -> List[str]:
    return [line for line in text.splitlines() if line.strip()]


def looks_like_meeting_text(text: str) -> bool:
    """A pasted meeting summary or notes (addendum 9): it goes to Capture as data, never to an understander."""
    lines = _nonblank(text)
    if len(lines) >= 8:
        return True
    return len(lines) >= 3 and (bool(MEETING_HEADER_RE.match(lines[0]))
                                or any(MEETING_LABEL_RE.match(line) for line in lines))


def meeting_source_hint(text: str) -> Optional[str]:
    """The header's source rule (addendum 6.3). None when nothing says, so the engine's header reading decides."""
    first5 = _nonblank(text)[:5]
    if (first5 and NOTES_START_RE.match(first5[0])) or any(NO_COPILOT_RE.search(line) for line in first5):
        return "seller_notes"
    if any(COPILOT_RE.search(line) for line in first5):
        return "copilot"
    return None


@dataclass
class Refs:
    quote: Optional[str] = None
    how: Optional[str] = None  # id | version | account | context
    candidates: List[str] = field(default_factory=list)  # several deals matched by account name
    other_user: Optional[str] = None


def _account_key(name: str) -> str:
    words = name.lower().split()
    return " ".join(words[:-1]) or words[0]  # "van der berg" matches "Van der Berg Holdings"


def resolve(text: str, user_id: str, deals: Deals, current_quote: Optional[str] = None) -> Refs:
    """Which quote the message means, using only the user's own deals."""
    refs = Refs()
    others = [u.upper() for u in SELLER_RE.findall(text) if u.upper() != user_id.upper()]
    refs.other_user = others[0] if others else None
    explicit = QUOTE_RE.search(text)
    if explicit:
        refs.quote, refs.how = explicit.group(0).upper(), "id"
        return refs
    quotes = deals.quotes_for(user_id)
    version = VERSION_RE.search(text)
    current = deals.quote(current_quote) if current_quote else None
    if version and current:
        for q in quotes:
            if q["opp_id"] == current["opp_id"] and int(q["quote_version"]) == int(version.group(1)):
                refs.quote, refs.how = q["quote_id"], "version"
                return refs
    latest = {}
    for q in quotes:  # ordered by version, so the last one per opportunity is the latest
        if _account_key(q["account_name"]) in text.lower():
            latest[q["opp_id"]] = q["quote_id"]
    if len(latest) == 1:
        refs.quote, refs.how = next(iter(latest.values())), "account"
    elif latest:
        refs.candidates = list(latest.values())
    elif current_quote:
        refs.quote, refs.how = current_quote, "context"
    return refs


def is_question(text: str) -> bool:
    return text.strip().endswith("?") or bool(QUESTION_RE.match(text))


# ---- understanders ----

class KeywordUnderstander:
    """Basic mode: catalogue keywords in priority order, one intent per clause."""

    def __init__(self, catalogue: Catalogue):
        self.catalogue = catalogue

    def understand(self, text: str, summary: Optional[dict] = None) -> List[Intent]:
        question = is_question(text)
        intents: List[Intent] = []
        for clause in (c.strip(" ,.") for c in SPLIT_RE.split(text)):
            if not clause:
                continue
            row = self.catalogue.match_keywords(clause)
            name = row.name if row else "ask"
            intent = Intent(name, self._slots(name, clause), 0.9 if row else 0.6, question, "keywords")
            if intents and intents[-1].name == name:
                self._merge(intents[-1], intent)
            else:
                intents.append(intent)
        return intents

    def _slots(self, name: str, clause: str) -> dict:
        slots: dict = {}
        quote, version = QUOTE_RE.search(clause), VERSION_RE.search(clause)
        if quote:
            slots["quote"] = quote.group(0).upper()
        if version:
            slots["version"] = int(version.group(1))
        if name == "apply_fix":
            slots["fix_kinds"] = [kind for pattern, kind in FIX_PATTERNS if re.search(pattern, clause, re.I)]
        if name == "submit":
            because = BECAUSE_RE.search(clause)
            if because:
                slots["override_reason"] = because.group(1).strip()
        if "question" in self.catalogue.get(name).slots:
            slots["question"] = clause
        return slots

    @staticmethod
    def _merge(into: Intent, other: Intent) -> None:
        kinds = into.slots.get("fix_kinds", []) + [k for k in other.slots.get("fix_kinds", [])
                                                     if k not in into.slots.get("fix_kinds", [])]
        for key, value in other.slots.items():
            into.slots.setdefault(key, value)
        if "fix_kinds" in into.slots:
            into.slots["fix_kinds"] = kinds


class ModelUnderstander:
    """The model proposes intents as JSON; the code keeps only what the catalogue allows."""

    def __init__(self, model: Model, catalogue: Catalogue, fallback: KeywordUnderstander, max_tokens: int = 400):
        self.model, self.catalogue, self.fallback, self.max_tokens = model, catalogue, fallback, max_tokens

    def understand(self, text: str, summary: Optional[dict] = None) -> List[Intent]:
        if not self.model.available:
            return self.fallback.understand(text, summary)
        prompt = f"Conversation state: {json.dumps(summary or {})}\n\nUser message: {text}"
        items = self._parse(self.model.complete(self.catalogue.prompt(), prompt, self.max_tokens))
        if items is None:
            return self.fallback.understand(text, summary)
        return [i for i in (self._check(d) for d in items) if i is not None]

    @staticmethod
    def _parse(raw: Optional[str]) -> Optional[list]:
        if not raw:
            return None
        try:
            data = json.loads(raw[raw.index("{"): raw.rindex("}") + 1])
        except ValueError:
            return None
        items = data.get("intents") if isinstance(data, dict) else None
        return items if isinstance(items, list) else None

    def _check(self, d: object) -> Optional[Intent]:
        if not isinstance(d, dict) or not self.catalogue.has(d.get("name")):
            return None
        row = self.catalogue.get(d["name"])
        allowed = set(row.slots) | {"quote", "version"}
        raw = d.get("slots") if isinstance(d.get("slots"), dict) else {}
        slots = {k: v for k, v in raw.items() if k in allowed and v not in (None, "", [])}
        if "quote" in slots:
            match = QUOTE_RE.fullmatch(str(slots["quote"]).strip())
            if match:
                slots["quote"] = match.group(0).upper()
            else:
                del slots["quote"]
        if "version" in slots:
            try:
                slots["version"] = int(slots["version"])
            except (TypeError, ValueError):
                del slots["version"]
        if "fix_kinds" in slots:
            kinds = slots["fix_kinds"] if isinstance(slots["fix_kinds"], list) else []
            slots["fix_kinds"] = [k for k in kinds if k in FIX_KINDS]
        try:
            confidence = min(max(float(d.get("confidence", 0.5)), 0.0), 1.0)
        except (TypeError, ValueError):
            confidence = 0.5
        return Intent(row.name, slots, confidence, bool(d.get("is_question", False)), "llm")
