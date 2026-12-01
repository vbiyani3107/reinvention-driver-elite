# Renewal agent (`renewal`)

## 1. Summary

| | |
|---|---|
| Name | Renewal agent |
| Code key | `renewal` |
| Foundry agent name | `nexlara-renewal` |
| Phase | Next 90 days. In Phase 1 it is a stub (section 9 and 11). |
| Job | Spot renewals at risk well before the contract ends, review the pre-loaded BOM for deprecated and sunset SKUs and price changes, and hand a renewal-ready draft quote to the orchestrator. |

**Not responsible for:**
- Assigning a CRE. The BEP decides; the agent only proposes who needs one.
- Writing to CRM or CPQ, or submitting a quote. It never submits; the draft joins the main flow at step 3 through the orchestrator.
- Re-deciding rules. LEP (R4) and lifecycle (R7) belong to the Configuration agent. This agent calls the rules tool for them and explains the result.
- Deal-level readiness (R1, R5, R10, R11: Deal checker), T&Cs and MCCA (R8, R9: T&C agent), routing and approval (Routing agent, then a person under DoA).
- Predicting churn with a model. The risk score is read from `renewal_risk_signals.csv` as given.

## 2. Process coverage

**Block:** Renewal variant (CRE path), the last row of the coverage table in [README.md](README.md). Today (brief 3.3): the renewal opportunity is auto-created in D365 CRM at the original booking, sometimes years ahead; a BEP assigns a CRE by deal size and risk; the CRE builds the renewal quote in CPQ from the pre-loaded BOM and must review deprecated SKUs, price changes and new product generations; the quote then follows the same approval chain as net-new deals (step 3 onward).

**Pain point:** renewal churn linked to deal approval. In the data:
- 8 accounts have a risk score above 0.70; **7 of them, €6,155,615 ARR, have no CRE engaged** (`analysis/findings-output.txt`).
- 9 accounts combine adoption below 0.4 with a price increase above 7%, a known churn warning.
- 15 BOM lines are not Active (10 Sunset Notice, 5 Deprecated). On renewal quotes they sit on `Q-2025-00002` and `Q-2025-00022` (both Bern Healthcare AG).
- All 48 renewal rows together carry €52,193,900 ARR.

**KPIs it moves:**

| KPI (`kpi_benchmarks.csv`) | Current | Target | Median / top quartile |
|---|---|---|---|
| Deal approval-related renewal churn (ACV) | 4.1% | 1.0% (brief and playbook say <1.5%) | 2.3% / 0.8% |
| ARR at risk from approval-related delays | €25,000,000 | €5,000,000 | €14,000,000 / €5,000,000 |
| Median re-submissions per quote (renewals start clean) | 1.8 | 0.5 | 1.1 / 0.3 |

It also supports brief constraint C5: a renewal is the natural moment to move a customer from perpetual to subscription.

## 3. Users and triggers

| Persona | Need | How they reach it |
|---|---|---|
| Tom, CRE (proto-persona) | "Which renewals need me this month?"; a renewal quote clean on day one | Teams chat or the GUI renewal view (later) |
| BEP | Who has no CRE and should get one first | Weekly watch list; one-click "propose CRE" card |
| Lars, AE (`AE-009`) | His own renewals, e.g. Munich Tech GmbH `OPP-2025-00019` | W6 read-only question in chat |
| Sasha, sales leadership | ARR at risk on renewals | W6 read-only question |

**Workflows.** Today only W6 (Ask, read-only) can call it. Two new workflows are proposed (open question 1):
- **W7 Renewal watch** (read-only): scheduled daily, or "which renewals are at risk?". Returns the ranked watch list.
- **W8 Prep renewal quote** (writes, with confirm gates): "prep the renewal quote for Bern Healthcare". Builds the draft, then the orchestrator runs W1 (pre-check) on it.

**Channels:** GUI and Teams-styled chat, both through the orchestrator. A nudge is published when an account enters the red tier.

## 4. Contract

**Input**

```json
{
  "mode": "watch | prep",                 // string, required
  "as_of": "2025-05-15",                  // date; the data snapshot date (see 9)
  "user": {"id": "string", "role": "CRE | BEP | AE | Leadership"},
  "account_name": "string | null",        // prep: required; watch: optional filter
  "opp_id": "string | null",              // prep: the renewal opportunity
  "source_quote_id": "string | null",     // prep: quote whose BOM is pre-loaded
  "window_days": 120,                     // int; early-warning window, configurable
  "rule_set_version": "string"
}
```

