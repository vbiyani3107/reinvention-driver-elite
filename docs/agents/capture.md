# Capture agent

## 1. Summary

| | |
|---|---|
| Name | Capture agent (renamed from "Quote Prep" in the design spec and Phase 1 plan) |
| Code key | `capture` (the Phase 1 plan still uses `quote_prep`; see Open questions) |
| Foundry agent name | `nexlara-capture` |
| Phase | Phase 1 ✓ (Excel offer → draft quote). Phase 1 addendum: meeting summary or seller's notes → confirmed draft quote ([design](../superpowers/specs/2026-12-01-meeting-summary-capture-design.md)) |
| Job | Turn what the seller already has (today: the Excel offer sent to the customer) into a draft CPQ quote header and BOM lines, so nobody re-types prices into CPQ. |

**Not responsible for:**
- Checking the lines. R3 Phasing, R4 LEP, R6 Auto-attach and R7 Lifecycle belong to the Configuration agent. Capture fills in line data (for example `is_lep_compliant`); it never raises or explains an issue.
- Readiness. R1, R5, R10 and R11, and the Ready / Fix needed status, belong to the Deal checker.
- Routing, approval, T&Cs or MCCA, and contracts.
- Writing. Capture returns a proposed draft; the orchestrator writes it to the CRM opportunity and the CPQ quote header after the owner confirms.

## 2. Process coverage

| Map block (lane) | What Capture does |
|---|---|
| 1 Create opportunity (AE) | Phase 1: checks that the offer's opportunity exists and belongs to the seller. Next 90: proposes a new opportunity from an email or Teams conversation. |
| CRM opportunity record (D365) | System of record. Capture proposes; the orchestrator writes. |
| 2 Pricing indication (AE) | Next 90: a quick price with the LEP floor shown per line, before the offer is sent. |
| Receives Excel offer (Customer) | Phase 1: parses the Excel offer the customer received. |
| 3 Create quote in CPQ (AE) | Builds the draft quote header and BOM lines, including the units mock CPQ auto-attaches. |
| CPQ quote header (D365) | System of record. Capture proposes; the orchestrator writes. |

**Pain point P1:** manual Excel→CPQ transcription, with LEP breaches surfacing only at submit. Capture removes the re-typing. Because the orchestrator runs W1 straight after the draft is created, a below-floor price shows up minutes after upload, not ~10 days later. The Configuration agent raises that issue, not Capture.

**KPIs moved** (`kpi_benchmarks.csv`):

| Metric | Current | Target | Industry median |
|---|---|---|---|
| Time-to-Quote from Opportunity Creation | 3.8 days | 1.5 days | 2.9 days |
| AE Time Spent on Quote Administration | 6.4 hrs per deal | 2.5 hrs per deal | 4.2 hrs per deal |

Capture is not the only lever for admin time. Decoding flags, tickets and chasing approvers also count; the playbook lists "Pricing built twice" as one of those causes.

## 3. Users and triggers

| Persona | How they reach Capture |
|---|---|
| Lars (AE, `AE-009`) | **GUI:** Submit a deal → upload an Excel offer for an opportunity, or (addendum) Submit a deal → Meeting summary. **Chat:** "turn my offer into a quote" with the file attached, or (addendum) paste a meeting summary or notes. |
| Mia, Priya, Sasha | Do not call Capture. They see its drafts only through later workflows and the audit log. |

- **Workflow:** W3 Offer → Quote only. Capture is step 1 to 5 of W3; the orchestrator then runs W1 (Configuration checks, then Deal checker readiness) on the new draft.
- **Channels:** GUI and the Teams-styled chat panel. Both call the same W3 and leave the same audit entries, apart from the channel field.
- Capture is never called by another agent (README: the workflow decides who goes next).

## 4. Contract

**Input**

```json
{
  "user_id": "string, the seller (owner check is done by the orchestrator first)",
  "channel": "gui | chat",
  "offer": {
    "opp_id": "string",
    "contract_start": "YYYY-MM-DD",
    "term_years": "int",
    "lines": [{"sku_text": "string, as written in the sheet", "quantity": "number", "discount_pct": "number"}]
  }
}
```

The orchestrator parses the workbook into `offer` (layout from the plan: row 1 headers `opp_id, contract_start, term_years`, row 2 values, row 4 headers `sku_id, quantity, discount_pct`, lines from row 5).

**Output**

