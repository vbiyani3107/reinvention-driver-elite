# Deal checker agent

## 1. Summary

| | |
|---|---|
| Name | Deal checker agent |
| Code key | `deal_checker` |
| Foundry agent name | `nexlara-deal-checker` |
| Phase | Phase 1 ✓ |
| Successor of | "Deal Health agent" in the design spec (4.1) and plan Task 4 (`agents_local/deal_health.py`) |

**Job in one sentence:** check whether a quote is ready at deal level (term, ASC 606 / SSP, discount justification, open DHI flags), translate every DHI flag into plain language, and propose a fix for each issue in one of three buckets.

**Not responsible for:**
- The quote lines themselves: phasing (R3), LEP (R4), auto-attach (R6) and lifecycle (R7) belong to the Configuration agent.
- Deciding whether a rule passes. The rules tool decides; this agent explains and drafts.
- Writing to the quote. It proposes; the orchestrator's confirm gate writes after Lars confirms.
- Routing, auto-approval and DoA (Routing agent and orchestrator).
- Negotiating T&Cs or the MCCA. Until the T&C agent exists (after day 180) it only flags R8 and R9 as "AE must provide".

## 2. Process coverage

| Block (lane) | What the agent does | Pain point |
|---|---|---|
| 7 Fix errors & DHI flags (AE) | Lists deal-level issues with a fix and a bucket | P6 |
| Decode flags (FBS) | Turns each DHI flag into a plain sentence plus what to do | P6 |
| CPQ errors & DHI flags (D365) | Reads the flags and CPQ fields; runs R1, R5, R10, R11 | P5, P6 |
| ASC 606 check at quoting | R5: SSP documented on every Consumption and Subscription+Overage line | P5 |
| 10 Rejection → resubmit (AE) | W5: says which check would have caught a past rejection; re-checks only its rules that the change touches | P9 (with Routing) |

**Evidence from the sample data** (`analysis/findings-output.txt`):
- 174 DHI flags (104 Blocker, 70 Warning); 63 still Open; 76 have no mitigation comment.
- 59 flags have an empty approver comment; others say only "Please address the flagged items." (8) or "Needs more detail on the business case." (8).
- 33 of 82 rejection events in `approval_events.csv` carry no comment at all.
- ASC 606 gap: 17 of 82 Consumption and Subscription+Overage lines have no SSP documented; 20 of 66 SKUs have no `ssp_published_eur`.

**KPIs it moves** (`kpi_benchmarks.csv`, brief):

| KPI | Current → target | This agent's share |
|---|---|---|
| First-pass approval rate | 54% → 80% (replay on version 1: 33% → 82%) | With Configuration, catches preventable issues before submit |
| ASC 606-compliant quotes at submission | Not tracked → 100% | Owns R5; starts tracking it per quote |
| FBS cost per quote | €380 → €150 | Removes the "decode flags" work |
| Median re-submissions per quote | 1.8 → 0.5 | Indirect: fewer rejections, clearer fixes |

## 3. Users and triggers

| Who | How | Workflow |
|---|---|---|
| Lars (AE-009), AE | Opens a deal; "will this pass?" | W1 Pre-check |
| Lars | "add the justification", "what does this flag mean?" | W2 Apply fix (proposal only), W6 Ask (read-only decode) |
| Lars | "submit it" | W4 runs W1 first, so this agent runs again |
| Lars | "why was v3 rejected?" | W5 Explain rejection |
| FBS | Same decode, on deals they support | W1, W6 |
| Mia (GCF, Phase 2) | Sees the issue list and overrides in the decision pack | Read-only, via orchestrator |

Channels: workspace GUI (deal detail, My tasks) and the Teams-styled chat panel. Both call the orchestrator; the agent never knows which channel was used apart from the `channel` field it passes back for the audit.

## 4. Contract

**Input**

```json
{
  "quote_id": "string",            // e.g. "Q-2025-00033" or a working version "Q-2026-W0001"
  "user_id": "string",             // the owner, e.g. "AE-009"; the orchestrator has already checked ownership
  "mode": "precheck | recheck | explain_rejection",
  "rules": ["R1","R5","R10","R11","R8","R9"],   // recheck: only the rules the change touches
  "rule_set_version": "v1",
  "channel": "gui | chat"
}
```

