# Deal Assistant: conversation-first deal workspace (design spec)

**Project:** Reinvention Driver Elite · **Date:** 1 Dec 2026 · **Status:** Draft for pod review. Revised 1 Dec 2026: **Foundry-first**. The build deploys to Azure and Microsoft Foundry; there is no local run mode.
**Builds on:** [playbook](../../playbook/nexlara-deal-approval.html), [personas and conversations](../../personas/nexlara-personas.html), [prototype blueprint](../../prototype-blueprint.md), [agent specs](../../agents/README.md)

> **Every session reads this first.** Section 10 says what must be in place before anyone deploys, and section 11 says how to deploy. The rules that apply to every session are repeated in `CLAUDE.md` at the repo root.

## 1. Problem and goal

41 of 49 rejected quotes in the sample data failed on things a system could catch before submission. Sellers learn about problems only after a ~10-day wait, flags are written in jargon, and the conversation about a deal happens in Teams and email, outside the system.

**Goal:** one front door to every deal. A seller talks to a Deal Assistant, or clicks in a workspace, and both reach the same workflows. Problems are caught and explained before submit, fixes are proposed and applied only on the owner's confirmation, and simple deals are approved automatically within policy.

**Target state:** the assistant lives in Microsoft Teams. **Demo state (Phase 1):** a web app in Azure with a Teams-styled chat panel, whose agents run in our Microsoft Foundry project. Everything outside our control (D365, M365, ServiceNow, Pricing App, Teams) is mocked behind adapters, and the mocks run in Azure too.

**Foundry-first means:**
- What we build is deployable as it is. There is no "run it on a laptop first" step and no local demo.
- People write code in the repo and run unit tests (in CI, and as a pre-deploy check). Everything else is checked in Azure, through a smoke test after each deploy.
- One command, `azd up`, creates or updates everything (section 11).
- Simple by design: one Container App, SQLite rebuilt from the CSVs, four Foundry agents. No database server, no separate web host, no keys.

## 2. Scope

| Phase | What | Personas |
|---|---|---|
| **Phase 1 (this build)** | Lars's workspace: My tasks, My deals, My processes, Submit a deal (Excel offer or meeting summary); Deal Assistant chat; workflows W1–W6; routing outcome shown to Lars; nudges; audit log. **Deployed to one Azure Container App, with Capture, Configuration, Deal checker and Routing as Foundry agents.** | Lars (AE); QE tester (read-only, see the [meeting summary addendum](2026-12-01-meeting-summary-capture-design.md) section 8) |
| Phase 1b | Entra sign-in; the rules as a Foundry tool; publish the orchestrator to Teams and Microsoft 365 Copilot; Agent Framework hosted agent | Lars |
| Phase 2 | Mia's decision queue and decision pack, approve/reject with mandatory reason, auto-approval audit feed, "only what changed" on resubmission | Mia (GCF / approver) |
| Phase 3 | Priya's rules and thresholds screen (versioned); Sasha's pipeline dashboard and weekly report on request | Priya, Sasha |
| Phase 4 | Renewals at risk, one-click CRE assign, renewal quote check | CRE |

Out of scope for every phase: real D365/M365/ServiceNow connections, and the ML approval score (it carries no signal: 0.53 on approved and rejected alike). There is no sign-in in Phase 1 (section 4.4); a role picker chooses the persona.

## 3. Design principles

1. **Rules decide, AI explains.** Policy checks are plain, testable code. The LLM interprets intent, explains and summarises. It never decides an outcome. One documented exception: the Capture agent may point to what a meeting summary says (section 4.2), and code checks every value before the seller confirms it.
2. **Agent proposes, a person confirms.** No change to a quote without a click from its owner.
3. **One engine, two front doors.** GUI buttons and chat messages call the same workflows and leave the same audit entries.
4. **Warn, don't block.** Lars can submit with an open red item if he gives a reason; the override is logged and shown to the approver (brief C7).
5. **Fail to a person.** If Foundry, the model or a system is unavailable, the app falls back to basic mode or a clear message, never a silent guess.
6. **Nothing hard-deleted.** Removals are soft, with a reason.
7. **Deployable by default.** Every change must keep `azd up` working. No secrets in git, in chat or in the deployed configuration; the deployed app signs in with a managed identity.

