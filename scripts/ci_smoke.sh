#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

export CI="${CI:-1}"

run_step() {
  local label="$1"
  shift
  echo ""
  echo "==> ${label}"
  "$@"
}

if [[ ! -d node_modules ]]; then
  run_step "Install Node dependencies" npm ci
fi

run_step "Python unit tests" python3 -m unittest discover -s tests -p 'test_*.py'
run_step "Playwright E2E smoke" npm run test:e2e
run_step "Playwright visual regression" npm run test:visual

echo ""
echo "CI smoke checks passed."
echo "If Playwright fails, inspect artifacts under: test-results/ and playwright-report/"
