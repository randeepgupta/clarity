#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"
FRONTEND_DIR="$ROOT_DIR/frontend"
VENV_DIR="$BACKEND_DIR/.venv"
MODE="${1:-dev}"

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
if ! python -c "import fastapi, uvicorn, yaml, httpx, pypdf, webview" >/dev/null 2>&1; then
  echo "Installing backend dependencies..."
  pip install --quiet --upgrade pip
  pip install --quiet -r "$BACKEND_DIR/requirements.txt"
fi

# 2. Frontend dependencies
if [ ! -d "$FRONTEND_DIR/node_modules" ]; then
  echo "Installing frontend dependencies..."
  (cd "$FRONTEND_DIR" && npm install)
fi

if [ "$MODE" = "--desktop" ]; then
  if [ ! -f "$FRONTEND_DIR/dist/index.html" ]; then
    echo "Building frontend bundle..."
    (cd "$FRONTEND_DIR" && npm run build)
  fi
  echo "Opening native Clarity desktop window..."
  cd "$BACKEND_DIR"
  PYTHONPATH="$BACKEND_DIR" exec python -m app.desktop
fi

cleanup() {
  echo ""
  echo "Shutting down Clarity..."
  [ -n "${BACKEND_PID:-}" ] && kill "$BACKEND_PID" 2>/dev/null || true
  [ -n "${FRONTEND_PID:-}" ] && kill "$FRONTEND_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

if [ "$MODE" = "--prod" ]; then
  if [ ! -f "$FRONTEND_DIR/dist/index.html" ]; then
    echo "Building frontend bundle..."
    (cd "$FRONTEND_DIR" && npm run build)
  fi
  echo "Starting Clarity (single-server mode) on http://127.0.0.1:8765 ..."
  (cd "$BACKEND_DIR" && uvicorn app.main:app --host 127.0.0.1 --port 8765) &
  BACKEND_PID=$!
  sleep 2
  if command -v open >/dev/null 2>&1; then
    open "http://127.0.0.1:8765" >/dev/null 2>&1 || true
  fi
  echo "Clarity is running at http://127.0.0.1:8765 (Ctrl+C to stop)"
  wait
  exit 0
fi

# 3. Start FastAPI backend (dev mode with auto-reload)
echo "Starting Clarity API on http://127.0.0.1:8765 ..."
(cd "$BACKEND_DIR" && uvicorn app.main:app --host 127.0.0.1 --port 8765 --reload) &
BACKEND_PID=$!

# 4. Start Vite frontend (dev mode)
echo "Starting Clarity UI on http://localhost:5173 ..."
(cd "$FRONTEND_DIR" && npm run dev -- --host 127.0.0.1 --port 5173) &
FRONTEND_PID=$!

sleep 2
if command -v open >/dev/null 2>&1; then
  open "http://localhost:5173" >/dev/null 2>&1 || true
fi

echo "Clarity is running at http://localhost:5173 (Ctrl+C to stop)"
wait
