#!/usr/bin/env bash
set -euo pipefail

if [[ -f .env ]]; then
  set -a
  source .env
  set +a
fi

export FLASK_APP="${FLASK_APP:-youface:app}"
export FLASK_RUN_HOST="${FLASK_RUN_HOST:-127.0.0.1}"
export FLASK_RUN_PORT="${FLASK_RUN_PORT:-5005}"

if [[ "$#" -gt 0 ]]; then
  echo "Usage: ./scripts/dev_start.sh"
  exit 1
fi

echo "[1/3] Installing Python dependencies..."
python -m pip install -r requirements.txt

echo "[2/3] Running database migrations..."
flask --app "$FLASK_APP" db upgrade

echo "[3/3] Starting Flask server on http://${FLASK_RUN_HOST}:${FLASK_RUN_PORT}"
exec flask --app "$FLASK_APP" run --host "$FLASK_RUN_HOST" --port "$FLASK_RUN_PORT"
