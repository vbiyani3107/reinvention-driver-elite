# Routing agent

## 1. Summary

| | |
|---|---|
| Name | Routing agent |
| Code key | `routing` |
| Foundry agent name | `nexlara-routing` |
| Phase | Phase 1: auto-approve check and DoA routing. Next 90 days: the full agent (change-aware resubmission, live status in Teams, quarter-end prioritisation) |
| Local stand-in | `prototype/backend/app/agents_local/routing.py` (plan Task 5) |

**Job in one sentence:** for a quote that is about to be submitted, recommend one of two routes: approve it automatically because it is inside policy, or send it to the right people in the Delegation of Authority (DoA) chain. In both cases it says why and how long the seller should expect to wait.

**Not responsible for:**
- **The approval decision.** The DoA "Approved?" step stays human. The agent never approves on a person's behalf. An auto-approval is a *recommendation* that the orchestrator's guardrail checks before anything is written.
- **Running policy rules.** R1 to R11 belong to the Configuration and Deal checker agents (README, rule ownership). Routing reads their results and does not re-decide them.
- **Writing.** It has no write path. The orchestrator sets the quote status, sends the notification and records the audit entry.
- **Summarising the deal for the approver.** The Approver assistant does that (next 90 days).

## 2. Process coverage

| Block on the as-is map | What changes |
|---|---|
| 8 Submit for approval (AE) | One "Submit" click or "submit it" in chat. The route and the reasons come back straight away |
| Submission support (FBS) | The route explanation and the seller's override note are drafted by the Explainer skill, so FBS is not needed to package a standard deal |
| Email notification (D365) | Phase 1: a mock M365 mail to the approver plus a status card for Lars. Next 90: live status in Teams |
| Auto-approval | Deals inside policy are approved within policy, with the reason logged |
| 10 Rejection → resubmit (AE) | Next 90: re-check and re-route only what changed (with the Deal checker) |
| Quarter-end congestion (Approvers) | A condition, not a step. Next 90: prioritise by close date and balance load across approvers |

**Pain points:** P7 approval black box · P9 any change restarts every check (median 1.8 cycles) · P10 quarter-end congestion (38% of deals in the final 3 days).

**KPIs it moves** (`kpi_benchmarks.csv`, current → target):

| KPI | Current | Target | How routing moves it |
|---|---|---|---|
| Auto-Approval Rate | 12% | 35% | Clean catalogue deals under the limit need no person |
| Median Re-submissions per Quote | 1.8 | 0.5 | Shared with the Deal checker; routing re-checks only what changed (next 90) |
| Quote-to-Approval Cycle Time | 9.2 days | 4.0 days | No wait for auto-approved deals; out-of-office approvers routed around |
| Quarter-End Approval Backlog | 38% | 20% | Prioritisation and load balancing (next 90) |

## 3. Users and triggers

| Who | Workflow | Channel | What they see |
|---|---|---|---|
| Lars (AE, `AE-009`) | **W4 Submit and route** | Submit button (GUI) or "submit it" (chat) | Status card: auto-approved, or "Sent to Jonas Weber (First Approver)", reasons and expected wait |
| Lars | **W1 Pre-check** | Opening a deal; "will this pass?" | Readiness status: Ready (would auto-approve), Fix needed, or Needs approval (will go to a person). W1 calls routing after the rule checks |
| Lars | W4 reroute | Nudge card "Route to Katrin Vogel?" | One click to move the quote to the Super Approver |
| Lars | W6 Ask | "Where's my deal?" | Read-only status from the same data (no new route) |
| Mia (GCF, Phase 2) | Auto-approval audit feed | GUI | Every auto-approval with its reasons and rule-set version |

The orchestrator calls routing. Agents never call it themselves (spec 4.4).

## 4. Contract

**Input** (from the orchestrator, after the rule checks):

```json
{
  "quote_id": "string",          // working version, e.g. "Q-2026-W0001"
  "issues": [                    // full current result from the rules tool
    {"key": "string", "rule_id": "string", "severity": "red|amber|info", "title": "string"}
  ]
}
```

