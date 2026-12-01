# Phase 1 build: one small session per task, in dependency order

**Plans being executed:**
- `docs/superpowers/plans/2026-12-01-deal-assistant-phase1-foundry.md` (the Foundry plan, 18 tasks; sessions **F01–F18**)
- `docs/superpowers/plans/2026-12-01-conversation-layer.md` (the conversation layer, 7 tasks; sessions **C1–C7**)

**Replaces:** `2026-12-01-phase1-parallel-sessions.md` (written for the superseded local plan).
**Status:** Wave 1 (F01, F12, C1, C7) is done and merged (PR #3). Waves 2 onwards are run by the coordinating Cursor agent, one wave at a time; check with the pod before starting any session here yourself, so no task is built twice.

Each session does **one task** on its own branch and opens a pull request into `main`. A session may start as soon as everything in its **Needs** column is merged into `main`. Sessions in the same wave don't depend on each other and can run at the same time.

---

## 1. Dependency map

```
 FOUNDRY BACKEND                       FRONT END              CONVERSATION LAYER        DEPLOY
 F01 scaffold, CSV loader              F12 scaffold, Card     C1 ports, catalogue       F15 image, deploy scripts (needs F01)
  └─▶ F02 DealStore                     └─▶ F13 views, chat    ├─▶ C2 understanders       │
       ├─▶ F03 rules + replay                   │              └─▶ C3 policy              │
       │    ├─▶ F04 config + deal checker       │                   └─▶ C4 service        │
       │    └─▶ F06 capture (needs F02, F03)    │                        ├─▶ C5 queue     │
       └─▶ F05 routing + guardrails             │                        └─▶ C6 utterances│
 F04 + F05 + F06 ─▶ F07 gateway, LLM, audit     │              C7 agent docs (no deps)    │
                     ├─▶ F08 workflow engine    │                                         │
                     │    └─▶ F09 chat (needs F08 + C4, C5, C6)                           │
                     │         └─▶ F10 views + HTTP API                                   │
                     │              └─▶ F11 demo-path test                                │
                     └─▶ F14 Foundry agent definitions                                    │
                              └──────────────▶ F16 infra, azd, CI (needs F13, F14, F15) ◀─┘
                                                     │
                     F11 + F16 + C5 + C6 ──────────▶ F17 FIRST DEPLOY (a person with Azure rights)
                                                     └─▶ F18 README and status
```

| Session | Plan task | Needs merged on `main` | Why |
|---|---|---|---|
| F01 | Foundry 1 | none | Creates `config.py`, `db.py`, `conftest.py`, seeds, `pytest.ini` |
| F02 | Foundry 2 | F01 | `deal_store.py` imports `store.db` |
| F03 | Foundry 3 | F02 | Rules read `DealStore.bundle`, `catalogue`, `term_years` |
| F04 | Foundry 4 | F03 | Imports `Issue`, `check` |
| F05 | Foundry 5 | F02 | Needs only `DealStore` and `Settings` |
| F06 | Foundry 6 | F02, F03 | Uses `DealStore.create_quote`; its test calls `rules.engine.check` |
| F07 | Foundry 7 | F04, F05, F06 | `gateway/fallback.py` imports all four fallback agents |
| F08 | Foundry 8 | F07 | Uses everything from Tasks 2–7 |
| F09 | Foundry 9 | F08, C4, C5, C6 | Wires the conversation package into chat |
| F10 | Foundry 10 | F09 | API wires all services |
| F11 | Foundry 11 | F10 | Demo path over HTTP |
| F12 | Foundry 12 | none | Codes against the API contract in the plan; Vitest mocks `fetch` |
| F13 | Foundry 13 | F12 | Uses `api`, `runAction`, `Card`, `StatusPill` |
| F14 | Foundry 14 | F07 | Its test imports `TASKS` from `app.gateway.foundry` |
| F15 | Foundry 15 | F01 | Tests run under `pytest.ini`; scripts are standard library only |
| F16 | Foundry 16 | F13, F14, F15 | Hooks call `deploy_agents.py` and `smoke_test.py`; CI builds the front end |
| F17 | Foundry 17 | F11, F16, C5, C6 | Everything; the only session that touches Azure |
| F18 | Foundry 18 | F17 | Records the deployed URL |
| C1 | Conversation 1 | none | Package skeleton, ports, catalogue, fakes |
| C2 | Conversation 2 | C1 | Uses `Catalogue`, `Intent`, `Deals`, `Model` |
| C3 | Conversation 3 | C1 | Uses `Catalogue`, `PHASE_TEXT`, `Intent`, `Deals` |
| C4 | Conversation 4 | C2, C3 | Uses everything above |
| C5 | Conversation 5 | C4 | Tests `ConversationService` |
| C6 | Conversation 6 | C4 | Tests `ConversationService` |
| C7 | Conversation 7 | none | Docs only |

**Critical path:** F01 → F02 → F03 → F04 → F07 → F08 → F09 → F10 → F11 → F17 → F18. Everything else runs beside it.

**Shared files to watch:**
- `prototype/backend/tests/conftest.py` gets a fixture block appended by F02, F05, F07, F08 and F09. Only F05 can run at the same time as another of them, and the conflict is trivial (keep both blocks).
- F01 and C1 both create `prototype/backend/pytest.ini` and an empty `app/__init__.py`. F08 and C1 both create an empty `app/orchestrator/__init__.py`. The contents are identical, so the merges are clean. If the file already exists, keep it.

---

## 2. Waves

Start every session in a wave at the same time. Merge its pull requests, then start the next wave. (You may start a session earlier if its Needs are already merged; the waves are just the simplest order.)

| Wave | Sessions (run in parallel) | Merge before the next wave |
|---|---|---|
| **1** | F01 · F12 · C1 · C7 | all four |
| **2** | F02 · F13 · F15 · C2 · C3 | all five |
| **3** | F03 · F05 · C4 | all three |
| **4** | F04 · F06 · C5 · C6 | all four |
| **5** | F07 | F07 |
| **6** | F08 · F14 | both |
| **7** | F09 · F16 | both |
| **8** | F10 | F10 |
| **9** | F11 | F11 |
| **10** | F17 (a person with Azure rights must be present) | nothing to merge unless a fix was needed |
| **11** | F18 | F18 |

25 sessions in 11 waves. Waves 1–4 have the most parallel work (up to five sessions).

---

## 3. Rules every session follows

Every prompt below says "follow section 3". This is that section.

1. **Start from the latest `main`.** Pull it. Check that the files your Needs sessions create exist. If one is missing, stop and say which.
2. **Work on a new branch** cut from `main` (use whatever branch name your tool requires).
3. **Read first:** `CLAUDE.md`; the plan's Goal, Global Constraints and File structure; then your task in full.
4. **Follow the task exactly.** The plan already contains the code and the tests. Step by step: write the test, see it fail, add the code, see it pass, commit with the message the plan gives. Don't redesign. If the plan is wrong, stop and report the step, the error and your proposed fix. Never change a name in a task's "Produces" line: later sessions import it.
5. **Touch only the files your task lists.** In `tests/conftest.py`, append your block at the end and change nothing else.
6. **No local app.** Never start uvicorn, a Vite dev server or a local demo. Unit tests are the only local runs. No Azure calls (F17 is the only exception).
7. **Secrets.** Never print, paste or commit `.env` values. Add files by path, never `git add -A`. Never commit `.venv/`, `node_modules/`, `*.db`, `prototype/frontend/dist/` or `.env`.
8. **Python:** the virtualenv is `prototype/backend/.venv` with Python 3.11 and `requirements.txt` installed. Create it if it's missing. If Python 3.11 can't be installed, use 3.12 and say so in your report.
9. **Before you finish:** the whole backend suite is green (`cd prototype/backend && .venv/bin/pytest -q`). Front-end sessions also run `cd prototype/frontend && npm test && npm run build`.
10. **Finish:** push the branch and open a pull request into `main` titled `Phase 1 <session id>: <task name>`. **Don't merge it.**
11. **Final report:** branch, pull request link, commit per task, the last lines of the test output, anything you did differently from the plan and why, open questions.

---

## 4. Prompts (copy one into a new session)

### Wave 1

#### F01 · Backend scaffold, seed data and CSV loader

```
You are session F01 of the Deal Assistant Phase 1 build.
Follow section 3 of docs/superpowers/plans/2026-12-01-phase1-foundry-sessions.md.
Needs: nothing.

Do Task 1 ("Backend scaffold, seed data and CSV loader") of
docs/superpowers/plans/2026-12-01-deal-assistant-phase1-foundry.md exactly as written:
requirements.txt, pytest.ini, config.py (Settings, load_settings, AGENT_NAMES, _backends),
store/db.py (connect, insert_rows, reset), seeds approvers.json and synthetic_opportunities.csv,
conftest.py with the settings fixture, test_store.py, test_config.py, and the .gitignore additions.

You are on the critical path: keep every name in the task's "Produces" line exactly as written.
Done when: .venv/bin/pytest -q is green, one commit, pull request open.
```

#### F12 · Front end scaffold, API client and shared Card component

```
You are session F12 of the Deal Assistant Phase 1 build.
Follow section 3 of docs/superpowers/plans/2026-12-01-phase1-foundry-sessions.md.
Needs: nothing. The backend does not exist yet; that is expected.

Do Task 12 ("Front end scaffold, API client and shared Card component") of
docs/superpowers/plans/2026-12-01-deal-assistant-phase1-foundry.md exactly as written.
Read Task 10's route list and Task 8's card shapes to understand what you code against; don't implement them.
Use the exact package versions in the plan. Run npm install only inside prototype/frontend and commit
package-lock.json (the image build uses npm ci). There is no dev script on purpose.
Touch nothing under prototype/backend.

Done when: npm test and npm run build pass, one commit, pull request open.
```

#### C1 · Conversation layer: ports, catalogue and test fakes

```
You are session C1 of the Deal Assistant Phase 1 build.
Follow section 3 of docs/superpowers/plans/2026-12-01-phase1-foundry-sessions.md.
Needs: nothing.

Do Task 1 ("Ports, catalogue and test fakes") of docs/superpowers/plans/2026-12-01-conversation-layer.md
exactly as written. Read the conversation spec docs/superpowers/specs/2026-12-01-conversation-layer-design.md
sections 3-7 first.
Create pytest.ini, app/__init__.py and app/orchestrator/__init__.py only if they are missing (session F01
creates identical files). The package is standard library only; the venv needs only pytest if F01 hasn't
merged yet.

Done when: .venv/bin/pytest tests/conversation -q is green, one commit, pull request open.
```

#### C7 · Point the agent docs at the conversation design

```
You are session C7 of the Deal Assistant Phase 1 build.
Follow section 3 of docs/superpowers/plans/2026-12-01-phase1-foundry-sessions.md (rules 8 and 9 don't
apply: this is docs only).
Needs: nothing.

Do Task 7 ("Point the agent docs at the new design") of docs/superpowers/plans/2026-12-01-conversation-layer.md
exactly as written: docs/agents/orchestrator.md (sections 6, 9, 10, 12) and docs/agents/renewal.md
(the handoff field uses the shared contract from the conversation spec section 5).
Touch no other file.

Done when: one commit, pull request open.
```

### Wave 2

#### F02 · DealStore

```
You are session F02 of the Deal Assistant Phase 1 build.
Follow section 3 of docs/superpowers/plans/2026-12-01-phase1-foundry-sessions.md.
Needs on main: F01 (prototype/backend/app/store/db.py exists).

Do Task 2 ("DealStore: typed reads, working versions, change operations") of
docs/superpowers/plans/2026-12-01-deal-assistant-phase1-foundry.md exactly as written.
Append the store fixture to the end of tests/conftest.py; change nothing else there.
Keep DealStore's method names and term_years exactly as the task's "Produces" line says:
F03, F05 and F06 import them.

Done when: .venv/bin/pytest -q is green, one commit, pull request open.
```

#### F13 · Workspace views, chat panel and app shell

```
You are session F13 of the Deal Assistant Phase 1 build.
Follow section 3 of docs/superpowers/plans/2026-12-01-phase1-foundry-sessions.md.
Needs on main: F12 (prototype/frontend/src/components/Card.jsx exists).

Do Task 13 ("Workspace views, chat panel and app shell") of
docs/superpowers/plans/2026-12-01-deal-assistant-phase1-foundry.md exactly as written:
App.jsx, chat/ChatPanel.jsx and the seven views. Card and ChatPanel must render the clarify and next_step
card types (each option button posts its message as a chat message).
You cannot run the app against a backend; say so plainly rather than claiming it works end to end.

Done when: npm test and npm run build pass, one commit, pull request open.
```

#### F15 · Container image and the deploy scripts

```
You are session F15 of the Deal Assistant Phase 1 build.
Follow section 3 of docs/superpowers/plans/2026-12-01-phase1-foundry-sessions.md.
Needs on main: F01 (prototype/backend/pytest.ini and requirements.txt exist).

Do Task 15 ("Container image and the deploy scripts") of
docs/superpowers/plans/2026-12-01-deal-assistant-phase1-foundry.md exactly as written:
prototype/Dockerfile, .dockerignore (allow-list starting with *), scripts/env_from_dotenv.py,
scripts/check_prereqs.py, prototype/backend/scripts/smoke_test.py and their two test files.
Don't build the image and don't call Azure or azd. env_from_dotenv.py must never copy a key or secret.

Done when: .venv/bin/pytest -q is green, one commit, pull request open.
```

#### C2 · Conversation layer: pre-pass and understanders

```
You are session C2 of the Deal Assistant Phase 1 build.
Follow section 3 of docs/superpowers/plans/2026-12-01-phase1-foundry-sessions.md.
Needs on main: C1 (prototype/backend/app/orchestrator/conversation/catalogue.py exists).

Do Task 2 ("Pre-pass and understanders") of docs/superpowers/plans/2026-12-01-conversation-layer.md
exactly as written: understand.py and tests/conversation/test_understand.py. Touch no other file
(C3 works on policy.py at the same time).

Done when: .venv/bin/pytest tests/conversation -q is green, one commit, pull request open.
```

#### C3 · Conversation layer: policy

```
You are session C3 of the Deal Assistant Phase 1 build.
Follow section 3 of docs/superpowers/plans/2026-12-01-phase1-foundry-sessions.md.
Needs on main: C1 (prototype/backend/app/orchestrator/conversation/catalogue.py exists).

Do Task 3 ("Policy") of docs/superpowers/plans/2026-12-01-conversation-layer.md exactly as written:
policy.py and tests/conversation/test_policy.py. Touch no other file (C2 works on understand.py at the
same time). Rules P1-P8 must apply in the spec's order; approve is always refused.

Done when: .venv/bin/pytest tests/conversation -q is green, one commit, pull request open.
```

### Wave 3

#### F03 · Rules tool (rule set v1) and replay

```
You are session F03 of the Deal Assistant Phase 1 build.
Follow section 3 of docs/superpowers/plans/2026-12-01-phase1-foundry-sessions.md.
Needs on main: F02 (prototype/backend/app/store/deal_store.py exists).

Do Task 3 ("Rules tool (rule set v1) and replay") of
docs/superpowers/plans/2026-12-01-deal-assistant-phase1-foundry.md exactly as written:
rules/ruleset.py, rules/engine.py (R1, R3-R11; there is no R2 by decision), scripts/replay.py, tests/test_rules.py.
The replay must reproduce the spec's numbers: at least one red issue on 44 of 49 rejected quotes and 17 of
18 approved. Q-2025-00033 must fail R3 (about 22%), R5, R7 (amber) and R11. If the numbers differ, debug;
never change the expected numbers to make a test pass.

Done when: .venv/bin/pytest -q is green, .venv/bin/python -m scripts.replay prints the expected counts,
one commit, pull request open.
```

#### F05 · Directory mock (M365), Routing agent and guardrails

```
You are session F05 of the Deal Assistant Phase 1 build.
Follow section 3 of docs/superpowers/plans/2026-12-01-phase1-foundry-sessions.md.
Needs on main: F02 (prototype/backend/app/store/deal_store.py exists).

Do Task 5 ("Directory mock (M365), Routing agent and guardrails") of
docs/superpowers/plans/2026-12-01-deal-assistant-phase1-foundry.md exactly as written:
mocks/m365.py, agents_fallback/routing.py, guardrails.py, tests/test_routing.py.
Append the directory fixture to the end of tests/conftest.py; change nothing else there.
Don't import rules/ or agents_fallback/fixes.py (F03/F04 build them in parallel). If the task's code
imports them, stop and report instead of stubbing.
The tests must prove: auto-approve only under EUR 250k with nothing open and every line pre-approved and in
its band; an auto-approval at or above the limit raises GuardrailError; another AE's quote is refused;
out of office proposes the Super Approver.

Done when: .venv/bin/pytest -q is green, one commit, pull request open.
```

#### C4 · Conversation layer: service, state and typed confirms

```
You are session C4 of the Deal Assistant Phase 1 build.
Follow section 3 of docs/superpowers/plans/2026-12-01-phase1-foundry-sessions.md.
Needs on main: C2 and C3 (understand.py and policy.py exist in app/orchestrator/conversation/).

Do Task 4 ("Service: state, single actions and typed confirms") of
docs/superpowers/plans/2026-12-01-conversation-layer.md exactly as written: service.py and
tests/conversation/test_service.py. A typed "yes" confirms only the single pending card of the same user,
under 30 minutes old; tokens and run ids never reach the model.
Keep ConversationService, StateStore and SCHEMA exactly as the task's "Produces" line says: F09 imports them.

Done when: .venv/bin/pytest tests/conversation -q is green, one commit, pull request open.
```

### Wave 4

#### F04 · Configuration and Deal checker agents

```
You are session F04 of the Deal Assistant Phase 1 build.
Follow section 3 of docs/superpowers/plans/2026-12-01-phase1-foundry-sessions.md.
Needs on main: F03 (prototype/backend/app/rules/engine.py exists).

Do Task 4 ("Configuration and Deal checker agents: issues, fix buckets and proposed changes") of
docs/superpowers/plans/2026-12-01-deal-assistant-phase1-foundry.md exactly as written:
agents_fallback/fixes.py, configuration.py (R3, R4, R6, R7), deal_checker.py (R1, R5, R10, R11;
R8/R9 as "AE must provide"), tests/test_fix_agents.py.
Don't touch routing.py, capture.py, guardrails.py or mocks/.

Done when: .venv/bin/pytest -q is green, one commit, pull request open.
```

#### F06 · Capture agent and sample Excel offers

```
You are session F06 of the Deal Assistant Phase 1 build.
Follow section 3 of docs/superpowers/plans/2026-12-01-phase1-foundry-sessions.md.
Needs on main: F02 and F03 (deal_store.py and rules/engine.py exist).

Do Task 6 ("Capture agent (was Quote Prep) and sample Excel offers") of
docs/superpowers/plans/2026-12-01-deal-assistant-phase1-foundry.md exactly as written:
agents_fallback/capture.py, scripts/make_sample_offers.py, tests/test_capture.py, and the two generated
files prototype/sample-data/offer-chicago-manufacturing.xlsx and offer-munich-tech-upsell.xlsx
(generate them with the script, then commit them).
The Chicago offer has exactly one line below LEP (Supply Chain); the Munich offer is all pre-approved SKUs
inside their bands and under EUR 250k. Don't touch conftest.py.

Done when: .venv/bin/pytest -q is green, one commit, pull request open. Report each offer's ACV and line count.
```

#### C5 · Conversation layer: queue, button confirms and "unclear twice"

```
You are session C5 of the Deal Assistant Phase 1 build.
Follow section 3 of docs/superpowers/plans/2026-12-01-phase1-foundry-sessions.md.
Needs on main: C4 (app/orchestrator/conversation/service.py exists).

Do Task 5 ("Queue, button confirms and 'unclear twice'") of
docs/superpowers/plans/2026-12-01-conversation-layer.md exactly as written: tests/conversation/test_queue.py.
Change service.py only if a test fails, and say exactly what you changed (C6 runs at the same time and
may also touch it).

Done when: .venv/bin/pytest tests/conversation -q is green, one commit, pull request open.
```

#### C6 · Conversation layer: test message set and the hard gate

```
You are session C6 of the Deal Assistant Phase 1 build.
Follow section 3 of docs/superpowers/plans/2026-12-01-phase1-foundry-sessions.md.
Needs on main: C4 (app/orchestrator/conversation/service.py exists).

Do Task 6 ("Test message set and the hard gate") of docs/superpowers/plans/2026-12-01-conversation-layer.md
exactly as written: tests/conversation/utterances.toml and test_utterances.py (and intents.toml keywords
only if needed).
Targets: the hard gate is 100% (no write ever starts from a question, a refused intent or file content);
keyword mode is at least 90% correct on Phase 1 lines. Never lower a target to pass.

Done when: .venv/bin/pytest tests/conversation -q is green, one commit, pull request open.
Report the keyword-mode accuracy.
```

### Wave 5

#### F07 · Explainer, LLM client, audit log and the gateway

```
You are session F07 of the Deal Assistant Phase 1 build.
Follow section 3 of docs/superpowers/plans/2026-12-01-phase1-foundry-sessions.md.
Needs on main: F04, F05 and F06 (agents_fallback/ has configuration.py, deal_checker.py, routing.py, capture.py).

Do Task 7 ("Explainer, LLM client, audit log and the gateway (fallback + Foundry)") of
docs/superpowers/plans/2026-12-01-deal-assistant-phase1-foundry.md exactly as written.
llm.py uses the OpenAI v1 client (OpenAI(base_url=AZURE_OPENAI_ENDPOINT), no API version) and has
probe(); its tests are in the task. Append the audit, llm and gateway fixtures to the end of
tests/conftest.py. No real Foundry or model calls: every test uses fakes.

Done when: .venv/bin/pytest -q is green, one commit, pull request open.
```

### Wave 6

#### F08 · Workflow engine (W1–W5), event bus, nudges

```
You are session F08 of the Deal Assistant Phase 1 build.
Follow section 3 of docs/superpowers/plans/2026-12-01-phase1-foundry-sessions.md.
Needs on main: F07 (app/gateway/foundry.py exists).

Do Task 8 ("Workflow engine (W1-W5), event bus, nudges") of
docs/superpowers/plans/2026-12-01-deal-assistant-phase1-foundry.md exactly as written:
orchestrator/events.py, orchestrator/workflows.py, tests/test_workflows.py, tests/test_foundry_explanations.py.
app/orchestrator/__init__.py may already exist (C1 created it, empty); keep it.
Append the bus and engine fixtures to the end of tests/conftest.py.
The tests must prove: no write without the owner's confirmation token; apply-fix re-runs only the affected
rules; submit routes correctly either side of EUR 250k.

Done when: .venv/bin/pytest -q is green, one commit, pull request open.
```

#### F14 · Foundry agent definitions and the deploy script

```
You are session F14 of the Deal Assistant Phase 1 build.
Follow section 3 of docs/superpowers/plans/2026-12-01-phase1-foundry-sessions.md.
Needs on main: F07 (app/gateway/foundry.py with TASKS exists).

Do Task 14 ("Foundry agent definitions and the deploy script") of
docs/superpowers/plans/2026-12-01-deal-assistant-phase1-foundry.md exactly as written:
prototype/foundry/agents/*.json and prototype/foundry/instructions/*.md for capture, configuration,
deal_checker and routing; prototype/backend/scripts/deploy_agents.py; tests/test_foundry_agents.py.
Don't run deploy_agents.py against Azure; the test uses a fake client. Agents only write wording:
the instructions must say they never decide or change a number.

Done when: .venv/bin/pytest -q is green, one commit, pull request open.
```

### Wave 7

#### F09 · Chat: wire in the conversation layer, plus read-only Ask (W6)

```
You are session F09 of the Deal Assistant Phase 1 build.
Follow section 3 of docs/superpowers/plans/2026-12-01-phase1-foundry-sessions.md.
Needs on main: F08, C4, C5 and C6 (orchestrator/workflows.py and conversation/service.py exist,
and .venv/bin/pytest tests/conversation -q is green on main).

Do Task 9 ("Chat: wire in the conversation layer, plus read-only Ask (W6)") of
docs/superpowers/plans/2026-12-01-deal-assistant-phase1-foundry.md exactly as written:
orchestrator/ask.py, orchestrator/chat.py (EngineAdapter, DealsAdapter, ChatService), tests/test_router_chat.py.
Append the chat fixture to the end of tests/conftest.py. Don't change the conversation package; if it
doesn't fit, stop and report.
The tests must prove: "can I submit this?" never submits; a plain "submit it" asks first; Ask (W6) has no
write path.

Done when: .venv/bin/pytest -q is green (including tests/conversation), one commit, pull request open.
```

#### F16 · Infrastructure (Bicep), azd project, hooks and CI

```
You are session F16 of the Deal Assistant Phase 1 build.
Follow section 3 of docs/superpowers/plans/2026-12-01-phase1-foundry-sessions.md.
Needs on main: F13, F14 and F15 (prototype/frontend/package-lock.json,
prototype/backend/scripts/deploy_agents.py and prototype/backend/scripts/smoke_test.py exist).

Do Task 16 ("Infrastructure (Bicep), azd project, hooks and CI") of
docs/superpowers/plans/2026-12-01-deal-assistant-phase1-foundry.md exactly as written:
infra/main.bicep, app.bicep, foundry-roles.bicep, main.parameters.json, azure.yaml,
scripts/hooks/*.sh and .github/workflows/ci.yml.
Install the Azure CLI if it is missing, only to run az bicep build (no sign-in needed). Never run
azd provision, azd up or any az command that changes Azure.
The app is deployed into the existing Foundry resource group (resource-group-scoped Bicep; the deployer
has no subscription-level rights). The predown hook must block azd down. The Bicep warning BCP334 on the
registry name length is expected.

Done when: az bicep build --file infra/main.bicep compiles, the sh -n hook check prints ok,
.venv/bin/pytest -q is green, one commit, pull request open.
```

### Wave 8

#### F10 · Views and the HTTP API (with kill switch)

```
You are session F10 of the Deal Assistant Phase 1 build.
Follow section 3 of docs/superpowers/plans/2026-12-01-phase1-foundry-sessions.md.
Needs on main: F09 (orchestrator/chat.py exists).

Do Task 10 ("Views and the HTTP API (with kill switch)") of
docs/superpowers/plans/2026-12-01-deal-assistant-phase1-foundry.md exactly as written:
app/views.py, app/api.py, app/main.py, tests/test_api.py.
/api/health takes llm_mode from llm.probe() and is a sync route. AGENTS_ENABLED=false makes workflow and
chat routes return 503 while views stay readable. Test with FastAPI's TestClient only; never start uvicorn.

tests/test_foundry_explanations.py::test_views_never_call_agents must now run, not skip (it skipped until
app/views.py existed); check with pytest -rs.

Done when: .venv/bin/pytest -q is green, one commit, pull request open. List the final API routes in your report.
```

### Wave 9

#### F11 · Backend demo-path test

```
You are session F11 of the Deal Assistant Phase 1 build.
Follow section 3 of docs/superpowers/plans/2026-12-01-phase1-foundry-sessions.md.
Needs on main: F10 (app/api.py exists).

Do Task 11 ("Backend demo-path test (no LLM key)") of
docs/superpowers/plans/2026-12-01-deal-assistant-phase1-foundry.md exactly as written:
tests/test_demo_path.py, the spec's section 5.5 demo path over HTTP with no Foundry and no model.
Also compare every call in prototype/frontend/src/api.js with the routes in app/api.py (path, method,
parameters, fields the views read) and list any mismatch. Don't fix the front end in this session;
report the mismatches.

Done when: .venv/bin/pytest -q is green, one commit, pull request open.
```

### Wave 10

#### F17 · First deploy and the demo walk-through

```
You are session F17 of the Deal Assistant Phase 1 build: the first deploy.
Follow section 3 of docs/superpowers/plans/2026-12-01-phase1-foundry-sessions.md, except rule 6: this
session is allowed to call Azure.
Needs on main: everything (F01-F16, C1-C7). Check that .venv/bin/pytest -q and
(cd prototype/frontend && npm test && npm run build) are green on main before anything else.

Do Task 17 ("First deploy and the demo walk-through") of
docs/superpowers/plans/2026-12-01-deal-assistant-phase1-foundry.md, following spec section 11.1.
- .env must be at the repo root (a worktree doesn't have it: copy it in by hand). Never print its values.
- Install what's missing: Azure CLI, Azure Developer CLI, Python 3.11, Node 20.
- Sign-in: a person with Contributor and role-assignment rights on the Foundry resource group and Foundry
  User (formerly Azure AI User) on the Foundry project must sign in (az login --tenant ..., azd auth login --tenant-id ...). On a machine
  without a browser use --use-device-code and show the person the code.
- Then python3 scripts/env_from_dotenv.py rde-demo and azd up.
- If the smoke test fails right after the first deploy, wait five minutes (role assignments take time),
  re-run only the smoke test, and only then change anything.
- A fix to a file goes into a separate commit on this branch, with the owning task named in the message.

Done when: azd up ends with the smoke test's OK line. Report the app URL. A person then walks the demo
path (spec 5.5) in the browser and finishes with Reset demo data.
```

### Wave 11

#### F18 · Run instructions and status update

```
You are session F18 of the Deal Assistant Phase 1 build.
Follow section 3 of docs/superpowers/plans/2026-12-01-phase1-foundry-sessions.md.
Needs: F17 done (the app is deployed and the smoke test passed). You need the app URL and the date.

Do Task 18 ("Run instructions and status update") of
docs/superpowers/plans/2026-12-01-deal-assistant-phase1-foundry.md exactly as written:
prototype/README.md, the "Working demo" row in README.md, and the Status section of CLAUDE.md.
Also mark docs/superpowers/plans/2026-12-01-phase1-foundry-sessions.md as done at the top.

Done when: one commit, pull request open.
```
