"""Plain-code readers for a meeting summary: header, account and product mentions, numbers, terms and dates.

Pure functions over numbered lines (addendum §4.2–4.4 and §6.3). Nothing here guesses: a value that can't be
read exactly comes back empty with a plain reason, and there is no fuzzy matching anywhere.
"""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass
from typing import Dict, Iterable, List, NamedTuple, Optional, Tuple

UNIT_WORDS = {"user", "users", "employee", "employees", "seat", "seats", "licence", "licences", "license", "licenses",
              "tenant", "tenants", "unit", "units", "credit", "credits", "transaction", "transactions", "hour", "hours"}
VAGUE_WORDS = ("around", "about", "approximately", "approx", "roughly", "circa", "~", "up to", "at least",
               "more than", "over", "under", "maybe", "possibly", "or so", "-ish")
LEGAL_SUFFIXES = {"gmbh", "ag", "nv", "sa", "ab", "inc", "ltd", "llc", "plc"}

# Only unit words that name exactly one catalogue unit metric narrow a generic "<family> <unit>" mention.
# "Credits", "hours", "seats" and "licences" span several metrics, so they list the whole family.
UNIT_METRICS = {"user": "Users", "users": "Users", "employee": "Employees", "employees": "Employees",
                "tenant": "Tenants", "tenants": "Tenants", "transaction": "Transactions",
                "transactions": "Transactions", "unit": "Consumption Units", "units": "Consumption Units"}
LEGACY_WORDS = {"legacy", "leg", "perpetual", "perp"}
STAGE_ORDER = {"Closed Won": 1, "Closed Lost": 2}          # every other stage is open and sorts first
LIFECYCLE_ORDER = {"Sunset Notice": 1, "Deprecated": 2}    # any other status (Active, "Direct") sorts first
MONTH_NAMES = ["", "January", "February", "March", "April", "May", "June", "July", "August", "September",
               "October", "November", "December"]
MONTHS = {**{m.lower(): i for i, m in enumerate(MONTH_NAMES) if m},
          **{m[:3].lower(): i for i, m in enumerate(MONTH_NAMES) if m}, "sept": 9}
NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
                "nine": 9, "ten": 10}


@dataclass
class MeetingHeader:
    title: Optional[str]
    meeting_date: Optional[str]
    organizer: Optional[str]
    attendees: List[str]
    source: str


@dataclass
class OppMatch:
    status: str                 # matched | ambiguous | not_found | none
    candidates: List[dict]      # opportunity rows, open stages first, then Closed Won, Closed Lost


# ---- words ---------------------------------------------------------------------------------------

_TOKEN = re.compile(r"[^\W_]+|&")


class _Tok(NamedTuple):
    word: str
    start: int
    end: int


def _tokens(text: str) -> List[_Tok]:
    return [_Tok("and" if m.group() == "&" else m.group().lower(), m.start(), m.end())
            for m in _TOKEN.finditer(text or "")]


def normalise(text: str) -> str:
    """Lower case, '&' read as 'and', punctuation dropped, single spaces. Legal suffixes are dropped only when
    matching accounts, and 'Nexlara' only when matching products."""
    return " ".join(t.word for t in _tokens(text))


def _find_keys(toks: List[_Tok], keys: Dict[Tuple[str, ...], object]) -> List[Tuple[int, int, object]]:
    """Every (first token, end token, value) where a run of whole words equals a key."""
    lengths = sorted({len(k) for k in keys}, reverse=True)
    words = [t.word for t in toks]
    found = []
    for s in range(len(words)):
        for n in lengths:
            key = tuple(words[s:s + n])
            if len(key) == n and key in keys:
                found.append((s, s + n, keys[key]))
    return found


# ---- header (addendum §6.3) ----------------------------------------------------------------------

def _label_re(*names: str) -> "re.Pattern[str]":
    return re.compile(r"^\s*(?:[-*•]\s*)?(?:\*\*)?(" + "|".join(names) + r")(?:\*\*)?\s*:\s*(?:\*\*)?\s*(.*?)\s*$",
                      re.I)


