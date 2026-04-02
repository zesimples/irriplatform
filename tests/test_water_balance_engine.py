from unittest import TestCase

from water_balance.engine import (
    recommend_irrigation,
    recommend_irrigation_with_explanation,
    update_dr,
    update_dr_with_explanation,
)


class WaterBalanceEngineTests(TestCase):
    def test_update_dr_with_explanation_matches_legacy_wrapper_shape(self):
        step = update_dr_with_explanation(prev_dr=30.0, eta_mm=4.2, rain_mm=2.0, irrigation_mm=1.5, taw_mm=90.0)
        dr, peff, ieff, stress = update_dr(prev_dr=30.0, eta_mm=4.2, rain_mm=2.0, irrigation_mm=1.5, taw_mm=90.0)

        self.assertAlmostEqual(step.dr_mm, dr)
        self.assertAlmostEqual(step.peff_mm, peff)
        self.assertAlmostEqual(step.ieff_mm, ieff)
        self.assertEqual(step.stress_level, stress)
        self.assertIn('Dr_t = clamp', step.explanation)

    def test_update_dr_tracks_deep_percolation_when_overfilled(self):
        step = update_dr_with_explanation(prev_dr=2.0, eta_mm=1.0, rain_mm=10.0, irrigation_mm=6.0, taw_mm=100.0)
        self.assertAlmostEqual(step.dr_mm, 0.0)
        self.assertGreater(step.deep_perc_mm, 0.0)

    def test_recommendation_below_raw_is_hold(self):
        rec = recommend_irrigation_with_explanation(
            dr_mm=20.0,
            taw_mm=100.0,
            raw_mm=30.0,
            irrigation_eff=0.85,
            target_refill=0.8,
            crop_type='olive',
        )
        self.assertEqual(rec.recommended_mm, 0.0)
        self.assertEqual(rec.priority, 'low')
        self.assertEqual(rec.strategy_code, 'hold_below_raw')

    def test_crop_specific_refill_strategy_differs_for_maize_vs_olive(self):
        common = {
            'dr_mm': 70.0,
            'taw_mm': 100.0,
            'raw_mm': 45.0,
            'irrigation_eff': 0.85,
            'target_refill': 0.7,
        }
        olive = recommend_irrigation_with_explanation(crop_type='olive', **common)
        maize = recommend_irrigation_with_explanation(crop_type='maize', **common)

        self.assertNotEqual(olive.strategy_code, maize.strategy_code)
        self.assertGreater(maize.target_refill_fraction, olive.target_refill_fraction)

    def test_legacy_recommend_irrigation_wrapper_is_backward_compatible(self):
        mm, prio, reason = recommend_irrigation(
            dr_mm=72.0,
            taw_mm=100.0,
            raw_mm=45.0,
            irrigation_eff=0.85,
            target_refill=0.75,
            crop_type='almond',
        )
        self.assertIsInstance(mm, float)
        self.assertIn(prio, {'low', 'medium', 'high'})
        self.assertIsInstance(reason, str)
        self.assertGreaterEqual(mm, 0.0)