## 4. Architecture (simple by design)

One container in Azure runs the whole app. Four Foundry agents write the plain-language text. Nothing else is needed for Phase 1.

```
 Browser (pod member)
     │  https://<app>.azurecontainerapps.io
     ▼
 ┌──────────────────────── Azure Container App (one replica) ────────────────────────┐
 │  Web page (React build)   ·   API (FastAPI)                                        │
 │  Intent router ─▶ Workflow engine W1–W6 ─▶ rules v1, fix builders, routing (code)  │
 │                         │ guardrails, confirm gates, audit log                     │
 │  SQLite, rebuilt from the CSVs on every start                                      │
 └─────────────┬───────────────────────────────────────────────┬──────────────────────┘
               │ managed identity                               │ managed identity
               ▼                                                ▼
   Foundry Agent Service (existing project)            Model deployment (existing)
   nexlara-capture · nexlara-configuration             intent router, W6 answers
   nexlara-deal-checker · nexlara-routing
   (write the explanations; never decide)
```

### 4.1 Components

| Unit | Does | Runs in |
|---|---|---|
| **Web page** | The four Lars views, deal detail, audit log, demo controls, Teams-styled chat panel | Container App (static files served by the API) |
| **API** | `/api/*` routes for views, workflows, chat, audit, demo controls | Container App |
| **Intent router** | Chat text → workflow, using the model deployment; keyword fallback | Container App |
| **Workflow engine** | W1–W6: fixed steps, confirm gates, re-check only what changed | Container App |
| **Rules and fix builders** | Rule set v1 (5.3), fix buckets, routing decision (5.4), offer → draft quote, meeting-summary checks (cited lines, catalogue and account matching, dates) | Container App (deterministic code) |
| **Foundry agents** | Capture, Configuration, Deal checker, Routing. Each gets the rules' result for its part and returns plain-language text | Foundry project |
| **Fallback text** | Explainer templates used whenever an agent can't answer | Container App |
| **Mocks** | M365 directory and out-of-office, mailbox, CPQ auto-attach | Container App |
| **Data** | SQLite loaded from `data/appendix-sample-data/` and `prototype/sample-data/` | Container App (in memory) |
| **Audit log** | Append-only table of every action, with which gateway answered | Container App (in memory) |

### 4.2 Agents in Microsoft Foundry: "the rules decide, the agents explain"

- **The numbers never come from a model.** The workflow engine runs the rules, builds the fixes and makes the routing decision in code. It then asks the agent that owns those rules to explain them.
- **What each agent receives and returns:**

| Agent (Foundry name) | Input | Output (JSON) |
|---|---|---|
| Configuration (`nexlara-configuration`) | `{"task": "explain_issues", "quote_id", "issues", "fixes"}` for R3, R4, R6, R7 | `{"explanations": {issue key: text}, "summary"}` |
| Deal checker (`nexlara-deal-checker`) | Same, for R1, R5, R8–R11 | Same |
| Routing (`nexlara-routing`) | `{"task": "explain_route", "quote_id", "route"}` | `{"text"}` |
| Capture (`nexlara-capture`) | `{"task": "explain_draft", "quote_id", "lines"}` | `{"text"}` |
| Capture (`nexlara-capture`) | `{"task": "extract_offer", "meeting_date", "lines": [{"n", "text"}], "products"}` (meeting summary, numbered lines) | `{"account", "products", "term_years", "contract_start"}`, each value with the line number it came from |

- **The app checks every reply.** It must be valid JSON and explain only issue keys it was sent. Otherwise the app uses the template text for that call, logs `gateway/fallback` in the audit log, and the card's `gateway` field says `fallback`.
- **Documented exception: `extract_offer`.** This is the one task where an agent's output becomes a proposed value, not just wording. The model may only point to what the summary says. Code then checks every field ([addendum](2026-12-01-meeting-summary-capture-design.md) section 4):
  - Each value must cite a line number, and that line must contain the value. Otherwise the field is left blank and flagged.
  - A product counts only if code's catalogue matcher resolves it to a single SKU. If several SKUs match, the seller picks.
  - Dates are parsed by code from the words the summary uses.
  - The account is matched by code against D365 opportunities. The model never sees the opportunity list.
  - A bad reply falls back to a deterministic extractor (`gateway: fallback`).
  - Nothing is saved until the seller confirms every field in a confirm card.
