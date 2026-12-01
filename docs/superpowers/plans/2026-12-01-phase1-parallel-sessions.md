# Phase 1 build: parallel sessions, dependency map and prompts

> **SUPERSEDED (1 Dec 2026).** This plan was written for a local build. The spec is now Foundry-first (see the spec sections 10 and 11, and `CLAUDE.md`). Do not execute this plan. Use `docs/superpowers/plans/2026-12-01-deal-assistant-phase1-foundry.md` instead, with the session prompts in `docs/superpowers/plans/2026-12-01-phase1-foundry-sessions.md`.

**Plan being executed:** `docs/superpowers/plans/2026-12-01-deal-assistant-phase1.md` (14 tasks, full code in the plan)
**Spec:** `docs/superpowers/specs/2026-12-01-deal-assistant-design.md`
**Status:** Draft. Nothing has been started.

---

## 1. Dependency map (from the plan's "Consumes" lines and imports)

```
 BACKEND                                                         FRONTEND (independent)
 T1 scaffold, seeds, CSV loader                                  T12 Vite scaffold, api.js, Card
  └─▶ T2 DealStore                                                └─▶ T13 views, chat panel, app shell
       ├─▶ T3 Rules tool + replay                                        │
       │    ├─▶ T4 Configuration + Deal checker agents                   │
       │    └─▶ T6 Capture agent + sample Excel offers                   │
       └─▶ T5 M365 mock, Routing agent, guardrails                       │
                                                                         │
 T4 + T5 + T6 ─▶ T7 Explainer, LLM, audit, AgentGateway                  │
                  └─▶ T8 WorkflowEngine W1–W5, events                    │
                       └─▶ T9 Router, Ask W6, ChatService                │
                            └─▶ T10 Views + HTTP API                     │
                                 └─▶ T11 Backend demo-path test          │
                                          └───────────┬──────────────────┘
                                                      ▼
                                        T14 README + live end-to-end demo check
```

| Task | Needs | Why (from the plan) |
|---|---|---|
| T1 | — | Creates `config.py`, `store/db.py`, `conftest.py`, seeds, `.gitignore` |
| T2 | T1 | `deal_store.py` imports `store.db` |
| T3 | T2 | `rules/engine.py` imports `store.deal_store.term_years`; replay uses `DealStore` |
| T4 | T3 | Imports `rules.engine.Issue, check` and `RULESET` |
| T5 | T2 | Consumes only `DealStore` and `Settings` (no rules) |
| T6 | T2, T3 | Uses `DealStore.create_quote`; its test calls `rules.engine.check` |
| T7 | T4, T5, T6 | `gateway/local.py` imports capture, configuration, deal_checker, routing |
| T8 → T11 | previous task | Strict chain: engine → chat → API → demo test |
| T12 | — | Consumes the API *contract* only; Vitest mocks fetch |
| T13 | T12 | Uses `api`, `runAction`, `Card`, `StatusPill` |
| T14 | T11, T13 | Docs and the live run need both halves |

**Critical path:** T1 → T2 → T3 → T4 → T7 → T8 → T9 → T10 → T11 → T14. Parallel lanes only shorten the side branches (T5, T6, frontend), so the backend core stays one person's lane end to end where it can.

**Shared-file hot spot:** `prototype/backend/tests/conftest.py` is appended to by T2, T5, T7, T8, T9. Only T5 touches it while running in parallel with others, so the only conflict to expect is T5's `directory` fixture block. Resolve by keeping both blocks.

---

## 2. Sessions and waves

| Wave | Session | Tasks | Branch (own worktree) | Starts from | Can start when |
|---|---|---|---|---|---|
| 1 | **S1 Backend foundation** | T1, T2 | `p1/s1-foundation` | `main` | Now |
| 1 | **S2 Frontend** | T12, T13 | `p1/s2-frontend` | `main` | Now |
| 2 | **S3 Rules + fix agents** | T3, T4 | `p1/s3-rules-agents` | `main` after Gate A | Gate A |
| 2 | **S4 Routing + guardrails** | T5 | `p1/s4-routing` | `main` after Gate A | Gate A |
| 2b | **S5 Capture** | T6 | `p1/s5-capture` | `main` after Gate B | Gate B (T3 merged) |
| 3 | **S6 Orchestrator + API** | T7, T8, T9, T10, T11 | `p1/s6-orchestrator` | `main` after Gate C | Gate C |
| 4 | **S7 Integration + demo** | T14, live run, finish | `p1/s7-integration` | `main` after Gate D | Gate D |

