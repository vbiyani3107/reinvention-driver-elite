# Configuration agent

## 1. Summary

| | |
|---|---|
| Name | Configuration agent |
| Code key | `configuration` |
| Foundry agent name | `nexlara-configuration` |
| Phase | Phase 1: checks and fixes on existing quote lines · next 90 days: full configuration |
| Job | Check the quote lines themselves (phasing, floor price, auto-attached units, product lifecycle) and propose the exact line changes, with their € effect, that make them pass. |

**Not responsible for:** deal-level readiness (contract term, SSP / ASC 606, discount justification, open DHI flags: Deal checker, R1, R5, R10, R11); T&Cs and MCCA (T&C agent, R8, R9); auto-approval and approver choice (Routing); turning an Excel offer into a quote (Capture); writing anything (the orchestrator writes, after Lars confirms). It never sets an SSP and never prices below LEP.

## 2. Process coverage

| Block (lane) | What changes | Pain point |
|---|---|---|
| 4 BOM configuration (AE) | Lines are checked as soon as they exist, not at submit | P1, P5 (line side) |
| Pricing & auto-attach (D365) | Below-LEP lines and unexplained auto-attached units are found and fixed in the flow | P2 |
| 5 Phasing (AE) | Year 1 share is computed per quote; a rephase to 50% is proposed | P3 |
| DMT phasing simulation (FBS) | **Replaced.** The rephase is computed from the BOM lines; no offline tool, no FBS hand-off | P3 |
| ServiceNow ticket (support) | **Replaced inside the flow.** Removing an auto-attached unit is a confirm card with a reason (soft removal) | P2 |

Evidence in the sample data: 45 auto-attached BOM lines (7 of them with `auto_attach_removal_requested` = TRUE), 14 lines with `is_lep_compliant` = FALSE, 5 Deprecated and 10 Sunset Notice lines. Flags: DHI-C-003 auto-attach (38), DHI-C-005 below LEP (27), DHI-C-002 phasing (22), DHI-C-006 lifecycle (12). Rejections: PHASING_NONCOMPLIANT 7, PRICE_BELOW_LEP 2.

| KPI (`kpi_benchmarks.csv`) | Current → target | How this agent moves it |
|---|---|---|
| First-pass approval rate | 54% → 80% | Phasing, LEP and lifecycle errors fixed before submit |
| Median re-submissions per quote | 1.8 → 0.5 | Only the line rules affected by a change re-run |
| AE time on quote administration | 6.4 → 2.5 h per deal | No DMT round trip, no ServiceNow ticket |
| FBS cost per quote | €380 → €150 | Phasing simulation and flag decoding move out of FBS |
| Time-to-quote from opportunity | 3.8 → 1.5 days | Lines are right first time |

## 3. Users and triggers

- **Lars (AE-009)**, primary. GUI: opening a deal, the Fix buttons on the deal detail. Teams-styled chat: "will this pass?", "fix the phasing", "swap the sunset SKU", "remove the AI unit, the customer declined it".
- **Elif (FBS)**, indirect: her phasing and flag know-how becomes the rules and fix builders. She handles the exceptions this agent sends to "AE must provide".
- **Workflows:** W1 pre-check (with the Deal checker, results merged by the orchestrator into one readiness card); W2 apply fix (builds the change, then re-checks only R3/R4/R6/R7 that the change touches); W3 offer → quote (Capture builds the draft, then W1 runs); W4 submit (runs W1 first). W5 and W6 may read its output; they never trigger a fix.

## 4. Contract

**Input**
```json
{
  "quote_id": "string",                 // the quote or its working version
  "mode": "check | recheck",            // recheck = after a confirmed change
  "only": ["R3","R4","R6","R7"],       // subset allowed; never other rule ids
  "related_issues": [Issue],            // optional, from Deal checker: R5 issues on auto-attached lines only
  "requested_fix": {"kind": "remove_line | swap_sku | rephase | raise_to_lep", "bom_id": "string|null"}  // optional, from chat
}
```

