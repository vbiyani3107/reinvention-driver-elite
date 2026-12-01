# Orchestrator (`orchestrator`, Foundry `nexlara-orchestrator`)

## 1. Summary

| | |
|---|---|
| Name | Orchestrator |
| Code key | `orchestrator` |
| Foundry name | `nexlara-orchestrator` |
| Phase | Phase 1 ✓ (local `WorkflowEngine`); later a Foundry hosted agent |

**Job, in one sentence:** take a click or a chat message, run the right fixed-step workflow (W1–W6), call each agent through the `AgentGateway`, stop at every point where a person must confirm, and log every step.

The orchestrator owns: the intent router (LLM plus keyword fallback), the workflow engine, confirm gates and confirmation tokens, all guardrails (ownership, DoA, the €250k auto-approval limit, override reasons, the `AGENTS_ENABLED` kill switch), the audit log, the event bus and nudges, the `AgentGateway` with per-agent backend routing, and the shared Issue/Fix contract (section 4).

**Not responsible for:** deciding whether a rule passes (the rules tool does that), building fixes (Configuration and Deal checker), choosing the approver tier (Routing), writing explanations (the Explainer skill), or approving a deal above the DoA limit (a person always does).

## 2. Process coverage

The orchestrator covers no single block on the as-is map; it is the path between them. It replaces the hand-offs that today run by email and Teams: AE → FBS (submission support, flag decoding), AE → Approvers (D365 email notification), and AE → support (ServiceNow ticket for an auto-attached unit).

| Pain point | How the orchestrator helps |
|---|---|
| P7 approval black box | Every step goes to the audit log and to My processes, with expected wait |
| P8 offline approvals (3.4% bypass) | One front door; every decision has an audit row with actor and reason |
| P9 any change restarts all checks | W2 re-runs only the rules a fix touches (`Fix.recheck`) |
| P10 quarter-end congestion | Nudges and the out-of-office reroute keep quotes moving |

KPIs it moves (from `kpi_benchmarks.csv`, current → target): quote-to-approval cycle time 9.2 → 4.0 days; first-pass approval rate 54% → 80%; median re-submissions 1.8 → 0.5; approval bypass rate 3.4% → 1.0%; AE time on quote admin 6.4 → 2.5 hours per deal.

## 3. Users and triggers

- **Personas.** Phase 1: Lars (`AE-009`). Later: Mia (approver, Phase 2), Priya and Sasha (Phase 3), CRE (Phase 4). Every request carries a `user` id; the orchestrator never acts without one.
- **Channels.** Workspace GUI buttons (`POST /api/workflows/*`) and the Deal Assistant chat (`POST /api/chat`). Both reach the same engine and leave the same audit rows, apart from `channel` (`gui` or `chat`). Target: Teams and Microsoft 365 Copilot, published from Foundry.
- **Workflows it runs:**

| ID | Router intent | Started by | Agents called, in order |
|---|---|---|---|
| W1 Pre-check | `precheck` | Opening a deal; "will this pass?" | Configuration, Deal checker → merge → Routing → Explainer |
| W2 Apply fix | `apply_fix` | Fix button; "fix the phasing" | W1 → confirm gate → write → only `recheck` rules |
| W3 Offer → quote | `offer` | Excel upload | Capture → W1 |
| W4 Submit and route | `submit` | Submit button; "submit it" | W1 → override gate if red open → Routing → M365 mock mail |
| W5 Explain rejection | `explain_rejection` | "Why was v1 rejected?" | Deal checker + Configuration (read-only) → Explainer |
| W6 Ask | `ask` | Any other question | Read-only query tools; no write tools |

## 4. Contract

### 4.1 Orchestrator interface: run and resume

```json
// run(request) -> RunResult
{ "workflow": "W1|W2|W3|W4|W5|W6",        // string, required
  "user": "AE-009",                        // string, required: the acting person
  "channel": "gui|chat|teams",             // string, required
  "slots": { "quote_id": "Q-2025-00033",   // string|null
             "fix_ids": ["R3:quote"],      // string[] (W2): Fix.fix_id values
             "override_reason": null,      // string|null (W4)
             "offer_file": null },         // bytes ref|null (W3)
  "text": "will this pass?" }              // string|null: the chat text, if any

// resume(request) -> RunResult   (only for a run in an awaiting_* state)
{ "run_id": "string", "user": "AE-009", "token": "string",
  "texts": { "R5:BOM-00142": "Customer declined the AI unit" },  // fix_id -> text/reason
  "reason": null, "channel": "chat" }

// RunResult
{ "run_id": "string",
  "workflow": "W1",
  "state": "done|awaiting_confirm|awaiting_reason|clarify|refused|failed",
  "card": { "type": "issues|confirm|status|override_needed|reroute|text|choose_fix|choose_deal" },
  "token": "string|null",                  // set only when state is awaiting_confirm
  "readiness": "Ready|Fix needed|Needs approval|null",
  "rule_set_version": "v1",
  "mode": "llm|basic",
  "audit_ids": [101, 102] }
```

