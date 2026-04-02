from unittest import TestCase

from eta_engine.confidence import hybrid_raw_confidence, signal_agreement_score


class EtaConfidenceMathTests(TestCase):
    def test_signal_agreement_score_behaviour(self):
        self.assertAlmostEqual(signal_agreement_score(0.65, None), 0.6)
        self.assertAlmostEqual(signal_agreement_score(0.70, 0.70), 1.0)
        self.assertLess(signal_agreement_score(1.2, 0.05), 0.2)

    def test_hybrid_raw_confidence_prefers_recent_valid_supported_signal(self):
        strong = hybrid_raw_confidence(
            days_since_clear_thermal=0,
            valid_frac=0.78,
            anchor_spread_c=12.0,
            interp_distance_days=0,
            signal_agreement=0.94,
            weather_ok=True,
        )
        weak = hybrid_raw_confidence(
            days_since_clear_thermal=18,
            valid_frac=0.12,
            anchor_spread_c=3.0,
            interp_distance_days=14,
            signal_agreement=0.22,
            weather_ok=False,
        )

        self.assertGreater(strong, weak)
        self.assertGreaterEqual(strong, 0.0)
        self.assertLessEqual(strong, 100.0)
        self.assertGreaterEqual(weak, 0.0)
        self.assertLessEqual(weak, 100.0)
