#!/bin/sh
# Before provisioning: prerequisites, then every unit test. A failure stops azd up.
set -e
python3 scripts/check_prereqs.py
prototype/backend/.venv/bin/pytest -q prototype/backend
(cd prototype/frontend && npm ci --silent && npm test)
