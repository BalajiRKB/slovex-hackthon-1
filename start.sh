#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
python3 -m venv "$ROOT/.venv"
"$ROOT/.venv/bin/pip" install -r "$ROOT/backend/requirements.txt"
( cd "$ROOT/frontend" && npm install )
if [ ! -f "$ROOT/data/voices/en_US-amy-medium.onnx" ]; then
  "$ROOT/.venv/bin/python" -m piper.download_voices --download-dir "$ROOT/data/voices" en_US-amy-medium
fi
echo "Starting API on http://127.0.0.1:8003 and UI on http://127.0.0.1:5173"
"$ROOT/.venv/bin/uvicorn" app.main:app --app-dir "$ROOT/backend" --port 8003 --reload &
API_PID=$!
trap 'kill $API_PID' EXIT
( cd "$ROOT/frontend" && npm run dev -- --host 127.0.0.1 --port 5173 --strictPort )
