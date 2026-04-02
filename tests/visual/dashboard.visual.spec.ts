import path from 'node:path';

import { expect, test } from '@playwright/test';

const FIXTURE_PNG = path.join(__dirname, 'fixtures', 'layer_mock.png');

const rsRows = [
  { day: '2026-03-04', ndvi_p50: 0.46, ndmi_p50: 0.12, sm_proxy_p50: 0.56, cloud_frac: 0.12, valid_frac: 0.88 },
  { day: '2026-03-05', ndvi_p50: 0.51, ndmi_p50: 0.17, sm_proxy_p50: 0.60, cloud_frac: 0.18, valid_frac: 0.82 },
  { day: '2026-03-06', ndvi_p50: 0.57, ndmi_p50: 0.21, sm_proxy_p50: 0.66, cloud_frac: 0.09, valid_frac: 0.91 },
  { day: '2026-03-07', ndvi_p50: 0.63, ndmi_p50: 0.24, sm_proxy_p50: 0.71, cloud_frac: 0.15, valid_frac: 0.85 },
];

const overview = {
  field: {
    id: 1,
    name: 'Visual Field',
    farm_id: 'farm-1',
    crop_type: 'olive',
    soil_type: 'loam',
    area_ha: 4.2,
  },
  from_day: '2026-03-01',
  to_day: '2026-03-10',
  generated_at: '2026-03-10T12:00:00Z',
  kpis: {
    et0_sum_mm: 46.2,
    eta_sum_mm: 33.8,
    rain_sum_mm: 7.1,
    irrigation_eff_sum_mm: 11.5,
    dr_latest_mm: 28.4,
    taw_latest_mm: 82.0,
    raw_latest_mm: 42.0,
    confidence_avg: 78.1,
    confidence_raw_avg: 84.7,
    uncertainty_penalty_avg: 0.076,
    qa_status_counts: { ok: 6, watch: 2, poor: 1, critical: 0 },
  },
  latest_recommendation: {
    field_id: 1,
    day: '2026-03-07',
    recommended_mm: 9.5,
    suggested_date: '2026-03-08',
    priority: 'medium',
    reason: 'Maintain target depletion level',
    confidence_score: 79.2,
  },
  series: [
    {
      day: '2026-03-04',
      et0_mm: 4.7,
      et0_source: 'fao56_pm',
      weather_qa_flag: 'ok',
      eta_mm: 3.4,
      kc_act: 0.72,
      etf: 0.74,
      et_source: 'thermal_anchor',
      confidence_score: 76.0,
      confidence_score_raw: 82.0,
      uncertainty_penalty: 0.073,
      qa_status: 'watch',
      qa_flags: 'qc:moderate_valid_fraction',
      dr_mm: 24.3,
      taw_mm: 82.0,
      raw_mm: 42.0,
      rain_mm: 0.0,
      peff_mm: 0.0,
      ieff_mm: 1.2,
      stress_level: 'mild',
    },
    {
      day: '2026-03-05',
      et0_mm: 4.8,
      et0_source: 'fao56_pm',
      weather_qa_flag: 'ok',
      eta_mm: 3.2,
      kc_act: 0.69,
      etf: 0.70,
      et_source: 'thermal_anchor',
      confidence_score: 80.8,
      confidence_score_raw: 85.0,
      uncertainty_penalty: 0.049,
      qa_status: 'ok',
      qa_flags: 'qc:source:thermal_anchor',
      dr_mm: 26.1,
      taw_mm: 82.0,
      raw_mm: 42.0,
      rain_mm: 0.0,
      peff_mm: 0.0,
      ieff_mm: 0.0,
      stress_level: 'mild',
    },
    {
      day: '2026-03-06',
      et0_mm: 5.1,
      et0_source: 'fao56_pm',
      weather_qa_flag: 'ok',
      eta_mm: 3.6,
      kc_act: 0.71,
      etf: 0.71,
      et_source: 'thermal_anchor',
      confidence_score: 84.1,
      confidence_score_raw: 87.4,
      uncertainty_penalty: 0.038,
      qa_status: 'ok',
      qa_flags: 'qc:source:thermal_anchor',
      dr_mm: 27.2,
      taw_mm: 82.0,
      raw_mm: 42.0,
      rain_mm: 0.0,
      peff_mm: 0.0,
      ieff_mm: 0.0,
      stress_level: 'mild',
    },
    {
      day: '2026-03-07',
      et0_mm: 5.0,
      et0_source: 'fao56_pm',
      weather_qa_flag: 'ok',
      eta_mm: 3.5,
      kc_act: 0.70,
      etf: 0.70,
      et_source: 'thermal_anchor',
      confidence_score: 79.2,
      confidence_score_raw: 83.1,
      uncertainty_penalty: 0.046,
      qa_status: 'watch',
      qa_flags: 'qc:low_signal_agreement',
      dr_mm: 28.4,
      taw_mm: 82.0,
      raw_mm: 42.0,
      rain_mm: 1.0,
      peff_mm: 0.7,
      ieff_mm: 0.0,
      stress_level: 'mild',
    },
  ],
};

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => {
    window.localStorage.clear();
    window.sessionStorage.clear();
  });

  await page.route('**.tile.openstreetmap.org/**', async (route) => {
    await route.fulfill({ status: 200, contentType: 'image/png', path: FIXTURE_PNG });
  });

  await page.route('**/v1/fields', async (route) => {
    if (route.request().method() === 'POST') {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ id: 1, name: 'Visual Field', farm_id: 'farm-1', crop_type: 'olive', soil_type: 'loam', area_ha: 4.2 }),
      });
      return;
    }

    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify([{ id: 1, name: 'Visual Field', farm_id: 'farm-1', crop_type: 'olive', soil_type: 'loam', area_ha: 4.2 }]),
    });
  });

  await page.route('**/v1/ops/data-sources', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        ok: true,
        sentinelhub_configured: true,
        landsat_enabled: true,
      }),
    });
  });

  await page.route('**/v1/dashboard/fields/1/geometry', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        field_id: 1,
        geometry: {
          type: 'Polygon',
          coordinates: [[[-9.15, 38.70], [-9.12, 38.70], [-9.12, 38.72], [-9.15, 38.72], [-9.15, 38.70]]],
        },
        bbox: [-9.15, 38.70, -9.12, 38.72],
      }),
    });
  });

  await page.route('**/v1/dashboard/fields/1/overview**', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify(overview),
    });
  });

  await page.route('**/v1/dashboard/fields/1/rs-series**', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({ field_id: 1, from_day: '2026-03-01', to_day: '2026-03-10', rows: rsRows }),
    });
  });

  await page.route('**/v1/dashboard/fields/1/s2-layer**', async (route) => {
    await route.fulfill({ status: 200, contentType: 'image/png', path: FIXTURE_PNG });
  });

  await page.route('**/v1/jobs/**', async (route) => {
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ ok: true, field_id: 1, pipeline: 'mock' }) });
  });

  await page.goto('/v1/ops/dashboard');
  await page.fill('#fromDay', '2026-03-01');
  await page.fill('#toDay', '2026-03-10');
  await page.click('#loadBtn');
  await expect(page.locator('#dataSourceStatus')).toContainText('Sentinel Hub configured; Landsat ON');
  await expect(page.locator('#kpis .kpi')).toHaveCount(9);
  await expect(page.locator('#sceneBadge')).toContainText('2026-03-07');
  await expect(page.locator('#layerCards .layer-card')).toHaveCount(4);
});

test('visual baseline - default dashboard state', async ({ page }) => {
  await expect(page).toHaveScreenshot('dashboard-default-state.png', {
    fullPage: true,
    animations: 'disabled',
  });
});

test('visual baseline - moisture and crop layers enabled', async ({ page }) => {
  await page.locator('input[data-layer-toggle="moisture_status"]').check();
  await page.locator('input[data-layer-toggle="crop_growth"]').check();
  await expect(page).toHaveScreenshot('dashboard-moisture-crop-layers.png', {
    fullPage: true,
    animations: 'disabled',
  });
});

test('visual baseline - timeline moved to previous scene', async ({ page }) => {
  await page.click('#prevSceneBtn');
  await expect(page.locator('#sceneBadge')).toContainText('2026-03-06');
  await expect(page).toHaveScreenshot('dashboard-timeline-previous-scene.png', {
    fullPage: true,
    animations: 'disabled',
  });
});