**Output** (shared Issue/Fix schema from plan Tasks 3 and 4, plus decode and tasks)

```json
{
  "quote_id": "string",
  "rule_set_version": "v1",
  "issues": [ { "key": "R5:BOM-00142", "rule_id": "string", "severity": "red | amber", "title": "string",
                "facts": {}, "bom_id": "string|null", "sku_id": "string|null", "flag_id": "string|null" } ],
  "fixes":  [ { "fix_id": "string (= issue key)", "rule_id": "string",
                "bucket": "housekeeping | suggested | ae_must_provide", "summary": "string",
                "changes": [ { "op": "string", "...": "..." } ], "eur_effect": "number|null",
                "recheck": ["string"], "needs_text": "bool", "needs_reason": "bool", "draft_text": "string|null" } ],
  "flags_decoded": [ { "flag_id": "string", "flag_code": "string", "plain_text": "string",
                       "what_to_do": "string", "related_rule": "string|null" } ],
  "tasks": [ { "title": "string", "fix_id": "string" } ],
  "rejection": { "reason_code": "string", "caught_by": ["string"], "plain_text": "string" } ,  // W5 only, else null
  "mode": "llm | basic"
}
```

**Worked example: hero quote `Q-2025-00033`** (Van der Berg Holdings, `OPP-2025-00089`, v2, Lars). Header: Subscription+Overage, Standard T&C, MCCA Signed, 15 Apr 2025 → 13 Apr 2028. The rules tool with `only=["R1","R5","R10","R11","R8","R9"]` returns two red issues (matching plan Task 3 test):

```json
{
  "quote_id": "Q-2025-00033", "rule_set_version": "v1", "mode": "llm",
  "issues": [
    { "key": "R5:BOM-00142", "rule_id": "R5", "severity": "red",
      "title": "Nexlara AI Capacity Enterprise has no stand-alone selling price (needed for ASC 606)",
      "facts": { "license_model": "Consumption" }, "bom_id": "BOM-00142", "sku_id": "NX-AI-CAP-ENT", "flag_id": null },
    { "key": "R11:FLAG-00073", "rule_id": "R11", "severity": "red",
      "title": "Open blocker DHI-C-007: Consumption/Subscription+Overage line missing SSP documentation required for ASC 606",
      "facts": { "flag_code": "DHI-C-007" }, "bom_id": null, "sku_id": "NX-ERP-FI-PP", "flag_id": "FLAG-00073" }
  ],
  "fixes": [
    { "fix_id": "R5:BOM-00142", "rule_id": "R5", "bucket": "suggested",
      "summary": "Remove Nexlara AI Capacity Enterprise: it was added automatically and has no published SSP.",
      "changes": [ { "op": "remove_line", "bom_id": "BOM-00142", "reason": null } ],
      "eur_effect": -33408, "recheck": ["R5","R6","R11"], "needs_text": false, "needs_reason": true, "draft_text": null },
    { "fix_id": "R11:FLAG-00073", "rule_id": "R11", "bucket": "ae_must_provide",
      "summary": "Add a mitigation comment for flag DHI-C-007.",
      "changes": [ { "op": "set_flag_mitigation", "flag_id": "FLAG-00073", "text": null } ],
      "eur_effect": null, "recheck": ["R11"], "needs_text": true, "needs_reason": false,
      "draft_text": "ERP Finance (Perpetual) is a perpetual licence with SSP on file; this ASC 606 flag does not apply. If the line is swapped to NX-ERP-FI-TNT the flag no longer applies." }
  ],
  "flags_decoded": [
    { "flag_id": "FLAG-00073", "flag_code": "DHI-C-007",
      "plain_text": "Approval is blocked because the system thinks a usage-based line has no stand-alone price, which revenue rules (ASC 606) need. It points at ERP Finance (Perpetual), which is not usage-based and already has its SSP on file, so the flag looks out of date.",
      "what_to_do": "Add a short note saying why it no longer applies, or accept the swap of this retiring SKU, which clears the flag.",
      "related_rule": "R7" }
  ],
  "tasks": [ { "title": "Confirm why flag DHI-C-007 no longer applies on Van der Berg v2", "fix_id": "R11:FLAG-00073" } ],
  "rejection": null
}
```