```json
{
  "status": "draft_proposed | needs_answers | rejected",
  "header": {"opp_id": "string", "deal_motion": "string", "contract_start_date": "date", "contract_end_date": "date",
             "close_date": "date", "total_acv_eur": "number", "total_tcv_eur": "number", "currency": "EUR",
             "license_model": "string", "mcca_status": "string", "t_and_c_type": "string", "is_synthetic": "bool"},
  "lines": [{"sku_id": "string", "matched_from": "string", "match_method": "exact | suggested", "quantity": "number",
             "list_price_per_unit_eur": "number", "lep_per_unit_eur": "number", "net_price_per_unit_eur": "number",
             "discount_pct": "number", "is_lep_compliant": "bool", "is_auto_attached": "bool",
             "year1_acv_eur": "number", "total_acv_eur": "number", "license_model": "string",
             "ssp_documented": "bool", "product_lifecycle_status": "string"}],
  "questions": [{"sku_text": "string", "candidates": ["sku_id"], "question": "string"}],
  "summary": "string, plain language",
  "rule_set_version": "v1"
}
```

**Worked example: Chicago Manufacturing** (`offer-chicago-manufacturing.xlsx`, `OPP-2025-00036`, Enterprise, DACH, Cross-sell, owner `AE-009`, no quote yet). Offer: start 2026-01-01, 2 years. Prices from `sku_catalogue.csv`:

| SKU | Qty | Disc. | List € | LEP € | Net € | Year-1 ACV € | Total € | Note |
|---|---|---|---|---|---|---|---|---|
| NX-ERP-FI-TNT | 8 | 15% | 18,000 | 9,000 | 15,300 | 122,400 | 244,800 | |
| NX-ERP-SC-TNT | 6 | 52% | 14,000 | 7,000 | 6,720 | 40,320 | 80,640 | `is_lep_compliant` = false |
| NX-HCM-EC-USR | 1,500 | 20% | 85 | 46.75 | 68 | 102,000 | 204,000 | |
| NX-AI-CAP-ENT | 10,000 | 0% | 1.20 | 0.78 | 1.20 | 12,000 | 24,000 | auto-attached by mock CPQ (Enterprise) |

Header: end date 2027-12-31, `total_acv_eur` 276,720 (sum of year-1 line ACV), `total_tcv_eur` 553,440, currency EUR, licence model Subscription (most common line), status Draft, version 1. `questions` is empty, so `status` = `draft_proposed`. After the write, W1 finds at least R4 on NX-ERP-SC-TNT, R5 on NX-AI-CAP-ENT (no published SSP) and R10 (52% is above the 30% ceiling). Those findings belong to Configuration and the Deal checker, not to Capture.

**Second example: Munich Tech upsell** (`offer-munich-tech-upsell.xlsx`, synthetic `OPP-SYN-0001`, Corporate, Upsell). NX-HCM-EC-USR 200 users at 15% (net €72.25, ACV €14,450) and NX-HCM-OB-USR 200 users at 15% (net €27.20, ACV €5,440). Total ACV €19,890, 1 year, end date 2026-12-31. No auto-attach, because the segment is Corporate. W1 is clean and W4 auto-approves (under €250k, inside the 17.8% bands).

## 5. Tools and data

| Tool / data | Read or write | Used for |
|---|---|---|
| `opportunity_pipeline.csv` (+ `synthetic_opportunities.csv`): `opp_id`, `account_segment`, `deal_motion`, `close_date_target`, `sales_rep_id` | Read | Opportunity lookup, segment for auto-attach, header defaults |
| `sku_catalogue.csv`: `sku_id`, `product_name`, `product_family`, `unit_metric`, `license_model`, `list_price_eur`, `lep_eur`, `ssp_published_eur`, `overage_rate_eur`, `product_lifecycle_status`, `is_auto_attach_eligible` | Read | SKU matching and pricing (66 SKUs) |
| `quote_header.csv`: `opp_id`, `quote_version` | Read | Next version number for the opportunity |
| Mock CPQ auto-attach | Read (a pure function) | Enterprise segment → add `NX-AI-CAP-ENT`, 10,000 units at list price |
| `catalogue.match(sku_text)` | Read | Exact match, then normalised match (case, spaces, product name) |
| Explainer skill `explain("capture_summary", …)` | Read | Plain-language summary and question text; template fallback |
| `DealStore.create_quote(header, lines)` | **Write, via the orchestrator only** | Creates the CPQ quote header and BOM lines (new `Q-2026-W…` id) |
| CRM opportunity create/update | **Write, via the orchestrator only** | Next 90 only |
| Rules tool | Not called | Capture owns no rules. W1 calls it afterwards |

No `bom_line_items.csv` history is read or changed. New lines take its column set; the plan's added columns (`removed`, `removed_reason`, `justification`, `rationale`) stay empty.

## 6. Behaviour

