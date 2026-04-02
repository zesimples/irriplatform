from datetime import date
from unittest import TestCase

from eta_engine.etf_gapfill import gapfill_etf_series


class EtaGapfillDetailsTests(TestCase):
    def test_gapfill_tracks_nearest_thermal_and_distances(self):
        out = gapfill_etf_series(
            start_day=date(2026, 3, 1),
            end_day=date(2026, 3, 4),
            thermal_etf_by_day={
                '2026-03-01': 0.50,
                '2026-03-03': 0.70,
            },
            proxy_etf_by_day={},
            max_interp_gap_days=6,
        )

        d2 = out['2026-03-02']
        self.assertEqual(d2.source_mode, 'interp')
        self.assertEqual(d2.nearest_thermal_day, '2026-03-01')
        self.assertEqual(d2.interp_distance_days, 1)
        self.assertEqual(d2.days_since_clear_thermal, 1)

        d4 = out['2026-03-04']
        self.assertEqual(d4.source_mode, 'carry')
        self.assertEqual(d4.nearest_thermal_day, '2026-03-03')
        self.assertEqual(d4.interp_distance_days, 1)
        self.assertEqual(d4.days_since_clear_thermal, 1)

    def test_gapfill_default_when_no_thermal_or_proxy(self):
        out = gapfill_etf_series(
            start_day=date(2026, 3, 1),
            end_day=date(2026, 3, 1),
            thermal_etf_by_day={},
            proxy_etf_by_day={},
        )
        d1 = out['2026-03-01']
        self.assertEqual(d1.source_mode, 'default')
        self.assertIsNone(d1.nearest_thermal_day)
        self.assertEqual(d1.interp_distance_days, 99)
        self.assertEqual(d1.days_since_clear_thermal, 99)
