from __future__ import annotations

import re
from pathlib import Path
from unittest import TestCase

from fastapi.testclient import TestClient

from api.main import app


class FrontendValidationTests(TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_ops_dashboard_html_smoke(self):
        r = self.client.get('/v1/ops/dashboard')
        self.assertEqual(r.status_code, 200)
        self.assertIn('text/html', r.headers.get('content-type', ''))

        html = r.text
        required_ids = [
            'fieldMap',
            'layerCards',
            'layerDay',
            'sceneSlider',
            'prevSceneBtn',
            'playPauseBtn',
            'nextSceneBtn',
            'cloudBadge',
            'validBadge',
            'confidenceBadge',
            'qaBadge',
            'ingestBtn',
            'pipelineBtn',
            'autoLoadSwitch',
        ]
        for rid in required_ids:
            self.assertIn(f'id="{rid}"', html)

    def test_layer_registry_contains_required_layers(self):
        html = self.client.get('/v1/ops/dashboard').text
        # Current dashboard layer registry keys (from map config/fallback)
        for layer_key in ['ndvi', 'ndmi', 'sm', 'ndre', 'evi']:
            self.assertRegex(html, rf"\b{re.escape(layer_key)}\b")

    def test_openapi_has_dashboard_and_job_paths(self):
        r = self.client.get('/openapi.json')
        self.assertEqual(r.status_code, 200)
        paths = set((r.json() or {}).get('paths', {}).keys())

        expected = {
            '/v1/ops/dashboard',
            '/v1/dashboard/fields/{field_id}/geometry',
            '/v1/dashboard/fields/{field_id}/rs-series',
            '/v1/dashboard/fields/{field_id}/s2-layer',
            '/v1/dashboard/fields/{field_id}/overview',
            '/v1/jobs/ingest-satellite/{field_id}',
            '/v1/jobs/recompute-field/{field_id}',
            '/v1/jobs/pipeline-field/{field_id}',
        }
        self.assertTrue(expected.issubset(paths), msg=f'Missing: {sorted(expected - paths)}')

    def test_ops_metrics_endpoints_smoke(self):
        m = self.client.get('/v1/ops/metrics')
        self.assertEqual(m.status_code, 200)
        self.assertIsInstance(m.json(), dict)

        p = self.client.get('/v1/ops/metrics.prom')
        self.assertEqual(p.status_code, 200)
        self.assertIn('text/plain', p.headers.get('content-type', ''))


class FrontendChecklistDocTests(TestCase):
    def test_validation_checklist_exists(self):
        path = Path(__file__).resolve().parents[1] / 'docs' / 'frontend_validation_checklist.md'
        self.assertTrue(path.exists(), msg='Missing docs/frontend_validation_checklist.md')
