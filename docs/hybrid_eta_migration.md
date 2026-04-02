# Hybrid ETA Migration Notes (M8)

This document captures the production cutover checklist from legacy ET (`v1`) to hybrid thermal ETA (`hybrid_v2`).

## Scope delivered

- Crop profile + thresholds config layer (`core/crop_profiles.py`)
- Hybrid ETA engine modules (`eta_engine/*`)
- Contextual thermal anchor extraction for Landsat ingest (`remote_sensing/thermal/*`)
- Water balance v2 + recommendation strategy/explanation logic
- ORM + migration for ET lineage/confidence metadata and recommendation explanation fields
- Worker default switched to `ETA_ENGINE_VERSION=hybrid_v2` with safe fallback to `v1`
- Expanded tests for ET/gapfill/confidence/water balance/route contract compatibility

## 1) Pre-cutover checklist

1. Ensure latest code is deployed.
2. Ensure `.env` (or runtime env) includes:
   - `ETA_ENGINE_VERSION=hybrid_v2`
3. Apply migrations:
   ```bash
   alembic upgrade head
   ```
4. Optional: set profile/threshold overrides:
   - `CROP_PROFILE_OVERRIDES_JSON`
   - `ETA_THRESHOLDS_OVERRIDES_JSON`

## 2) Initial data refresh

Run a full refresh for each target field:

1. Ingest satellite
2. Recompute ET

Via API:

- `POST /v1/jobs/ingest-satellite/{field_id}`
- `POST /v1/jobs/recompute-field/{field_id}`

Or pipeline trigger:

- `POST /v1/jobs/pipeline-field/{field_id}`

## 3) Validation checks (operator)

Use dashboard and API checks:

- Dashboard recommendation card includes richer reason/explanation text.
- Daily series endpoint includes optional hybrid metadata fields.
- Recommendation endpoint includes optional strategy fields.

Example endpoint checks:

- `GET /v1/fields/{field_id}/timeseries?from_day=YYYY-MM-DD&to_day=YYYY-MM-DD`
- `GET /v1/fields/{field_id}/recommendation/latest`

Watch for QA clues:

- `eta_engine:fallback_v1` in `qa_flags` indicates hybrid runtime fallback was used.
- `contextual_fallback_raw` in Landsat ingest QA indicates contextual anchor failed and raw fallback was used.

## 4) Rollback / safety

### Soft rollback (preferred)

Set:

```bash
ETA_ENGINE_VERSION=v1
```

Then rerun recompute job for target fields.

### Hard rollback

If required, roll back deployment version and re-run recompute.

## 5) CI + regression checks

Before and after cutover run:

```bash
./scripts/ci_smoke.sh
```

This validates:

- Python unit tests
- Playwright E2E smoke
- Playwright visual baselines