1. **Check the opportunity.** It must exist, and its `sales_rep_id` must equal `user_id` (the orchestrator also enforces this). Otherwise → `rejected`.
2. **Check the sheet.** It needs `opp_id`, `contract_start`, `term_years` and at least one line. A missing field → `rejected`, naming the field and the row.
3. **Match each line** to the catalogue:
   - Exact `sku_id` → `match_method: exact`.
   - Not exact: deterministic normalised match on `sku_id` and `product_name`. If that fails, the LLM may propose up to three candidate `sku_id`s, taken only from the catalogue.
   - Any line that is not an exact or unique normalised match becomes a **question**. Capture never picks for the seller.
4. **Price each line** with the catalogue only: net = `list_price_eur` × (1 − discount ÷ 100); year-1 ACV = net × quantity; total = year-1 ACV × years; `is_lep_compliant` = net ≥ `lep_eur`; `ssp_documented` = SSP published. These are data fields. Capture does not decide or explain anything about them.
5. **Mock CPQ auto-attach.** If `account_segment` = Enterprise, append `NX-AI-CAP-ENT` (10,000 units, 0% discount) with `is_auto_attached` = true.
6. **Build the header**: end date = start + term − 1 day, totals as in section 4, currency EUR, `deal_motion` and `close_date` from the opportunity, `is_synthetic` = true.
7. **Return** `draft_proposed`, or `needs_answers` with the questions. The orchestrator writes the draft, audits it as `W3 / draft_created`, then runs W1.

| Situation | Output | Seller sees |
|---|---|---|
| All lines exact, opportunity owned | `draft_proposed` | "Built draft quote Q-2026-W… with 4 lines from your offer", then the W1 card |
| A line like "ERP supply chain" | `needs_answers` | "Line 2 says 'ERP supply chain'. Did you mean NX-ERP-SC-TNT (Subscription) or NX-ERP-SC-PP (Perpetual, Deprecated)?" with buttons |
| Unknown code, e.g. `NX-NOPE` | `needs_answers`, no candidates | "NX-NOPE isn't in the catalogue. Pick a product or remove the line." |
| Opportunity not found or not the seller's | `rejected` | Plain reason; nothing written |
| Not an Excel file, or no lines | `rejected` | "The file is not a readable Excel workbook" / "The offer has no product lines" |

**LLM versus deterministic.** The LLM may only (a) suggest catalogue candidates for messy SKU text and (b) word the summary and questions. Matching decisions, prices, ACV, the auto-attach rule, dates and totals are code. With no LLM, step 3 uses exact and normalised matching only, and everything else is unchanged.

## 7. Instructions sketch (Foundry, outline only)

- **Role:** you turn a seller's offer into a draft quote for Nexlara's CPQ. You prepare; you do not check, approve or write.
- **Must:** use the `catalogue.match` and pricing tools for every number; return only the JSON in section 4; turn every unclear line into a question with candidates from the catalogue; use EUR and plain words.
- **Must not:** invent a SKU, price, discount or quantity; change a seller's discount; comment on LEP, phasing, SSP or approval chances (that is the Configuration agent and the Deal checker); call other agents; write anything.
- **Output:** the section 4 JSON. `summary` is at most two sentences, for example "4 lines, €276,720 a year for 2 years. CPQ added an AI capacity unit for this Enterprise deal."

## 8. Guardrails and human-in-the-loop

Inherited (orchestrator, code not prompt): no write without the owner's confirmation token; an AE acts only on their own opportunities; every step writes an `audit_log` row with `rule_set_version` = `v1`; historical rows are never changed; nothing hard-deleted; kill switch `AGENTS_ENABLED=false` stops W3.