The local stand-in also reads, through the store: the quote bundle (header, lines, flags, opportunity), the catalogue, settings, the M365 directory mock and the median approval time.

**Output** (`RouteDecision`, plan Task 5):

```json
{
  "outcome": "auto_approved | human",
  "reasons": ["string"],                                   // plain-language, one per failed condition
  "chain": [{"tier": "string", "person_id": "string", "name": "string"}],   // empty when auto-approved
  "expected_days": 0,                                      // integer days
  "ooo_alternative": {"tier": "Super Approver", "person_id": "string", "name": "string"} // or null
}
```

**Worked example (demo step 4).** Van der Berg Holdings, `OPP-2025-00089` (DACH). Source quote `Q-2025-00033` (v2, ACV €218,221, rejected `PHASING_NONCOMPLIANT`). After Lars's three fixes the working version `Q-2026-W0001` (v5) has these lines: `NX-SUP-ENT` (8.15% discount, band 10.6%), `NX-ERP-CX-TNT` (not pre-approved eligible), `NX-ERP-HR-TNT` (18.71%, band 22.8%) and the Finance line swapped from `NX-ERP-FI-PP` to its successor `NX-ERP-FI-TNT`. All rules are green.

```json
{
  "outcome": "human",
  "reasons": ["Nexlara ERP Customer Experience is not in the pre-approved catalogue"],
  "chain": [{"tier": "First Approver", "person_id": "APPR-005", "name": "Jonas Weber"}],
  "expected_days": 5,
  "ooo_alternative": null
}
```

The ACV is under €250k, but one product is outside the pre-approved catalogue, so a person decides. `expected_days` = 5 is the median `days_since_submission` of the 43 `Approved` rows in `approval_events.csv`.

## 5. Tools and data

| Tool or data | Read / write | Used for |
|---|---|---|
| Rules tool result (`issues` in the input) | Read | "No open red or amber issue"; includes R5 SSP, R7 lifecycle, R11 open flags. Routing does not call `rules.check` with rules of its own: its auto-approval conditions are its rules |
| `quote_header.csv` / working version: `total_acv_eur`, `opp_id`, `first_approver_id`, `quote_status` | Read | ACV against the limits; status |
| `bom_line_items.csv`: `sku_id`, `product_name`, `discount_pct`, `removed` | Read | Line-by-line catalogue and band check (removed lines ignored) |
| `sku_catalogue.csv`: `pre_approved_config_eligible`, `pre_approved_discount_band_pct` | Read | 24 of 66 SKUs are eligible |
| `opportunity_pipeline.csv`: `geography`, `sales_rep_id` | Read | Market unit for the chain; who gets the nudge |
| `approval_events.csv`: `event_type`, `days_since_submission`, `approver_ooo_flag` | Read | Expected wait (median of `Approved` rows); OOO history |
| `prototype/sample-data/approvers.json` (synthetic) | Read | People and market units: first, super and MU CFO per market unit |
| M365 mock `Directory`: `market_unit()`, `person_card()`, `is_ooo()` | Read | Approver lookup and out-of-office check |
| Settings: `AUTO_APPROVE_ACV_EUR` (250,000), `mu_cfo_acv_eur` (1,000,000), `board_acv_eur` (2,000,000, assumption) | Read | Thresholds, one place, versioned with the rule set |
| Status change, M365 mail, nudge, reroute, audit | **Write, orchestrator only** | `submit`, `_auto_approve`, `reroute` in the workflow engine |

Market units in the seed: DACH → Jonas Weber `APPR-005`, Super Approver Katrin Vogel `APPR-002`, MU CFO Stefan Roth `CFO-DACH`; North America → `APPR-008` / `APPR-001` / `CFO-NA`; Benelux → `APPR-006` / `APPR-002` / `CFO-BNL`; Nordics → `APPR-009` / `APPR-002` / `CFO-NORD`; ANZ → `APPR-003` / `APPR-001` / `CFO-ANZ`. Unknown geography falls back to DACH.

## 6. Behaviour

**Steps (Phase 1, all deterministic):**

