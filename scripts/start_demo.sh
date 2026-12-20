#!/usr/bin/env bash
# One-command local demo launcher for macOS/Linux (zero API keys required).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

PY="python3"
if [ -x ".venv/bin/python" ]; then
  PY=".venv/bin/python"
fi

echo "Starting Conduit Sentinel API on http://127.0.0.1:8000 (demo/offline mode)..."
"$PY" -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000 &
API_PID=$!
trap 'kill "$API_PID" 2>/dev/null || true' EXIT

cd "$ROOT/web"
if [ ! -d "node_modules" ]; then
  echo "Installing frontend dependencies..."
  npm install
fi
echo "Starting dashboard on http://localhost:5173/?demo=1 ..."
npm run dev