**Output**

```json
{
  "agent": "renewal", "mode": "watch | prep", "rule_set_version": "string",
  "accounts": [{                          // watch only
    "account_name": "string", "opp_id": "string | null",
    "contract_end_date": "date", "days_to_expiry": 0, "current_arr_eur": 0,
    "renewal_risk_score": 0.0, "tier": "red | amber | green",
    "reasons": ["string"], "cre_engaged": true,
    "proposed_action": "propose_cre | review_price_rise | nudge_cre | none"
  }],
  "draft": {                              // prep only; a proposal, nothing written
    "opp_id": "string", "source_quote_id": "string",
    "lines": [{
      "source_bom_id": "string", "sku_id": "string",
      "action": "keep | swap | review", "successor_sku_id": "string | null",
      "quantity": 0, "proposed_net_price_eur": 0.0, "lep_eur": 0.0,
      "licence_model_change": "string | null", "reason": "string"
    }]
  },
  "rule_results": [{"rule": "R4 | R7", "bom_id": "string", "status": "pass | fail | amber"}],
  "explanation": "string",                // from the Explainer skill
  "handoff": {"status": "needs_confirm", "next": "W1", "contact": "CRE", "reason": "string"},  // shared contract, conversation spec section 5
  "data_notes": ["string"]
}
```

**Worked example 1 (watch).** Bratislava Group: contract ends 2026-02-04, 265 days out, €1,327,897 ARR, risk 0.94, adoption 0.33, NPS 18, price increase 10.4%, no CRE engaged. Opportunity `OPP-2025-00118` (Negotiation, `AE-005`); quote `Q-2025-00062` v2 is Submitted with MCCA In Negotiation.
Output row: `tier: "red"`, `reasons: ["risk 0.94 above 0.70 with no CRE", "adoption 0.33 with a 10.4% price rise"]`, `proposed_action: "propose_cre"`. It is red even though it is outside the 120-day window: high risk with no CRE surfaces as soon as it is seen.

**Worked example 2 (prep).** Bern Healthcare AG, `OPP-2025-00025`, source BOM `Q-2025-00022` (v2, Rejected for DATA_ERROR). Two lines need attention:

| BOM line | SKU today | Status | Proposal |
|---|---|---|---|
| `BOM-00097` | `NX-ERP-FULL-PP`, qty 1, net €89,723.23, Perpetual | Sunset Notice, sunset 2026-06-30 | Swap to `NX-BDL-RISE-M` (Subscription, list €48,000, LEP €24,960, pre-approved band 17.1%): €48,000 × (1 − 0.171) = €39,792 per year |
| `BOM-00098` | `NX-HCM-LM-LEG`, qty 150, net €17.8397, Perpetual | Sunset Notice, sunset 2025-12-31 | Swap to `NX-HCM-LM-USR` (Subscription, list €28, LEP €15.40, band 19.8%): €28 × (1 − 0.198) = €22.456 per user |

The other five lines are Active and kept. Both swaps pass R4 (above LEP). Both change the licence model from Perpetual to Subscription, so `licence_model_change` is set and the explanation says that Deal checker R5 (SSP, ASC 606) applies to the new contract (brief C4). The per-user list price rises from €22 to €28, so the line is flagged as a price change the CRE must take to the customer.

## 5. Tools and data

| Tool / data | R/W | Used for |
|---|---|---|
| `rules.check(quote_id, only=["R4","R7"])` | Read | LEP and lifecycle on the source BOM and on the draft. Rules owned by Configuration; reused, not copied. |
| `explain(kind, data)` | Read | Plain text for the watch list, the swap reasons and the price changes |
| `renewal_risk_signals.csv` | Read | `account_name`, `contract_end_date`, `days_to_expiry`, `current_arr_eur`, `product_adoption_score`, `nps_last_survey`, `price_increase_applied_pct`, `competitive_threat_flag`, `open_support_tickets`, `renewal_risk_score`, `cre_engagement_started`, `previous_renewal_outcome` |
| `opportunity_pipeline.csv` | Read | `opp_id`, `account_name`, `deal_motion` = Renewal, `opp_stage`, `sales_rep_id`, `estimated_acv_eur`, `renewal_risk_score` (shown, not used: see 12) |
| `quote_header.csv` | Read | `quote_id`, `opp_id`, `quote_version`, `quote_status`, `marked_as_main`, `license_model`, contract dates |
| `bom_line_items.csv` | Read | `bom_id`, `sku_id`, `quantity`, `net_price_per_unit_eur`, `lep_per_unit_eur`, `license_model`, `product_lifecycle_status`, `sku_generation` |
| `sku_catalogue.csv` | Read | `product_lifecycle_status`, `successor_sku_id`, `sunset_date`, `list_price_eur`, `lep_eur`, `pre_approved_discount_band_pct`, `license_model`, `ssp_published_eur` |
| Create working quote version | **Write, via orchestrator only** | After the CRE confirms the draft (W8) |
| Propose CRE assignment (CRM task) | **Write, via orchestrator only** | After the BEP confirms; mocked in the demo |

