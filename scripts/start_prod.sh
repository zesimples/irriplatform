#!/usr/bin/env bash
set -euo pipefail

PORT="${PORT:-8090}"
HOST="${HOST:-0.0.0.0}"

echo "[start_prod] Running DB migrations..."
alembic upgrade head

echo "[start_prod] Starting API on ${HOST}:${PORT}..."
exec uvicorn api.main:app --host "${HOST}" --port "${PORT}"
