# Operator Runbook — Irri Platform Dashboard

This runbook describes day-to-day operation of the IrriWatch-style dashboard and recovery actions.

## 1) Start & access

1. Start API:
   ```bash
   source .venv/bin/activate
   uvicorn api.main:app --reload --host 0.0.0.0 --port 8090
   ```
2. Open dashboard: `http://localhost:8090/v1/ops/dashboard`

## 2) Normal operator flow

1. Pick field and date range.
2. Click **Load all**.
3. Check:
   - scene/cloud/valid badges
   - confidence + QA badges
   - recommendation panel
4. Use layer cards/timeline playback to inspect anomalies.
5. Read recommendation reason text for strategy/explanation hints (refill strategy, trigger, target depletion).
6. If data is stale/missing:
   - **Ingest satellite**
   - then **Recompute ET**
   - or **Run full pipeline** for complete refresh

## 3) Job status behavior (stabilized)

- The status line is now **job-prioritized**:
  - completion messages for ingest/recompute/pipeline are pinned briefly
  - transient informational updates (like "Loaded S2 series...") do not immediately overwrite job completion feedback
- Errors always override and display immediately.
- Hybrid ETA is now default in compute runs; if hybrid runtime fails, worker auto-falls back to v1 and marks QA flags with `eta_engine:fallback_v1` for traceability.
- Job monitor UI (`/v1/ops/job-monitor`) uses the same visual language as dashboard cards/controls so trigger, status, and logs are easier to scan during incident response.

## 4) Troubleshooting

### A) Layer unavailable / fallback scene used

Symptoms:
- Status: `Layer unavailable...` or `Using nearest available scene...`
- QA chip indicates fallback/no-data.

Actions:
1. Confirm selected scene date has RS observations.
2. Run **Ingest satellite**.
3. Re-load S2 charts and retry layer date.

### B) Weak recommendation confidence

Symptoms:
- low confidence badge
- QA status `watch/poor/critical`

Actions:
1. Inspect layer QA tooltip for cloud/valid context.
2. Move along timeline to nearest better-quality scene.
3. Run **Run full pipeline** after ingestion.

### C) Jobs triggered but uncertain if completed

Actions:
1. Watch status line for pinned completion message.
2. Verify updated KPI/recommendation timestamps and chart rows.
3. Optionally open job monitor: `/v1/ops/job-monitor`.

## 5) Validation commands

Quick CI-parity smoke run:

```bash
./scripts/ci_smoke.sh
```

Equivalent explicit commands:

```bash
python3 -m unittest discover -s tests -p 'test_*.py'
npm run test:e2e
npm run test:visual
```

## 6) Hybrid ETA migration runbook

### Cutover checklist

1. Apply DB migrations:
   ```bash
   alembic upgrade head
   ```
2. Confirm environment has `ETA_ENGINE_VERSION=hybrid_v2`.
3. For each field: run **Ingest satellite** then **Recompute ET** (or full pipeline).
4. Verify output quality:
   - recommendation reason shows strategy/explanation details
   - QA flags do **not** repeatedly show `eta_engine:fallback_v1`
   - ingest QA does **not** repeatedly show `contextual_fallback_raw`

### If issues appear

- Soft rollback engine behavior:
  - set `ETA_ENGINE_VERSION=v1`
  - rerun recompute jobs for affected fields
- Keep investigating hybrid failure root cause using logs + QA flags.

## 7) Escalation checklist

- Capture screenshot of dashboard state.
- Copy status line text and selected field/date.
- Record whether fallback/no-data QA chips are present.
- Record whether `eta_engine:fallback_v1` or `contextual_fallback_raw` appears.
- Attach failing test output (if any) from `test-results/`.
