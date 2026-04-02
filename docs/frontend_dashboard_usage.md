# IrriWatch-style Dashboard Usage

URL: `GET /v1/ops/dashboard`

## Quick start

1. Select a field (or draw polygon and create one).
2. Set `From`/`To` dates.
3. Click **Load all**.
4. Use layer cards to enable/disable NDVI / moisture / soil moisture proxy / crop growth overlays.

## Map + layers

- Each layer card includes:
  - visibility toggle
  - opacity slider
  - legend/colorbar
  - QA chip with tooltip diagnostics
- QA chip tooltip includes layer day used, cloud/valid %, ET QA, confidence, and fallback notes.

## Time navigation

- Select date manually in **Layer date**.
- Or use timeline controls:
  - previous / next scene
  - play / pause scene playback
  - scene slider
- Clicking a point in RS chart syncs the selected scene date to map overlays.

## Quality badges

- **Cloud** and **Valid** badges reflect RS scene quality.
- **Confidence** and **QA** badges reflect ET daily confidence/QA for selected day.
- Field fill color/opacity indicates confidence severity overlay.

## Quick actions

- **Ingest satellite**: refresh RS observations.
- **Recompute ET**: run ET + water balance recomputation.
- **Run full pipeline**: run ingest + compute pipeline.

## Usability settings

- **Auto-load on field switch** reduces clicks by loading data automatically when changing field.
- Preferences are persisted in browser localStorage:
  - selected field
  - date range
  - selected scene date
  - layer visibility/opacity
  - auto-load toggle

## Recommended operator flow

1. `Load all`
2. Check QA/confidence badges.
3. Inspect NDVI + moisture layers with timeline playback.
4. If stale/missing data, run **Ingest satellite**.
5. Run **Recompute ET** or **Run full pipeline** and review updated charts/overlays.