_DATE_LABEL = _label_re("meeting date", "date")
_ATTENDEE_LABEL = _label_re("attendees", "participants")
_ORGANIZER_LABEL = _label_re("organi[sz]er", "host", "seller")
_ACCOUNT_LABEL = _label_re("account", "customer", "company", "client")
_HEADER_LABEL = _label_re("meeting date", "date", "attendees", "participants", "organi[sz]er", "host", "seller",
                          "account", "customer", "company", "client")
_NOTES_START = re.compile(r"^\s*#*\s*(here are my notes|my notes|notes)\b", re.I)
_NO_COPILOT = re.compile(r"\b(no|declined|without)\s+copilot\b", re.I)
_COPILOT = re.compile(r"\b(copilot|recap)\b", re.I)


def _label_value(m: "re.Match[str]") -> str:
    return m.group(2).strip().strip("*").strip()


def _split_top(value: str, sep: str) -> List[str]:
    """Split on `sep` outside brackets, so 'Karen Ellis (CIO, Nashville Healthcare)' stays one person."""
    parts, cur, depth = [], [], 0
    for ch in value:
        if ch in "([":
            depth += 1
        elif ch in ")]" and depth:
            depth -= 1
        if ch == sep and depth == 0:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    parts.append("".join(cur))
    return [p.strip() for p in parts if p.strip()]


def _source(nonblank: List[str]) -> str:
    first5 = nonblank[:5]
    if (first5 and _NOTES_START.match(first5[0])) or any(_NO_COPILOT.search(l) for l in first5):
        return "seller_notes"
    if any(_COPILOT.search(l) for l in first5):
        return "copilot"
    return "seller_notes"


def parse_header(lines: List[str]) -> MeetingHeader:
    """Title, meeting date, organizer text, attendees and source. The seller is always the signed-in user;
    the organizer is kept as text only."""
    nonblank = [l for l in lines if l.strip()]
    title = (nonblank[0].strip().lstrip("#").strip() or None) if nonblank else None
    meeting_date: Optional[str] = None
    organizer: Optional[str] = None
    attendees: Optional[List[str]] = None
    for line in lines:
        m = _DATE_LABEL.match(line)
        if m and meeting_date is None:
            meeting_date = _explicit_date(_label_value(m))
            continue
        m = _ATTENDEE_LABEL.match(line)
        if m and attendees is None:
            value = _label_value(m)
            people = _split_top(value, ";")
            attendees = people if len(people) > 1 else _split_top(value, ",")
            continue
        m = _ORGANIZER_LABEL.match(line)
        if m and organizer is None:
            organizer = _label_value(m) or None
    return MeetingHeader(title, meeting_date, organizer, attendees or [], _source(nonblank))


# ---- accounts (addendum §4.2) --------------------------------------------------------------------

def _account_words(name: str) -> Tuple[str, ...]:
    words = normalise(name).split()
    while len(words) > 1 and words[-1] in LEGAL_SUFFIXES:
        words.pop()
    return tuple(words)


def match_accounts(mention: Optional[str], opportunities: List[dict]) -> OppMatch:
    """Matched when the mention equals one account name, or is a leading run of its words of at least
    4 characters ("Van der Berg" → Van der Berg Holdings; "Berg" → Berg Medizintechnik only)."""
    key = _account_words(mention or "")
    if not key:
        return OppMatch("none", [])
    long_enough = len(" ".join(key)) >= 4
    hits = []
    for opp in opportunities:
        name = _account_words(opp.get("account_name") or "")
        if name == key or (long_enough and name[:len(key)] == key):
            hits.append(dict(opp))
    hits.sort(key=lambda o: (STAGE_ORDER.get(o.get("opp_stage"), 0), o.get("opp_id") or ""))
    status = "matched" if len(hits) == 1 else "ambiguous" if hits else "not_found"
    return OppMatch(status, hits)