**Output**
```json
{
  "agent": "configuration",
  "quote_id": "string",
  "rule_set_version": "v1",
  "issues": [Issue],   // rule_id, severity "red"|"amber", title, facts{}, bom_id, sku_id, flag_id, key
  "fixes":  [Fix],     // fix_id (= issue.key), rule_id, bucket "housekeeping"|"suggested"|"ae_must_provide",
                       // summary, changes[], eur_effect (number|null), recheck[], needs_text, needs_reason, draft_text
  "apply_order": ["fix_id"]  // line changes first, rephase last
}
```
`Issue` and `Fix` are the shared schema from plan Tasks 3 and 4. `changes[]` uses only the `DealStore.apply_change` ops `update_line`, `set_year1`, `remove_line`, `set_line_text`, `swap_sku`. Reasons and texts stay `null` until confirm time.

**Worked example: hero quote `Q-2025-00033`** (Van der Berg Holdings, `OPP-2025-00089`, v2, rejected PHASING_NONCOMPLIANT). The orchestrator passes Deal checker's `R5:BOM-00142` (auto-attached `NX-AI-CAP-ENT`, Consumption, no SSP in the catalogue).

```json
{
  "agent": "configuration", "quote_id": "Q-2025-00033", "rule_set_version": "v1",
  "issues": [
    {"key": "R3:quote", "rule_id": "R3", "severity": "red",
     "title": "Year 1 is below 50% of the total contract value",
     "facts": {"share": 0.2172, "year1": 46998.27, "total": 216345.63, "needed": 61174.54}},
    {"key": "R7:BOM-00143", "rule_id": "R7", "severity": "amber", "bom_id": "BOM-00143", "sku_id": "NX-ERP-FI-PP",
     "title": "Nexlara ERP Finance (Perpetual) is being retired (sunset notice)",
     "facts": {"status": "Sunset Notice", "successor": "NX-ERP-FI-TNT"}}
  ],
  "fixes": [
    {"fix_id": "R5:BOM-00142", "rule_id": "R5", "bucket": "suggested", "needs_reason": true,
     "summary": "Remove Nexlara AI Capacity Enterprise: it was added automatically and has no published SSP.",
     "changes": [{"op": "remove_line", "bom_id": "BOM-00142", "reason": null}],
     "eur_effect": -33408.0, "recheck": ["R5", "R6", "R11", "R3"]},
    {"fix_id": "R7:BOM-00143", "rule_id": "R7", "bucket": "suggested",
     "summary": "Swap Nexlara ERP Finance (Perpetual) for its successor Nexlara ERP Finance Core.",
     "changes": [{"op": "swap_sku", "bom_id": "BOM-00143", "sku_id": "NX-ERP-FI-TNT"}],
     "eur_effect": -23457.6, "recheck": ["R4", "R5", "R7", "R10", "R11", "R3"]},
    {"fix_id": "R3:quote", "rule_id": "R3", "bucket": "suggested",
     "summary": "Move €61,176 into year 1 so it reaches 50% of the total.",
     "changes": [{"op": "set_year1", "bom_id": "BOM-00142", "year1_acv_eur": 19129.58},
                 {"op": "set_year1", "bom_id": "BOM-00143", "year1_acv_eur": 67162.91}],
     "eur_effect": 61175.55, "recheck": ["R3"]}
  ],
  "apply_order": ["R5:BOM-00142", "R7:BOM-00143", "R3:quote"]
}
```
R6 does not fire on this quote: flag `FLAG-00072` (DHI-C-003) is Mitigated. R4 does not fire: every line is at or above LEP. The rephase shown is against today's lines; section 6 explains why it is recomputed after the first two fixes.

## 5. Tools and data

| Tool | Read / write | Use |
|---|---|---|
| `rules.check(quote_id, only=[R3,R4,R6,R7])` | Read | Deterministic rule results. Local: `app.rules.engine.check`; Azure: Azure Function tool |
| `config.propose(issues, quote_id)` | Read | Deterministic fix builder (plan Task 4 builders for R3, R4, R6, R7 and the auto-attached removal behind R5). Computes changes and `eur_effect` |
| `store.bundle(quote_id)`, `store.catalogue()` | Read | Quote header, lines, flags; SKU master |
| `explain(kind="issue"|"fix", data)` | Read | Plain-language text; templates when no LLM |
| Writes | **None** | Changes go back to the orchestrator; W2 writes with Lars's confirmation token |