1. Read the ACV. If it is at or above `AUTO_APPROVE_ACV_EUR` (€250,000), add a reason.
2. Count open red or amber issues in the input. Any → add a reason. This covers R5 (SSP), R7 (sunset or deprecated SKU) and R11 (open Blocker flag).
3. For every line not removed: if the SKU is not `pre_approved_config_eligible`, add a reason; else if `discount_pct` is above `pre_approved_discount_band_pct`, add a reason with both numbers.
4. No reasons → `auto_approved`, empty chain, one "within policy" reason.
5. Otherwise build the chain for the opportunity's market unit: First Approver; add MU CFO at ACV ≥ €1,000,000; add Board at ACV ≥ €2,000,000 (assumption). A Board tier in the chain is the early warning that the deal will go to the Board.
6. If the First Approver is out of office (M365 mock), return the market unit's Super Approver as `ooo_alternative`. Routing does not switch; Lars confirms.
7. `expected_days` = median approval days from history (5 today).

**Decision table:**

| ACV | Open red/amber or open Blocker/Warning flag | All lines eligible and in band | Outcome | Chain |
|---|---|---|---|---|
| < €250k | none | yes | `auto_approved` | none |
| < €250k | any | any | `human` | First Approver |
| < €250k | none | no | `human` | First Approver |
| €250k – < €1M | any | any | `human` | First Approver |
| €1M – < €2M | any | any | `human` | First Approver → MU CFO |
| ≥ €2M (assumed) | any | any | `human` | First Approver → MU CFO → Board |

**LLM versus deterministic.** The outcome, reasons, chain, OOO alternative and expected wait are all code. The LLM (via the Explainer skill, `kind: "route"`) only turns the decision into a plain sentence, for example "Sent to Jonas Weber (First Approver). Deals like this usually take about 5 days. Not auto-approved because: …". Without an LLM the template text is used.

## 7. Instructions sketch

- **Role:** You explain the routing decision for a Nexlara quote to the seller, in plain English, in EUR.
- **Must:** call the routing tool and use its output as it stands; give every reason it returns; name the approver and tier; give the expected wait as "about N days"; offer the Super Approver when `ooo_alternative` is set; say plainly when a Board tier is in the chain.
- **Must not:** decide or change an outcome; promise an approval date; suggest ways around the catalogue, the band or the limit; split a deal to get under €250k; write to the quote or contact an approver.
- **Output format:** the `RouteDecision` JSON unchanged, plus one `text` field of at most three sentences.

## 8. Guardrails and human-in-the-loop

Inherited: agent proposes, person confirms; the workflow decides who goes next; ownership (Lars acts only on quotes of opportunities where `sales_rep_id` = `AE-009`); every result records rule-set version `v1`; every step writes an audit row.

Routing-specific (all in the orchestrator, not the prompt):
- **Auto-approval guardrail.** `assert_auto_approve_allowed` refuses any auto-approval at or above `AUTO_APPROVE_ACV_EUR`, or when the outcome isn't `auto_approved`. A refusal writes the audit step `auto_approve_blocked`, and the quote stays `Draft`. This holds whichever gateway (local or Foundry) produced the decision.
- **Auto-approval is logged** with actor `AGENT-ROUTING` (event "Auto-approved within policy.") and the reasons, so Mia can audit it (brief C3).
- **Warn, don't block.** Open red items do not stop a submit. Lars gives an override reason, which is logged and sent to the approver (brief C7). Such a quote can never auto-approve.
- **Reroute is a human step.** The OOO alternative is only a proposal; `reroute` needs Lars's click and is audited as `rerouted`.
- **The DoA decision stays human** for every `human` route.

## 9. Failure and fallback

| Failure | Behaviour |
|---|---|
| Foundry unreachable (`AgentUnavailable`) | Gateway falls back to the local stand-in; same output |
| LLM missing or bad output | Template route text, "basic mode" badge |
| Catalogue row missing for a SKU | Treated as not eligible → `human` (fail to a person) |
| ACV missing | Treated as 0 by the stand-in; open question 6 proposes failing to a person instead |
| Unknown geography | DACH market unit (seed default); should be flagged in the reasons |
| No approval history | `expected_days` falls back to 5 |
| Directory/OOO mock unavailable | Route to the First Approver without an alternative |
| `AGENTS_ENABLED=false` | Submit returns 503; views stay readable |