**Gates (done by the integrator: this coordinating session, or you by hand):**

| Gate | Condition | Merge into `main` (local, no push) |
|---|---|---|
| A | S1 reports T1+T2 green | `git merge --no-ff p1/s1-foundation` |
| B | S3 reports T3 green and gives its commit sha | `git merge --no-ff <T3 sha>` (S3 keeps going on T4) |
| C | S3 (T4), S4 (T5), S5 (T6) all green | merge `p1/s3-rules-agents`, then `p1/s4-routing`, then `p1/s5-capture`; run `pytest -q` on main |
| D | S6 green (T11 passes) and S2 green | merge `p1/s6-orchestrator`, then `p1/s2-frontend` |

At every gate the integrator runs the full backend suite on `main` before the next wave starts: `cd prototype/backend && .venv/bin/pytest -q`.

Best-case timeline: Wave 1 (S1 ‖ S2) → Wave 2 (S3 ‖ S4, then S5 joins at Gate B) → Wave 3 (S6, while S2 can still be finishing) → Wave 4 (S7). Five sessions can overlap at the peak.

---

## 3. Rules every session follows (repeated in each prompt)

1. Superpowers skills: start with `superpowers:executing-plans` for your task range (or `superpowers:subagent-driven-development` if you want a fresh subagent per task with review). Use `superpowers:systematic-debugging` the moment a test fails unexpectedly, `superpowers:verification-before-completion` before you claim anything is done, and `superpowers:finishing-a-development-branch` at the end, choosing **"keep the branch, don't merge"**: the integrator merges.
2. The plan already contains the code and the tests. Follow it step by step: write the test, see it fail, add the code, see it pass, commit. Do not redesign. If the plan is wrong, stop and report the exact step, error and your proposed fix; don't silently change contracts other tasks consume.
3. Touch only the files your tasks list. `conftest.py`: append your fixture block at the end, never edit others.
4. Global Constraints in the plan (lines 20–34) are non-negotiable: Python 3.9 syntax, no hard deletes, no writes without a token, no secrets, rule set `v1`.
5. Never `git add -A`. Add files by path. Never commit `.venv/`, `node_modules/`, `*.db`, `.env`.
6. Commit per task with the message the plan gives. Never push, never merge into `main`.
7. Final report (your last message): branch name, commit shas per task, test command and its last output lines, anything you changed versus the plan and why, open questions.

---

## 4. Prompts (copy one into a new session)

### S1 · Backend foundation (Tasks 1–2) · Wave 1

```
You are session S1 of a parallel build of Deal Assistant Phase 1 in /Users/vinaykumar.biyani/developer/rdeusecase.

Read first:
- docs/superpowers/plans/2026-12-01-phase1-parallel-sessions.md (sections 1–3: the dependency map and the shared rules)
- docs/superpowers/plans/2026-12-01-deal-assistant-phase1.md lines 1–110 (goal, Global Constraints, file structure)
- The same plan, Task 1 (lines 111–398) and Task 2 (lines 399–780)
- Skim docs/superpowers/specs/2026-12-01-deal-assistant-design.md sections 6 and 8

Work in your own git worktree on branch p1/s1-foundation, cut from main.

Use superpowers:executing-plans to run Task 1 then Task 2 exactly as written, step by step, TDD (failing test first, then code, then green, then commit with the plan's message). Use superpowers:systematic-debugging on any unexpected failure and superpowers:verification-before-completion before you say a task is done.

Scope:
- Task 1: backend scaffold, requirements.txt, pytest.ini, config.py, store/db.py (CSV → SQLite loader + app tables), conftest.py with the `settings` fixture, test_store.py, prototype/sample-data/approvers.json and synthetic_opportunities.csv, and the .gitignore additions (.venv/, node_modules/, *.db, .env).
- Task 2: store/deal_store.py (typed reads, working versions Q-2026-W0001…, change ops with soft delete), the `store` fixture appended to conftest.py, tests appended to test_store.py.
- Create the virtualenv at prototype/backend/.venv and install requirements.txt there. Do not install anything globally.
- Do not create any file belonging to Task 3 or later.

You are on the critical path: five other sessions wait for you. Keep the public names exactly as the plan's "Produces" lines say (Settings, connect, insert_rows, DealStore and its method names, term_years), because Tasks 3, 5 and 6 import them.

Done means: `cd prototype/backend && .venv/bin/pytest -q` is green on your branch, two commits (one per task), working tree clean.
Then run superpowers:finishing-a-development-branch and choose to keep the branch (do NOT merge or push).

Final report: branch, commit sha per task, the last lines of the pytest output, the Python version you ran on, any deviation from the plan and why.
```

