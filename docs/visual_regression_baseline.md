# Visual Regression Baseline (P1)

This document defines the visual snapshot harness for the IrriWatch-like dashboard.

## Scope

Baseline states covered:

1. **Default dashboard state** (loaded field, KPI + map + NDVI layer)
2. **Moisture + crop layers enabled**
3. **Timeline moved to previous scene**

Snapshots are generated with Playwright from deterministic mocked API responses to reduce environmental flakiness.

## Files

- Config: `playwright.visual.config.ts`
- Visual test: `tests/visual/dashboard.visual.spec.ts`
- Fixture PNG: `tests/visual/fixtures/layer_mock.png`
- Baselines: `tests/visual/baseline/*.png`

## Commands

Install JS dependencies (first time):

```bash
npm install
npx playwright install chromium
```

Generate/update baselines:

```bash
npm run test:visual:update
```

Run visual regression check:

```bash
npm run test:visual
```

## Notes

- The harness runs the local FastAPI app via Playwright `webServer` config.
- OSM tiles and backend data endpoints are mocked at browser level for deterministic screenshots.
- Visual test setup pins `from/to` date inputs and mocks `/v1/ops/data-sources` to avoid day-to-day/environment drift in snapshots.
- Browser local/session storage is cleared before each run so persisted dashboard prefs do not affect snapshots.
- If a UI change is intended, regenerate baselines with `test:visual:update` and review PNG diffs.
