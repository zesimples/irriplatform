#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT_DIR"

DASHBOARD_URL="http://localhost:8090/dashboard.html"
HEALTH_URL="http://localhost:8090/v1/health"

echo "[1/4] Starting containers (db + api)..."
docker compose up -d db api

echo "[2/4] Waiting for API to be ready..."
for i in {1..60}; do
  if curl -fsS "$HEALTH_URL" >/dev/null 2>&1; then
    echo "API is up."
    break
  fi
  sleep 1
  if [[ "$i" -eq 60 ]]; then
    echo "ERROR: API did not become ready in time."
    echo "Check logs with: docker compose logs --tail=100 api"
    exit 1
  fi
done

echo "[3/4] Opening dashboard in browser..."
if command -v xdg-open >/dev/null 2>&1; then
  xdg-open "$DASHBOARD_URL" >/dev/null 2>&1 || true
else
  echo "Open this URL manually: $DASHBOARD_URL"
fi

echo "[4/4] Done."
echo "Dashboard: $DASHBOARD_URL"