### S2 · Frontend (Tasks 12–13) · Wave 1

```
You are session S2 of a parallel build of Deal Assistant Phase 1 in /Users/vinaykumar.biyani/developer/rdeusecase.

Read first:
- docs/superpowers/plans/2026-12-01-phase1-parallel-sessions.md (sections 1–3)
- docs/superpowers/plans/2026-12-01-deal-assistant-phase1.md lines 1–110, then Task 12 (lines 3646–4067) and Task 13 (lines 4068–4492)
- For the API contract and card shapes you code against: Task 10's route list (lines 3190–3553) and the card shapes in Task 8 (lines 2309–2869). Read them; do not implement them.
- Spec section 5 (Lars's views, workflows, demo path)

Work in your own git worktree on branch p1/s2-frontend, cut from main. The backend does not exist yet on your branch; that is expected.

Use superpowers:executing-plans to run Task 12 then Task 13 exactly as written. TDD where the plan has tests (Card.test.jsx with Vitest). Use superpowers:systematic-debugging on failures and superpowers:verification-before-completion before claiming done.

Scope:
- Task 12: prototype/frontend/package.json (exact versions from the plan: React 18.3.1, Vite 5.4.11, Vitest 2.1.8), vite.config.js (with the /api proxy the plan gives), index.html, src/main.jsx, api.js, actions.js, styles.css, components/StatusPill.jsx, components/Card.jsx, components/Card.test.jsx.
- Task 13: App.jsx, chat/ChatPanel.jsx, views/MyTasks, MyDeals, MyProcesses, SubmitDeal, DealDetail, AuditLog, DemoControls.
- Run `npm install` inside prototype/frontend only. Commit package-lock.json if one is produced. Never commit node_modules: main's .gitignore may not list it yet, so add files by path and check `git status` before every commit.
- Do not touch anything under prototype/backend, and do not edit the root .gitignore (S1 owns it).

Done means: `cd prototype/frontend && npx vitest run` is green and `npm run build` succeeds, two commits (one per task), working tree clean. You cannot run the app against a backend yet; S7 does the live check, so say that plainly in your report rather than claiming the UI works end to end.

Then superpowers:finishing-a-development-branch → keep the branch (do NOT merge or push).

Final report: branch, commit shas, vitest and build output tail, any API endpoint or card field you assumed that you could not confirm from Tasks 8/10, deviations from the plan.
```

### S3 · Rules tool + Configuration and Deal checker agents (Tasks 3–4) · Wave 2

