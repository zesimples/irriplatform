# Irri Platform (Production Refactor)

This folder contains the production-grade refactor of the existing IrriPlatform prototype.

## Current status
- Scaffolded architecture (API, DB, models, workers)
- Initial Postgres/PostGIS schema via SQLAlchemy models
- FastAPI skeleton with health + field endpoints
- Legacy prototype remains untouched at workspace root (`irriwatch_local_backend.py`)

## Run (dev)
1. Create venv and install dependencies from `requirements.txt`
2. Set env vars (see `.env.example`)
3. Initialize DB schema (choose one):
   ```bash
   python scripts/init_db.py
   # or
   alembic upgrade head
   ```
4. Start API:
   ```bash
   uvicorn api.main:app --reload --host 0.0.0.0 --port 8090
   ```

## Job sequence (per field)
1. Ingest satellite observations:
   - `POST /v1/jobs/ingest-satellite/{field_id}`
2. Recompute ET/water balance/recommendation:
   - `POST /v1/jobs/recompute-field/{field_id}`
3. Or run the full Prefect pipeline (async):
   - `POST /v1/jobs/pipeline-field/{field_id}`
   - returns `flow_run_id`
   - check status: `GET /v1/jobs/pipeline-runs/{flow_run_id}`
   - logs: `GET /v1/jobs/pipeline-runs/{flow_run_id}/logs?limit=200`
   - fallback: if Prefect is unavailable and `allow_fallback=true` (default), API executes local sync pipeline
4. Read outputs:
   - `GET /v1/fields/{field_id}/timeseries?from_day=YYYY-MM-DD&to_day=YYYY-MM-DD`
   - `GET /v1/fields/{field_id}/recommendation/latest`
   - `GET /v1/dashboard/fields/{field_id}/overview?from_day=YYYY-MM-DD&to_day=YYYY-MM-DD`
   - `GET /v1/dashboard/farms/{farm_id}/overview`

## Dashboard UI (ops)
- Job monitor: `GET /v1/ops/job-monitor`
- Field dashboard: `GET /v1/ops/dashboard`
- Metrics JSON: `GET /v1/ops/metrics`
- Metrics Prometheus text: `GET /v1/ops/metrics.prom`
- Operator usage guide: `docs/frontend_dashboard_usage.md`
- Operator runbook: `docs/operator_runbook.md`
- Validation checklist: `docs/frontend_validation_checklist.md`
- Design refresh v2 notes (ops UI consistency): see runbook section 3
- Visual regression baseline guide: `docs/visual_regression_baseline.md`
- Playwright E2E guide: `docs/playwright_e2e.md`
- Hybrid ETA migration notes: `docs/hybrid_eta_migration.md`

## CI checks
- GitHub Actions workflow: `.github/workflows/irri-platform-ci.yml`
- Runs:
  - Python unit tests (`unittest`)
  - Playwright E2E smoke (`npm run test:e2e`)
  - Playwright visual regression check (`npm run test:visual`)
- Uploads Playwright artifacts (`test-results`, `playwright-report`) when checks fail.
- Local one-command CI parity check:
  ```bash
  ./scripts/ci_smoke.sh
  ```

## ET crop profiles + thresholds (M1 scaffold)
- Supported default crop profiles: `olive`, `maize`, `almond`
- Profiles now define per-crop defaults used by water balance/recommendation core:
  - root depth (`zr`)
  - depletion fraction (`p`)
  - target refill
- Optional overrides via environment JSON:
  - `CROP_PROFILE_OVERRIDES_JSON`
  - `ETA_THRESHOLDS_OVERRIDES_JSON`

## ETA engine version switch (M2/M6)
- `ETA_ENGINE_VERSION=hybrid_v2` (default): modular hybrid ETA pipeline (`eta_engine/*`) is used by compute workers.
- `ETA_ENGINE_VERSION=v1`: forces legacy ET path.
- Safe fallback: when `hybrid_v2` runtime fails inside compute, worker auto-falls back to v1 for continuity and records fallback QA metadata.

## Contextual thermal anchor extraction (M3)
- Landsat ingest now derives anchor candidates with crop-aware NDVI class rules (`remote_sensing/thermal/*`).
- Crop profile Ts thresholds/biases are used to form contextual hot/cold anchor classes, with stability checks and fallback-to-raw anchor logic.
- Adapter wiring: `stats_landsat_for_date(..., crop_type=field.crop_type, use_contextual_anchor=True)`.
- Safe fallback: ingest retries with `use_contextual_anchor=False` if contextual extraction errors.

## Water balance/recommendation v2 core (M4)
- Daily depletion update now computes explicit deep percolation side-effects (`update_dr_with_explanation`) while preserving legacy tuple wrapper compatibility.
- Recommendation engine now applies crop-specific refill strategies (`maize`, `almond`, `olive`) and returns structured explanation fields in the decision object.

## Hybrid ET metadata schema exposure (M5)
- New Alembic migration: `0007_hybrid_eta_metadata_fields`.
- ORM now persists optional ET lineage/confidence metadata (engine version, thermal/proxy components, interpolation distance, nearest thermal day, confidence component summary).
- Water balance rows now include optional deep percolation/depletion fraction/explanation fields.
- Recommendation rows now include optional strategy/explanation fields (`strategy_code`, `trigger`, `target_refill_fraction`, `target_depletion_mm`, `gross_depth_mm`, `net_depth_mm`, `explanation`).
- API responses expose these fields as optional properties while preserving existing fields for backward compatibility.

Example override:
```bash
export CROP_PROFILE_OVERRIDES_JSON='{"maize":{"target_refill_fraction":0.94}}'
export ETA_THRESHOLDS_OVERRIDES_JSON='{"max_recommendation_mm":45.0}'
```

## RBAC scaffold (optional)
- Enable with `AUTH_ENABLED=true`
- Header-based actor context:
  - `X-Actor-Id`
  - `X-Role` (`viewer|manager|admin`)
  - `X-Farm-Id` (required for non-admin)
- Farm-scoped guards are enforced on field/farm endpoints when auth is enabled.

## Prefect orchestration
- Flow code: `orchestration/prefect_flows.py`
- CLI runner:
  ```bash
  python orchestration/run_prefect.py --mode daily
  python orchestration/run_prefect.py --mode field --field-id 1
  ```
- Deployment spec: `orchestration/prefect.yaml` (daily 05:00 Europe/Lisbon)
- Ops UI: `GET /v1/ops/job-monitor` (trigger + status + logs)
- Create deployments + start worker before async API trigger:
  ```bash
  prefect deploy -p orchestration/prefect.yaml
  prefect worker start --pool default-agent-pool
  ```

## Deploy for team testing (shared URL)
- Render blueprint (recommended): `render.yaml`
- Start command inside container: `scripts/start_prod.sh` (runs Alembic then Uvicorn)
- Full guide: `docs/deploy_team_testing.md`

Quick health check after deploy:
```bash
curl https://<your-domain>/v1/health
```

## Next steps
See `docs/upgrade_plan.md`.
