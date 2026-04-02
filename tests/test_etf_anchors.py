from unittest import TestCase

from remote_sensing.etf_anchors import landsat_anchor_etf


class LandsatEtfAnchorTests(TestCase):
    def test_anchor_etf_nominal_case(self):
        out = landsat_anchor_etf(
            lst_p10=295.0,
            lst_p50=301.0,
            lst_p90=309.0,
            valid_frac=0.62,
            cloud_frac=0.32,
        )
        self.assertIsNotNone(out.etf)
        self.assertEqual(out.source_mode, 'thermal_anchor')
        self.assertGreater(float(out.etf), 0.05)
        self.assertLess(float(out.etf), 1.2)
        self.assertAlmostEqual(float(out.anchor_spread_c), 14.0, places=3)

    def test_anchor_etf_low_spread_sets_diag(self):
        out = landsat_anchor_etf(
            lst_p10=300.0,
            lst_p50=301.5,
            lst_p90=303.0,
            valid_frac=0.55,
            cloud_frac=0.40,
        )
        self.assertIsNotNone(out.etf)
        self.assertEqual(out.source_mode, 'thermal_anchor_low_spread')
        self.assertIn('low_anchor_spread', out.qa_diag)

    def test_anchor_etf_rejects_very_low_valid_fraction(self):
        out = landsat_anchor_etf(
            lst_p10=294.0,
            lst_p50=300.0,
            lst_p90=306.0,
            valid_frac=0.05,
            cloud_frac=0.94,
        )
        self.assertIsNone(out.etf)
        self.assertEqual(out.source_mode, 'thermal_low_valid_fraction')
        self.assertIn('very_low_valid_fraction', out.qa_diag)

    def test_anchor_etf_rejects_invalid_percentile_order(self):
        out = landsat_anchor_etf(
            lst_p10=300.0,
            lst_p50=298.0,
            lst_p90=310.0,
            valid_frac=0.70,
            cloud_frac=0.20,
        )
        self.assertIsNone(out.etf)
        self.assertEqual(out.source_mode, 'thermal_invalid_anchors')
        self.assertIn('invalid_anchor_percentile_order', out.qa_diag)

    def test_anchor_etf_adds_moderate_valid_fraction_diag(self):
        out = landsat_anchor_etf(
            lst_p10=295.0,
            lst_p50=301.0,
            lst_p90=309.0,
            valid_frac=0.30,
            cloud_frac=0.20,
        )
        self.assertIsNotNone(out.etf)
        self.assertEqual(out.source_mode, 'thermal_anchor')
        self.assertIn('moderate_valid_fraction', out.qa_diag)
