# Deal Assistant agents: one orchestrator, eight agents

This folder is the single place where every agent is planned. Each agent has one spec file, written to the template below. The design spec (`docs/superpowers/specs/2026-12-01-deal-assistant-design.md`, section 4.3) defines how agents are hosted; these files define what each agent does.

**Why not one agent per process block.** The as-is map (`docs/playbook/nexlara_as_is_process_map.jpg`) has about 25 blocks. Some must stay human (the DoA decision) or the customer's (signing), and some are systems of record that agents write to (CRM, CPQ). Neighbouring blocks share the same quote lines and rules, so splitting them would add hand-offs, failure points, test scenarios and run cost. So every block is covered by one of eight agents under one orchestrator.

## The agents

| # | Agent | Code key | Foundry agent name | Spec | When |
|---|---|---|---|---|---|
| 0 | Orchestrator | `orchestrator` | `nexlara-orchestrator` | [orchestrator.md](orchestrator.md) | Phase 1 ✓ |
| 1 | Capture agent | `capture` | `nexlara-capture` | [capture.md](capture.md) | Phase 1 ✓ |
| 2 | Configuration agent | `configuration` | `nexlara-configuration` | [configuration.md](configuration.md) | Phase 1 (checks) → next 90 (full) |
| 3 | Deal checker agent | `deal_checker` | `nexlara-deal-checker` | [deal-checker.md](deal-checker.md) | Phase 1 ✓ |
| 4 | Routing agent | `routing` | `nexlara-routing` | [routing.md](routing.md) | Phase 1 (auto-approve + DoA) → next 90 (full) |
| 5 | Approver assistant | `approver_assistant` | `nexlara-approver-assistant` | [approver-assistant.md](approver-assistant.md) | Next 90 |
| 6 | Renewal agent | `renewal` | `nexlara-renewal` | [renewal.md](renewal.md) | Next 90 |
| 7 | T&C agent | `terms` | `nexlara-terms` | [terms.md](terms.md) | After day 180 |
| 8 | Contract agent | `contract` | `nexlara-contract` | [contract.md](contract.md) | After day 180 |

The code key is what `AgentGateway.invoke(name, input)` and `AGENT_BACKENDS` use. The Foundry agent name is what gets deployed. They map one to one, so agents can move to Foundry one at a time.

**Two shared pieces that are not agents, on purpose:**

- **Rules tool** (`rules.check(quote_id, only=[rule ids]) → [Issue]`). The deterministic rule set v1 (spec 5.3). Each agent calls it with only its own rules. Agents explain results; they never re-decide them. Python code inside the app; the orchestrator runs it and sends each agent the result. Exposing it to agents as a Foundry tool is Phase 1b.
- **Explainer skill** (`explain(kind, data) → text`). Plain-language text for issues, fixes, routes and rejections, with templates as the no-LLM fallback. Every agent and the orchestrator use it; it is not a ninth agent.

## Rule ownership (rule set v1)

| Rule | Owner agent | Note |
|---|---|---|
| R3 Phasing, R4 LEP, R6 Auto-attach, R7 Lifecycle | Configuration | The quote lines themselves |
| R1 Term, R5 SSP / ASC 606, R10 Discount justification, R11 Open DHI flags | Deal checker | Deal-level readiness |
| R8 MCCA, R9 Non-standard T&C | T&C agent (after day 180) | Until then Deal checker flags them as "AE must provide" |
| Auto-approval conditions (spec 5.4) | Routing | Uses the other agents' results; the DoA guardrail stays in the orchestrator |
| Materiality rules N1, D1–D4, F1–F5 (proposed, thresholds are assumptions) | Contract | Post-approval change: none / delta / full re-approval |

"Owner" means the agent that turns the rule's result into issues and fixes. Other agents may *call* a rule without owning it: Renewal calls R4 and R7 on a renewal draft, and Capture calls none.

## Workflow registry

W1–W6 are the Phase 1 workflows in spec 5.2. The later agents propose these; IDs are fixed here so specs don't clash.

| ID | Workflow | Agent | When |
|---|---|---|---|
| W7 | Renewal watch (read-only) | Renewal | Next 90 |
| W8 | Prep renewal quote | Renewal | Next 90 |
| W9 | Prepare decision pack | Approver assistant | Next 90 |
| W10 | Draft rejection reason | Approver assistant | Next 90 |
| W11 | Capture offline approval | Approver assistant | Next 90 |
| W12 (a–c) | Contract and change: generate and send, assess a change, book | Contract | After day 180 |
| W13 | Compare terms (or a step inside W1; open question) | T&C | After day 180 |

## Coverage of the as-is process map