## 10. Evaluation

| # | Scenario (sample data) | Expected |
|---|---|---|
| 1 | `Q-2025-00033` as it stands, with a red issue | `human`, chain Jonas Weber `APPR-005`, reason "not in the pre-approved catalogue", 5 days |
| 2 | `Q-2025-00033` reduced to `NX-ERP-HR-TNT` (18.71%, band 22.8%), no issues | `auto_approved`, empty chain |
| 3 | Same quote with ACV set to €2,500,000 | Chain First Approver → MU CFO → Board |
| 4 | `APPR-005` set out of office | `ooo_alternative` = Katrin Vogel `APPR-002`; reroute sets `first_approver_id` to `APPR-002` |
| 5 | Van der Berg v5 after fixes (demo step 4) | `human` because of `NX-ERP-CX-TNT`; mail to `APPR-005` |
| 6 | Munich Tech upsell `OPP-SYN-0001` (`NX-HCM-EC-USR` and `NX-HCM-OB-USR` at 15%, band 17.8%) | `auto_approved`; status `Approved` |
| 7 | Chicago Manufacturing `OPP-2025-00036` (DACH) offer | Fix needed (R4, R5, R10); routes to a person |
| 8 | Forged `auto_approved` decision on the Chicago quote | Guardrail refuses; audit `auto_approve_blocked`; status `Draft` |
| 9 | Discount 0.1 point over band on an eligible SKU | `human`, reason names both percentages |

**Foundry evaluation set:** scenarios 1–9, plus replay of all 85 historical quotes through routing to check that the routing tool's output and the agent's text agree (no reason dropped, no outcome changed, no invented approver or wait).

**Acceptance:** the outcome matches the deterministic stand-in on 100% of cases; zero auto-approvals at or above €250k; every reason appears in the text; tests in `test_routing.py` (5) and the W4 tests in `test_workflows.py` pass with no LLM key.

## 11. Roadmap

| Phase | Scope |
|---|---|
| **Phase 1** | Auto-approve check (spec 5.4), DoA chain per market unit, OOO → Super Approver proposal, single median wait, mock M365 mail, status card |
| **Next 90 days** | **Change-aware resubmission (P9):** on resubmit, compare with the rejected version, re-run only affected rules, send only the changed lines to the approvers they affect, and keep earlier sign-offs unless a change crosses a threshold. **Live status in Teams (P7):** current step, with whom, how long, nudges. **Quarter-end prioritisation (P10):** order queues by close date and value, spread load across approvers, warn which deals miss the quarter. Expected wait per tier and market unit. Submission narrative for the approver via the Explainer skill, shared with the Approver assistant's decision pack. Move to Foundry |
| **After day 180** | Pre-approved configuration catalogue per segment and motion owned by Priya's team; thresholds managed in the versioned rules screen; routing for contract changes after signature (P11) with the Contract agent |

## 12. Open questions

1. **Auto-approval limit.** €250k is our default; Priya must agree it (spec open question 1).
2. **Board threshold.** Not in the brief (spec open question 2). The plan assumes €2M; it needs a clarification session.
3. **MU CFO threshold.** Now marked as an assumption in the plan and in spec open question 2. The plan uses €1M by value; the brief describes the MU CFO tier by margin, billing terms and senior authority, not by value. Also an assumption.
4. **Open Warning flags.** Resolved in the Phase 1 plan: Routing refuses auto-approval while any Blocker or Warning flag is still Open, even with a mitigation comment (spec 5.4). R11 is unchanged, so the replay figures are unchanged.
5. **Expected wait.** The median of approved events (5 days) differs from the 9.2-day cycle KPI and the 24 days current waiting quotes have spent. Which should Lars see?
6. **Missing ACV.** Should a missing ACV fail to a person rather than count as €0?
7. **Comp impact.** Auto-approval moves bookings, and commission, earlier (spec open question 3).
