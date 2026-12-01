# Deal Assistant: conversation-first deal workspace (design spec)

**Project:** Reinvention Driver Elite · **Date:** 1 Dec 2026 · **Status:** Draft for pod review
**Builds on:** [playbook](../../playbook/nexlara-deal-approval.html), [personas and conversations](../../personas/nexlara-personas.html), [prototype blueprint](../../prototype-blueprint.md)

## 1. Problem and goal

41 of 49 rejected quotes in the sample data failed on things a system could catch before submission. Sellers learn about problems only after a ~10-day wait, flags are written in jargon, and the conversation about a deal happens in Teams and email, outside the system.

**Goal:** one front door to every deal. A seller talks to a Deal Assistant, or clicks in a workspace, and both reach the same workflows. Problems are caught and explained before submit, fixes are proposed and applied only on the owner's confirmation, and simple deals are approved automatically within policy.

**Target state:** the assistant lives in Microsoft Teams. **Demo state:** a local web app with a Teams-styled chat panel. Everything outside our control (D365, M365, ServiceNow, Pricing App, Teams) is mocked behind adapters.

## 2. Scope

| Phase | What | Personas |
|---|---|---|
| **Phase 1 (this build)** | Lars's workspace: My tasks, My deals, My processes, Submit a deal; Deal Assistant chat; workflows W1–W6; routing outcome shown to Lars; nudges; audit log | Lars (AE) |
| Phase 2 | Mia's decision queue and decision pack, approve/reject with mandatory reason, auto-approval audit feed, "only what changed" on resubmission | Mia (GCF / approver) |
| Phase 3 | Priya's rules and thresholds screen (versioned); Sasha's pipeline dashboard and weekly report on request | Priya, Sasha |
| Phase 4 | Renewals at risk, one-click CRE assign, renewal quote check | CRE |

Out of scope for every phase: a real Teams bot, real D365/M365 connections, sign-in (a role picker stands in for SSO), and the ML approval score (it carries no signal: 0.53 on approved and rejected alike).

## 3. Design principles

1. **Rules decide, AI explains.** Policy checks are plain, testable code. The LLM interprets intent, explains and summarises. It never decides an outcome.
2. **Agent proposes, a person confirms.** No change to a quote without a click from its owner.
3. **One engine, two front doors.** GUI buttons and chat messages call the same workflows and leave the same audit entries.
4. **Warn, don't block.** Lars can submit with an open red item if he gives a reason; the override is logged and shown to the approver (brief C7).
5. **Fail to a person.** If the LLM or a system is unavailable, the app falls back to basic mode or a clear message, never a silent guess.
6. **Nothing hard-deleted.** Removals are soft, with a reason.

## 4. Architecture

```
 FRONT DOORS                      ORCHESTRATOR                       AGENTS                 ADAPTERS
 ┌──────────────────────┐        ┌───────────────────────────┐      ┌──────────────────┐    ┌──────────────────────────────┐
 │ Workspace GUI        │─click─▶│ Intent router             │      │ Capture          │    │ Deal store (SQLite from the  │
 │  My tasks            │        │  LLM → {workflow, slots}  │      │ Configuration    │◀──▶│   CSVs; stands in for D365)  │
 │  My deals            │        │  fallback: keyword/button │      │ Deal checker     │    │ M365 mock (mail, OOO)        │
 │  My processes        │        ├───────────────────────────┤ ───▶ │ Routing          │    │ ServiceNow mock              │
 │  Submit a deal       │        │ Workflow engine           │      │ + rules tool     │    │ Pricing = sku_catalogue      │
 ├──────────────────────┤        │  fixed steps, confirm     │      └──────────────────┘    │ Teams mock = chat panel      │
 │ Deal Assistant chat  │─text──▶│  gates, delta re-check    │                              └──────────────────────────────┘
 │  (Teams-styled panel)│◀─cards─├───────────────────────────┤      ┌──────────────────────────────────────────────────┐
 └──────────────────────┘        │ Event bus → nudges        │─────▶│ Audit log (append-only)                          │
            ▲ push nudges ───────┤ Guardrails                │      └──────────────────────────────────────────────────┘
                                 └───────────────────────────┘
```

### 4.1 Components

Each unit has one job and one interface, and can be tested on its own.

