import path from 'node:path';

import { expect, test } from '@playwright/test';

type FieldRow = {
  id: number;
  name: string;
  farm_id: string;
  crop_type: string;
  soil_type: string;
  area_ha: number;
};

const FIXTURE_PNG = path.join(__dirname, '..', 'visual', 'fixtures', 'layer_mock.png');

const rsRows = [
  { day: '2026-03-04', ndvi_p50: 0.46, ndmi_p50: 0.12, sm_proxy_p50: 0.56, cloud_frac: 0.12, valid_frac: 0.88 },
  { day: '2026-03-05', ndvi_p50: 0.51, ndmi_p50: 0.17, sm_proxy_p50: 0.60, cloud_frac: 0.18, valid_frac: 0.82 },
  { day: '2026-03-06', ndvi_p50: 0.57, ndmi_p50: 0.21, sm_proxy_p50: 0.66, cloud_frac: 0.09, valid_frac: 0.91 },
  { day: '2026-03-07', ndvi_p50: 0.63, ndmi_p50: 0.24, sm_proxy_p50: 0.71, cloud_frac: 0.15, valid_frac: 0.85 },
];

function makeOverview(fieldId: number, name: string) {
  return {
    field: {
      id: fieldId,
      name,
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
      field_id: fieldId,
      day: '2026-03-07',
      recommended_mm: 9.5,
      suggested_date: '2026-03-08',
      priority: 'medium',
      reason: 'Maintain target depletion level',
      confidence_score: 79.2,
    },
    series: [
      {
        day: '2026-03-04', et0_mm: 4.7, et0_source: 'fao56_pm', weather_qa_flag: 'ok', eta_mm: 3.4,
        kc_act: 0.72, etf: 0.74, et_source: 'thermal_anchor', confidence_score: 76.0,
        confidence_score_raw: 82.0, uncertainty_penalty: 0.073, qa_status: 'watch',
        qa_flags: 'qc:moderate_valid_fraction', dr_mm: 24.3, taw_mm: 82.0, raw_mm: 42.0,
        rain_mm: 0.0, peff_mm: 0.0, ieff_mm: 1.2, stress_level: 'mild',
      },
      {
        day: '2026-03-05', et0_mm: 4.8, et0_source: 'fao56_pm', weather_qa_flag: 'ok', eta_mm: 3.2,
        kc_act: 0.69, etf: 0.70, et_source: 'thermal_anchor', confidence_score: 80.8,
        confidence_score_raw: 85.0, uncertainty_penalty: 0.049, qa_status: 'ok',
        qa_flags: 'qc:source:thermal_anchor', dr_mm: 26.1, taw_mm: 82.0, raw_mm: 42.0,
        rain_mm: 0.0, peff_mm: 0.0, ieff_mm: 0.0, stress_level: 'mild',
      },
      {
        day: '2026-03-06', et0_mm: 5.1, et0_source: 'fao56_pm', weather_qa_flag: 'ok', eta_mm: 3.6,
        kc_act: 0.71, etf: 0.71, et_source: 'thermal_anchor', confidence_score: 84.1,
        confidence_score_raw: 87.4, uncertainty_penalty: 0.038, qa_status: 'ok',
        qa_flags: 'qc:source:thermal_anchor', dr_mm: 27.2, taw_mm: 82.0, raw_mm: 42.0,
        rain_mm: 0.0, peff_mm: 0.0, ieff_mm: 0.0, stress_level: 'mild',
      },
      {
        day: '2026-03-07', et0_mm: 5.0, et0_source: 'fao56_pm', weather_qa_flag: 'ok', eta_mm: 3.5,
        kc_act: 0.70, etf: 0.70, et_source: 'thermal_anchor', confidence_score: 79.2,
        confidence_score_raw: 83.1, uncertainty_penalty: 0.046, qa_status: 'watch',
        qa_flags: 'qc:low_signal_agreement', dr_mm: 28.4, taw_mm: 82.0, raw_mm: 42.0,
        rain_mm: 1.0, peff_mm: 0.7, ieff_mm: 0.0, stress_level: 'mild',
      },
    ],
  };
}

async function drawPolygonOnMap(page: any) {
  // Reliable synthetic draw hook for deterministic E2E flow.
  await page.evaluate(() => {
    window.eval(`
      (function(){
        const poly = L.polygon([
          [38.70, -9.15],
          [38.72, -9.15],
          [38.72, -9.12],
          [38.70, -9.12]
        ]);
        drawnItems.clearLayers();
        drawnItems.addLayer(poly);
        lastDrawnLayer = poly;
        createFieldStatus.textContent = 'Polygon drawn. Ready to create field.';
      })();
    `);
  });
}

