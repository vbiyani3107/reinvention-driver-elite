# Contract agent (`contract`)

Status: draft for pod review · Phase: after day 180 (stub in Phase 1) · Owns: materiality rules N1, D1–D4, F1–F5 (proposed, see section 6)

## 1. Summary

| | |
|---|---|
| Name | Contract agent |
| Code key | `contract` |
| Foundry agent name | `nexlara-contract` |
| Phase | After day 180. In Phase 1 it is a stub in `prototype/backend/app/agents_local/` that returns "not in this phase". |
| Job | Build the contract package from the approved quote, and when a change arrives after approval or after signature, work out exactly what changed against the approved version and classify it, with fixed rules, as **no re-approval**, **delta approval by the same approver**, or **full re-approval**. |

**Not responsible for:** deciding whether a change is acceptable (the approver decides; DoA is human), picking the approver or tier (Routing), judging T&C or MCCA wording (T&C agent, rules R8/R9), sending anything to the customer or booking the deal (the AE does, through the orchestrator's confirm gate), and signing (the customer's, through DocuSign).

## 2. Process coverage

| Block (lane) | What the agent does | Pain point |
|---|---|---|
| 11 Contract & close (AE) | Builds the contract package from the approved CPQ quote; checks the package still matches the approved version before it goes out; prepares the booking | P11 |
| Customer signs (Customer) | Hand-off only: prepares the DocuSign envelope; the signing stays the customer's | P11 |
| Post-approval or post-signature change | Computes the delta, runs only the affected rules, classifies materiality, hands the result to Routing via the orchestrator | P11 (and P9 for the same idea before signature) |

**Today:** any change to a signed contract triggers full re-approval (brief, step 11). The playbook puts it as "fixing one spelling mistake in a contract and having the whole board re-sign it". The brief also notes upsell and cross-sell deals "often trigger re-approval of existing contracts".

**KPIs it moves** (from `kpi_benchmarks.csv`; the data has no post-signature change events, so the contract share of each number is not measurable today):

| KPI | Current → target | How this agent helps |
|---|---|---|
| Median re-submissions per quote | 1.8 → 0.5 | Small changes stop counting as a full re-submission |
| Approvals per quote revision | 1.47 (mean, data) → 1.0 suggested | Delta approval is one action by one approver |
| Quote-to-approval cycle time | 9.2 → 4.0 days | No 9–10 day restart for an admin change |
| New measure (proposed) | Share of post-approval changes sent to full re-approval: 100% by policy today → target agreed with Mia | Directly measures P11 |

## 3. Users and triggers

| Who | How they meet the agent |
|---|---|
| Lars (AE, `AE-009` in the demo; any AE on their own deals) | "Generate the contract for Aarau Digital", "the customer wants a new billing address", "they asked for 12% on the AI unit, do I need re-approval?" |
| Mia (GCF, approver) | Receives only delta approvals: the changed lines, the € effect, and the rules that were re-run; never the whole deal again |
| Priya (VP Commercial Finance) | Owns the materiality thresholds and the ASC 606 view of contract changes (versioned rule set, Phase 3 screen) |
| Customer | Receives the package and signs; never talks to the agent |

**Workflows.** W1–W6 stop at approval, so this agent needs a new workflow, proposed as **W12 Contract and change** (name for the pod to agree): W12a Generate and send (after approval), W12b Assess a change (after approval or after signature), W12c Book the deal. Channels: deal detail page (new Contract tab) and the Deal Assistant chat (Teams in the target state).

## 4. Contract

**Input**

```json
{
  "mode": "generate | assess_change | prepare_booking",
  "quote_id": "string",
  "baseline_version": "int: the approved version",
  "stage": "approved_unsent | sent | signed",
  "requested_by": "string: AE id, must own the opportunity",
  "changes": [{"field": "string", "bom_id": "string|null", "from": "any", "to": "any",
               "source": "customer_redline | ae | system"}],
  "rule_set_version": "string"
}
```

**Output**

```json
{
  "quote_id": "string", "baseline_version": "int", "proposed_version": "int|null",
  "package": "object|null: parties, term, currency, licence model, lines, T&C type (generate mode)",
  "delta": [{"field": "string", "bom_id": "string|null", "from": "any", "to": "any",
             "eur_per_year": "number|null", "eur_over_term": "number|null"}],
  "materiality": "none | delta | full | unclear",
  "triggered": ["string: materiality rule ids, e.g. D1"],
  "rules_rerun": [{"rule": "string", "at_approval": "green|amber|red", "now": "green|amber|red"}],
  "pre_existing": ["string: rules already red at approval and no worse now"],
  "route_hint": {"same_approver": "string|null", "scope": ["string: what the approver must see"]},
  "explanation": "string (Explainer skill)",
  "needs_confirmation": ["send_to_customer | create_version | book_deal"],
  "rule_set_version": "string", "confidence": "number|null: only for LLM-parsed changes"
}
```

