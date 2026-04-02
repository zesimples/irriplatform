from unittest import TestCase

from core.observability import InMemoryMetrics
from core.qa_qc import apply_uncertainty_penalty, evaluate_et_qc
from remote_sensing.etf_anchors import landsat_anchor_etf


class IntegrationQcFlowTests(TestCase):
    def test_anchor_to_qc_to_confidence_penalty_flow(self):
        anchor = landsat_anchor_etf(
            lst_p10=300.0,
            lst_p50=302.6,
            lst_p90=304.5,
            valid_frac=0.18,
            cloud_frac=0.72,
        )
        self.assertIsNotNone(anchor.anchor_spread_c)

        qc = evaluate_et_qc(
            source_mode=anchor.source_mode,
            interp_distance_days=2,
            days_since_clear_thermal=2,
            valid_frac=0.18,
            anchor_spread_c=anchor.anchor_spread_c,
            signal_agreement=0.35,
            weather_qa_flag='fallback_provider_et0',
            thermal_diag_flags=anchor.qa_diag,
        )

        adjusted = apply_uncertainty_penalty(78.0, qc.uncertainty_penalty)
        self.assertLess(adjusted, 78.0)
        self.assertIn(qc.qa_status, {'watch', 'poor', 'critical'})

        metrics = InMemoryMetrics()
        metrics.record_http(method='GET', path='/v1/dashboard/fields/1/overview', status_code=200, duration_ms=17.2)
        snap = metrics.snapshot()
        self.assertEqual(snap['requests_total'], 1)