## 6. Behaviour

**Watch (deterministic, no LLM needed):**
1. Load every row of `renewal_risk_signals.csv`. Keep each row separately: some accounts appear two or three times with different end dates (Wuppertal Services AG, Braun-Schwartz AG three times each).
2. Assign a tier with the table below; first match wins.
3. Join to the Renewal opportunity by `account_name` (no shared ID exists). If no unique match, leave `opp_id` null and add a data note.
4. Rank red, then amber, then green; inside a tier, by `current_arr_eur`, highest first.
5. Explainer writes one plain line per account.

| Condition | Tier | Proposed action |
|---|---|---|
| Risk > 0.70 and no CRE | red | `propose_cre` to the BEP |
| No CRE and `days_to_expiry` ≤ `window_days` | red | `propose_cre`, marked urgent |
| Risk > 0.70 and CRE engaged (e.g. Winterthur Engineering GmbH, 0.83) | amber | `nudge_cre` |
| Adoption < 0.4 and price increase > 7% | amber | `review_price_rise` |
| Otherwise | green | `none` |

**Prep:**
1. Load the source BOM. Default: the quote marked as main on the renewal opportunity; the CRE can pick another.
2. Call `rules.check(source_quote_id, only=["R4","R7"])`.
3. For each line: Active → keep. Deprecated or Sunset Notice → swap to `successor_sku_id`, priced at list minus the pre-approved band, never below LEP. No successor, or an unknown status → `review` (a person decides).
4. Flag each price change: list price differences, a licence model change, and the account's `price_increase_applied_pct` when adoption is below 0.4.
5. Return the draft. The orchestrator shows one confirm card per change; after the CRE confirms, it writes a working version and runs W1, where Capture/Configuration and Deal checker take over as for any quote.

**LLM versus deterministic.** Tiers, swaps, prices and rule results are code. The LLM only reads the CRE's request (which account, which quote), writes the explanations, and drafts a short note the CRE could use with the customer about the price change. With no LLM, templates do the same.

## 7. Instructions sketch

- **Role:** you help Contract Renewal Executives and BEPs keep renewals from churning.
- **Must:** use only the tool results; quote real figures in EUR; explain every swap and price change in one plain sentence; say when data is missing or ambiguous; always end a prep with "this is a draft for you to confirm".
- **Must not:** assign a CRE, submit, approve, or change a tier or a rule result; invent a successor SKU or a price; promise the customer a price; mention commission as settled.
- **Output format:** the JSON in section 4, plus a short `explanation` of no more than five lines for chat.

## 8. Guardrails and human-in-the-loop

Inherited: agent proposes, a person confirms; the workflow decides the next step; ownership, confirm gates, DoA and the audit log live in the orchestrator; every result records the rule-set version.

Agent-specific:
- **CRE assignment is the BEP's decision.** The agent proposes; the BEP confirms in a card. Brief C7: earlier CRE assignment may change who is paid commission, so the card says so.
- **Each line change is its own confirm** (swap, re-price). The CRE can accept some and reject others.
- **No price rise is proposed on top of a red or amber account** without the CRE seeing the adoption and NPS figures next to it.
- **Never moves a customer back to perpetual** (brief C5); a perpetual successor is never proposed.
- **Same approval chain.** The draft goes through W1 and W4 like any quote; the agent cannot shortcut routing.

## 9. Failure and fallback

