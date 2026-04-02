from unittest import TestCase

from remote_sensing.thermal.contextual_anchor import derive_contextual_anchor
from remote_sensing.thermal.field_temperature import extract_field_temperature_stats


class ContextualAnchorTests(TestCase):
    def test_field_temperature_stats_extracts_percentiles(self):
        lst = [[300.0, 301.0], [302.0, 303.0]]
        ndvi = [[0.20, 0.30], [0.60, 0.70]]
        stats = extract_field_temperature_stats(lst, ndvi)

        self.assertGreater(stats.valid_frac, 0.99)
        self.assertAlmostEqual(stats.cloud_frac, 0.0)
        self.assertIsNotNone(stats.lst_p10_raw)
        self.assertIsNotNone(stats.lst_p50_raw)
        self.assertIsNotNone(stats.lst_p90_raw)

    def test_contextual_anchor_prefers_contextual_when_classes_are_present(self):
        # Build distribution with enough hot/vegetated classes for olive thresholds.
        lst = [[305.0] * 12 + [300.0] * 12 + [296.0] * 12 for _ in range(3)]
        ndvi = [[0.10] * 12 + [0.45] * 12 + [0.75] * 12 for _ in range(3)]

        stats = extract_field_temperature_stats(lst, ndvi)
        out = derive_contextual_anchor(
            lst=lst,
            ndvi=ndvi,
            crop_type='olive',
            base_stats=stats,
            min_class_pixels=20,
        )

        self.assertEqual(out.anchor_method, 'contextual')
        self.assertTrue(out.source_mode.startswith('thermal_anchor_contextual'))
        self.assertIsNotNone(out.anchor_spread_c)
        self.assertGreater(float(out.anchor_spread_c), 0.0)

    def test_contextual_anchor_falls_back_when_not_enough_class_pixels(self):
        lst = [[300.0, 301.0], [302.0, 303.0]]
        ndvi = [[0.30, 0.30], [0.30, 0.30]]

        stats = extract_field_temperature_stats(lst, ndvi)
        out = derive_contextual_anchor(
            lst=lst,
            ndvi=ndvi,
            crop_type='maize',
            base_stats=stats,
            min_class_pixels=5,
        )

        self.assertEqual(out.anchor_method, 'fallback_raw')
        self.assertEqual(out.source_mode, 'thermal_anchor_fallback_raw')
        self.assertIn('contextual_insufficient_class_pixels', out.qa_diag)