CSV columns used:
- `bom_line_items`: `bom_id, quote_id, sku_id, product_name, quantity, list_price_per_unit_eur, lep_per_unit_eur, net_price_per_unit_eur, discount_pct, is_lep_compliant, is_auto_attached, auto_attach_removal_requested, phasing_applied, year1_acv_eur, total_acv_eur, license_model, ssp_documented, product_lifecycle_status`
- `sku_catalogue`: `sku_id, product_name, list_price_eur, lep_eur, standard_discount_ceiling_pct, ssp_published_eur, product_lifecycle_status, successor_sku_id, is_auto_attach_eligible, sunset_date`
- `dhi_flags`: `flag_code, triggered_by_sku, status` (a cleared DHI-C-003 on the same SKU satisfies R6)
- `quote_header`: `contract_start_date, contract_end_date` (term years for a swap), `currency`

## 6. Behaviour

1. Call `rules.check` with `only` (default R3, R4, R6, R7). Record `rule_set_version`.
2. Add `related_issues` from Deal checker only if they point at an auto-attached line; the R5 result itself is never re-decided.
3. Call `config.propose` for each issue and for `requested_fix`, if any.
4. Order: removals, then swaps, then raise-to-LEP, then rephase. Any change to a line's `year1_acv_eur` or `total_acv_eur` adds R3 to its `recheck`, so the rephase is recomputed on the changed lines.
5. Ask the Explainer for one plain sentence per issue and fix. Return the output.

| Rule / situation | Bucket | Change | € effect |
|---|---|---|---|
| R3, enough room in the phased lines | Suggested | `set_year1` on phased lines, split by headroom, +€1 margin | € moved into year 1 |
| R3, not enough room | AE must provide | None; deal structure must change | — |
| R4, net below LEP | Suggested | `update_line` to LEP; discount, Y1 and total ACV scaled | `gap_eur` = (LEP − net) × quantity |
| R4, flag false but net already ≥ LEP | Housekeeping | `update_line` `is_lep_compliant` = TRUE | — |
| R6, auto-attached, customer keeps it | AE must provide | `set_line_text` rationale, drafted text | — |
| R6 or R5 on auto-attached line, customer declined (or `auto_attach_removal_requested`) | Suggested, needs reason | `remove_line` (soft) | − line `total_acv_eur` |
| R7, successor exists | Suggested | `swap_sku` to `successor_sku_id` | (new list − old list) × (1 − discount) × quantity |
| R7, no successor | AE must provide | None; pick a replacement | — |
| Successor would itself sit below LEP | Suggested (two cards) | Swap, then raise to LEP | Both shown |

**Hero sequence.** If Lars confirms the rephase first and the swap and removal in a later step, year 1 falls back to 43.3% (€48,745.20 of €112,559.17), because the swap shrinks BOM-00143 and the removal takes the AI line's share with it. Resolved in the Phase 1 plan: every fix that changes a line's value re-checks R3, so phasing comes back red with a fresh rephase (€7,534 more into year 1). When all three are confirmed together, the rephase is applied last and rebuilt on the changed lines (€26,580.06 into BOM-00143), and R3 passes.

**LLM versus deterministic.** Rule results, the changes, every number and the bucket are deterministic. The LLM only explains, picks the words of the draft rationale or removal reason from what Lars said ("customer said no on Tuesday"), and answers follow-up questions about a fix.

## 7. Instructions sketch

- **Role:** you check and fix the lines of one Nexlara quote for an Account Executive.
- **Must:** call `rules.check` with only R3, R4, R6, R7; call `config.propose` for every fix; copy issues, changes and `eur_effect` exactly as the tools return them; give each fix one plain sentence in EUR; explain jargon on first use (LEP = lowest price allowed).
- **Must not:** decide or change a rule result; compute a number yourself; propose a price below LEP; invent an SSP; run other agents' rules; promise approval.
- **Output:** the JSON contract in section 4 and nothing else.

## 8. Guardrails and human-in-the-loop

