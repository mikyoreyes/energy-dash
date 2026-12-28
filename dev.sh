#!/usr/bin/env bash
# Run Energy Dash without Docker: backend on :8000, frontend on :5173 (proxies to backend).
set -e
cd "$(dirname "$0")"
if [ ! -d backend/.venv ]; then
  python3 -m venv backend/.venv
  backend/.venv/bin/pip install -q -r backend/requirements.txt
fi
[ -d frontend/node_modules ] || (cd frontend && npm install)
trap 'kill 0' EXIT
(cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000) &
(cd frontend && npm run dev) &
echo
echo "  Energy Dash → http://localhost:5173"
echo
wait