def find_account_mention(lines: List[str], opportunities: List[dict]) -> Optional[Tuple[str, int]]:
    """(mention as written, 1-based line). Order: a labelled line; then the earliest line naming a known
    account (full names before names without their last word); then the title fragment after the first ':'."""
    for i, line in enumerate(lines):
        m = _ACCOUNT_LABEL.match(line)
        value = _label_value(m).rstrip(" .;,") if m else ""
        if value:
            return value, i + 1

    keys: Dict[Tuple[str, ...], int] = {}
    for opp in opportunities:
        words = tuple(normalise(opp.get("account_name") or "").split())
        if not words:
            continue
        keys[words] = 0
        short = words[:-1]
        if short and len(" ".join(short)) >= 4:
            keys.setdefault(short, 1)
    for i, line in enumerate(lines):
        toks = _tokens(line)
        found = _find_keys(toks, keys)
        if found:
            s, e, _ = min(found, key=lambda f: (f[2], f[0]))
            return line[toks[s].start:toks[e - 1].end], i + 1

    for i, line in enumerate(lines):
        if not line.strip():
            continue
        title = line.strip().lstrip("#").strip()
        if ":" not in title:
            return None
        fragment = re.split(r",|—|–| - ", title.split(":", 1)[1], maxsplit=1)[0].strip()
        return (fragment, i + 1) if fragment else None
    return None


# ---- products (addendum §4.3) --------------------------------------------------------------------

_SKU_RE = re.compile(r"\bNX(?:-[A-Z0-9]+)+\b", re.I)
_KIND_RANK = {"sku": 0, "full": 1, "short": 2, "generic": 3}


def _product_words(name: str) -> List[str]:
    return [w for w in normalise(name).split() if w != "nexlara"]


def _family_words(family: str) -> List[str]:
    return normalise(family or "").split()


def _product_keys(catalogue: Dict[str, dict]) -> Dict[Tuple[str, ...], str]:
    keys: Dict[Tuple[str, ...], str] = {}

    def add(key: Iterable[str], kind: str) -> None:
        key = tuple(key)
        if key and (key not in keys or _KIND_RANK[kind] < _KIND_RANK[keys[key]]):
            keys[key] = kind

    for sku, p in catalogue.items():
        add(normalise(sku).split(), "sku")
        full = _product_words(p["product_name"])
        add(full, "full")
        family = _family_words(p.get("product_family"))
        if family and len(full) > 1 and full[0] == family[0]:
            add(full[1:], "short")
        for fam in (family, family[:1]):
            for unit in UNIT_WORDS:
                add([*fam, unit], "generic")
    return keys


def _after_proper_noun(line: str, toks: List[_Tok], s: int, exempt: set) -> bool:
    """True when the words follow a capitalised word with only a space between, as in 'Chicago Manufacturing':
    there the words are part of a name, not a product."""
    if s == 0:
        return False
    prev = toks[s - 1]
    return (line[prev.end:toks[s].start].isspace() and line[prev.start:prev.end][:1].isupper()
            and prev.word not in exempt)


def find_product_mentions(line: str, catalogue: Dict[str, dict]) -> List[str]:
    """Product mentions on one line, as written, longest first and never overlapping. A mention is an SKU id,
    a product name without "Nexlara", that name without the family's first word, or '<family> <unit word>'.
    A unit word right after a name joins the mention ("HCM Employee Central users"). Labelled header lines
    (Date:, Attendees:, Account: …) name people and accounts, so they have no product mentions."""
    if _HEADER_LABEL.match(line):
        return []
    toks = _tokens(line)
    exempt = {"nexlara"} | {w for p in catalogue.values() for w in _family_words(p.get("product_family"))[:1]}
    found = []
    for s, e, kind in _find_keys(toks, _product_keys(catalogue)):
        if kind == "sku" and line[toks[s].start:toks[e - 1].end].upper() not in catalogue:
            continue
        if kind in ("short", "generic") and _after_proper_noun(line, toks, s, exempt):
            continue
        found.append((s, e, kind))
    found.sort(key=lambda f: (f[0] - f[1], f[0]))
    taken: set = set()
    chosen = []
    for s, e, kind in found:
        if taken.isdisjoint(range(s, e)):
            taken.update(range(s, e))
            chosen.append((s, e, kind))
    mentions = []
    for s, e, kind in sorted(chosen):
        if (kind != "generic" and e < len(toks) and e not in taken and toks[e].word in UNIT_WORDS
                and line[toks[e - 1].end:toks[e].start].strip() in ("", ")")):
            e += 1
        start, end = toks[s].start, toks[e - 1].end
        if line.count("(", start, end) > line.count(")", start, end) and line[end:end + 1] == ")":
            end += 1
        mentions.append(line[start:end])
    return mentions