```
You are session S3 of a parallel build of Deal Assistant Phase 1 in /Users/vinaykumar.biyani/developer/rdeusecase.

Precondition: Gate A is done, so main contains Tasks 1–2 (prototype/backend/app/store/deal_store.py exists). If it does not, stop and say so.

Read first:
- docs/superpowers/plans/2026-12-01-phase1-parallel-sessions.md (sections 1–3)
- docs/superpowers/plans/2026-12-01-deal-assistant-phase1.md lines 1–110, Task 3 (lines 781–1127), Task 4 (lines 1128–1433)
- Spec sections 5.2 (fix buckets), 5.3 (rules R1, R3–R11) and 8 (testing, replay numbers)
- docs/agents/configuration.md and docs/agents/deal-checker.md (contracts; the plan wins if they differ, but report the difference)

Work in your own git worktree on branch p1/s3-rules-agents, cut from main. Reuse prototype/backend/.venv if it exists in your worktree; otherwise create it there and install requirements.txt.

Use superpowers:executing-plans for Task 3 then Task 4, TDD, one commit per task. superpowers:systematic-debugging on failures, superpowers:verification-before-completion before claiming done.

Scope:
- Task 3: rules/__init__.py, rules/ruleset.py (rule set v1), rules/engine.py (Issue + R1, R3–R11; there is no R2 by decision), scripts/replay.py, tests/test_rules.py. The replay must reproduce the spec's numbers: at least one red issue on 44 of 49 rejected quotes and 17 of 18 approved. Q-2025-00033 must fail R3 (~22%), R5, R7 (amber) and R11. If the numbers differ, use systematic-debugging; do not change the expected numbers to make the test pass.
- IMPORTANT hand-off: as soon as Task 3 is committed and green, post a short message "S3: T3 ready at <sha>" and keep going. The integrator merges that sha into main (Gate B) so S5 (Capture) can start. Do not wait for a reply.
- Task 4: agents_local/__init__.py, fixes.py (Fix schema, OWNER map), configuration.py (R3, R4, R6, R7 + line fixes), deal_checker.py (R1, R5, R10, R11; R8/R9 flagged as "AE must provide"), tests/test_fix_agents.py.
- Do not edit conftest.py unless the plan's Task 3/4 says so. Do not touch routing.py, capture.py, guardrails.py or mocks/ (S4 and S5 own them).

Keep the "Produces" names exact (Issue, check(quote, only=[...]), RULESET, Fix, OWNER, propose(...), run(bundle, catalogue, only=None, issues=None)); Task 7's LocalGateway imports them.

Done means: `.venv/bin/pytest -q` green, `python scripts/replay.py` prints the expected counts, two commits, clean tree.
Then superpowers:finishing-a-development-branch → keep the branch (do NOT merge or push).

Final report: branch, both shas (flag the T3 sha), pytest tail, replay output, deviations.
```

### S4 · M365 mock, Routing agent, guardrails (Task 5) · Wave 2

```
You are session S4 of a parallel build of Deal Assistant Phase 1 in /Users/vinaykumar.biyani/developer/rdeusecase.

Precondition: Gate A is done, so main contains Tasks 1–2. If prototype/backend/app/store/deal_store.py is missing, stop and say so.

Read first:
- docs/superpowers/plans/2026-12-01-phase1-parallel-sessions.md (sections 1–3)
- docs/superpowers/plans/2026-12-01-deal-assistant-phase1.md lines 1–110 and Task 5 (lines 1434–1694)
- Spec sections 5.4 (routing), 7 (guardrails) and 8 (routing and guardrail tests)
- docs/agents/routing.md (contract; the plan wins if they differ, but report the difference)

Work in your own git worktree on branch p1/s4-routing, cut from main. Create or reuse prototype/backend/.venv in your worktree.

Use superpowers:executing-plans for Task 5, TDD, one commit. superpowers:systematic-debugging on failures, superpowers:verification-before-completion before claiming done.

Scope:
- mocks/__init__.py, mocks/m365.py (Directory: people, out-of-office, mailbox, read from prototype/sample-data/approvers.json), agents_local/routing.py (auto-approve vs DoA chain, Super Approver when the First Approver is OOO, board early warning), guardrails.py (GuardrailError, assert_owner, assert_opp_owner, assert_auto_approve_allowed, new_token), tests/test_routing.py.
- Append the `directory` fixture to the END of tests/conftest.py. Change nothing else in that file. Expect a trivial merge conflict there later; that's fine.
- Task 5 needs only DealStore and Settings. Do not import rules/ or agents_local/fixes.py (they are being built in parallel by S3). If the plan's Task 5 code turns out to import them, stop and report instead of stubbing.
- Do not touch rules/, configuration.py, deal_checker.py, capture.py.

Must be proven by tests: auto-approve only under €250k with no open red/amber issue, no open Blocker/Warning DHI flag, every line pre-approved and inside its band; an auto-approval at/above the limit raises GuardrailError; acting on another AE's quote is refused; OOO proposes the Super Approver.

Done means: `.venv/bin/pytest -q` green, one commit, clean tree.
Then superpowers:finishing-a-development-branch → keep the branch (do NOT merge or push).

Final report: branch, sha, pytest tail, deviations, and the exact lines you appended to conftest.py.
```