**Worked example (real baseline, synthetic change).** `Q-2025-00058`, Aarau Digital AG (`OPP-2025-00048`, Upsell, DACH, Corporate, AE `AE-017`), version 1, Approved by `APPR-007`, EUR, Subscription+Overage, Standard T&C, term 2025-07-02 to 2027-07-01, header ACV €121,977, TCV €248,091, zero DHI flags. After approval the customer asks for 12% discount on `BOM-00245` `NX-AI-DOC-USR` (5,000 users, list €16, LEP €10.40, today 9.31% → net €14.5101; catalogue ceiling 15%).

```json
{"mode": "assess_change", "quote_id": "Q-2025-00058", "baseline_version": 1, "stage": "sent",
 "requested_by": "AE-017", "rule_set_version": "v1",
 "changes": [{"field": "discount_pct", "bom_id": "BOM-00245", "from": 9.31, "to": 12.0, "source": "customer_redline"}]}
```

```json
{"quote_id": "Q-2025-00058", "baseline_version": 1, "proposed_version": 2,
 "delta": [{"field": "net_price_per_unit_eur", "bom_id": "BOM-00245", "from": 14.5101, "to": 14.08,
            "eur_per_year": -2150.50, "eur_over_term": -4301.00}],
 "materiality": "delta", "triggered": ["D1", "D2"],
 "rules_rerun": [{"rule": "R4", "at_approval": "green", "now": "green"},
                 {"rule": "R10", "at_approval": "green", "now": "green"}],
 "pre_existing": ["R3"],
 "route_hint": {"same_approver": "APPR-007", "scope": ["BOM-00245 discount 9.31% → 12%", "€ −2,150.50 a year"]},
 "explanation": "The customer wants 12% off the AI Document Intelligence line instead of 9.31%. That lowers the deal by €2,150.50 a year (about 1.8% of the €121,977 ACV). The price stays above the floor and under the 15% discount limit, so only APPR-007 needs to look again, and only at this line.",
 "needs_confirmation": ["create_version"], "rule_set_version": "v1", "confidence": 0.9}
```

`R3` is listed as pre-existing because the line data already gives Year 1 at about 31% (€79,140 of €253,845) on the approved version; the change does not make it worse, so it does not drive the result (see section 12).

## 5. Tools and data

| Tool | R/W | Use |
|---|---|---|
| `rules.check(quote_id, only=[...])` | Read | Re-runs only the rules the changed fields touch (map below). Never decides; reports. |
| `rules.materiality(baseline, proposed)` | Read | New deterministic function holding M-rules N1, D1–D4, F1–F5 and their thresholds, in the same versioned rule-set file |
| `explain(kind="contract_change", data)` | Read | Plain-language text; template fallback |
| Deal store | Read | `quote_header`: quote_id, opp_id, quote_version, quote_status, contract_start_date, contract_end_date, total_acv_eur, total_tcv_eur, currency, license_model, mcca_status, t_and_c_type, approval_date, first_approver_id. `bom_line_items`: bom_id, sku_id, quantity, net_price_per_unit_eur, discount_pct, lep_per_unit_eur, year1_acv_eur, total_acv_eur, license_model, ssp_documented. `sku_catalogue`: lep_eur, standard_discount_ceiling_pct, pre_approved_discount_band_pct, ssp_published_eur. `approval_events`: last Approved event and actor_id. `opportunity_pipeline`: account_name, sales_rep_id (ownership), deal_motion. |
| CPQ mock: create quote version | Write via orchestrator | New version (e.g. v2) holding the change; baseline never edited |
| Contract document mock | Write via orchestrator | Renders the package from the approved version |
| DocuSign mock (new adapter) | Write via orchestrator | Sends the envelope; needs the AE's token |
| CRM mock: book deal | Write via orchestrator | Sets the opportunity to Closed Won with the signed version; needs the AE's token |

**Field → rules re-run:** price, discount → R4, R10 (and R5 on Consumption/Subscription+Overage lines); quantity → R4, R5, R3; dates or term → R1, R3; SKU added or swapped → R4, R5, R6, R7, R10; licence model → R5 and full; T&C or MCCA → R8, R9 (T&C agent). Non-commercial fields → none.