In Phase 1 these map to the plan's engine methods: `run(W1)` = `precheck`, `run(W2)` = `propose_fix`, `resume` = `confirm`, `run(W4)` = `submit` (an `override_needed` card is `awaiting_reason`; the seller re-submits with `override_reason`), `run(W3)` = `offer_to_quote`, `run(W5)` = `explain_rejection`, plus `reroute`. Card shapes are those in plan Task 8.

### 4.2 Agent call: one envelope for every agent

`AgentGateway.invoke(agent_key, input) -> output`. Every checking agent (Configuration, Deal checker, later T&C) returns the same envelope:

```json
// input
{ "quote_id": "Q-2025-00033", "only": ["R3", "R7"] }      // only: string[]|null, a subset of the agent's own rules
// output
{ "agent": "configuration", "quote_id": "Q-2025-00033", "rule_set_version": "v1",
  "mode": "llm|basic", "issues": [Issue], "fixes": [Fix] }
```

### 4.3 Shared Issue schema (all agents)

| Field | Type | Meaning |
|---|---|---|
| `key` | string | `"{rule_id}:{bom_id or flag_id or 'quote'}"`, unique per quote; used to merge and to link a Fix |
| `rule_id` | string | `R1`, `R3`–`R11` (no R2) |
| `severity` | `"red"` \| `"amber"` | red blocks a clean submit (override reason needed); amber needs attention |
| `title` | string | Short plain-language headline |
| `facts` | object | Numbers the rule used, e.g. R3 on the hero quote: `{"share": 0.2172, "year1": 46998.27, "total": 216345.63, "needed": 61174.55}` |
| `bom_id`, `sku_id`, `flag_id` | string \| null | What the issue points at |
| `agent` | string | Code key of the owner agent (`configuration`, `deal_checker`, `terms`) |
| `text` | string \| null | Explainer text; filled by the orchestrator before the card is shown |

### 4.4 Shared Fix schema (all agents)

| Field | Type | Meaning |
|---|---|---|
| `fix_id` | string | Equals the Issue `key` it fixes |
| `rule_id` | string | Same as the Issue |
| `bucket` | `"housekeeping"` \| `"suggested"` \| `"ae_must_provide"` | Housekeeping: mechanical, one click accepts all. Suggested fix: the answer is in our data (SSP, raise to LEP, successor SKU, rephase Y1 to 50%); accept or reject each. AE must provide: needs a person or document (MCCA, Legal, customer acceptance, justification); a task is added |
| `summary` | string | One line, e.g. "Swap ERP Finance (Perpetual) for its successor" |
| `changes` | object[] | `DealStore.apply_change` ops: `update_line`, `set_year1`, `remove_line`, `set_line_text`, `set_flag_mitigation`, `swap_sku`. Empty for `ae_must_provide` |
| `eur_effect` | number \| null | Change to total ACV in EUR |
| `recheck` | string[] | Rules to re-run after the write |
| `needs_text`, `needs_reason` | boolean | The owner must type text or a reason at confirm time |
| `draft_text` | string \| null | Suggested text the owner can edit |

### 4.5 Worked example: W1 on the hero quote

`Q-2025-00033` (Van der Berg Holdings, `OPP-2025-00089`, v2, Rejected, €218,221 ACV, Subscription+Overage, owner `AE-009`).

1. Configuration: `rules.check(only=[R3,R4,R6,R7])` → `R3:quote` red (Year 1 is €46,998 of €216,346 line ACV, about 22%; the rule needs 50%), `R7:BOM-00143` amber (`NX-ERP-FI-PP` on Sunset Notice; fix `swap_sku` to `NX-ERP-FI-TNT`, bucket suggested).
2. Deal checker: `rules.check(only=[R1,R5,R10,R11] + flag R8,R9)` → `R5:BOM-00142` red (`NX-AI-CAP-ENT` consumption line, `ssp_documented` FALSE; the catalogue has no published SSP, so the fix is `remove_line` with `needs_reason`), `R11:FLAG-00073` red (Blocker DHI-C-007 Open, no mitigation).
3. Merge → readiness card "Fix needed", four issues: `R3:quote`, `R5:BOM-00142`, `R7:BOM-00143`, `R11:FLAG-00073`.
4. Routing: outcome `human`, First Approver `APPR-005` (Jonas Weber, synthetic seed). ACV is below €250k, but there are open issues and `NX-ERP-CX-TNT` is outside the pre-approved catalogue.

## 5. Tools and data