### S5 · Capture agent and sample Excel offers (Task 6) · Wave 2b

```
You are session S5 of a parallel build of Deal Assistant Phase 1 in /Users/vinaykumar.biyani/developer/rdeusecase.

Precondition: Gate B is done, so main contains Tasks 1–3 (prototype/backend/app/rules/engine.py exists). If it is missing, stop and say so.

Read first:
- docs/superpowers/plans/2026-12-01-phase1-parallel-sessions.md (sections 1–3)
- docs/superpowers/plans/2026-12-01-deal-assistant-phase1.md lines 1–110 and Task 6 (lines 1695–1918)
- Spec section 5.5 steps 5 and 5b (Chicago Manufacturing and Munich Tech offers)
- docs/agents/capture.md (contract; the plan wins if they differ, but report the difference)

Work in your own git worktree on branch p1/s5-capture, cut from main. Create or reuse prototype/backend/.venv in your worktree.

Use superpowers:executing-plans for Task 6, TDD, one commit. superpowers:systematic-debugging on failures, superpowers:verification-before-completion before claiming done.

Scope:
- agents_local/capture.py (parse_offer, build_quote, OfferError; mock CPQ auto-attach), scripts/make_sample_offers.py (CHICAGO, MUNICH, make_offer_bytes), tests/test_capture.py, and the two generated files prototype/sample-data/offer-chicago-manufacturing.xlsx and offer-munich-tech-upsell.xlsx (generate them with the script, then commit them).
- The Chicago offer must contain exactly one line below LEP (Supply Chain) so the pre-check finds it; the Munich offer must be all pre-approved SKUs inside their bands and under €250k. Prove both with the plan's tests.
- Do not touch rules/, configuration.py, deal_checker.py, routing.py, guardrails.py, mocks/ or conftest.py.

Done means: `.venv/bin/pytest -q` green, one commit, clean tree.
Then superpowers:finishing-a-development-branch → keep the branch (do NOT merge or push).

Final report: branch, sha, pytest tail, the ACV and line count of each generated offer, deviations.
```

### S6 · Orchestrator, gateway and API (Tasks 7–11) · Wave 3

```
You are session S6 of a parallel build of Deal Assistant Phase 1 in /Users/vinaykumar.biyani/developer/rdeusecase.

Precondition: Gate C is done, so main contains Tasks 1–6 and `pytest -q` is green there. Check: agents_local/ has configuration.py, deal_checker.py, routing.py and capture.py. If anything is missing or red, stop and say so.

Read first:
- docs/superpowers/plans/2026-12-01-phase1-parallel-sessions.md (sections 1–3)
- docs/superpowers/plans/2026-12-01-deal-assistant-phase1.md lines 1–110, then Tasks 7–11 (lines 1919–3645)
- Spec sections 4 (architecture, AgentGateway, hand-offs), 5.2 (W1–W6), 5.5 (demo path), 7 (guardrails, basic mode, kill switch), 8 (parity and fallback tests)
- docs/agents/orchestrator.md

Work in your own git worktree on branch p1/s6-orchestrator, cut from main. Create or reuse prototype/backend/.venv.

This is a strict chain (T7 → T8 → T9 → T10 → T11), so use superpowers:subagent-driven-development: one fresh implementer subagent per task, then a review of that task against the plan and spec before the next one starts. TDD, one commit per task. superpowers:systematic-debugging on failures, superpowers:verification-before-completion before claiming done.

Scope:
- T7: agents_local/explainer.py, llm.py (graceful failure → basic mode), audit.py (append-only), gateway/base.py, local.py, foundry.py (FoundryGateway raises AgentUnavailable; RoutedGateway falls back to local). Fixtures audit, llm, gateway appended to conftest.py.
- T8: orchestrator/events.py, workflows.py (W1–W5, confirm tokens, delta re-check, reroute, OOO). Fixtures bus, engine.
- T9: orchestrator/router.py (LLM + keyword fallback), ask.py (W6 read-only, no write tools), chat.py. Fixture chat.
- T10: views.py, api.py, main.py; AGENTS_ENABLED=false → workflow and chat endpoints return 503, views stay readable.
- T11: tests/test_demo_path.py: the whole spec 5.5 path with NO LLM key.
- No Foundry calls, no credentials, no .env. Run every test with no ANTHROPIC/Azure keys set.
- Do not touch prototype/frontend.

Done means: `.venv/bin/pytest -q` green including test_demo_path.py, five commits, clean tree. Also start the API once (`.venv/bin/uvicorn app.main:app --port 8000`), hit GET /health and one GET /views endpoint for AE-009, paste the responses, then stop it.
Then superpowers:finishing-a-development-branch → keep the branch (do NOT merge or push).

Final report: branch, sha per task, pytest tail, the two HTTP responses, the final list of API routes (S7 checks the frontend against it), deviations.
```

