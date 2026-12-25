#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
if [[ "${1:-}" == "--runner" ]]; then
  docker build -t neuroforge-runner:local runner
  export RUNNER_ENABLED=true
fi
(cd frontend && npm ci && npm run build)
cd backend
alembic upgrade head
exec python -m uvicorn app.main:app --host 127.0.0.1 --port 3000 --no-access-log
