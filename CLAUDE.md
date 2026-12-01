# Reinvention Driver Elite: rules for every session

The Nexlara Deal Assistant is built **Foundry-first**: what we build deploys to Azure and Microsoft Foundry. There is no local run mode.

## Read first

- Design spec: `docs/superpowers/specs/2026-12-01-deal-assistant-design.md`. Section 10 lists the prerequisites; section 11 is the deploy runbook.
- Agent specs: `docs/agents/README.md` and one file per agent.

## Rules

- **Plan before build.** Don't write or run app code until the plan for that work is approved.
- **No local app.** Never start uvicorn, the Vite dev server or a local demo. Unit tests (pytest, Vitest) are the only local runs; everything else is checked in Azure with `prototype/backend/scripts/smoke_test.py`.
- **Keep `azd up` working.** Every change must leave the repo deployable as it is.
- **Simple by design:** one Container App (API + web page), SQLite rebuilt from the CSVs, four Foundry agents. No database server, no separate web host, no keys.
- **Foundry agents are defined in the repo** (`prototype/foundry/agents/`, `prototype/foundry/instructions/`) and deployed by `prototype/backend/scripts/deploy_agents.py`. Never create or edit an agent by hand in the Foundry portal. Agents only write wording; the rules produce every number.
- **Rules decide, AI explains.** Guardrails (confirm gates, ownership, DoA, auto-approval limit, audit log) live in the orchestrator code, never in agent instructions.
- **`.env` at the repo root holds the Azure and Foundry settings.** It is git-ignored. Never print its values, paste them into chat, commit them or copy them into docs; refer to names only. A git worktree doesn't have it, so copy it in by hand.
- **No keys in the deployed app.** It uses its managed identity. `AZURE_OPENAI_API_KEY` is never copied into the `azd` environment.
- **Never run `azd down`.** The app is deployed into the Foundry resource group (the deployer has no rights outside it), so `azd down` would delete Foundry too; a `predown` hook blocks it. Never delete or change the Foundry resource, project or model deployments named in `.env`.

## Deploy (details in spec section 11)

```bash
az login --tenant <AZURE_TENANT_ID>
azd auth login --tenant-id <AZURE_TENANT_ID>
python3 scripts/env_from_dotenv.py rde-demo
azd up
```

Check the sign-in first with `az account show`. It is shared by every local session but expires.

## Status (1 Dec 2026)

- Implementation plan: `docs/superpowers/plans/2026-12-01-deal-assistant-phase1-foundry.md` (18 tasks; Task 17 is the first deploy). The two older plans in that folder are superseded.
- Build order: `docs/superpowers/plans/2026-12-01-phase1-foundry-sessions.md` splits both plans into one session per task, in dependency waves, with a prompt for each.
- `prototype/` has no code yet. Nothing is deployed.