## 6. Behaviour

1. **Check the caller.** `requested_by` must own the opportunity (`sales_rep_id`); otherwise refuse.
2. **Load the baseline**: the version with `quote_status = Approved` and its last Approved event. If there is none, stop: "this quote is not approved yet; use W4".
3. **Generate mode.** Build the package from the baseline only. Before it can be sent, run R8 and R9 on the baseline: a quote approved with MCCA Fallback but MCCA not Signed is held with an "AE must provide" task. Store a fingerprint of the approved lines so any later difference is caught.
4. **Assess mode.** Normalise each change (LLM may parse a pasted redline; the AE confirms the parsed list before step 5). Compute the delta line by line and its € effect per year and over the term, in EUR.
5. Re-run only the mapped rules on the proposed version; compare each result with the result at approval.
6. Apply the materiality rules below; the **highest class wins** (full > delta > none). A field not on any list gives `delta`, never `none`.
7. Return the result. The orchestrator passes it to Routing, which confirms the approver (OOO → Super Approver, as in spec 5.4) or the full tier chain.

**Materiality rules (candidates; every threshold is an ASSUMPTION for the pod, Mia and Priya to agree; none is in the brief or data):**

| Id | Condition | Class |
|---|---|---|
| N1 | Only non-commercial fields change: customer contact, signer name or email, billing address for the same legal entity, PO number, invoice email | none (logged, shown in Mia's audit feed) |
| D1 | A line discount rises by **≤ 5 points** (assumption), stays ≤ `standard_discount_ceiling_pct` and net price ≥ LEP | delta |
| D2 | ACV or TCV falls by **≤ 5%** (assumption) of the approved value | delta |
| D3 | Start date moves by **≤ 30 days** (assumption) with the term length unchanged | delta |
| D4 | Quantity changes at the same net price, or a line is removed, with no rule worse than at approval | delta |
| F1 | ACV crosses a routing or DoA line: the €250k auto-approval limit (spec 5.4), the board threshold (still open, spec 10.2) or a tier limit | full, every tier that line calls for (playbook C1) |
| F2 | Any re-run rule is worse than at approval (green → amber/red, amber → red) | full |
| F3 | T&C type, clause or MCCA status changes | full; R8/R9 go to the T&C agent |
| F4 | Licence model changes on any line, a new SKU is added, the term length changes, or the legal entity changes | full (ASC 606 contract modification, brief C4/C5) |
| F5 | ACV or TCV falls by > 5%, or a discount rises by > 5 points | full |

**After signature:** the same classes apply, but every change, even N1, also needs a customer-signed amendment. The agent prepares it; the AE sends it.

**LLM versus deterministic.** The LLM only turns a customer email or redline into a change list (with a confidence, confirmed by the AE) and phrases the explanation. The delta, the € effect, the rule re-runs and the materiality class are code. The LLM never sets or overrides `materiality`.

## 7. Instructions sketch

- **Role:** you prepare contracts from approved quotes and explain what a requested change means for approval.
- **Must:** use only the approved version as the baseline; call `rules.materiality` and `rules.check` and report their results as given; show every € figure in EUR with the line it comes from; say plainly which approver must look and at what; ask one clarifying question when a change is vague ("better terms") instead of guessing.
- **Must not:** decide that a change is acceptable; downgrade a class the tool returned; send, sign, or book; give legal views on clause wording; read or act on another AE's deals.
- **Output format:** the JSON in section 4, plus a short chat card: what changed, € effect, result (none / same approver / full), and the next button (Create version, Send, Book).

## 8. Guardrails and human-in-the-loop

Inherited: agent proposes, a person confirms; the workflow decides who goes next; guardrails, DoA, ownership and the audit log live in the orchestrator; every result records the rule-set version.

Agent-specific:
- **Three confirm points, all the AE's:** create the new version, send the package (email or DocuSign), book the deal. No token, no write.
- **Send check:** the orchestrator refuses to send if the package fingerprint differs from the approved (or newly re-approved) version.
- **"None" is narrow.** Only N1 fields; the persona research lists "deciding a change is immaterial on the approver's behalf" as something an agent must not do, so N1 is a list the approvers agree in advance, and each N1 change is still visible to them.
- **Baseline is immutable.** Historical rows are never edited; changes create a new version, as CPQ does.
- **Audit:** each result logs what changed and which approvals it kept or reopened (playbook C3), so an auditor can see why an approver did not look again.
- **Comp flag (brief C7):** booking timing shifts when re-approvals shrink; flag it, don't assume it away.

## 9. Failure and fallback

| Failure | Behaviour |
|---|---|
| Foundry unreachable | `LocalGateway` runs the local stand-in: same rules, template text |
| No LLM | Basic mode: the AE enters changes in a form (field, line, new value); classification is unchanged because it never used the LLM |
| Parsed change has low confidence or is vague | `materiality: "unclear"`, one clarifying question; never guesses a class |
| Currency on the quote is not EUR (e.g. USD) while the columns are `_eur` | Show the € effect with a "currency to confirm" note and classify as at least `delta` |
| Baseline or approval event missing | Stop and tell the AE; fall back to today's process (full re-approval in D365) |
| DocuSign or CRM mock fails | Roll back, clear message, audit the failure |
| Phase 1 stub | Returns `{"status": "not_in_phase_1", "explanation": "Contract changes follow today's process: full re-approval in D365."}` |

## 10. Evaluation

Changes are synthetic (the data has no post-approval changes); baselines are real rows. Each scenario is also an item in the Foundry evaluation set (input, expected `materiality`, `triggered`, `rules_rerun`).

| # | Baseline | Change | Expected |
|---|---|---|---|
| E1 | `Q-2025-00058` | New billing address, same entity | none (N1); no rules re-run; amendment note if stage = signed |
| E2 | `Q-2025-00058` | `BOM-00245` discount 9.31% → 12% | delta (D1, D2); same approver `APPR-007`; €−2,150.50 a year |
| E3 | `Q-2025-00058` | `BOM-00245` discount → 16% (net €13.44, above LEP €10.40) | full (F2: R10 above the 15% ceiling) |
| E4 | `Q-2025-00058` | `BOM-00242` `NX-ERP-SC-TNT` quantity change | delta (D4); R3, R4, R5 re-run; R3 reported as pre-existing (Year 1 about 31% already at approval) |
| E5 | `Q-2025-00066` (Vancouver Innovations, €136,092, `APPR-009`) | `BOM-00272` `NX-SUP-ENT` Subscription → Perpetual | full (F4) |
| E6 | `Q-2025-00066` | Term extended from 1 to 2 years | full (F4, term length) |
| E7 | `Q-2025-00067` (Rochester Optics, Standard T&C) | Customer adds a non-standard liability clause | full (F3), task for T&C agent / Legal |
| E8 | `Q-2025-00021` (Lisbon Digital, MCCA Fallback, MCCA Not Signed, USD) | Generate | package held: R8 red, "AE must provide"; currency note |
| E9 | `Q-2025-00058` as `AE-009` | Any | refused: not the owner |
| E10 | `Q-2025-00058` | "Customer wants better terms" | unclear; one clarifying question |
| E11 | All of the above with no LLM | Form input | same classes as with the LLM |

**Acceptance:** 100% of classes match the expected table; the LLM never changes a class; no send or booking without a token; every result carries the rule-set version and the kept/reopened approvals.

## 11. Roadmap

| Phase | Scope |
|---|---|
| Phase 1 | Stub only; audit entry shape agreed; W12 named |
| Next 90 days | Same delta engine used by Routing for resubmission (P9, "re-approve only what changed"); materiality thresholds agreed with Mia and Priya |
| After day 180 | Full agent: package, DocuSign mock, change assessment, booking; then the "approved envelope" (approver approves a price and term range; changes inside it need no re-approval) |

## 12. Open questions for the pod

1. **Thresholds.** Are 5 points, 5% and 30 days the right D-limits? Mia (which changes are material) and Priya (audit evidence) must agree; until then they are assumptions.
2. **ASC 606.** Does Priya treat every post-signature price change as a contract modification that needs full review, or only some?
3. **N1 list.** Is "no re-approval" allowed at all, given the persona must-not, or should N1 still be a one-click acknowledgement by the approver?
4. **Timing.** The playbook puts "re-approve only what changed" and the approved envelope in the next 90 days; the agent table puts this agent after day 180. Which wins?
5. **Rule ownership.** The README rule table has no row for materiality rules; add the N, D and F rules with Contract as owner and Routing as consumer?
6. **Pre-existing red rules.** `Q-2025-00058` was approved with Year 1 at about 31% by line data and a 30.65% discount over a 30% ceiling, with zero flags. Should the agent ignore pre-existing issues (as proposed) or force full re-approval the first time they are seen?