def _by_lifecycle(skus: Iterable[str], catalogue: Dict[str, dict]) -> List[str]:
    return sorted(skus, key=lambda s: (LIFECYCLE_ORDER.get(catalogue[s].get("product_lifecycle_status"), 0), s))


def _is_legacy(product: dict) -> bool:
    return bool(LEGACY_WORDS & set(_product_words(product["product_name"]))) or product.get("license_model") == "Perpetual"


def match_products(mention: str, catalogue: Dict[str, dict]) -> List[str]:
    """Catalogue candidates for a mention: [] (not in the catalogue), one SKU (resolved), or several for the
    seller to pick from, Active first and Sunset Notice / Deprecated last."""
    written = []
    for m in _SKU_RE.finditer(mention or ""):
        sku = m.group().upper()
        if sku in catalogue and sku not in written:
            written.append(sku)
    if written:
        return _by_lifecycle(written, catalogue) if len(written) > 1 else written

    said = [w for w in normalise(mention or "").split() if w != "nexlara" and not w.isdigit()]
    units = [w for w in said if w in UNIT_WORDS]
    words = [w for w in said if w not in UNIT_WORDS]
    if not words:
        return []

    for family in sorted({p.get("product_family") or "" for p in catalogue.values()}):
        fam = _family_words(family)
        if fam and (words == fam or words == fam[:1]):
            metric = next((UNIT_METRICS[u] for u in units if u in UNIT_METRICS), None)
            return _by_lifecycle([s for s, p in catalogue.items() if p.get("product_family") == family
                                  and (metric is None or p.get("unit_metric") == metric)], catalogue)

    legacy = [w for w in words if w in LEGACY_WORDS]
    core = set(words) - LEGACY_WORDS
    if not core:
        return []
    candidates = [s for s, p in catalogue.items()
                  if core <= set(_product_words(p["product_name"])) | set(_family_words(p.get("product_family")))]
    if legacy:
        candidates = [s for s in candidates if _is_legacy(catalogue[s])]
        if len(candidates) <= 1:
            return candidates
    # Unit words are optional for a candidate, but a name word such as "Employee" still counts as said here.
    ignore = set(said) | (LEGACY_WORDS if legacy else set())
    exact = [s for s in candidates
             if not set(_product_words(catalogue[s]["product_name"])) - ignore
             - set(_family_words(catalogue[s].get("product_family")))]
    if len(exact) == 1:
        return exact
    return _by_lifecycle(candidates, catalogue)


# ---- numbers -------------------------------------------------------------------------------------

