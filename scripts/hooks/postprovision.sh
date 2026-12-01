#!/bin/sh
# After provisioning: create a new version of each Foundry agent from prototype/foundry/.
set -e
prototype/backend/.venv/bin/python prototype/backend/scripts/deploy_agents.py
