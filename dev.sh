#!/usr/bin/env bash
# Run Energy Dash without Docker: backend on :8000, frontend on :5173 (proxies to backend).
set -e
cd "$(dirname "$0")"
# Pick the newest Python 3 on PATH (3.9+ required; 3.11+ recommended).
PY=""
for c in python3.13 python3.12 python3.11 python3.10 python3.9 python3; do
  if command -v "$c" >/dev/null 2>&1; then PY="$(command -v "$c")"; break; fi
done
[ -n "$PY" ] || { echo "Python 3.9+ not found. Install with: brew install python@3.12"; exit 1; }
if [ ! -d backend/.venv ]; then
  echo "Creating virtualenv with $PY ($("$PY" --version))"
  "$PY" -m venv backend/.venv
  backend/.venv/bin/pip install -q --upgrade pip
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