_NUM = re.compile(r"(?<![\w.,])(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?)(?!\d)")
_COMMA_THOUSANDS = re.compile(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?")
_DOT_THOUSANDS = re.compile(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?")


def _to_number(s: str) -> float:
    if _COMMA_THOUSANDS.fullmatch(s):
        return float(s.replace(",", ""))
    if _DOT_THOUSANDS.fullmatch(s):
        return float(s.replace(".", "").replace(",", "."))
    return float(s.replace(",", "."))


def _number_spans(line: str) -> List[Tuple[float, int, int]]:
    return [(_to_number(m.group()), m.start(), m.end()) for m in _NUM.finditer(line or "")]


def numbers_in(line: str) -> List[float]:
    """Every number on the line: "1,200" and "1.200" → 1200, "46,75" → 46.75, "10%" → 10."""
    return [v for v, _, _ in _number_spans(line)]


def _vague_before_re() -> "re.Pattern[str]":
    words = sorted((w for w in VAGUE_WORDS if w not in ("~", "or so", "-ish")), key=len, reverse=True)
    return re.compile(r"(?:\b(?:" + "|".join(re.escape(w) for w in words) + r")\.?|~)\s*(?:€\s*|eur\s+)?$", re.I)


_VAGUE_BEFORE = _vague_before_re()
_RANGE_SEP = re.compile(r"\s*(?:–|—|-|to|or)\s*", re.I)


def _unit_after(line: str, pos: int) -> str:
    m = re.match(r"\s+([^\W\d_]+)", line[pos:])
    return m.group(0) if m and m.group(1).lower() in UNIT_WORDS else ""


def vague_reason(line: str, value: float) -> Optional[str]:
    """Why `value` on this line can't be taken as stated: part of a range, or next to a vague word.
    None when the value is stated plainly (or isn't on the line)."""
    spans = _number_spans(line)
    for i, (v, s, e) in enumerate(spans):
        if abs(v - value) > 1e-9:
            continue
        for a, b in ((i - 1, i), (i, i + 1)):
            if a < 0 or b >= len(spans):
                continue
            between = line[spans[a][2]:spans[b][1]]
            if _RANGE_SEP.fullmatch(between) or (
                    re.fullmatch(r"\s*and\s*", between, re.I) and re.search(r"\bbetween\s*$", line[:spans[a][1]], re.I)):
                text = line[spans[a][1]:spans[b][2]] + _unit_after(line, spans[b][2])
                return f"The summary gives a range ({text}). Enter the number."
        m = _VAGUE_BEFORE.search(line[:s])
        if m:
            return f"The summary is vague ('{line[m.start():e]}{_unit_after(line, e)}'). Enter the number."
        m = re.match(r"-?ish\b", line[e:], re.I) or re.match(r"(?:\s+[^\W\d_]+)?\s+or so\b", line[e:], re.I)
        if m:
            return f"The summary is vague ('{line[s:e + m.end()]}'). Enter the number."
    return None


# ---- term ----------------------------------------------------------------------------------------

_NUMW = r"(\d+(?:[.,]\d+)?|" + "|".join(NUMBER_WORDS) + r")"
_TERM_RANGE = re.compile(rf"(?<![\w.,]){_NUMW}\s*(?:–|—|-|to|or)\s*{_NUMW}[\s-]*(?:years?|yrs?)\b", re.I)
_TERM_YEARS = re.compile(rf"(?<![\w.,]){_NUMW}[\s-]*(?:years?|yrs?)\b", re.I)
_TERM_MONTHS = re.compile(rf"(?<![\w.,]){_NUMW}[\s-]*months?\b", re.I)


def _term_number(s: str) -> float:
    return float(NUMBER_WORDS.get(s.lower()) or s.replace(",", "."))


def parse_term(text: str) -> Tuple[Optional[int], Optional[str]]:
    """(years, reason). Whole years only: "3 years", "3-year", "three years", "36 months" → 3.
    A range, a vague word, months that aren't whole years, or two different terms give (None, reason).
    (None, None) means the text states no term at all."""
    text = text or ""
    m = _TERM_RANGE.search(text)
    if m:
        return None, f"The summary gives a range for the term ('{m.group(0)}'). Enter the term in years."
    found = [(m, False) for m in _TERM_YEARS.finditer(text)] + [(m, True) for m in _TERM_MONTHS.finditer(text)]
    values: List[int] = []
    for m, months in sorted(found, key=lambda f: f[0].start()):
        vague = _VAGUE_BEFORE.search(text[:m.start()])
        if vague:
            return None, f"The term is vague ('{text[vague.start():m.end()]}'). Enter the term in years."
        n = _term_number(m.group(1))
        years = n / 12 if months else n
        if years != int(years):
            return None, f"The term is {m.group(0)}, which isn't a whole number of years. Enter the term in years."
        values.append(int(years))
    if not values:
        return None, None
    if len(set(values)) > 1:
        return None, f"The summary gives more than one term ('{text.strip()}'). Enter the term in years."
    return values[0], None


# ---- dates (addendum §4.4) -----------------------------------------------------------------------

_MON = r"(" + "|".join(sorted(MONTHS, key=len, reverse=True)) + r")\b\.?"
_DAY_MONTH = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?{_MON}(?:,?\s+(\d{{4}})\b)?", re.I)
_MONTH_DAY = re.compile(rf"\b{_MON}\s+(\d{{1,2}})(?:st|nd|rd|th)?\b(?:,?\s+(\d{{4}})\b)?", re.I)
_ISO = re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")
_NUMERIC_DATE = re.compile(r"\b\d{1,4}/\d{1,2}(?:/\d{2,4})?\b|\b\d{1,2}\.\d{1,2}\.\d{2,4}\b")
_VAGUE_DATE = re.compile(r"\b(early|mid|late|q[1-4]|next month|next quarter|this quarter|next year|this year|asap|"
                         r"spring|summer|autumn|winter|beginning of|end of)\b", re.I)


class _Date(NamedTuple):
    start: int
    end: int
    day: int
    month: int
    year: Optional[int]
    text: str


def _find_dates(text: str) -> List[_Date]:
    found = []
    for m in _DAY_MONTH.finditer(text):
        found.append(_Date(m.start(), m.end(), int(m.group(1)), MONTHS[m.group(2).lower()],
                           int(m.group(3)) if m.group(3) else None, m.group(0)))
    for m in _MONTH_DAY.finditer(text):
        found.append(_Date(m.start(), m.end(), int(m.group(2)), MONTHS[m.group(1).lower()],
                           int(m.group(3)) if m.group(3) else None, m.group(0)))
    for m in _ISO.finditer(text):
        found.append(_Date(m.start(), m.end(), int(m.group(3)), int(m.group(2)), int(m.group(1)), m.group(0)))
    kept: List[_Date] = []
    for d in sorted(found, key=lambda d: (d.start, d.start - d.end)):
        if not kept or d.start >= kept[-1].end:
            kept.append(d)
    return kept


def _make_date(year: int, month: int, day: int) -> Optional[dt.date]:
    try:
        return dt.date(year, month, day)
    except ValueError:
        return None


def _explicit_date(text: str) -> Optional[str]:
    """ISO date for a header value that states one full date with its year; otherwise None."""
    if _NUMERIC_DATE.search(text):
        return None
    found = _find_dates(text)
    if len(found) != 1 or found[0].year is None:
        return None
    d = _make_date(found[0].year, found[0].month, found[0].day)
    return d.isoformat() if d else None


def _next_after(day: int, month: int, ref: dt.date) -> Optional[dt.date]:
    for year in range(ref.year, ref.year + 9):
        d = _make_date(year, month, day)
        if d and d > ref:
            return d
    return None


def resolve_date(said: str, meeting_date: Optional[str], today: dt.date) -> Tuple[Optional[str], Optional[str]]:
    """(ISO date, reason). A date without a year is the next one strictly after the meeting date (or after
    today, with a reason, when there is no meeting date). Vague, numeric or unreadable dates give (None, reason).
    A past date is kept as stated, with a reason."""
    said = (said or "").strip()
    unreadable = f"I couldn't read a date in '{said}'. Enter the date."
    if _NUMERIC_DATE.search(said):
        return None, f"'{said}' is in an ambiguous date format (day and month could be swapped). Enter the date."
    if _VAGUE_DATE.search(said):
        return None, f"The start date is vague: '{said}'. Enter the date."
    found = _find_dates(said)
    if not found:
        return None, unreadable
    if len({(d.day, d.month, d.year) for d in found}) > 1:
        return None, f"'{said}' gives more than one date. Enter the date."
    d = found[0]
    reason = None
    if d.year is not None:
        value = _make_date(d.year, d.month, d.day)
    else:
        try:
            ref = dt.date.fromisoformat(meeting_date) if meeting_date else None
        except ValueError:
            ref = None
        if ref is None:
            ref = today
            reason = (f"No meeting date found; '{d.text}' was read as the next {d.day} {MONTH_NAMES[d.month]} "
                      f"after today.")
        value = _next_after(d.day, d.month, ref)
    if value is None:
        return None, unreadable
    if value < today:
        return value.isoformat(), "This date is in the past."
    return value.isoformat(), reason