| Unit | Does | Interface | Depends on |
|---|---|---|---|
| **Workspace GUI** | The four Lars views plus a deal detail page | Calls `POST /workflows/{name}`, `GET /views/*` | API |
| **Chat panel** | Teams-styled conversation; renders cards with buttons | `POST /chat` returns messages and cards; the panel polls for nudges every 2 s | API |
| **Intent router** | Text → `{workflow, slots}` or `ask` (read-only Q&A) or `clarify` | `route(text, user, context) → Intent` | LLM client, keyword fallback |
| **Workflow engine** | Runs a workflow's fixed steps; pauses at confirm gates; resumes with a confirmation token | `run(name, slots, user)`, `resume(run_id, token)` | Agents, store, audit, guardrails |
| **Rules tool** | All policy rules (rule set v1); pure functions, not an agent | `check(quote, only=[rule ids]) → [Issue]` | Store (read), rule set |
| **Capture agent** | Excel offer → draft quote header and BOM lines (was "Quote Prep") | `build(offer) → quote_id` | Catalogue, mock CPQ auto-attach |
| **Configuration agent** | Rules R3, R4, R6, R7: issues plus line fixes (rephase, raise to LEP, swap, remove auto-attached unit) | `propose(quote_id) → {issues, fixes}` | Rules tool, store (read), catalogue |
| **Deal checker agent** | Rules R1, R5, R10, R11 (and R8/R9 flagged until the T&C agent exists): issues, fixes, decoded DHI flags (was "Deal Health") | `propose(quote_id) → {issues, fixes}` | Rules tool, store (read), catalogue |
| **Routing agent** | Auto-approve or pick the DoA tier and approver; expected wait | `route(quote) → RouteDecision` | Rule set, approval history, M365 mock (OOO) |
| **Explainer skill** | Shared skill, not an agent: plain-language text for issues, fixes, rejections, answers | `explain(kind, data) → str` | LLM client, templates |
| **Adapters** | One per outside system | `DealStore`, `MailOOO`, `Tickets`, `Chat` | SQLite or mock data |
| **Event bus + nudges** | Turns events into chat messages and tasks | `publish(event)`, subscribers | Workflow engine |
| **Audit log** | Append-only record of every action | `record(entry)`; `GET /audit` | SQLite |

### 4.2 Stack and Microsoft mapping

| Demo component | Stack | Production equivalent |
|---|---|---|
| Chat panel | React (Vite) | Microsoft Teams and M365 Copilot, published from Foundry |
| Workspace GUI | React (Vite) | Azure Static Web Apps (demo in Azure); Power Apps or a D365 app (production) |
| Intent router | Python; LLM via a Foundry model deployment (Claude API as a local alternative); keyword fallback | A model call inside the orchestrator workflow (Foundry model deployment) |
| Workflow engine | Python (FastAPI) | Microsoft Agent Framework workflow (sequential + human-in-the-loop), run as a Foundry hosted agent (section 4.4) |
| Agents | Local stand-ins behind `AgentGateway` (Phase 1) | Microsoft Foundry agents (specs in `docs/agents/`); Azure Functions for rule tools |
| Deal store | SQLite loaded from the CSVs | Azure SQL Database loaded from the CSVs (demo in Azure); D365 CPQ and CRM (production) |
| M365, ServiceNow mocks | Python fakes with seed data | Microsoft Graph, ServiceNow connector |
| Audit log | SQLite table | Azure SQL table + Foundry tracing (demo in Azure); Dataverse audit + Microsoft Purview (production) |

The LLM model is configured in one place. With no LLM available, the app runs in basic mode (section 7).

### 4.3 Agent hosting: Microsoft Foundry

The pod has access to Microsoft Foundry, so in the target design **every agent is a Foundry agent**. What we build is the front end and the orchestrator; the agents are hosted and versioned in Foundry.

- **Agent specs are written separately, by the pod**, one per agent, in `docs/agents/` (index: `docs/agents/README.md`, eight agents plus the orchestrator). This spec defines only the *contract* each agent must meet, not its prompt, model or tools.
- **The orchestrator calls agents through one `AgentGateway` interface:** `invoke(agent_name, input) → output`. Each agent has a typed input and output (section 4.1), so the orchestrator doesn't care where an agent runs.
- **Two gateway implementations:**
  - `LocalGateway` runs local stand-ins: the rules engine plus template text. We build and test the whole app on it before any Foundry agent exists, and it is also the fallback when Foundry is unreachable.
  - `FoundryGateway` calls the deployed Foundry agents through the Foundry project endpoint (Azure AI Projects SDK).
  - Which gateway is used is set per agent in config, so agents can move to Foundry one at a time.