Capture-specific:
- **Confirm point.** In Phase 1 the upload itself is the owner's confirmation (plan: `confirmed_by` = the seller, reason "Seller uploaded the offer"). Each answer to a SKU question is a separate click, audited.
- **Draft only.** Capture output is always status Draft. It never sets Submitted or Approved.
- **No silent guesses.** A suggested match is used only after the seller picks it. `match_method` and `matched_from` are kept on the line, so approvers can see where each line came from.
- **The auto-attached unit is visible.** It is marked `is_auto_attached`, and the summary says so (P2: Lars's customer never saw it). Removing it is a Configuration fix (R6), not a Capture step.
- **Seller's numbers stand.** Capture copies discounts as written, even below the floor (Chicago: 52% on NX-ERP-SC-TNT). Fixing them is a confirmed W2 change.

## 9. Failure and fallback

| Failure | Behaviour |
|---|---|
| Foundry unreachable | `AgentGateway` falls back to the local stand-in (`prototype/backend/app/agents_local/quote_prep.py` in the plan). Same output. |
| No LLM key, LLM error or bad output | Basic mode: exact and normalised matching only; template text. The demo path (spec 5.5 steps 5 and 5b) still works, because both sample offers use exact SKU ids. |
| Catalogue or opportunity data missing | `rejected` with a clear message; nothing written. |
| Write fails | The orchestrator rolls back, shows a message and audits the failure. |
| Local stand-in today | The Phase 1 stand-in raises `OfferError` on unknown SKUs instead of returning questions. Accepted for the demo; the target contract is `needs_answers`. |

## 10. Evaluation

| # | Scenario | Expected |
|---|---|---|
| C1 | Chicago offer, `OPP-2025-00036` | 4 lines, last is NX-AI-CAP-ENT auto-attached; ACV €276,720; end 2027-12-31; status Draft; W1 then shows R4 (NX-ERP-SC-TNT), R5 (NX-AI-CAP-ENT), R10 |
| C2 | Munich offer, `OPP-SYN-0001` | 2 lines, no auto-attach, ACV €19,890; W1 clean; W4 auto-approves |
| C3 | Round trip | `parse_offer` gives line 2 = NX-ERP-SC-TNT, qty 6, 52% |
| C4 | Unknown SKU `NX-NOPE` | `needs_answers` (stand-in: `OfferError` naming NX-NOPE); nothing written |
| C5 | Messy text "ERP Supply Chain" | Candidates NX-ERP-SC-TNT and NX-ERP-SC-PP; no line until the seller picks |
| C6 | Not Excel / no lines | `rejected`, plain message |
| C7 | Offer for `OPP-2025-00001` (owner `AE-007`) uploaded by `AE-009` | Refused by the ownership guardrail; audited |
| C8 | Same offer from GUI and chat | Identical audit entries apart from `channel` |
| C9 | No LLM key | C1, C2, C4 unchanged |

**Foundry evaluation set:** C1–C6 plus about 20 messy-name variants built from real `product_name` values in `sku_catalogue.csv` (case, spacing, missing "Nexlara", legacy versus current pairs such as NX-HCM-EC-USR / NX-HCM-EC-LEG). Score: (a) no invented SKU ids, (b) the correct SKU is among the candidates, (c) numbers are identical to the deterministic stand-in.

**Acceptance:** 100% of numbers match the stand-in; 0 invented SKUs; 0 lines added without an exact match or the seller's pick; C1 and C2 pass with no LLM.

## 11. Roadmap

| Phase | Capture does |
|---|---|
| Phase 1 | Excel offer → draft CPQ quote header and lines; mock CPQ auto-attach; hands over to W1. Addendum: task `extract_offer` points to the account, products, quantities, prices, term and start date in a meeting summary, each with its source line. Code checks every value, matches the account, and creates a draft (and, for an unknown account, a draft new opportunity) only after the owner confirms. |
| Next 90 days | Create the opportunity from an email or Teams conversation (proposed fields, seller confirms). Pricing indication before the offer is sent: catalogue prices with the LEP floor per line, so the offer and the quote start from the same numbers. Messy-SKU matching with the LLM. Real D365 CRM and CPQ writes through the orchestrator. |
| After day 180 | Excel retired as the place prices are calculated (playbook C2): the offer is generated from the CPQ quote, not the other way round. Capture also takes offer revisions as changes to an existing quote, so only what changed is re-checked (P9). |

## 12. Open questions

1. **Code key rename.** The plan and gateway use `quote_prep` (`AGENTS` tuple, `actor="agent:quote_prep"`). Rename to `capture` in code, or map the alias in `AGENT_BACKENDS`?
2. **Who writes?** The plan's local stand-in calls `store.create_quote` itself, so the agent has a write path. The README says agents have none. Should the stand-in return the proposal and the engine write it?
3. **Unknown SKUs.** The plan fails the whole offer (`OfferError`). This spec returns questions. Which one do we build for Phase 1?
4. **Header defaults.** The stand-in sets `mcca_status` = Signed and `t_and_c_type` = Standard on every draft. That could hide R8 or R9 on real Enterprise deals. Should they be "Unknown, AE must provide" instead?
5. **Auto-attach rule.** "Enterprise → NX-AI-CAP-ENT, 10,000 units at list" is a mock assumption. `is_auto_attach_eligible` is TRUE on other SKUs too. Confirm the real CPQ rule in a clarification session.
6. **Close date.** `OPP-2025-00036` has `close_date_target` 2025-08-02, before the 2026-01-01 contract start. Capture copies it as it stands; should it ask instead?
7. **Estimated versus quoted ACV.** Chicago's opportunity says €1,475,450 estimated ACV; the offer builds €276,720. Should Capture point out a large gap to the seller?