| # | Block (lane) | Covered by | Pain points |
|---|---|---|---|
| 1 | Create opportunity (AE) | Capture | — |
| — | CRM opportunity record (D365) | System of record; Capture writes to it | — |
| 2 | Pricing indication (AE) | Capture | P1 |
| — | Receives Excel offer (Customer) | Customer; Capture turns the offer into a quote | P1 |
| 3 | Create quote in CPQ (AE) | Capture | — |
| — | CPQ quote header (D365) | System of record; Capture writes to it | — |
| 4 | BOM configuration (AE) | Configuration | P1, P5 |
| — | Pricing & auto-attach (D365) | Configuration | P2 |
| 5 | Phasing (AE) | Configuration | P3 |
| — | DMT phasing simulation (FBS) | Configuration (replaces it) | P3 |
| — | ServiceNow ticket (support) | Configuration (removal of auto-attached unit inside the flow) | P2 |
| 6 | T&Cs / MCCA (AE) | T&C agent | P4 |
| — | MCCA handling (D365) | T&C agent | P4 |
| 7 | Fix errors & DHI flags (AE) | Deal checker | P6 |
| — | Decode flags (FBS) | Deal checker | P6 |
| — | CPQ errors & DHI flags (D365) | Deal checker | P5, P6 |
| 8 | Submit for approval (AE) | Routing | — |
| — | Submission support (FBS) | Routing (narrative drafted by the Explainer skill) | — |
| — | Email notification (D365) | Routing (becomes live status) | P7 |
| — | Quarter-end congestion (Approvers) | Routing (a condition, not a step: prioritisation) | P10 |
| 9 | Approval chain (Approvers) | Approver assistant (summarises, never decides) | P7 |
| — | Offline approvals (D365) | Approver assistant (captures them into D365) | P8 |
| ◇ | Approved? | **Human**: DoA decision, the brief's non-negotiable | — |
| 10 | Rejection → resubmit (AE) | Routing (re-checks only what changed) + Deal checker | P9 |
| 11 | Contract & close (AE) | Contract agent | P11 |
| — | Customer signs | **Customer** | P11 |
| — | Renewal variant (CRE path) | Renewal agent | renewal churn |

Pain points (from the map): P1 manual Excel→CPQ transcription, LEP breaches surface only at submit · P2 auto-attached AI units, removal needs a ServiceNow ticket · P3 phasing errors, DMT offline · P4 enterprise T&Cs negotiated field by field · P5 ASC 606 gap at quoting · P6 jargon-heavy DHI flags with no fix guidance · P7 approval black box · P8 offline approvals never recorded (3.4% bypass) · P9 any change restarts all checks (median 1.8 cycles) · P10 quarter-end congestion (38% of deals in the final 3 days) · P11 any change to a signed contract triggers full re-approval.

## Rules every agent follows

- **Agent proposes, a person confirms.** Agents have no write path. Writes go through the orchestrator's confirm gate with the owner's confirmation token.
- **The workflow decides who goes next, not the agents** (spec 4.4). Agents never hand control to each other in a workflow that writes.
- **Guardrails live in the orchestrator**: ownership, confirm gates, DoA, the auto-approval limit and the audit log apply whichever gateway runs the agent.
- **Every agent runs in Foundry and only writes the wording.** The numbers come from its deterministic stand-in in `prototype/backend/app/agents_fallback/`, which also supplies template text whenever Foundry can't answer (spec 4.2).
- **Typed contracts.** Input and output are JSON objects with fixed fields; the orchestrator does not care where the agent runs.
- Plain language, EUR, no jargon without an explanation.

## Spec template (every file uses these sections, in this order)

1. **Summary**: name, code key, Foundry name, phase, one-sentence job, and what it is *not* responsible for.
2. **Process coverage**: blocks from the map, pain points, and the KPIs it moves (current → target).
3. **Users and triggers**: personas, workflows (W1–W6) and channels (GUI, Teams chat) that call it.
4. **Contract**: input and output as JSON with field types and one worked example on real sample data.
5. **Tools and data**: rules-tool rule IDs, store reads, mocks, CSV tables and columns. Mark each tool read or write (writes only via the orchestrator).
6. **Behaviour**: step-by-step logic, decision table, and what the LLM does versus what stays deterministic.
7. **Instructions sketch**: outline of the Foundry agent instructions (role, must, must not, output format). Not the final prompt.
8. **Guardrails and human-in-the-loop**: inherited rules plus agent-specific ones; confirm points.
9. **Failure and fallback**: what happens when Foundry, the LLM or data is missing; the local stand-in.
10. **Evaluation**: test scenarios with sample-data IDs, the evaluation set for Foundry evaluations, acceptance criteria.
11. **Roadmap**: Phase 1 / next 90 days / after day 180.
12. **Open questions** for the pod.

Keep each spec to about 150–250 lines. Use real IDs and numbers from `data/appendix-sample-data/`; never invent figures.