- **Rules stay deterministic.** The rule checks are exposed as a tool (a local function now, an Azure Function later) that a Foundry agent *calls*. The agent explains the result; it never re-decides it.
- **Guardrails stay in the orchestrator**, not in agent prompts: confirm gates, ownership, DoA and the audit log apply whichever gateway is used.
- **Credentials (later stage).** No secrets in chat or in git. Locally, the person signs in themselves with `az login`, and the app uses `DefaultAzureCredential`. The endpoint and project names go in a git-ignored `.env`. When deployed, the app uses a managed identity with least-privilege roles on the Foundry project.

### 4.4 Orchestration platform and hand-offs

**Decision: the workflow decides, not the agents.**

- **Orchestrator.** In the local demo it is our Python `WorkflowEngine`. In Azure the same fixed steps become a **Microsoft Agent Framework workflow** (sequential pattern with human-in-the-loop steps), run as a **Foundry hosted agent**. A simpler first step in Azure is to run the same Python app on Azure Container Apps; only the hosting changes.
- **Agent-to-agent hand-off.** The orchestrator passes one agent's structured output (section 4.1 contracts) to the next agent. Agents never transfer control to each other on their own in any workflow that writes. Agent Framework's free *handoff* pattern, where agents pick who goes next, is allowed later for read-only questions only (W6), because a quote skipping a step on an AI's choice would break DoA and traceability.
- **Human hand-off.** A confirm gate (W2, override reason in W4, reroute in W4) is a human-in-the-loop step. The workflow cannot continue without the owner's confirmation token.
- **Parallel agents.** In W1, Configuration and Deal checker depend only on the quote and the rules tool, so they may run in parallel; Routing waits for their merged result. Phase 1 runs them in sequence for simplicity; the contracts allow fan-out without change.
- **Publishing.** The orchestrator agent is published to Teams and Microsoft 365 Copilot from Foundry (preview at the time of writing). The web app calls the same orchestrator through the API.

### 4.5 Target Azure deployment (later stage, not in the Phase 1 plan)

| Piece | Azure service |
|---|---|
| Web app | Azure Static Web Apps |
| Orchestrator + API | Foundry hosted agent (Agent Framework workflow); first step: Azure Container Apps |
| Agents and model | Foundry Agent Service + one Foundry model deployment |
| Rules tool | Azure Function, exposed to agents as a tool |
| Deal store and audit | Azure SQL Database, loaded from the CSVs |
| Teams | Foundry publish to Teams and Microsoft 365 Copilot |
| Observability | Application Insights + Foundry tracing and evaluations |
| Secrets and identity | Key Vault; Entra ID; managed identity with least-privilege roles |

Plain-language explainer for the pod: [docs/foundry/microsoft-foundry-explained.html](../../foundry/microsoft-foundry-explained.html).

## 5. Phase 1 experience (Lars)

**Lars = `AE-009`.** His data: five opportunities, among them **Van der Berg Holdings `OPP-2025-00089`** (four quote versions, four rejections, four different reasons) and **Chicago Manufacturing `OPP-2025-00036`** (in Approval, €1.48M estimated ACV, no quote yet).

### 5.1 Views

- **My tasks.** What needs Lars now: fixes waiting for his confirm, sign-offs to chase (MCCA, Legal), nudges. Each task links to its deal and opens the matching chat card.
- **My deals.** Every quote with its readiness status: **Ready** (green), **Fix needed** (amber/red), **Needs approval** (it will go to a person). Columns: account, version, licence model, ACV, open issues, status.
- **My processes.** Every submitted quote: current step, with whom, for how long, expected wait, and the history of events.
- **Submit a deal.** Upload an Excel offer for an opportunity (W3), or pick an existing quote, then pre-check and submit (W4).
- **Deal detail.** Header, BOM lines, the issue list with the fix bucket for each, and the audit trail for this quote.

### 5.2 Workflows

| ID | Workflow | Started by | Steps |
|---|---|---|---|
| **W1** | Pre-check quote | Opening a deal; "will this pass?" | Load quote → Configuration (R3, R4, R6, R7) and Deal checker (R1, R5, R10, R11, R8/R9 flagged) each call the rules tool and return issues and fixes → orchestrator merges them → Explainer skill writes plain text → readiness status and issue card |
| **W2** | Apply fix | Fix button; "fix the phasing" | Confirm card showing the exact change and its € effect → **owner confirms** → write → audit → re-run only the affected rules → updated status |
| **W3** | Offer → Quote | Excel upload; "turn my offer into a quote" | Parse the sheet → match SKUs to the catalogue → price against LEP → mock CPQ adds auto-attach units → create draft quote → run W1 |
| **W4** | Submit and route | Submit button; "submit it" | Run W1 → if red items are open, ask for an override reason (logged) → Routing: auto-approve or queue for the right tier → mock M365 notification to the approver → status card with the expected wait |
| **W5** | Explain rejection | "Why was v1 rejected?" | Read reason code, approver comments and flags → plain answer plus which check would have caught it |
| **W6** | Ask (read-only) | Any other question | LLM with read-only query tools (my deals, stuck deals, status, catalogue lookups). No write tools. |

