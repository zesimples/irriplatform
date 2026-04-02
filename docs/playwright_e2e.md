# Playwright E2E Suite (P2)

This suite validates key end-to-end dashboard UX flows.

## Implemented flows

1. **Field create/draw flow**
   - Draw polygon on Leaflet map
   - Create field from drawn geometry
   - Verify field selection + recommendation visibility after load

2. **Quick actions flow**
   - Ingest satellite
   - Recompute ET
   - Run full pipeline

3. **Layer + timeline flow**
   - Toggle additional map layers
   - Verify active-layer badge updates
   - Run timeline playback and verify scene date changes
   - Verify recommendation panel remains visible

## Files

- Config: `playwright.e2e.config.ts`
- Tests: `tests/e2e/dashboard.e2e.spec.ts`

## Commands

```bash
npm install
npx playwright install chromium
npm run test:e2e
```

## Notes

- Tests use deterministic route mocks for backend and map tiles to reduce flakiness.
- Browser local/session storage is cleared at test start to avoid state bleed between runs.
- `/v1/ops/data-sources` is mocked in E2E to keep test behavior independent from local backend credentials/config.
- Timeline playback assertions use poll-based scene-change checks (instead of fixed sleeps) to reduce CI timing flakiness.
- The suite focuses on frontend user flows and interaction wiring.
