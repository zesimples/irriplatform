from unittest import TestCase

from core.observability import InMemoryMetrics


class ObservabilityTests(TestCase):
    def test_metrics_snapshot_and_prometheus(self):
        m = InMemoryMetrics()
        m.record_http(method='GET', path='/v1/health', status_code=200, duration_ms=8.5)
        m.record_http(method='GET', path='/v1/health', status_code=200, duration_ms=11.5)
        m.record_http(method='POST', path='/v1/jobs/recompute-field/1', status_code=500, duration_ms=41.0)

        snap = m.snapshot()
        self.assertEqual(snap['requests_total'], 3)
        self.assertEqual(snap['errors_total'], 1)
        self.assertEqual(len(snap['series']), 2)

        prom = m.render_prometheus()
        self.assertIn('irri_http_requests_total', prom)
        self.assertIn('path="/v1/health"', prom)
        self.assertIn('status="500"', prom)