### S7 · Integration, live demo check and README (Task 14) · Wave 4

```
You are session S7, the integration session for Deal Assistant Phase 1 in /Users/vinaykumar.biyani/developer/rdeusecase.

Precondition: Gate D is done, so main contains Tasks 1–13 (backend and frontend merged). If not, stop and say so.

Read first:
- docs/superpowers/plans/2026-12-01-phase1-parallel-sessions.md
- docs/superpowers/plans/2026-12-01-deal-assistant-phase1.md Task 14 (lines 4493–end)
- Spec section 5.5 (the demo path to rehearse) and section 8

Work in your own worktree on branch p1/s7-integration, cut from main.

Steps:
1. superpowers:verification-before-completion mindset throughout: evidence before claims.
2. Backend: `cd prototype/backend && .venv/bin/pytest -q` must be green. Frontend: `cd prototype/frontend && npx vitest run && npm run build`.
3. Contract check: compare every call in prototype/frontend/src/api.js with the routes in prototype/backend/app/api.py (path, method, params, response fields used by the views). List mismatches. Fix them in the frontend unless the plan says otherwise; report each fix.
4. Add backend (uvicorn on 8000) and frontend (vite) entries to .claude/launch.json and run both through the preview tools. Walk the spec 5.5 demo path step by step in the browser with no LLM key: pick Lars, open Q-2025-00033, three fixes via chat, submit (routes to First Approver, not auto-approved), Chicago offer upload (below-LEP fix, human tier), Munich upsell (auto-approved), approver OOO nudge (Super Approver), audit log. Screenshot each step. Use superpowers:systematic-debugging for any failure; fix with a failing test first where the bug is in backend code.
5. Task 14: update prototype/README.md and the README.md status row "Working demo" as the plan says.
6. superpowers:finishing-a-development-branch → keep the branch (do NOT merge or push).

Final report: branch, shas, test and build tails, the mismatch list and fixes, one line per demo step (pass/fail + screenshot), anything not verified.
```

---

## 5. How to run it

**Option A, recommended: the coordinating session starts them and integrates.** It starts S1 and S2 now as real sessions in their own worktrees, merges at each gate after re-running the tests on `main`, then starts the next wave. You can open, watch or steer any session from the sidebar. Merges stay local; nothing is pushed without your say-so.

**Option B: you run them by hand.** Open a new session per prompt in wave order. At each gate, merge into `main` yourself:

```bash
cd /Users/vinaykumar.biyani/developer/rdeusecase && git checkout main && git merge --no-ff p1/s1-foundation && (cd prototype/backend && .venv/bin/pytest -q)
```

(Swap the branch name per gate; for Gate B merge the T3 sha S3 reports.)

Subagents are not a good fit here: each lane runs for a long time and needs its own worktree, and you can't open or steer a subagent the way you can a session.
