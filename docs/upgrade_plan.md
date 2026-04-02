# Upgrade Plan (Prototype -> Production)

## Phase 1 (now)
- [x] Create production scaffold in `irri_platform/`
- [x] Add FastAPI entrypoint + modular routes
- [x] Add SQLAlchemy data model foundation
- [x] Keep legacy Flask prototype untouched

## Phase 2 (in progress)
- [x] Add Alembic migration baseline for all current tables.
- [x] Add `weather` module with ET0 provider integration + FAO-56 driver-level ET0 computation and weather-driver persistence.
- [x] Extract ETf/ETa/water-balance logic from `irriwatch_local_backend.py` into package modules.
- [x] Robust Landsat ETf anchoring (p10/p50/p90 thermal anchors) + QA diagnostics persisted into ET results.
- [x] QA/QC framework with persisted uncertainty penalties + QA status on ET results.
- [x] Add worker orchestration (Prefect flow) for scheduled daily recompute.
- [x] Add persistence write-path: weather_daily, et_results, water_balance_daily, recommendations.
- [x] Add API endpoint to trigger recompute per field and read joined daily timeseries.
- [x] Dashboard-ready API endpoints + frontend wiring (`/v1/dashboard/*` + `/v1/ops/dashboard`).

## Phase 3
1. [x] Sentinel Hub primary connector module (initial implementation + ingest worker).
2. [x] QA/confidence weighted scoring formula (initial implementation in compute worker).
3. [x] Authentication/RBAC and farm/org separation (initial scaffold: header-based role/farm scope guards).
4. [x] Observability (initial scaffold: request logging middleware + in-memory metrics endpoint).
5. [x] Integration tests and regression test data packs (initial integration test suite added).

## Hybrid thermal ETA scope (post-roadmap)
- [x] M1 crop profiles/config thresholds
- [x] M2 hybrid ETA modular engine + version gate
- [x] M3 contextual thermal anchor + crop-aware extraction
- [x] M4 water balance/recommendation v2 equation + strategy explanations
- [x] M5 ORM/migration/API optional metadata exposure
- [x] M6 hybrid default worker path + safe runtime fallback
- [x] M7 test expansion (math/anchors/gapfill/confidence/water balance/route contracts)
- [x] M8 final verification + docs + operator migration notes

## Migration strategy
- Route new API under `/v1` while old prototype remains runnable.
- Move model logic first, then swap frontend calls endpoint-by-endpoint.
- Decommission root-level prototype only after parity checks pass.