| Tool / data | Read or write | Notes |
|---|---|---|
| `AgentGateway.invoke` | read | `LocalGateway`, `FoundryGateway`, `RoutedGateway` (picks per agent from `AGENT_BACKENDS`, e.g. `deal_checker=foundry,routing=local`; missing key = local) |
| Rules tool `rules.check` | read | Called by agents, not re-decided by anyone; the orchestrator only passes `only` |
| Explainer skill `explain(kind, data)` | read | `issue`, `route`, `rejection`; templates when no LLM |
| `DealStore` (SQLite from the 8 CSVs) | **write, only here** | `ensure_working` (new working version `Q-2026-W0001`…), `apply_change`, `update_header`, `add_event`. Historical rows never change |
| `workflow_runs` table | write | `run_id, user_id, workflow, quote_id, payload, token, status, channel, created_at` |
| `audit_log` table | write (append-only) | See section 8 |
| `chat_messages`, `tasks`, `events` | write | Event bus: `post`, `add_task`, `nudge` |
| M365 mock `Directory` | read + mock write | `is_ooo`, `send_mail` (approver notification), `market_unit` |
| CSV columns used directly | read | `opportunity_pipeline.sales_rep_id` (ownership), `quote_header.quote_status`, `total_acv_eur`, `rejection_reason_code`, `approval_events.comment_text` (W5) |

## 6. Behaviour

**Intent router.** Designed in `docs/superpowers/specs/2026-12-01-conversation-layer-design.md` and built as `prototype/backend/app/orchestrator/conversation/`: a plain-code pre-pass (confirm and cancel words, which quote), a model understander checked against the intent catalogue (`intents.toml`) with a keyword fallback, plain-code policy (approve always refused, persona, phase, ownership, a write asked as a question is clarified), and a queue for messages with several actions. A write always ends at a confirm gate; a typed "yes" confirms only the single pending card.

**W1 sequence (new agent names):**

```
Lars / chat ─▶ Orchestrator: assert_owner(AE-009, Q-2025-00033)
  ├─▶ Configuration ─▶ rules.check(R3,R4,R6,R7) ─▶ {issues, fixes}
  ├─▶ Deal checker  ─▶ rules.check(R1,R5,R10,R11) + flag R8,R9 as ae_must_provide ─▶ {issues, fixes}
  │      (Phase 1 in sequence; the two may fan out in parallel later, contracts unchanged)
  ├─ merge: union by Issue.key, owner agent wins on a clash, sort red → amber → one readiness card
  ├─▶ Routing(quote_id, merged issues) ─▶ RouteDecision {outcome, reasons, chain, expected_days, ooo_alternative}
  ├─▶ Explainer skill ─▶ one plain text per issue
  └─ audit "precheck" ─▶ issues card (GUI and chat)
```

**Readiness decision table:**

| Open issues (red or amber) | Routing outcome | Readiness |
|---|---|---|
| any | any | Fix needed |
| none | `auto_approved` | Ready |
| none | `human` | Needs approval |

**W2 gate.** `propose_fix` keeps only fixes with `changes`; `ae_must_provide` ones become tasks. It stores a run with a single-use token and returns a confirm card. `confirm` checks run state, user and token, re-assesses, refuses missing text or reasons, creates the working version, applies the changes (rephasing last), then re-runs only the union of `recheck`; earlier results for other rules are kept.

**W4.** Red items open and no reason → `override_needed`. Otherwise Routing decides; auto-approval passes the DoA guardrail first; a human route sets the first approver, mails them (mock), and nudges Lars with a reroute card if they are out of office.

**LLM versus deterministic.** The LLM only routes intent and polishes text. Rule results, fix contents, readiness, routing, tokens and every write are deterministic code.

## 7. Instructions sketch (Foundry hosted agent)

- **Role.** You are the Nexlara Deal Assistant's front door. You run fixed workflows; you do not decide outcomes.
- **Must.** Identify the user and the quote; pick one workflow; call agents in the workflow's order; show every proposed change with its EUR effect and wait for the owner's confirmation; say plainly when a deal goes to a person and why; mark basic mode.
- **Must not.** Write without a confirmation token; act on another AE's quote; approve at or above €250k ACV; let an agent choose the next step in a writing workflow; invent figures.
- **Output.** One card per turn (Task 8 shapes) plus a short plain-language message, EUR amounts with thousands separators.

## 8. Guardrails and human-in-the-loop

All are code in the orchestrator, so they hold whichever gateway runs an agent:

- **Ownership.** `assert_owner` / `assert_opp_owner`: `sales_rep_id` must equal the user. Breach → 403 and audit.
- **Confirm gate.** Token from `secrets.token_urlsafe(16)`, bound to `run_id` and user, single use. Forged token or wrong user → `confirm_refused` audit row.
- **DoA and auto-approval limit.** `assert_auto_approve_allowed`: outcome must be `auto_approved` and ACV below `AUTO_APPROVE_ACV_EUR` (default 250000). Otherwise `auto_approve_blocked` is logged and the quote goes to a person.
- **Override reason.** Red items open at submit need a reason; it is logged and sent with the submission (warn, don't block).
- **Soft delete.** `remove_line` sets `removed=TRUE` plus `removed_reason`.
- **Kill switch.** `AGENTS_ENABLED=false` → workflow and chat routes return 503; views stay readable (manual-process fallback).
- **Audit row per step:** `actor, on_behalf_of, channel, workflow, step, quote_id, input, output, rule_set_version, confidence, confirmed_by, reason` (plus `id`, `timestamp`).
- **Human-in-the-loop points:** W2 confirm, W4 override reason, W4 reroute to the Super Approver, and the DoA decision itself (always a person).

## 9. Failure and fallback

| Failure | Behaviour |
|---|---|
| Foundry agent unreachable (`AgentUnavailable`) | `RoutedGateway` falls back to the local stand-in, audits `gateway/fallback_to_local` |
| No LLM key, timeout or bad JSON | Basic mode: keyword router and template text, "basic mode" badge; full demo path still works |
| Intent unclear / no quote | One clarifying question or `choose_deal` card; after two unclear replies, name the contact (conversation spec 6.4) |
| Write fails | Roll back, plain message, audit the failure |
| Token expired or reused | "This confirmation has expired. Ask me again." |
| Kill switch | 503 on workflows and chat; read-only views |

Local stand-in: the orchestrator itself is local in Phase 1 (`prototype/backend/app/orchestrator/`).

## 10. Evaluation

| Scenario | Data | Pass when |
|---|---|---|
| W1 hero pre-check | `Q-2025-00033`, `AE-009` | Issues exactly `R3:quote`, `R5:BOM-00142`, `R7:BOM-00143`, `R11:FLAG-00073`; status Fix needed; audit `precheck` |
| W2 three fixes | same, fix ids above | New working version `Q-2026-W0001`; three `fix_applied` rows confirmed by `AE-009`; only `recheck` rules re-run; source quote stays Rejected |
| Token guardrail | forged token; user `AE-021` | Both refused, two `confirm_refused` rows; a token works once |
| Ownership | `AE-021` on `Q-2025-00033`; `AE-009` on `Q-2025-00001` | Refused in GUI and chat |
| W4 after fixes | working version | Routed to `APPR-005`, not auto-approved (CX SKU outside catalogue) |
| Override | submit `Q-2025-00033` unfixed | `override_needed` with 3 red items; with a reason → routed, reason in events |
| Auto-approve both sides of €250k | Munich Tech upsell (synthetic) vs Chicago `OPP-2025-00036` | Munich auto-approved; Chicago to a human tier |
| W5 | `Q-2025-00028` | Answer names `PHASING_NONCOMPLIANT` and R3 |
| Router | `prototype/backend/tests/conversation/utterances.toml` | Keyword mode ≥ 90% correct; no write from a question, refusal or file content (100%) |
| Kill switch, parity, no LLM | all routes | 503; button and chat audit rows equal apart from `channel`; demo path passes in basic mode |

Foundry evaluation set: the router test texts plus the 5.5 demo-path messages, scored for correct workflow and slots.

## 11. Roadmap

- **Phase 1.** Python `WorkflowEngine` W1–W6, `RoutedGateway` with local stand-ins, Foundry stub, kill switch, audit log, chat panel.
- **Next 90 days.** Run the same app on Azure Container Apps; move agents to Foundry one at a time via `AGENT_BACKENDS`; parallel fan-out of Configuration and Deal checker; Mia's decision queue and "only what changed" on resubmit.
- **After day 180.** Rebuild as a Microsoft Agent Framework sequential workflow with human-in-the-loop steps, hosted as a Foundry agent and published to Teams / M365 Copilot; T&C agent takes R8/R9 from Deal checker; Contract and Renewal workflows; handoff pattern allowed for read-only W6 only.

## 12. Open questions

1. Who agrees the €250k auto-approval limit (Priya) and the Board early-warning threshold (plan assumes €2M; not in the brief)?
2. Should an amber-only quote count as "Fix needed" or as ready to route? Plan Task 8 says Fix needed.
3. ~~Should `resume` also handle the W4 override reason?~~ Closed: the engine's submit is unchanged; in chat the bot always asks before submitting, and in the GUI the Submit click is the confirmation (conversation spec section 3).
4. When Configuration and Deal checker disagree on the same key (unlikely while rules are split), is "owner wins" enough?
5. Token lifetime: single use today, no time limit. Do we need expiry for Teams cards?