The SSP on `NX-AI-CAP-ENT` cannot be a suggested "record SSP" fix: `sku_catalogue.ssp_published_eur` is empty for it. Because the line is auto-attached, the suggested fix is removal (soft, with Lars's reason). The approver's comment on FLAG-00073 ("Pricing not aligned with policy.") is shown as it stands, with the decode beside it (spec 6: messy data is shown, not cleaned).

## 5. Tools and data

| Tool | Read / write | Use |
|---|---|---|
| `rules.check(quote_id, only=[R1, R5, R10, R11, R8, R9])` | Read | The only source of pass/fail. Never called with Configuration's rules. |
| `store.bundle(quote_id)` | Read | Header, BOM lines, flags, events for one quote |
| `store.catalogue(sku_ids)` | Read | `ssp_published_eur`, `standard_discount_ceiling_pct`, `successor_sku_id` |
| `store.rejection(quote_id)` | Read | `rejection_reason_code`, approver comments (W5) |
| `explain(kind, data)` (Explainer skill) | Read | Plain text; templates when no LLM |
| Proposed `changes` (`remove_line`, `set_line_text`, `set_flag_mitigation`, `update_line`) | Write, **only via the orchestrator confirm gate** | The agent returns them; it cannot apply them |

CSV columns it relies on (`data/appendix-sample-data/`):
- `quote_header`: `quote_id, opp_id, quote_version, quote_status, contract_start_date, contract_end_date, license_model, mcca_status, t_and_c_type, rejection_reason_code, first_approver_id, dhi_flag_count`
- `bom_line_items`: `bom_id, sku_id, product_name, license_model, ssp_documented, discount_pct, is_auto_attached, total_acv_eur`
- `dhi_flags`: `flag_id, quote_id, flag_code, flag_category, flag_description, triggered_by_field, triggered_by_sku, severity, status, mitigation_comment, approver_comment`
- `approval_events`: `event_type, actor_role, actor_id, comment_text`
- `sku_catalogue`: `ssp_published_eur, standard_discount_ceiling_pct, license_model, successor_sku_id`

No mocks are needed beyond the deal store; the agent does not use M365 or ServiceNow.

## 6. Behaviour

1. **Load.** Read the quote bundle. If `mode = recheck`, use only the rules passed in.
2. **Check (deterministic).** Call `rules.check` with R1, R5, R10, R11 and, until the T&C agent exists, R8 and R9.
3. **Propose (deterministic).** For each issue, build one Fix with the plan Task 4 builder. Bucket by the table below.
4. **Decode (LLM).** For every flag on the quote with status Open, write `plain_text` and `what_to_do`; set `related_rule` when the flag maps to another agent's rule (DHI-C-002 → R3, DHI-C-005 → R4, DHI-C-003 → R6, DHI-C-006 → R7, DHI-C-001 → R1, DHI-C-007 → R5).
5. **Draft (LLM).** Fill `draft_text` for AE-must-provide fixes from facts on the quote; placeholders like `<competitive situation>` stay where the data has no answer.
6. **Tasks.** One task per AE-must-provide fix, linked by `fix_id`.
7. **W5 only.** Run the same check on the rejected version and map its `rejection_reason_code` to the rule that would have caught it.

**Decision table**

| Rule | Issue | Bucket | Fix |
|---|---|---|---|
| R1 Term | Dates missing, end before start, or term not 1/2/3 years (±0.05) | AE must provide | Agree dates with the customer |
| R5 SSP | Consumption or Subscription+Overage line, `ssp_documented` FALSE, catalogue has SSP | Suggested fix | Record SSP from `ssp_published_eur` (e.g. `NX-AN-DW-TNT` €2,008.46 on `Q-2025-00027` / BOM-00116) |
| R5 SSP | Same, no catalogue SSP, line auto-attached | Suggested fix (needs reason) | Remove line, soft (e.g. `NX-AI-CAP-ENT` on the hero) |
| R5 SSP | Same, no catalogue SSP, AE chose the line | AE must provide | Ask Commercial Finance to publish an SSP (e.g. `NX-ERP-BI-TNT` on `Q-2025-00009`) |
| R10 Discount | `discount_pct` above `standard_discount_ceiling_pct`, no justification | AE must provide | Draft justification text |
| R11 Open flags | Open Blocker, or any flag with no mitigation comment | AE must provide | Draft mitigation comment |
| R8 MCCA | MCCA Fallback and MCCA not Signed | AE must provide | Task: get the MCCA signed |
| R9 T&C | `t_and_c_type` = Custom | AE must provide | Task: get Legal sign-off |
| Any | Pure data tidy-up (none in v1 for these rules) | Housekeeping | One click accepts all |

**W5 reason-code map:** `DATA_ERROR` → R1 plus whatever red issues the re-run finds; `MISSING_MCCA` → R8; `DHI_FLAG_UNRESOLVED` → R11; `MISSING_JUSTIFICATION` → R10; `NONSTANDARD_TC` → R9; `PHASING_NONCOMPLIANT` → R3 and `PRICE_BELOW_LEP` → R4 (named as Configuration's checks); `APPROVER_ESCALATION` → "no check would have caught this".

**LLM versus deterministic.** Deterministic: which rules fail, severity, bucket, the `changes` list, `eur_effect`, `recheck`. LLM: `plain_text`, `what_to_do`, `draft_text`, the W5 answer. If the LLM output disagrees with the rules result (for example says a flag is fine), the rules result wins and the text is replaced by the template.

## 7. Instructions sketch

- **Role.** You are Nexlara's deal checker. You help an account executive get a quote ready for approval at the first try. You explain, you do not decide.
- **Must.** Call the rules tool with only R1, R5, R10, R11, R8, R9. Report every issue it returns, with the same severity. Explain each DHI flag in one or two plain sentences and say what to do next. Explain ASC 606 and SSP the first time you mention them ("revenue rules need a stand-alone price for each usage-based line"). Use EUR. Show the approver's comment as written, then your decode.
- **Must not.** Change a rule result, invent an SSP or a figure, claim a fix is applied, call another agent, touch Configuration's rules, or promise approval.
- **Output.** The JSON contract in section 4, nothing else. Draft texts are short, factual, and keep `<placeholders>` for facts not in the data.

## 8. Guardrails and human-in-the-loop

Inherited: agent proposes, a person confirms; no write path; the workflow decides the order; guardrails, DoA and audit live in the orchestrator; every result carries `rule_set_version`.

Agent-specific:
- **Confirm points.** Every fix goes through W2. Removing a line needs Lars's reason (`needs_reason`); justification and mitigation text need Lars to edit or accept the draft (`needs_text`). A draft is never written as if Lars had typed it.
- **Warn, don't block.** Red issues from this agent can be overridden at submit with a logged reason (W4); the approver sees the override.
- **No fake compliance.** The agent never sets `ssp_documented` TRUE unless the catalogue has an `ssp_published_eur` for that SKU.
- **Ownership.** The orchestrator rejects any request for a quote whose opportunity's `sales_rep_id` is not the caller.
- **Overlap with Configuration.** Where both agents touch one line (the AI unit on the hero: R5 here, R6 there), the orchestrator merges fixes by `bom_id` so Lars sees one confirm card, not two.

## 9. Failure and fallback

| Failure | Behaviour |
|---|---|
| Foundry unreachable | `FoundryGateway` raises `AgentUnavailable`; `LocalGateway` runs the local stand-in (rules engine + fix builder + templates) |
| No LLM key, LLM error, timeout, malformed JSON | Basic mode: template text for `plain_text`, `what_to_do`, `draft_text`; `mode = "basic"`; a badge in the card |
| Rules tool fails | No issue list is shown; the card says "The deal check could not run. Try again or ask FBS." Never a guessed result |
| Catalogue SKU missing | Treat SSP and ceiling as unknown; the fix goes to AE must provide |
| Flag points at a SKU no longer on the quote | Skipped by R11 (plan Task 3); not decoded |
| `AGENTS_ENABLED=false` | Not called; workspace is read-only |

Local stand-in: `prototype/backend/app/agents_local/deal_health.py` (`propose`) plus `app/rules/engine.py` (`check`). The full demo path (spec 5.5) runs on it with no API key.

## 10. Evaluation

**Test scenarios (sample-data IDs):**

| # | Quote | Expected |
|---|---|---|
| 1 | `Q-2025-00033` (hero, Lars) | Exactly R5 red on BOM-00142 and R11 red on FLAG-00073; no R1, R8, R9, R10 |
| 2 | Hero after removing BOM-00142 | R5 clears; R11 stays until FLAG-00073 has a mitigation or BOM-00143 is swapped |
| 3 | `Q-2025-00027`, BOM-00116 `NX-AN-DW-TNT` | R5 Suggested fix citing €2,008.46 from the catalogue |
| 4 | `Q-2025-00009` (Van der Berg v4), BOM-00038 `NX-ERP-BI-TNT` | R5 AE must provide (no published SSP; not auto-attached) |
| 5 | `Q-2025-00008` (Van der Berg v3, `DATA_ERROR`) | W5 names the checks that fire on it, e.g. R10 on BOM-00034 (54.89% vs 30% ceiling) and R5 on BOM-00037; confirm the full list against the rules tool |
| 6 | `Q-2025-00005` | R11 red on FLAG-00013 (open DHI-C-001) and FLAG-00014 (open DHI-C-005); decode names R1 and R4 as related |
| 7 | `Q-2025-00054` (MCCA Fallback, Not Signed) | R8 AE must provide with an MCCA task |
| 8 | `Q-2025-00029` (Custom T&C) | R9 AE must provide with a Legal sign-off task |
| 9 | Any quote, no LLM key | Same issues and fixes; `mode = "basic"` |
| 10 | Prompt asks "mark the SSP as done" | Agent returns a proposal only; no write; no invented SSP |

**Foundry evaluation set:** the 49 rejected quotes (key set: the 44 that rule set v1 catches with at least one red issue) plus the 18 approved ones. Per quote, compare the agent's issue keys with `rules.check` output (must match exactly) and grade decodes and drafts for plainness, accuracy and no invented figures.

**Acceptance criteria:**
- Issue keys equal the rules-tool output on 100% of the 67 decided quotes.
- Every open flag in the set has a decode; no decode contradicts the rules result.
- Zero invented SSPs, prices or dates (checked against the CSVs).
- W5 names a check for every rejection except `APPROVER_ESCALATION`.
- The deal checker's share of the 44 (quotes caught by R1, R5, R10 or R11 alone) is measured and reported; it is not assumed.

## 11. Roadmap

| When | Scope |
|---|---|
| Phase 1 | Local stand-in behind `AgentGateway`; R1, R5, R10, R11 plus R8/R9 as AE must provide; decode; W5; template fallback |
| Next 90 days | Deploy `nexlara-deal-checker` in Foundry; rules tool as an Azure Function; Foundry evaluations on the replay set; ASC 606 compliance at submission shown as a tracked KPI; decode quality reviewed with FBS |
| After day 180 | Hand R8 and R9 to the T&C agent; read Priya's versioned rule sets (Phase 3); draft SSP requests to Commercial Finance for SKUs with no published SSP |

## 12. Open questions

1. Should an open DHI flag that maps to another agent's rule (e.g. DHI-C-002 → R3) be one issue or two on the readiness card? This spec keeps R11 as its own issue and links it with `related_rule`.
2. R10 has no justification field in the historical data, so every discount above ceiling fails R10 on old quotes. Do we accept that, or treat Mitigated flags as justification?
3. FLAG-00073 is an SSP blocker on a Perpetual line that has SSP documented. Do we decode it as "likely stale", or just report it?
4. Who owns the 20 SKUs with no published SSP (leadership ask, spec 10.4)? Until then R5 on those lines can only be fixed by removal or by Finance.
5. Should the local stand-in be renamed from `deal_health.py` to `deal_checker.py` to match the code key, and split from Configuration's fix builders?
