#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

if [[ -x ".venv/bin/python" ]]; then
  PYTHON=".venv/bin/python"
  UVICORN=".venv/bin/uvicorn"
else
  PYTHON="python3"
  UVICORN="uvicorn"
fi

echo "[run_dev] Seeding CoopFinance SQLite demo database..."
"$PYTHON" -m backend.app.seed

BACKEND_PID=""
FRONTEND_PID=""

cleanup() {
  local exit_code=$?
  echo ""
  echo "[run_dev] Shutting down dev servers..."
  if [[ -n "$BACKEND_PID" ]] && kill -0 "$BACKEND_PID" 2>/dev/null; then
    kill "$BACKEND_PID" 2>/dev/null || true
    wait "$BACKEND_PID" 2>/dev/null || true
  fi
  if [[ -n "$FRONTEND_PID" ]] && kill -0 "$FRONTEND_PID" 2>/dev/null; then
    kill "$FRONTEND_PID" 2>/dev/null || true
    wait "$FRONTEND_PID" 2>/dev/null || true
  fi
  exit "$exit_code"
}

trap cleanup INT TERM EXIT

echo "[run_dev] Starting FastAPI backend on http://127.0.0.1:8000 ..."
if [[ -x "$UVICORN" ]]; then
  "$UVICORN" backend.app.main:app --host 127.0.0.1 --port 8000 &
else
  "$PYTHON" -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 &
fi
BACKEND_PID=$!

echo "[run_dev] Starting Vite frontend on http://127.0.0.1:5173 ..."
npm --prefix frontend run dev -- --host 127.0.0.1 --port 5173 &
FRONTEND_PID=$!

echo "[run_dev] Both servers running. Press Ctrl+C to stop."
wait -n "$BACKEND_PID" "$FRONTEND_PID"