- **Agents are defined in the repo:** `prototype/foundry/agents/<code key>.json` (Foundry name, model setting, task) and `prototype/foundry/instructions/<code key>.md`. `scripts/deploy_agents.py` creates a new version of each agent through the Azure AI Projects SDK. Nobody edits agents by hand in the Foundry portal.
- **The app calls agents by name** with its managed identity (Azure AI Projects SDK, Responses API). Configuration and Deal checker are called in parallel; the call times out after 20 s.
- **`AGENT_BACKENDS`** can pin one agent to `fallback`, for example `deal_checker=fallback`, while its instructions are fixed.
- **Views never call agents.** Lists and counts come from the rules only, so pages load fast. Agents are called for the cards a person reads: pre-check, fix result, submit, and new draft.
- **Later (not Phase 1):** give the agents the rules as a tool, publish the orchestrator to Teams, and move the workflow into an Agent Framework hosted agent.

### 4.3 Orchestration and hand-offs

- **The workflow decides, not the agents.** The engine passes structured results between steps. Agents never hand control to each other.
- **Human hand-off.** A confirm gate (W2, override reason in W4, reroute in W4) cannot pass without the owner's confirmation token.

### 4.4 Azure resources

Phase 1 uses **one resource group**, the existing Foundry RG (`AZURE_RESOURCE_GROUP` in `.env`). The deployer's rights (Contributor, Role Based Access Control Administrator, Foundry User) stop at that group, so the app can't have its own group (open question 7, resolved 1 Dec 2026).

| What | Who creates it |
|---|---|
| The existing Foundry resource, project and model deployment | Already exists. The deploy never modifies them; it only adds two role assignments and creates agent versions. |
| Container registry, Container Apps environment, the Container App, one user-assigned managed identity, Log Analytics (all tagged `azd-env-name`) | `azd up`, with resource-group-scoped Bicep. |

**Never run `azd down`.** It would delete the whole group, Foundry included. A `predown` hook blocks it. To remove the app, delete only the resources tagged `azd-env-name` in the portal.

**Role assignments** (Bicep):

| Identity | Role | Scope |
|---|---|---|
| App managed identity | AcrPull | Container registry |
| App managed identity | Foundry User (formerly Azure AI User) | Foundry resource (call the agents) |
| App managed identity | Cognitive Services OpenAI User | Foundry resource (call the model deployment) |

**Sign-in:** none in Phase 1. The URL is public, and the data is synthetic and fictional. Adding Entra sign-in to the Container App is a later step (open question 6).

## 5. Phase 1 experience (Lars)

**Lars = `AE-009`.** His data: five opportunities, among them **Van der Berg Holdings `OPP-2025-00089`** (four quote versions, four rejections, four different reasons) and **Chicago Manufacturing `OPP-2025-00036`** (in Approval, €1.48M estimated ACV, no quote yet).

### 5.1 Views

