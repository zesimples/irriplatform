from unittest import TestCase

from core.qa_qc import apply_uncertainty_penalty, evaluate_et_qc


class QaQcPenaltyTests(TestCase):
    def test_good_thermal_case_has_low_penalty(self):
        out = evaluate_et_qc(
            source_mode='thermal_anchor',
            interp_distance_days=0,
            days_since_clear_thermal=0,
            valid_frac=0.75,
            anchor_spread_c=12.0,
            signal_agreement=0.92,
            weather_qa_flag='ok',
            thermal_diag_flags=[],
        )
        self.assertLess(out.uncertainty_penalty, 0.2)
        self.assertEqual(out.qa_status, 'ok')

    def test_default_no_thermal_weather_missing_is_critical(self):
        out = evaluate_et_qc(
            source_mode='default',
            interp_distance_days=99,
            days_since_clear_thermal=99,
            valid_frac=0.0,
            anchor_spread_c=None,
            signal_agreement=0.1,
            weather_qa_flag='missing_weather_data',
            thermal_diag_flags=['missing_landsat_anchor_percentiles'],
        )
        self.assertGreater(out.uncertainty_penalty, 0.6)
        self.assertEqual(out.qa_status, 'critical')
        self.assertIn('qc:weather_missing', out.qa_flags)

    def test_invalid_anchor_order_diag_increases_penalty(self):
        out = evaluate_et_qc(
            source_mode='thermal',
            interp_distance_days=0,
            days_since_clear_thermal=0,
            valid_frac=0.8,
            anchor_spread_c=8.0,
            signal_agreement=0.9,
            weather_qa_flag='ok',
            thermal_diag_flags=['invalid_anchor_percentile_order'],
        )
        self.assertGreaterEqual(out.uncertainty_penalty, 0.16)
        self.assertIn(out.qa_status, {'watch', 'poor', 'critical'})

    def test_apply_uncertainty_penalty(self):
        self.assertEqual(apply_uncertainty_penalty(80.0, 0.25), 60.0)