**Fix buckets** (from the playbook):
- **Housekeeping.** Mechanical fixes such as totals, currency or dates; one click accepts them all.
- **Suggested fix.** The answer is in our data: SSP from `sku_catalogue.ssp_published_eur`, raise to LEP, swap a sunset SKU to its `successor_sku_id`, rephase Y1 to 50%. Lars accepts or rejects each one.
- **AE must provide.** Needs a person or a document: MCCA signature, Legal sign-off, customer acceptance of an AI unit, a discount justification. The assistant drafts text where it can and adds a task.

### 5.3 Rules (rules tool, rule set v1; owner agents in docs/agents/README.md)

| Rule | Check | Source |
|---|---|---|
| R1 Term | Contract term is 1, 2 or 3 years; end date after start date | DHI-C-001, DATA_ERROR |
| R3 Phasing | Year-1 ACV ≥ 50% of total ACV | DHI-C-002, PHASING_NONCOMPLIANT |
| R4 LEP | Net price ≥ LEP on every line | DHI-C-005, PRICE_BELOW_LEP |
| R5 SSP | SSP documented on every Consumption and Subscription+Overage line | DHI-C-007, approver comments |
| R6 Auto-attach | An auto-attached AI unit has a rationale or customer confirmation | DHI-C-003 |
| R7 Lifecycle | No Deprecated SKU; Sunset Notice SKUs proposed for swap | DHI-C-006 |
| R8 MCCA | If T&C type is MCCA Fallback, MCCA status is Signed | MISSING_MCCA |
| R9 T&C | Non-standard T&Cs have a Legal sign-off | NONSTANDARD_TC |
| R10 Discount | Discount above `standard_discount_ceiling_pct` has a justification | MISSING_JUSTIFICATION |
| R11 Open flags | No Blocker flag Open; every flag has a mitigation comment | DHI_FLAG_UNRESOLVED |

Thresholds live in one versioned rule-set file, so Priya's team can own them later (Phase 3).

### 5.4 Routing (rule set v1)

Auto-approve only if **all** hold: ACV below **€250k** (default, configurable); no open Blocker or Warning; every line inside its pre-approved discount band; R5 green. Otherwise: First Approver for the market unit. If that approver is out of office (M365 mock), propose the Super Approver; Lars confirms. ACV above the board threshold triggers an early warning that the deal will go to the Board.

### 5.5 Demo path (rehearse this)