- Inherited: agent proposes, Lars confirms; no write path; guardrails, ownership and the audit log live in the orchestrator; the workflow decides who goes next.
- The orchestrator compares every returned Fix against `config.propose` output for the same issue. A mismatch is dropped, logged, and the deterministic fix is used.
- `only` outside R3/R4/R6/R7 is refused.
- Removal of an auto-attached unit is soft and needs Lars's reason; nothing is hard-deleted.
- Below LEP is never a fix. If Lars wants to stay below the floor, the card says it needs senior escalation and the override reason is logged (warn, don't block).
- **Confirm points:** one card per Suggested fix (Lars accepts or rejects each); one card for all Housekeeping fixes; text fields for AE-must-provide items.

## 9. Failure and fallback

| Failure | Behaviour |
|---|---|
| Foundry unreachable | `LocalGateway` runs `agents_local/configuration.py`: rules engine plus fix builders plus template text |
| No LLM key or bad output | Basic mode: template text, same issues and fixes |
| Rules tool fails | No result; card says "line checks unavailable", Submit shows the gap; never "green" |
| Successor SKU missing from catalogue | AE must provide: "pick a replacement" |
| Quote not in EUR (e.g. `Q-2025-00006` is USD) | Fixes are shown, with a note that amounts follow the quote currency |
| Kill switch `AGENTS_ENABLED=false` | Read-only viewer |

## 10. Evaluation

| Scenario | Data | Expected |
|---|---|---|
| Hero pre-check | `Q-2025-00033` | R3 red (share 0.2172), R7 amber `BOM-00143` → `NX-ERP-FI-TNT`; no R4, no R6 |
| Hero three fixes | `Q-2025-00033` → v5 | After removal, swap and recomputed rephase, R3/R4/R6/R7 clean |
| LEP plus phasing plus removal request | `Q-2025-00012` | R4 `BOM-00053` gap €828.50 (raise 7.5343 → 7.70); R3 share 0.2518, needs €144,952.52; R6 `BOM-00057` (removal requested), effect −€199,173 |
| Deprecated and below LEP | `Q-2025-00006` | R7 red `BOM-00026` → `NX-HCM-EC-USR`; R4 gap €244.19; after swap net €45.07 is still below LEP €46.75, so a raise card follows (€84.15); R6 `BOM-00025` |
| Only selected rules | any | `only=["R4"]` returns only R4 |
| Mismatched fix from LLM | hero | dropped and logged |
| Replay | all 85 quotes | Rule hits per rule match the local engine exactly |

Foundry evaluation set: the three quotes above plus every quote with a DHI-C-002, C-003, C-005 or C-006 flag. Acceptance: 100% match with the local engine on issues, changes and `eur_effect`; explanations rated plain and correct by Elif on a sample of 20.

## 11. Roadmap

- **Phase 1:** checks R3, R4, R6, R7 on existing quotes; rephase, raise-to-LEP, swap-to-successor and soft removal as confirm cards; DMT and ServiceNow removal tickets no longer needed for these cases.
- **Next 90 days:** build a compliant BOM from Lars's intent ("ERP Finance for 3 tenants, 3 years"); in-flow phasing simulation (try several year splits, see the share each time); what-if pricing (discount versus LEP, ceiling and pre-approved band).
- **After day 180:** move into D365 CPQ natively; retire DMT; auto-attach rules agreed with Product so units are not added without consent.

## 12. Open questions

1. **Who owns the auto-attached removal on the hero?** It is built from Deal checker's R5 issue, because R6 does not fire (FLAG-00072 is Mitigated). Is `related_issues` the right hand-off, or should R6 also fire when the AI line has no SSP?
2. **€ effect basis.** The swap effect is one year of net price (−€23,457.60); the change in total ACV is −€70,378.46 over three years. Which do Lars and Mia see?
3. **Keep or remove for R6.** One issue has two answers. Return both as cards, or only the "keep" card plus a chat-triggered removal?
4. **Swaps that change licence model** (Perpetual → Subscription on BOM-00143) change revenue recognition. Does Finance need to see these?
5. **Successor discount above the new ceiling** (`Q-2025-00006`: 45% at LEP versus a 35% ceiling) triggers Deal checker's R10 next. Tell Lars up front?