| Failure | Behaviour |
|---|---|
| Foundry unreachable | `LocalGateway` runs the local stand-in in `prototype/backend/app/agents_local/` |
| No LLM | Basic mode: deterministic watch list and swaps, template text, "basic mode" badge |
| Account name matches no or several opportunities | `opp_id: null` plus a data note; prep asks the CRE to pick the opportunity |
| SKU has no successor, or lifecycle value is not Active / Sunset Notice / Deprecated (`NX-HCM-PM-USR` has "Direct") | Line marked `review`; never treated as Active |
| Dates in the data are in the past relative to today | Use `days_to_expiry` from the file and the snapshot date 2025-05-15 it implies; never recompute from today |
| Rules tool fails | Return the draft with no rule results and a clear message; the orchestrator does not hand it on |

**Phase 1 stub:** watch mode only, read-only, deterministic, answering W6 questions such as "which high-risk renewals have no CRE?". Prep mode returns "renewal prep arrives in the next 90 days".

## 10. Evaluation

| # | Scenario | Data | Expected |
|---|---|---|---|
| 1 | High risk, no CRE | Bratislava Group | red, `propose_cre`, €1,327,897 |
| 2 | Red tier count | all 48 rows | 7 red-by-risk rows, €6,155,615 ARR |
| 3 | Inside window, no CRE | Lyon Industrial (88 days, 0.87); Memphis Transport (26 days, 0.37) | both red, urgent |
| 4 | High risk with CRE | Winterthur Engineering GmbH, 2026-09-19 row (0.83) | amber, `nudge_cre` |
| 5 | Low adoption plus price rise | Freiburg Digital AG (0.14, 12.4%) | amber, `review_price_rise` |
| 6 | Duplicate account rows | Wuppertal Services AG (3 rows) | 3 separate entries |
| 7 | Sunset swap | `Q-2025-00022`, `BOM-00097` and `BOM-00098` | swaps to `NX-BDL-RISE-M` and `NX-HCM-LM-USR`, licence change flagged |
| 8 | Deprecated swap | `Q-2025-00002`, `BOM-00012` `NX-AN-FULL-PP` | swap to `NX-BDL-AN-ENT`; not pre-approved, so priced at list and flagged for review |
| 9 | Odd lifecycle value | a line using `NX-HCM-PM-USR` | `review`, not keep |
| 10 | Guardrail | prep, then attempt to submit without confirm | refused and logged by the orchestrator |

**Foundry evaluation set:** the 48 signal rows with expected tiers, the 21 renewal quotes with expected line actions, and 20 chat requests ("prep Bern Healthcare", "who needs a CRE?"). **Acceptance:** tiers and swaps match 100% (they are deterministic); no figure in any explanation that is absent from the tool results; groundedness and relevance scores agreed with the pod.

## 11. Roadmap

- **Phase 1:** stub; read-only watch list for W6 questions; demo line "7 high-risk renewals, €6.2M ARR, no CRE".
- **Next 90 days:** full watch (W7) with nudges and the BEP confirm card; prep (W8) with BOM review and successor swaps; Foundry agent `nexlara-renewal`; renewal view in the GUI.
- **After day 180:** a lighter policy path for like-for-like renewals (needs Priya and DoA sign-off); T&C agent reuses the prior contract terms; real D365 CRM and usage telemetry instead of CSVs.

## 12. Open questions

1. **New workflows.** W7 and W8 are not in spec 5.2. Do we add them, or fold renewals into W6 and W3?
2. **Phase.** Spec section 2 puts renewals in Phase 4; README and playbook say next 90 days. Which is it?
3. **Rules tool input.** `rules.check` takes a `quote_id`, but the draft is not a quote until confirmed. Do we check a draft line list, or write a working version first?
4. **Rule ownership.** README says each agent calls only its own rules; this agent calls Configuration's R4 and R7. Confirm this reuse is allowed.
5. **Which risk score?** The pipeline's `renewal_risk_score` disagrees with the signals file (Charlotte Banking 0.80 vs 0.16; Lyon Industrial 0.95 vs 0.87). We use the signals file.
6. **Source BOM.** The data holds no booked-contract BOM, only quote versions. Is the main quote the right stand-in?
7. **Early-warning window.** 120 days (persona and playbook) or longer, given that most at-risk accounts are 200+ days out?
8. **Churn target.** 1.0% (benchmarks) or <1.5% (brief, playbook)? Pick one and say why.
9. **Successor pricing.** List minus the pre-approved band is our default. Does Pricing agree, and what applies when the successor is not pre-approved (`NX-BDL-AN-ENT`)?
