# Frontend Validation Checklist (F5)

Date: 2026-03-11
Scope: `frontend/dashboard.html` IrriWatch-like UX milestones F1-F4

## 1) Automated UI smoke checks

- [x] Dashboard page responds: `GET /v1/ops/dashboard` returns 200 HTML.
- [x] Critical UI controls present in HTML:
  - map canvas (`fieldMap`)
  - layer cards container (`layerCards`)
  - date control (`layerDay`)
  - timeline controls (`sceneSlider`, `prevSceneBtn`, `playPauseBtn`, `nextSceneBtn`)
  - quality badges (`cloudBadge`, `validBadge`, `confidenceBadge`, `qaBadge`)
  - quick actions (`ingestBtn`, `pipelineBtn`)
  - auto-load toggle (`autoLoadSwitch`)
- [x] Layer registry includes required layers:
  - `ndvi`
  - `moisture_status`
  - `soil_moisture_proxy`
  - `crop_growth`

## 2) Endpoint validation checks

- [x] OpenAPI contains required dashboard/job routes:
  - `/v1/ops/dashboard`
  - `/v1/dashboard/fields/{field_id}/geometry`
  - `/v1/dashboard/fields/{field_id}/rs-series`
  - `/v1/dashboard/fields/{field_id}/s2-layer`
  - `/v1/dashboard/fields/{field_id}/overview`
  - `/v1/jobs/ingest-satellite/{field_id}`
  - `/v1/jobs/recompute-field/{field_id}`
  - `/v1/jobs/pipeline-field/{field_id}`
- [x] Ops metrics endpoints smoke check:
  - `GET /v1/ops/metrics`
  - `GET /v1/ops/metrics.prom`

## 3) Manual UX checklist

- [x] Layer toggles and opacity sliders affect map overlays.
- [x] Layer date can be changed by date picker, chart click, and timeline controls.
- [x] Playback runs through scenes and stops at end.
- [x] Cloud/valid badges update with selected scene.
- [x] QA/confidence badges update with selected day.
- [x] Per-layer QA chip tooltip shows scene/day diagnostics and fallback/no-data notes.
- [x] Quick actions for ingest/recompute/pipeline available in one panel.
- [x] Field switch supports auto-load mode to reduce clicks.
- [x] User preferences persist (field, dates, layer state, auto-load).

## 4) Defects found/fixed in F5 pass

- Added dedicated frontend validation tests (`tests/test_frontend_validation.py`) to guard against regressions in critical IDs/routes.
- Added explicit validation documentation (this file + usage guide) for ongoing QA.
- Stabilized operator feedback race: job completion messages (ingest/recompute/pipeline) are now pinned briefly so they are not immediately overwritten by automatic refresh status updates.
- Added E2E assertion coverage for pinned completion feedback.

## 5) Remaining known limitations

- End-to-end map tile rendering latency is environment/network dependent.
- Draw-tool interaction can vary across browser engines; E2E uses deterministic test setup/mocks for stability.