1. Pick Lars. My tasks shows Van der Berg needing attention.
2. Open `Q-2025-00033` (v2). The pre-check shows: Year 1 at about 22% by the line data (the approver's comment says 31%; the rule needs 50%), the SSP gap on a consumption line, an auto-attached AI unit, ERP Finance on Sunset Notice. Each issue has a plain-language explanation and a bucket.
3. In chat: "fix the phasing, swap the sunset SKU, and remove the AI unit, the customer declined it". Three confirm cards appear (the AI unit removal is soft, with Lars's reason). Lars confirms; only R3, R5, R6 and R7 re-run. Removing the AI unit also clears the SSP gap, because `NX-AI-CAP-ENT` has no published SSP in the catalogue. The working version becomes v5.
4. "Submit it." All checks are green, but the deal is **not** auto-approved: `NX-ERP-CX-TNT` is outside the pre-approved catalogue. The assistant says so in plain words and routes the quote to the First Approver with the expected wait. This shows the routing logic honestly.
5. Upload the sample Excel offer for Chicago Manufacturing. A draft quote is built and pre-checked. The pre-check finds the line below LEP, Lars accepts the fix, and the quote routes to a human tier because it's above the threshold.
5b. Upload the small upsell offer for Munich Tech GmbH (all catalogue SKUs, inside their bands, under €250k). It is pre-checked green and **auto-approved**, with the reason logged.
6. Simulate "approver out of office". The assistant nudges and proposes the Super Approver.
7. Open the audit log: every step, both from chat and from clicks, with actor, time, rule version and reason.

Two sample Excel offers are synthetic and built from catalogue SKUs:
- `prototype/sample-data/offer-chicago-manufacturing.xlsx` includes one line below LEP, so the pre-check has something to find.
- `prototype/sample-data/offer-munich-tech-upsell.xlsx` is a small upsell. Munich Tech's existing opportunity is Closed Won, so the seed data adds a new synthetic Upsell opportunity for it (marked synthetic).

## 6. Data

- The eight CSVs load into SQLite on start. **Historical rows are never changed**; they are the evidence.
- Live edits create a new working version of the quote (v5 for Van der Berg), the way CPQ versions quotes.
- New tables: `audit_log`, `workflow_runs`, `tasks`, `chat_messages`, `events`, `rule_sets`.
- Mock data the CSVs don't hold: approver names and out-of-office calendar, mock mailbox. A ServiceNow mock is added when a workflow first needs a ticket (not in Phase 1). Seed files live in `prototype/sample-data/`, clearly marked synthetic.
- Known messy data is shown, not cleaned. For example, `Q-2025-00033` has an open SSP blocker flag on a line whose `ssp_documented` is TRUE; the pre-check reports the open blocker as it stands.
- **No totals rule (no R2).** Header ACV never reconciles with the sum of BOM lines anywhere in the synthetic data, so a totals check would flag every quote. We list it as a data recommendation instead.

## 7. Guardrails and failure handling

**Guardrails (code, not prompts):**
- The workflow engine refuses any write step without a confirmation token from the quote owner. The LLM has no write tools.
- Ownership: an AE can act only on quotes on their own opportunities.
- Routing cannot auto-approve outside the rules in 5.4. An attempt is blocked and logged.
- Every result records the rule-set version.

**Failures:**

| Failure | Behaviour |
|---|---|
| No API key, LLM error, timeout or malformed output | Basic mode: keyword/button router and template text, with a "basic mode" badge. The full demo path still works. |
| Intent unclear | One clarifying question with buttons. Never guess at a write. |
| Write fails | Roll back, show a clear message, audit the failure |
| Kill switch `AGENTS_ENABLED=false` | Workspace becomes a read-only viewer: the manual-process fallback |

**Audit entry:** `id, timestamp, actor (person or agent), on_behalf_of, workflow, step, quote_id, input, output, rule_set_version, confidence, confirmed_by, reason`.

## 8. Testing

- **Rules:** one unit test per rule, built on real rows. For example, `Q-2025-00033` must fail R3 (about 22%), R5, R7 (amber) and R11.
- **Replay:** run every historical quote through the rules. Rule set v1 finds at least one red issue on **44 of the 49** rejected quotes, and on 17 of the 18 approved quotes (some were approved through relationships, as the brief says). The playbook's "41 of 49 preventable" counts reason codes, a different measure; the pitch should quote each with its own definition.
- **Workflows:** apply fix changes only the targeted fields and re-runs only the affected rules. Submit routes correctly either side of €250k. OOO proposes the Super Approver.
- **Guardrails:** a write without a token is refused; acting on another AE's quote is refused; auto-approve outside policy is refused and logged.
- **Fallback:** the whole demo path (5.5) passes with no API key.
- **Parity:** the same action from a button and from chat produces identical audit entries, apart from the channel field.

## 9. Repository layout

```
prototype/
  backend/        FastAPI app: api/, orchestrator/ (router, engine, events), gateway/ (local, foundry), agents_local/, rules/, adapters/, audit/
  frontend/       React (Vite): views/, chat/, components/
  sample-data/    synthetic seeds: approvers, OOO calendar, mailbox, sample Excel offer
  tests/
```

## 10. Open questions for the pod

1. **Auto-approval threshold.** €250k is our default. It needs Priya's agreement (one of the four asks to leadership).
2. **Board threshold** for the early warning: not in the brief, so it needs an assumption or a clarification session. The plan also assumes an MU CFO tier at ACV €1M (`mu_cfo_acv_eur`); the brief defines that tier by margin and billing terms, not deal value, so it needs the same agreement.
3. **Comp impact.** Auto-approval moves bookings earlier, which could change commission timing. We flag it in the pitch and don't assume it away (brief C7).
4. **SSP gaps in the catalogue.** Some SKUs, such as `NX-AI-CAP-ENT`, have no published SSP, so no quote containing them can pass R5 without Finance. This backs the leadership ask to publish the missing SSPs.
5. **Foundry deployment** (later stage): which Foundry project and region, which model deployment each agent uses, and whether the front end is hosted in Azure (App Service / Static Web Apps) or stays local for the demo.
