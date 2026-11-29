#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"
FRONTEND_DIR="$ROOT_DIR/frontend"
VENV_DIR="$BACKEND_DIR/.venv"

export CLARITY_VAULT_PATH="${CLARITY_VAULT_PATH:-$HOME/ClarityVault}"
mkdir -p "$CLARITY_VAULT_PATH"

echo "Clarity — Local-first Personal Knowledge Hub"
echo "Vault: $CLARITY_VAULT_PATH"

# 1. Python virtual environment & dependencies
if [ ! -d "$VENV_DIR" ]; then
  echo "Creating Python virtual environment..."
  python3 -m venv "$VENV_DIR"
fi

# shellcheck disable=SC1091
source "$VENV_DIR/bin/activate"
if ! python -c "import fastapi, uvicorn, yaml, httpx, pypdf" >/dev/null 2>&1; then
  echo "Installing backend dependencies..."
  pip install --quiet --upgrade pip
  pip install --quiet -r "$BACKEND_DIR/requirements.txt"
fi

# 2. Frontend dependencies
if [ ! -d "$FRONTEND_DIR/node_modules" ]; then
  echo "Installing frontend dependencies..."
  (cd "$FRONTEND_DIR" && npm install)
fi

cleanup() {
  echo ""
  echo "Shutting down Clarity..."
  [ -n "${BACKEND_PID:-}" ] && kill "$BACKEND_PID" 2>/dev/null || true
  [ -n "${FRONTEND_PID:-}" ] && kill "$FRONTEND_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

# 3. Start FastAPI backend
echo "Starting Clarity API on http://127.0.0.1:8765 ..."
(cd "$BACKEND_DIR" && uvicorn app.main:app --host 127.0.0.1 --port 8765) &
BACKEND_PID=$!

# 4. Start Vite frontend
echo "Starting Clarity UI on http://localhost:5173 ..."
(cd "$FRONTEND_DIR" && npm run dev -- --host 127.0.0.1 --port 5173) &
FRONTEND_PID=$!

sleep 2
if command -v open >/dev/null 2>&1; then
  open "http://localhost:5173" >/dev/null 2>&1 || true
fi

echo "Clarity is running at http://localhost:5173 (Ctrl+C to stop)"
wait
