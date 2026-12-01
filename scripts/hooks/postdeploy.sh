#!/bin/sh
# After deploying: check the live app end to end (spec section 8).
set -e
prototype/backend/.venv/bin/python prototype/backend/scripts/smoke_test.py "$APP_URL"