- **My tasks.** What needs Lars now: fixes waiting for his confirm, sign-offs to chase (MCCA, Legal), nudges. Each task links to its deal and opens the matching chat card.
- **My deals.** Every quote with its readiness status: **Ready** (green), **Fix needed** (amber/red), **Needs approval** (it will go to a person). Columns: account, version, licence model, ACV, open issues, status.
- **My processes.** Every submitted quote: current step, with whom, for how long, expected wait, and the history of events.
- **Submit a deal.** Two tabs: **Excel offer** (upload an Excel offer for an opportunity, W3) and **Meeting summary** (paste or upload a Copilot meeting recap or the seller's own notes, then confirm the extracted details, W3; [addendum](2026-12-01-meeting-summary-capture-design.md)). Or pick an existing quote, then pre-check and submit (W4).
- **Deal detail.** Header, BOM lines, the issue list with the fix bucket for each, and the audit trail for this quote.

### 5.2 Workflows

| ID | Workflow | Started by | Steps |
|---|---|---|---|
| **W1** | Pre-check quote | Opening a deal; "will this pass?" | Load quote → Configuration (R3, R4, R6, R7) and Deal checker (R1, R5, R10, R11, R8/R9 flagged) each call the rules tool and return issues and fixes → orchestrator merges them → Explainer skill writes plain text → readiness status and issue card |
| **W2** | Apply fix | Fix button; "fix the phasing" | Confirm card showing the exact change and its € effect → **owner confirms** → write → audit → re-run only the affected rules → updated status |
| **W3** | Offer → Quote | Excel upload; "turn my offer into a quote"; meeting summary or notes (pasted in chat or uploaded as .txt, .md or .docx) | **Excel:** parse the sheet → Capture matches SKUs to the catalogue and prices against LEP → mock CPQ adds auto-attach units → create draft quote → run W1. **Meeting summary** ([addendum](2026-12-01-meeting-summary-capture-design.md)): store the meeting record (`summary_received`) → Capture `extract_offer` points to account, products, quantities, prices, term and start date, each with its source line, and code checks every one → code matches the account to opportunities (all owners shown) → confirm card with blanks flagged (`extraction_proposed`, `awaiting_confirm`) → **owner confirms** on their own opportunity, or a draft new one → one atomic save of opportunity, quote and lines (`draft_created`, or `save_failed` with the proposal kept for retry) → run W1 |
| **W4** | Submit and route | Submit button; "submit it" | Run W1 → if red items are open, ask for an override reason (logged) → Routing: auto-approve or queue for the right tier → mock M365 notification to the approver → status card with the expected wait |
| **W5** | Explain rejection | "Why was v1 rejected?" | Read reason code, approver comments and flags → plain answer plus which check would have caught it |
| **W6** | Ask (read-only) | Any other question | Model with read-only query tools (my deals, stuck deals, status, catalogue lookups). No write tools. |

**Fix buckets** (from the playbook):
- **Housekeeping.** Mechanical fixes such as totals, currency or dates; one click accepts them all.
- **Suggested fix.** The answer is in our data: SSP from `sku_catalogue.ssp_published_eur`, raise to LEP, swap a sunset SKU to its `successor_sku_id`, rephase Y1 to 50%. Lars accepts or rejects each one.
- **AE must provide.** Needs a person or a document: MCCA signature, Legal sign-off, customer acceptance of an AI unit, a discount justification. The assistant drafts text where it can and adds a task.

### 5.3 Rules (rule set v1; owner agents in docs/agents/README.md)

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

### 5.5 Demo path (rehearse this, on the deployed app)

Before each rehearsal, reset the demo data (section 11.4).

1. Open the app URL and pick Lars. My tasks shows Van der Berg needing attention.
2. Open `Q-2025-00033` (v2). The pre-check shows: Year 1 at about 22% by the line data (the approver's comment says 31%; the rule needs 50%), the SSP gap on a consumption line, an auto-attached AI unit, ERP Finance on Sunset Notice. Each issue has a plain-language explanation and a bucket.
3. In chat: "fix the phasing, swap the sunset SKU, and remove the AI unit, the customer declined it". Three confirm cards appear (the AI unit removal is soft, with Lars's reason). Lars confirms; only R3, R5, R6 and R7 re-run. Removing the AI unit also clears the SSP gap, because `NX-AI-CAP-ENT` has no published SSP in the catalogue. The working version becomes v5.
4. "Submit it." All checks are green, but the deal is **not** auto-approved: `NX-ERP-CX-TNT` is outside the pre-approved catalogue. The assistant says so in plain words and routes the quote to the First Approver with the expected wait. This shows the routing logic honestly.
5. Upload the sample Excel offer for Chicago Manufacturing. A draft quote is built and pre-checked. The pre-check finds the line below LEP, Lars accepts the fix, and the quote routes to a human tier because it's above the threshold.
5b. Upload the small upsell offer for Munich Tech GmbH (all catalogue SKUs, inside their bands, under €250k). It is pre-checked green and **auto-approved**, with the reason logged.
5c. Under Submit a deal → Meeting summary, upload the Copilot recap `prototype/sample-data/meetings/hero-nashville-healthcare-recap.docx`. The confirm card shows the meeting, Lars and Nashville Healthcare (`OPP-2025-00055`, his). It also shows 200 HCM Employee Central users at 10% discount, 3 years, starting 1 March 2027, each with the summary line it came from. Lars confirms. The draft is pre-checked: the AI unit that mock CPQ attached has no SSP and no rationale. Lars removes it, and the quote is auto-approved: it is under €250k, and Employee Central at 10% is inside its pre-approved band. The audit log shows which summary line each field came from.
6. Simulate "approver out of office" from the demo controls. The assistant nudges and proposes the Super Approver.
7. Open the audit log: every step, both from chat and from clicks, with actor, time, rule version, reason and which gateway answered (Foundry or fallback). Open the Foundry portal to show the four agents and their runs.

Two sample Excel offers are synthetic and built from catalogue SKUs:
- `prototype/sample-data/offer-chicago-manufacturing.xlsx` includes one line below LEP, so the pre-check has something to find.
- `prototype/sample-data/offer-munich-tech-upsell.xlsx` is a small upsell. Munich Tech's existing opportunity is Closed Won, so the seed data adds a new synthetic Upsell opportunity for it (marked synthetic).

## 6. Data

- The eight CSVs in `data/appendix-sample-data/` and the seeds in `prototype/sample-data/` are built into the container image. On every start the app loads them into SQLite in memory. **Historical rows are never changed**; they are the evidence.
- **Reset demo** (a button in Demo controls, and `POST /api/admin/reset-demo`) reloads everything from the CSVs. Restarting the container does the same.
- Live edits create a new working version of the quote (v5 for Van der Berg), the way CPQ versions quotes.
- App tables: `audit_log`, `workflow_runs`, `tasks`, `chat_messages`, `ooo`, `conversation_state`, `meeting_summaries` (the meeting summaries and notes sellers paste or upload; [addendum](2026-12-01-meeting-summary-capture-design.md) section 6). They live until the next reset or restart, which is fine for a demo.
- Mock data the CSVs don't hold: approver names and out-of-office calendar, mock mailbox. All seed files are clearly marked synthetic.
- Known messy data is shown, not cleaned. For example, `Q-2025-00033` has an open SSP blocker flag on a line whose `ssp_documented` is TRUE; the pre-check reports the open blocker as it stands.
- **No totals rule (no R2).** Header ACV never reconciles with the sum of BOM lines anywhere in the synthetic data, so a totals check would flag every quote. We list it as a data recommendation instead.
- The Container App runs **exactly one replica** (min 1, max 1), because the data is in memory.

## 7. Guardrails and failure handling

**Guardrails (code, not prompts):**
- The workflow engine refuses any write step without a confirmation token from the quote owner. Agents and the model have no write path.
- Ownership: an AE can act only on quotes on their own opportunities.
- Routing cannot auto-approve outside the rules in 5.4. An attempt is blocked and logged.
- Every result records the rule-set version and which gateway wrote the text (`foundry` or `fallback`).
- **Meeting summary capture** ([addendum](2026-12-01-meeting-summary-capture-design.md)):
  - Nothing is written to D365 (opportunity, quote, lines) until the seller confirms the card.
  - Account search reads all opportunities and shows their owners, but a draft is created only on the seller's own opportunity, or on a new one owned by them.
  - Every proposed value cites a summary line that contains it, or it is left blank and flagged. Code never guesses.
  - The opportunity, quote and lines are saved in one transaction. A failed save leaves nothing behind and keeps the proposal for retry.
  - A pasted summary never reaches the intent router, so text inside it can't start a workflow.
- **QE tester sign-in** (`QE-01`, read-only): can open, pre-check and explain any quote. Every write path refuses it in code (fix, confirm, submit, reroute, Excel upload, meeting capture), and the refusal is audited. It gets no nudges or tasks. Like the rest of the role picker, this is not a security boundary (open question 6).

**Failures:**

| Failure | Behaviour |
|---|---|
| A Foundry agent errors, times out (20 s) or returns a reply that fails the check | Template text for that call; `gateway/fallback` in the audit log |
| Model deployment unavailable | Keyword/button router and template text, with a "basic mode" badge. The full demo path still works. |
| Intent unclear | One clarifying question with buttons. Never guess at a write. |
| Write fails | Clear message, failure audited. For a meeting-summary draft: rolled back as a whole, proposal kept for retry (Demo controls can simulate this) |
| Kill switch `AGENTS_ENABLED=false` (Container App setting) | Workspace becomes a read-only viewer: the manual-process fallback |

**Audit entry:** `id, timestamp, actor (person or agent), on_behalf_of, channel, gateway, workflow, step, quote_id, input, output, rule_set_version, confidence, confirmed_by, reason`.

## 8. Testing

**Before deploy** (GitHub Actions on every push, and the `azd` pre-provision hook). Unit tests only; nobody starts the app on a laptop.
- **Rules:** one unit test per rule, built on real rows. For example, `Q-2025-00033` must fail R3 (about 22%), R5, R7 (amber) and R11.
- **Replay:** rule set v1 finds at least one red issue on **44 of the 49** rejected quotes, and on 17 of the 18 approved quotes. The playbook's "41 of 49 preventable" counts reason codes, a different measure; the pitch quotes each with its own definition.
- **Workflows:** apply fix changes only the targeted fields and re-runs only the affected rules. Submit routes correctly either side of €250k. OOO proposes the Super Approver.
- **Guardrails:** a write without a token is refused; acting on another AE's quote is refused; auto-approve outside policy is refused and logged.
- **Gateway:** an agent's text is used when its reply passes the check; a timeout, bad JSON or an unknown issue key falls back and is audited; views never call agents.
- **Parity:** the same action from a button and from chat produces identical audit entries, apart from the channel field.
- **Demo path (5.5)** runs end to end over HTTP with no Foundry and no model.
- **Meeting summary capture and the QE sign-in:** one automated test per QE scenario 1–13, plus the read-only checks for QE-01 ([addendum](2026-12-01-meeting-summary-capture-design.md) section 10).
- **Front end:** component tests (Vitest) and a production build.

**After deploy** (`azd` post-deploy hook, `scripts/smoke_test.py`, against the deployed URL):
- `/api/health` reports Foundry agents on and the model answering (`llm_mode: "llm"` only after a real model call succeeds, so a wrong address, deployment name or role fails the deploy instead of leaving chat in basic mode).
- Pre-check on `Q-2025-00033` returns R3, R5, R7 and R11, with the text written by the Foundry agents (`gateway: foundry`).
- The demo data is reset afterwards.

A deploy is done only when the smoke test passes. Then a person walks the demo path (5.5) in the browser.

## 9. Repository layout

```
CLAUDE.md                 rules every session follows (points here)
azure.yaml                azd project: one service (app) and three hooks
.dockerignore             allow-list: only the folders the image needs (never .env)
infra/
  main.bicep              app resource group, app module, Foundry role module
  app.bicep               registry, identity, Log Analytics, Container Apps environment, Container App
  foundry-roles.bicep     role assignments on the existing Foundry resource
  main.parameters.json    reads the azd environment
prototype/
  Dockerfile              builds the front end, then the Python image that serves it
  backend/                FastAPI app: api, orchestrator, gateway (foundry, fallback), agents_fallback,
                          rules, store, mocks, audit; tests/; scripts/ (deploy_agents, smoke_test, replay)
  frontend/               React (Vite): views/, chat/, components/
  foundry/
    agents/               one <code key>.json per Phase 1 agent
    instructions/         one <code key>.md per agent
  sample-data/            synthetic seeds and the two sample Excel offers
scripts/
  env_from_dotenv.py      copies the allowed .env names into the azd environment
  check_prereqs.py        section 10 checks; run by the pre-provision hook
  hooks/                  preprovision.sh, postprovision.sh, postdeploy.sh
.github/workflows/ci.yml  unit tests and front-end build on every push
```

## 10. Prerequisites (must be in place before anyone deploys)

### 10.1 Already in place

- **`.env` at the repo root.** It exists and is git-ignored (`.env` and `.env.*`). It holds the Foundry project details. **Never print its values, paste them into chat, commit them, or copy them into docs.** Refer to variables by name only. A git worktree doesn't have it; copy it in by hand.
- **A Foundry project with a model deployment**, in the resource group named in `.env`. Use a chat model deployment (for example a GPT-4.1 family model). The agents and the router both use it.

### 10.2 What `.env` holds and how each name is used

`scripts/env_from_dotenv.py` copies these into the `azd` environment under the names on the right. It never copies anything else, and never anything named like a key or secret.

| `.env` name | azd environment name | Used for |
|---|---|---|
| `AZURE_TENANT_ID` | `AZURE_TENANT_ID` | Sign-in tenant check |
| `AZURE_SUBSCRIPTION_ID` | `AZURE_SUBSCRIPTION_ID` | Where `azd` deploys |
| `AZURE_LOCATION` | `AZURE_LOCATION` | Region for the app's resources |
| `AZURE_RESOURCE_GROUP` | `FOUNDRY_RESOURCE_GROUP` and `AZURE_RESOURCE_GROUP` | The existing Foundry RG. `azd` deploys the app into the group named by `AZURE_RESOURCE_GROUP`, which is the same group |
| `AZURE_AI_FOUNDRY_RESOURCE_NAME` | `FOUNDRY_ACCOUNT_NAME` | Scope of the role assignments |
| `AZURE_AI_PROJECT_ENDPOINT` | `FOUNDRY_PROJECT_ENDPOINT` | Where agents are created and called |
| `AZURE_OPENAI_ENDPOINT` | `AZURE_OPENAI_ENDPOINT` | Model endpoint for the router. Must be the v1 address ending in `/openai/v1`; the app uses the OpenAI v1 API, which needs no API version |
| `AZURE_OPENAI_DEPLOYMENT` | `LLM_DEPLOYMENT` | Model for the agents and the router |
| `AZURE_OPENAI_API_VERSION` | **not copied** | Not used: the v1 API has no API version. It can stay in `.env` |
| `AZURE_OPENAI_API_KEY` | **not copied** | A person's manual check only. The app uses its managed identity. |
| `AZURE_ANTHROPIC_ENDPOINT`, `AZURE_CLAUDE_DEPLOYMENT` | not copied in Phase 1 | Open question 5 |

### 10.3 Still needed before the first deploy

| Prerequisite | Check |
|---|---|
| Azure CLI, Azure Developer CLI, Python 3.11, Node 20 | `az version`, `azd version`, `python3.11 --version`, `node --version` |
| Signed in to the `.env` tenant (shared by every local session until it expires; signed out on 1 Dec 2026) | `az account show`, `azd auth login --check-status` |
| Deployer has Contributor on the Foundry RG | `azd up` fails at step 2 if not. Confirmed 1 Dec 2026, with a read-only what-if |
| Deployer can assign roles in the Foundry RG (Owner, User Access Administrator or Role Based Access Control Administrator, no condition) | same. Confirmed 1 Dec 2026 |
| Deployer has Foundry User (formerly Azure AI User) or higher on the Foundry project (to create agents) | `deploy_agents.py` fails at step 3 if not. Confirmed 1 Dec 2026 |
| Resource providers registered: `Microsoft.App`, `Microsoft.ContainerRegistry`, `Microsoft.OperationalInsights`, `Microsoft.ManagedIdentity` | `check_prereqs.py` |
| Test environment for the hooks: `prototype/backend/.venv` with the requirements installed | `check_prereqs.py` |

`scripts/check_prereqs.py` checks every row it can and stops the deploy with a plain message if one fails. It never prints values from `.env`.

## 11. How to deploy

All commands run from the repo root.

### 11.1 First deploy

```bash
python3.11 -m venv prototype/backend/.venv
prototype/backend/.venv/bin/pip install -r prototype/backend/requirements.txt
az login --tenant <AZURE_TENANT_ID>
azd auth login --tenant-id <AZURE_TENANT_ID>
python3 scripts/env_from_dotenv.py rde-demo
azd up
```

`azd up` then:
1. **Pre-provision hook:** `check_prereqs.py`, the backend tests and the front-end tests. A failure stops here.
2. **Provision:** Bicep creates the app's resources in the Foundry RG and the role assignments on the Foundry resource.
3. **Post-provision hook:** `deploy_agents.py` creates a new version of the four Foundry agents.
4. **Deploy:** builds the image in the registry (front end and API together) and rolls out the Container App.
5. **Post-deploy hook:** `smoke_test.py` (section 8). It prints the app URL.

### 11.2 Redeploy after a change

| Changed | Command |
|---|---|
| App code (backend or front end) | `azd deploy` |
| Agent instructions or definitions | `prototype/backend/.venv/bin/python prototype/backend/scripts/deploy_agents.py`, then the smoke test |
| Infrastructure (`infra/`) | `azd up` (provision alone would leave the placeholder image running until the next deploy) |
| Not sure | `azd up` (safe to re-run) |

Smoke test on its own: `prototype/backend/.venv/bin/python prototype/backend/scripts/smoke_test.py "$(azd env get-value APP_URL)"`.

### 11.3 Run one agent on the fallback

```bash
azd env set AGENT_BACKENDS "deal_checker=fallback"
azd up
```

Set it to an empty value and run `azd up` again to go back to Foundry.

### 11.4 Reset the demo data before a rehearsal

Click **Reset demo data** under Demo controls, or:

```bash
curl -X POST "$(azd env get-value APP_URL)/api/admin/reset-demo"
```

### 11.5 Tear down

**Don't use `azd down`** (the `predown` hook blocks it). The app shares the Foundry resource group, so `azd down` would delete the Foundry resource, project and model deployments too. Instead, in the Azure portal, delete only the resources in the group tagged `azd-env-name=<env name>`: the Container App, Container Apps environment, container registry, managed identity and the app's Log Analytics workspace. The Foundry agents stay in the project; delete them in the Foundry portal if they're no longer needed.

## 12. Open questions for the pod

1. **Auto-approval threshold.** €250k is our default. It needs Priya's agreement (one of the four asks to leadership).
2. **Board threshold** for the early warning: not in the brief, so it needs an assumption or a clarification session. The plan also assumes an MU CFO tier at ACV €1M (`mu_cfo_acv_eur`); the brief defines that tier by margin and billing terms, not deal value, so it needs the same agreement.
3. **Comp impact.** Auto-approval moves bookings earlier, which could change commission timing. We flag it in the pitch and don't assume it away (brief C7).
4. **SSP gaps in the catalogue.** Some SKUs, such as `NX-AI-CAP-ENT`, have no published SSP, so no quote containing them can pass R5 without Finance. This backs the leadership ask to publish the missing SSPs.
5. **Claude deployment.** Every agent uses `LLM_DEPLOYMENT`. Whether any agent should use the Claude deployment in `.env` depends on which models our Foundry project supports for agents; check before changing an agent's definition.
6. **Sign-in.** Phase 1 has a public URL with synthetic data. Confirm that is acceptable for the pitch, or add Entra sign-in to the Container App (a small change, but it needs an app registration in the tenant).
7. **App resource group.** Resolved 1 Dec 2026: the deployer can't create a resource group, so the app is deployed into the existing Foundry RG and a `predown` hook blocks `azd down` (section 4.4).
8. **DoA threshold for QE test 25.** The QE scenarios assume a €1M ACV DoA threshold "until confirmed". The code already uses `mu_cfo_acv_eur` = €1M to add the MU CFO to the chain (open question 2). Both numbers are still unconfirmed. `Q-2025-00061` (€2.98M) also crosses the assumed €2M Board threshold. Its header says USD, but the app treats every amount as EUR.
9. **Meeting summary capture decisions still open:** see [addendum](2026-12-01-meeting-summary-capture-design.md) section 12 (generic product words such as "HCM users", drafts on Closed opportunities, and QE tests that need a write on another seller's quote).