test.describe('dashboard e2e flows', () => {
  let jobCalls = { ingest: 0, recompute: 0, pipeline: 0 };

  test.beforeEach(async ({ page }) => {
    jobCalls = { ingest: 0, recompute: 0, pipeline: 0 };

    await page.addInitScript(() => {
      window.localStorage.clear();
      window.sessionStorage.clear();
    });

    let fields: FieldRow[] = [
      { id: 1, name: 'Base Field', farm_id: 'farm-1', crop_type: 'olive', soil_type: 'loam', area_ha: 4.2 },
    ];

    await page.route('**.tile.openstreetmap.org/**', async (route) => {
      await route.fulfill({ status: 200, contentType: 'image/png', path: FIXTURE_PNG });
    });

    await page.route('**/v1/fields', async (route) => {
      if (route.request().method() === 'POST') {
        const payload = route.request().postDataJSON() as any;
        const row: FieldRow = {
          id: fields.length + 1,
          name: payload.name || `Field ${fields.length + 1}`,
          farm_id: payload.farm_id || 'farm-1',
          crop_type: payload.crop_type || 'olive',
          soil_type: payload.soil_type || 'loam',
          area_ha: Number(payload.area_ha || 4.2),
        };
        fields = [...fields, row];
        await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(row) });
        return;
      }

      await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(fields) });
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

    await page.route('**/v1/dashboard/fields/*/geometry', async (route) => {
      const m = route.request().url().match(/\/dashboard\/fields\/(\d+)\/geometry/);
      const id = Number(m?.[1] || '1');
      const xShift = (id - 1) * 0.01;
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          field_id: id,
          geometry: {
            type: 'Polygon',
            coordinates: [[[-9.15 + xShift, 38.70], [-9.12 + xShift, 38.70], [-9.12 + xShift, 38.72], [-9.15 + xShift, 38.72], [-9.15 + xShift, 38.70]]],
          },
          bbox: [-9.15 + xShift, 38.70, -9.12 + xShift, 38.72],
        }),
      });
    });

    await page.route('**/v1/dashboard/fields/*/overview**', async (route) => {
      const m = route.request().url().match(/\/dashboard\/fields\/(\d+)\/overview/);
      const id = Number(m?.[1] || '1');
      const field = fields.find((f) => f.id === id) || fields[0];
      await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(makeOverview(id, field.name)) });
    });

    await page.route('**/v1/dashboard/fields/*/rs-series**', async (route) => {
      const m = route.request().url().match(/\/dashboard\/fields\/(\d+)\/rs-series/);
      const id = Number(m?.[1] || '1');
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ field_id: id, from_day: '2026-03-01', to_day: '2026-03-10', rows: rsRows }),
      });
    });

    await page.route('**/v1/dashboard/fields/*/s2-layer**', async (route) => {
      await route.fulfill({ status: 200, contentType: 'image/png', path: FIXTURE_PNG });
    });

    await page.route('**/v1/jobs/ingest-satellite/*', async (route) => {
      jobCalls.ingest += 1;
      await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ ok: true, field_id: 1 }) });
    });
    await page.route('**/v1/jobs/recompute-field/*', async (route) => {
      jobCalls.recompute += 1;
      await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ ok: true, field_id: 1 }) });
    });
    await page.route('**/v1/jobs/pipeline-field/*', async (route) => {
      jobCalls.pipeline += 1;
      await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ ok: true, field_id: 1, pipeline: 'mock' }) });
    });

    await page.goto('/v1/ops/dashboard');
    await expect(page.locator('#fieldMap')).toBeVisible();
  });

  test('field create + draw flow', async ({ page }) => {
    await drawPolygonOnMap(page);

    await page.click('#createFieldBtn');
    await expect(page.locator('#createFieldStatus')).toContainText('Field created: #2');
    await expect(page.locator('#fieldId')).toHaveValue('2');

    await page.click('#loadBtn');
    await expect(page.locator('#recommendationOut')).toContainText('recommended_mm');
    await expect(page.locator('#fieldSelect option')).toHaveCount(2);
  });

  test('quick actions + layer toggles + timeline playback + recommendation visibility', async ({ page }) => {
    await page.click('#loadBtn');

    await expect(page.locator('#recommendationOut')).toContainText('recommended_mm');
    await expect(page.locator('#activeLayersBadge')).toContainText('1');

    await page.locator('input[data-layer-toggle="moisture_status"]').check();
    await expect(page.locator('#activeLayersBadge')).toContainText('2');

    await page.click('#ingestBtn');
    await expect.poll(() => jobCalls.ingest).toBe(1);
    await expect(page.locator('#status')).toContainText('Ingest completed');

    await page.click('#recomputeBtn');
    await expect.poll(() => jobCalls.recompute).toBe(1);
    await expect(page.locator('#status')).toContainText('Recompute completed');

    await page.click('#pipelineBtn');
    await expect.poll(() => jobCalls.pipeline).toBe(1);
    await expect(page.locator('#status')).toContainText('Pipeline completed');

    const before = await page.locator('#sceneBadge').innerText();
    await page.click('#playPauseBtn');
    await expect(page.locator('#playPauseBtn')).toContainText('Pause');

    await expect
      .poll(async () => page.locator('#sceneBadge').innerText(), {
        timeout: 5000,
        message: 'Timeline playback should advance to a different scene without relying on fixed sleep',
      })
      .not.toBe(before);

    await page.click('#playPauseBtn');
    await expect(page.locator('#playPauseBtn')).toContainText('Play');
    await expect(page.locator('#recommendationOut')).toContainText('confidence_score');
  });
});
